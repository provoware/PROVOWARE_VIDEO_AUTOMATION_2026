from __future__ import annotations

import hashlib
import importlib.util
import stat
import ctypes
import errno
import json
import shlex
import os
import shutil
import subprocess
import tempfile
import time
import zipfile
import uuid
from pathlib import Path, PurePosixPath
from typing import Any, Callable

from .update_validation import UpdateCheck, read_manifest, safe_member, validate_update_package
from .safe_io import atomic_write_bytes, fsync_directory



from .update_result import UpdateInstallResult
from .update_candidate import (
    _safe_candidate_target, _unique_manifest_pairs, _release_record, _compact_release_records,
    _release_manifest_snapshot, _candidate_tree_snapshot, _sync_candidate_tree,
    _TREE_EXCLUDED_PARTS, _TREE_EXCLUDED_SUFFIXES,
)
from .update_rescue_starter import _check_starter_file, ensure_independent_starter, migrate_independent_controller
from .update_recovery import recover_update
from .update_install import prepare_candidate, verify_candidate, activate_candidate


def _atomic_write(path: Path, data: bytes, mode: int) -> None:
    atomic_write_bytes(path, data, mode=mode)


def _write_report(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    _atomic_write(path, (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"), 0o600)


def _fsync_directory(path: Path) -> None:
    # Dieselbe geprüfte Fail-Closed-Grenze wie bei atomaren Dateischreibvorgängen.
    fsync_directory(path)


def _sync_rename_parents(first: Path, second: Path) -> None:
    _fsync_directory(first.parent)
    if second.parent != first.parent:
        _fsync_directory(second.parent)


def _atomic_exchange_dirs(first: Path, second: Path) -> None:
    """Atomisch zwei vorhandene Verzeichnisse auf demselben Linux-Dateisystem tauschen.

    Anders als zwei aufeinanderfolgende os.replace-Aufrufe lässt RENAME_EXCHANGE
    den Installationsnamen auch bei abruptem Prozessende niemals unbesetzt.
    Auf nicht unterstützten Dateisystemen wird die Aktualisierung blockiert.
    """
    renameat2 = getattr(ctypes.CDLL(None, use_errno=True), "renameat2", None)
    if renameat2 is None:
        raise OSError(errno.ENOSYS, "Atomarer Linux-Verzeichnistausch nicht verfügbar")
    renameat2.argtypes = [
        ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint,
    ]
    renameat2.restype = ctypes.c_int
    at_fdcwd = -100
    rename_exchange = 2
    if renameat2(
        at_fdcwd, os.fsencode(first), at_fdcwd, os.fsencode(second), rename_exchange
    ) != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), str(first))


# Exact published predecessor at main be220243 (not a version string).
_LEGACY_RESCUE_SHA256 = "d9d730d7069405890a9cc589fb8d23f25e753a70eeb75929782c832290dacfe1"
# Exact published controller at main 783316e, before strict journal parsing.
_PREVIOUS_RESCUE_SHA256 = "51aceecd4c25d3c75122cca2c46c89af0002dca239d79862236827a801e115a2"

# Published controller from #337 and #338, before syncing both rename parents.
_STRICT_JOURNAL_RESCUE_SHA256 = "ff7557aea0001bbd1bfbc28419da41e2236f5e80d2cfaf7a97ca4af45a238694"


# Published controller before direct installation-link rejection.
_PRE_LINK_GUARD_RESCUE_SHA256 = "d9bac3982e692cb09afd5e90633ab8e2b69f946477bfdd1f75c1c47652111a1d"


_PRE_WORK_GUARD_RESCUE_SHA256 = "3cfce8763d982b57b50c9ed4e4a0ccf32d46fa889e53c47b732bbf05d9d06d17"


_PRE_ANCESTOR_GUARD_RESCUE_SHA256 = "333ea32758498a3546b15e5e19662ad5cc79a26d48f75818ec6468f320112321"


def _migrate_independent_controller(controller: Path, previous: bytes, replacement: bytes) -> None:
    migrate_independent_controller(
        controller, previous, replacement, _fsync_directory=_fsync_directory,
        _atomic_write=_atomic_write, _check_starter_file=_check_starter_file,
    )


def _ensure_independent_starter(install_root: Path) -> Path:
    return ensure_independent_starter(
        install_root, _pending_update_path=_pending_update_path, _check_starter_file=_check_starter_file,
        _atomic_write=_atomic_write, _migrate_independent_controller=_migrate_independent_controller,
        known_hashes={_LEGACY_RESCUE_SHA256, _PREVIOUS_RESCUE_SHA256, _STRICT_JOURNAL_RESCUE_SHA256,
                      _PRE_LINK_GUARD_RESCUE_SHA256, _PRE_WORK_GUARD_RESCUE_SHA256,
                      _PRE_ANCESTOR_GUARD_RESCUE_SHA256},
    )


def _unique_journal_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Update-Journal enthält doppelte JSON-Schlüssel.")
        result[key] = value
    return result


def _pending_update_path(install_root: Path) -> Path:
    return install_root.parent / f".{install_root.name}.update_pending.json"


def _remove_pending_update(journal: Path) -> None:
    journal.unlink(missing_ok=True)
    _fsync_directory(journal.parent)


def recover_interrupted_update(install_root: Path, *, failed_start: bool = False) -> bool:
    return recover_update(
        install_root, failed_start=failed_start, _pending_update_path=_pending_update_path,
        _unique_journal_pairs=_unique_journal_pairs, _sync_rename_parents=_sync_rename_parents,
        _fsync_directory=_fsync_directory, _remove_pending_update=_remove_pending_update,
        _atomic_exchange_dirs=_atomic_exchange_dirs,
    )


def finish_local_update_first_start(install_root: Path, *, normal_ui_ready: bool) -> str:
    """Lokalen Update-Rückfall erst nach echtem Erststart endgültig freigeben.

    'confirmed': neuer Stand gestartet; Sicherung bleibt für Nutzer erhalten.
    'restored': Start gescheitert; alte Version ist wieder aktiv.
    'none': kein entsprechendes neues Update wartet auf die Bestätigung.
    """
    install_root = Path(install_root)
    install_root = install_root.absolute()
    if ".." in install_root.parts or any(p.is_symlink() for p in (install_root, *install_root.parents)) or not install_root.is_dir():
        raise OSError("Programmstartpfad fehlt oder enthält symbolische Links.")
    journal = _pending_update_path(install_root)
    if journal.is_symlink():
        raise OSError("Update-Journal ist ein symbolischer Link.")
    if not journal.exists():
        return "none"
    if journal.is_symlink() or not journal.is_file():
        raise OSError("Update-Journal ist kein regulärer Eintrag.")
    record = json.loads(journal.read_text(encoding="utf-8"), object_pairs_hook=_unique_journal_pairs)
    if not isinstance(record, dict) or record.get("phase") != "awaiting_first_start":
        raise ValueError("Update-Journal enthält keine ausstehende Erststart-Bestätigung.")
    if normal_ui_ready:
        # Wiederanlauf prüft erst Pfade, Gerätekennung und Sicherungs-Inode.
        recover_interrupted_update(install_root)
        if not journal.exists():
            # Der alte Stand war schon wieder aktiviert.
            return "none"
        _remove_pending_update(journal)
        return "confirmed"
    if recover_interrupted_update(install_root, failed_start=True):
        return "restored"
    return "none"


def apply_update_package(
    package: Path,
    install_root: Path,
    current_version: str,
    progress: Callable[[str, str], None] | None = None,
    timeout: int = 240,
) -> UpdateInstallResult:
    """Install a local update through immutable candidate verification and atomic swap."""
    progress = progress or (lambda phase, detail: None)
    check = validate_update_package(package, current_version)
    if not check.valid:
        return UpdateInstallResult(False, check.version, check.message)
    install_root = Path(install_root).resolve()
    parent = install_root.parent
    if not install_root.is_dir() or install_root.is_symlink():
        return UpdateInstallResult(False, check.version, "Installationsordner wurde nicht gefunden oder ist ein Link.")
    work = Path(tempfile.mkdtemp(prefix=".videobatch_update_", dir=parent))
    candidate = work / "candidate"
    from .paths import state_dir

    report_dir = state_dir() / "updates"
    report_path = report_dir / f"update_{time.strftime('%Y%m%d_%H%M%S')}.json"
    backup = parent / f"{install_root.name}.backup_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex}"
    journal = _pending_update_path(install_root)
    activated = False
    try:
        prepare_candidate(
            package, install_root, candidate, progress, read_manifest=read_manifest,
            _safe_candidate_target=_safe_candidate_target, _atomic_write=_atomic_write,
        )
        failure = verify_candidate(
            candidate, check, report_path, progress, timeout,
            _release_manifest_snapshot=_release_manifest_snapshot,
            _candidate_tree_snapshot=_candidate_tree_snapshot, _write_report=_write_report,
        )
        if failure is not None:
            return failure
        activate_candidate(
            install_root, work, candidate, backup, journal, progress,
            _sync_candidate_tree=_sync_candidate_tree, _ensure_independent_starter=_ensure_independent_starter,
            _write_report=_write_report, _atomic_exchange_dirs=_atomic_exchange_dirs,
            _sync_rename_parents=_sync_rename_parents, _remove_pending_update=_remove_pending_update,
        )
        activated = True
        return UpdateInstallResult(
            True,
            check.version,
            "Update wurde unverändert geprüft, installiert und kann nach einem Neustart verwendet werden.",
            backup=str(backup),
            report=str(report_path),
        )
    except subprocess.TimeoutExpired:
        return UpdateInstallResult(False, check.version, "Der Update-Selbsttest hat das Zeitlimit überschritten.", report=str(report_path))
    except Exception as exc:
        if activated and backup.exists() and not install_root.exists():
            os.replace(backup, install_root)
        return UpdateInstallResult(
            False,
            check.version,
            f"Updateinstallation fehlgeschlagen: {exc}",
            backup=str(backup) if backup.exists() else "",
            report=str(report_path),
        )
    finally:
        # Bei einem unvollständigen Austausch muss die frühere Version im
        # temporären Kandidatenordner für den nächsten Start erhalten bleiben.
        if not journal.exists():
            shutil.rmtree(work, ignore_errors=True)
