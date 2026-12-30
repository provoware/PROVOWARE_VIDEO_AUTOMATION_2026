from __future__ import annotations

import json
from pathlib import Path




def recover_update(install_root: Path, *, failed_start: bool, _pending_update_path,
                   _unique_journal_pairs, _sync_rename_parents, _fsync_directory,
                   _remove_pending_update, _atomic_exchange_dirs) -> bool:
    """Vor dem normalen GUI-Start eine unfertige lokale Installation zurückholen.

    Liefert True, wenn der bisherige bestätigte Programmordner wieder
    aktiviert wurde. Fehlen eindeutige Belege, wird nicht blind umbenannt.
    """
    install_root = Path(install_root)
    install_root = install_root.absolute()
    if ".." in install_root.parts or any(p.is_symlink() for p in (install_root, *install_root.parents)) or not install_root.is_dir():
        raise OSError("Programmstartpfad fehlt oder enthält symbolische Links.")
    journal = _pending_update_path(install_root)
    if journal.is_symlink():
        raise OSError("Update-Journal ist ein symbolischer Link.")
    if not journal.exists():
        return False
    if journal.is_symlink() or not journal.is_file():
        raise OSError("Update-Wiederanlaufdatei ist kein regulärer Eintrag.")
    record = json.loads(journal.read_text(encoding="utf-8"), object_pairs_hook=_unique_journal_pairs)
    if not isinstance(record, dict) or record.get("schema_version") != 1:
        raise ValueError("Update-Wiederanlaufdatei hat ein ungültiges Format.")
    if record.get("install_root") != str(install_root):
        raise ValueError("Update-Wiederanlaufdatei gehört zu einer anderen Installation.")
    candidate, backup, parent, phase, old_id = _recovery_paths(install_root, record)
    if not install_root.is_dir() or install_root.is_symlink():
        raise OSError("Programmstartordner fehlt; keine automatische riskante Reparatur.")
    current = install_root.stat()
    if (current.st_dev, current.st_ino) == old_id:
        # A previous rollback may have completed the rename but failed to sync.
        if candidate.parent.is_symlink():
            raise OSError("Update-Arbeitsordner ist ein symbolischer Link.")
        if candidate.parent.exists():
            _sync_rename_parents(install_root, candidate)
        else:
            _fsync_directory(parent)
        _remove_pending_update(journal)
        return False
    old_locations = []
    for location in (candidate, backup):
        if location.is_dir() and not location.is_symlink():
            info = location.stat()
            if (info.st_dev, info.st_ino) == old_id:
                old_locations.append(location)
    if phase == "awaiting_first_start" and not failed_start:
        # Ein aktivierter Kandidat darf zuerst EINMAL real starten.
        # Das Journal bleibt bis zur bestätigten Qt-Bereitschaft erhalten.
        if len(old_locations) != 1:
            raise OSError("Letzte bestätigte Installation ist nicht eindeutig gesichert.")
        return False
    for location in old_locations:
        if location.is_dir() and not location.is_symlink():
            info = location.stat()
            if (info.st_dev, info.st_ino) == old_id:
                _atomic_exchange_dirs(install_root, location)
                _sync_rename_parents(install_root, location)
                _remove_pending_update(journal)
                return True
    raise OSError("Bisherige Installation nicht zweifelsfrei auffindbar; manuelle Diagnose nötig.")


def _recovery_paths(install_root, record):
    candidate = Path(str(record.get("candidate", "")))
    backup = Path(str(record.get("backup", "")))
    parent = install_root.parent
    if (
        candidate.name != "candidate"
        or candidate.parent.parent != parent
        or not candidate.parent.name.startswith(".videobatch_update_")
        or backup.parent != parent
        or not backup.name.startswith(install_root.name + ".backup_")
    ):
        raise ValueError("Update-Wiederanlaufdatei enthält unzulässige Pfade.")
    if candidate.parent.is_symlink():
        raise OSError("Update-Arbeitsordner ist ein symbolischer Link.")
    phase = record.get("phase", "exchanging")
    if phase not in {"exchanging", "awaiting_first_start"}:
        raise ValueError("Update-Wiederanlaufdatei meldet eine unbekannte Phase.")
    old_id = (int(record["old_device"]), int(record["old_inode"]))
    return candidate, backup, parent, phase, old_id
