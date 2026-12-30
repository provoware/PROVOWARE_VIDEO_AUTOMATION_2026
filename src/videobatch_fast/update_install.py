from __future__ import annotations

import json
import os
import shutil
import subprocess
import zipfile
from pathlib import PurePosixPath




from .update_result import UpdateInstallResult

def prepare_candidate(package, install_root, candidate, progress, *, read_manifest, _safe_candidate_target, _atomic_write):
    progress("prepare", "Kandidat wird aus der bestehenden Installation erzeugt.")
    shutil.copytree(install_root, candidate, symlinks=True)
    with zipfile.ZipFile(package) as archive:
        manifest = read_manifest(archive)
        for item in manifest["files"]:
            relative = PurePosixPath(str(item["path"]))
            target = _safe_candidate_target(candidate, relative)
            operation = str(item["operation"])
            if operation == "delete":
                if target.is_dir():
                    raise OSError(f"Update darf keine Verzeichnisse rekursiv löschen: {relative}")
                target.unlink(missing_ok=True)
                continue
            mode_text = str(item.get("mode", "0o644"))
            try:
                mode = int(mode_text, 8) if mode_text.startswith("0o") else int(mode_text)
            except ValueError:
                mode = 0o644
            _atomic_write(target, archive.read(str(relative)), mode & 0o777)


def verify_candidate(candidate, check, report_path, progress, timeout, *, _release_manifest_snapshot, _candidate_tree_snapshot, _write_report):
    progress("integrity", "Release-Manifest und Kandidat werden vor dem Selbsttest verglichen.")
    before = _release_manifest_snapshot(candidate)
    tree_before = _candidate_tree_snapshot(candidate)
    test_script = candidate / "scripts/dev/test.sh"
    if not test_script.is_file():
        test_script = candidate / "test.sh"
    if not test_script.is_file():
        return UpdateInstallResult(False, check.version, "Kandidat enthält kein test.sh.", report=str(report_path))
    env = {
        **os.environ,
        "PYTHONPATH": str(candidate / "src"),
        "PYTHONDONTWRITEBYTECODE": "1",
        "VIDEOBATCH_EXTERNAL_QUALITY_MODE": "auto",
        "VIDEOBATCH_EXTERNAL_WHEELHOUSE": "1",
    }
    progress("self_test", "Kandidat wird vollständig und schreibgeschützt geprüft.")
    result = subprocess.run(
        ["bash", str(test_script)],
        cwd=candidate,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
        errors="replace",
    )
    try:
        after = _release_manifest_snapshot(candidate)
        tree_after = _candidate_tree_snapshot(candidate)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        report = {
            "schema_version": 2,
            "version": check.version,
            "returncode": result.returncode,
            "candidate_unchanged": False,
            "integrity_error": str(exc),
            "stdout": result.stdout[-20_000:],
            "stderr": result.stderr[-20_000:],
        }
        _write_report(report_path, report)
        return UpdateInstallResult(
            False,
            check.version,
            "Selbsttest hat manifestierte Kandidatendateien verändert.",
            report=str(report_path),
        )
    unchanged = before == after and tree_before == tree_after
    report = {
        "schema_version": 2,
        "version": check.version,
        "returncode": result.returncode,
        "candidate_unchanged": unchanged,
        "manifest_files": len(after),
        "tree_files_before": len(tree_before),
        "tree_files_after": len(tree_after),
        "stdout": result.stdout[-20_000:],
        "stderr": result.stderr[-20_000:],
    }
    _write_report(report_path, report)
    if result.returncode != 0:
        return UpdateInstallResult(False, check.version, "Kandidat hat den Selbsttest nicht bestanden.", report=str(report_path))
    if not unchanged:
        return UpdateInstallResult(False, check.version, "Selbsttest hat manifestierte Kandidatendateien verändert.", report=str(report_path))

    return None

def activate_candidate(install_root, work, candidate, backup, journal, progress, *, _sync_candidate_tree, _ensure_independent_starter, _write_report, _atomic_exchange_dirs, _sync_rename_parents, _remove_pending_update):
    progress("activate", "Geprüfter Kandidat wird dauerhaft gespeichert und atomisch aktiviert.")
    _sync_candidate_tree(candidate)
    # An earlier backup is user data. Never delete or overwrite one for a
    # timestamp collision; a fresh opaque name is reserved for each update.
    if backup.exists() or backup.is_symlink():
        raise FileExistsError(f"Update-Sicherung bereits vorhanden: {backup}")
    if journal.exists() or journal.is_symlink():
        raise OSError("Vorherige Update-Transaktion nicht abgeschlossen; zuerst neu starten.")
    # The external launcher is installed BEFORE persisting a transaction.
    # A new broken STARTEN.sh or debug_launcher.py cannot disable recovery.
    _ensure_independent_starter(install_root)
    old_stat = install_root.stat()
    _write_report(journal, {
        "schema_version": 1,
        "install_root": str(install_root),
        "candidate": str(candidate),
        "backup": str(backup),
        "old_device": old_stat.st_dev,
        "old_inode": old_stat.st_ino,
    })
    # _write_report nutzt atomar schreibende safe_io-Routine
    # und synchronisiert den übergeordneten Ordner bereits selbst.
    exchanged = False
    try:
        # Der alte Programmordner bleibt während des gesamten Wechsels
        # jederzeit unter einem Namen erreichbar. Beide Seiten liegen
        # auf demselben Datenträger; kein nicht-atomarer Zwischenzustand.
        _atomic_exchange_dirs(install_root, candidate)
        exchanged = True
        _sync_rename_parents(install_root, candidate)
        # Erst nach dem Austausch wird die alte Version gesichert.
        # Bei SIGKILL davor liegt sie weiterhin im Arbeitsordner.
        os.replace(candidate, backup)
        _sync_rename_parents(backup, candidate)
        # Noch KEINE Bestätigung: erst der erste echte normale Qt-Start
        # beendet die Transaktion. Ein fehlerhafter Erststart fällt zurück.
        _write_report(journal, {
            "schema_version": 1,
            "phase": "awaiting_first_start",
            "install_root": str(install_root),
            "candidate": str(candidate),
            "backup": str(backup),
            "old_device": old_stat.st_dev,
            "old_inode": old_stat.st_ino,
        })
    except Exception:
        if exchanged:
            old_location = backup if backup.exists() else candidate
            if old_location.exists() and not old_location.is_symlink():
                _atomic_exchange_dirs(install_root, old_location)
                _sync_rename_parents(install_root, old_location)
                if old_location == backup:
                    # Hier liegt nach dem Rücktausch der fehlgeschlagene
                    # neue Kandidat, nicht die frühere Sicherung.
                    failed_candidate = work / "failed_candidate"
                    os.replace(backup, failed_candidate)
                    _sync_rename_parents(backup, failed_candidate)
        # Nach dokumentiertem Rückfall kann das Journal entfernt werden.
        if not exchanged or (install_root.exists() and install_root.stat().st_ino == old_stat.st_ino):
            _remove_pending_update(journal)
        raise
