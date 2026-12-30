from __future__ import annotations

import hashlib
import shlex
import os
from pathlib import Path




def _check_starter_file(path: Path) -> bytes | None:
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise OSError(f"Externer Sicherheitsstarter widersprüchlich; nicht überschreiben: {path}")
    return path.read_bytes() if path.exists() else None


def migrate_independent_controller(controller: Path, previous: bytes, replacement: bytes, *, _fsync_directory, _atomic_write, _check_starter_file) -> None:
    """Preserve the known old inode before atomically replacing its active name."""
    digest = hashlib.sha256(previous).hexdigest()
    archive = controller.with_name(f"{controller.name}.legacy-{digest}")
    if _check_starter_file(archive) is None:
        # link fails rather than overwrites if another file already occupies the name.
        os.link(controller, archive, follow_symlinks=False)
    if _check_starter_file(archive) != previous or _check_starter_file(controller) != previous:
        raise OSError("Sicherheitsstarter oder Migrationssicherung verändert; Update blockiert.")
    # Also synchronize on retry: an earlier attempt may have failed after link().
    _fsync_directory(controller.parent)
    _atomic_write(controller, replacement, 0o700)


def ensure_independent_starter(install_root: Path, *, _pending_update_path, _check_starter_file, _atomic_write, _migrate_independent_controller, known_hashes) -> Path:
    """Provision rescue; migrate only the exact known predecessor, before a transaction."""
    journal = _pending_update_path(install_root)
    if journal.exists() or journal.is_symlink():
        raise OSError("Vorherige Update-Transaktion nicht abgeschlossen; zuerst neu starten.")
    parent = install_root.parent
    source = Path(__file__).resolve().parents[2] / "scripts" / "local_update_rescue.py"
    if not source.is_file() or source.is_symlink():
        raise OSError("Unabhängiges Startprogramm fehlt; lokales Update blockiert.")
    controller = parent / f".{install_root.name}.independent_start.py"
    launcher = parent / f"{install_root.name}-SICHER-STARTEN.sh"
    controller_bytes = source.read_bytes()
    root_name = shlex.quote(install_root.name)
    rescue_name = shlex.quote(controller.name)
    wrapper_bytes = (
        "#!/usr/bin/env bash\n"
        "set -Eeuo pipefail\n"
        'BASE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"\n'
        f"APP={root_name}\n"
        f"HELPER={rescue_name}\n"
        'exec "${VIDEOBATCH_BOOTSTRAP_PYTHON:-python3}" "$BASE/$HELPER" "$BASE/$APP" "$@"\n'
    ).encode("utf-8")
    existing_wrapper = _check_starter_file(launcher)
    existing_controller = _check_starter_file(controller)
    if existing_wrapper is not None and existing_wrapper != wrapper_bytes:
        raise OSError(f"Externer Sicherheitsstarter widersprüchlich; nicht überschreiben: {launcher}")
    if existing_controller is None:
        _atomic_write(controller, controller_bytes, 0o700)
    elif existing_controller != controller_bytes:
        if hashlib.sha256(existing_controller).hexdigest() not in known_hashes:
            raise OSError(f"Externer Sicherheitsstarter widersprüchlich; nicht überschreiben: {controller}")
        _migrate_independent_controller(controller, existing_controller, controller_bytes)
    if existing_wrapper is None:
        _atomic_write(launcher, wrapper_bytes, 0o700)
    return launcher
