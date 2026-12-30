from __future__ import annotations

import hashlib
import importlib.util
import stat
import json
import os
from pathlib import Path, PurePosixPath
from typing import Any

from .update_validation import safe_member
from .safe_io import fsync_directory



def _safe_candidate_target(candidate: Path, relative: PurePosixPath) -> Path:
    target = candidate.joinpath(*relative.parts)
    parent = target.parent
    while parent != candidate.parent:
        if parent.is_symlink():
            raise OSError(f"Update-Ziel liegt unter einem symbolischen Link: {relative}")
        if parent == candidate:
            break
        parent = parent.parent
    if target.is_symlink():
        raise OSError(f"Update-Ziel ist ein symbolischer Link: {relative}")
    resolved_parent = target.parent.resolve()
    if resolved_parent != candidate and candidate not in resolved_parent.parents:
        raise OSError(f"Update-Ziel verlässt den Kandidaten: {relative}")
    return target


def _unique_manifest_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Doppelter Release-Manifest-Schlüssel: {key}")
        result[key] = value
    return result


def _release_record(root: Path, path: Path) -> dict[str, Any]:
    relative = path.relative_to(root)
    target = _safe_candidate_target(root, PurePosixPath(relative.as_posix()))
    if not target.is_file() or target.is_symlink():
        raise OSError(f"Release-Datei fehlt oder ist ein Link: {relative}")
    raw = target.read_bytes()
    return {
        "path": relative.as_posix(),
        "size": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "mode": "0o755" if target.stat().st_mode & 0o111 else "0o644",
    }


def _compact_release_records(root: Path) -> list[dict[str, Any]]:
    # Load the existing release selection contract from the running, trusted
    # installation, never from an unverified update candidate or its Git index.
    source = Path(__file__).resolve().parents[2] / "scripts/release_file_contract.py"
    spec = importlib.util.spec_from_file_location("_videobatch_release_selection", source)
    if spec is None or spec.loader is None:
        raise OSError("Vertrauenswürdiger Release-Dateivertrag fehlt.")
    contract = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(contract)
    return [_release_record(root, path) for path in contract.candidate_release_files(root)]


def _release_manifest_snapshot(root: Path) -> dict[str, str]:
    manifest_path = _safe_candidate_target(root, PurePosixPath("RELEASE_MANIFEST.json"))
    if not manifest_path.is_file():
        raise OSError("Kandidat enthält kein RELEASE_MANIFEST.json.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"), object_pairs_hook=_unique_manifest_pairs)
    if not isinstance(manifest, dict) or type(manifest.get("file_count")) is not int:
        raise OSError("Release-Manifest enthält keine gültige Dateizahl.")
    if type(manifest.get("schema_version")) is not int:
        raise OSError("Unbekanntes Release-Manifestformat.")
    count = manifest["file_count"]
    if count <= 0:
        raise OSError("Release-Manifest enthält keine Dateien.")
    if manifest.get("schema_version") == 3 and manifest.get("representation") == "compact":
        if "files" in manifest:
            raise OSError("Kompaktes Release-Manifest enthält eine mehrdeutige Dateiliste.")
        records = _compact_release_records(root)
        encoded = json.dumps(records, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        if len(records) != count or hashlib.sha256(encoded).hexdigest() != manifest.get("files_sha256"):
            raise OSError("Kompaktes Release-Manifest stimmt nicht mit Kandidatendateien überein.")
        return {str(item["path"]): str(item["sha256"]) for item in records}
    if manifest.get("schema_version") != 2 or "representation" in manifest or "files_sha256" in manifest:
        raise OSError("Unbekanntes Release-Manifestformat.")
    items = manifest.get("files")
    if not isinstance(items, list):
        raise OSError("Release-Manifest enthält keine gültige Dateiliste.")
    snapshot: dict[str, str] = {}
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            raise OSError("Ungültiger Release-Dateieintrag.")
        name = item["path"]
        relative = PurePosixPath(name)
        if not safe_member(name) or name != relative.as_posix() or name == "." or name in snapshot:
            raise OSError(f"Release-Manifest enthält unsicheren oder doppelten Pfad: {name}")
        actual = _release_record(root, root.joinpath(*relative.parts))
        if actual != item:
            raise OSError(f"Release-Datei stimmt nicht mit Manifest überein: {relative}")
        snapshot[name] = str(actual["sha256"])
    if count != len(snapshot):
        raise OSError("Release-Manifest-Dateizahl stimmt nicht.")
    return snapshot


_TREE_EXCLUDED_PARTS = {"__pycache__", ".git", ".pytest_cache", ".venv", "visual_actual", "quarantine", "keys", "diagnostics", "actual", "diff"}
_TREE_EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".pvak", ".coverage"}


def _candidate_tree_snapshot(root: Path) -> dict[str, str]:
    snapshot: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if any(part in _TREE_EXCLUDED_PARTS for part in relative.parts) or path.suffix in _TREE_EXCLUDED_SUFFIXES:
            continue
        mode = path.lstat().st_mode
        if stat.S_ISLNK(mode):
            # Never follow links; protect the existing link target string.
            value = "link:" + os.readlink(path)
        elif stat.S_ISREG(mode):
            value = "file:" + hashlib.sha256(path.read_bytes()).hexdigest()
        elif stat.S_ISDIR(mode):
            continue
        else:
            raise OSError(f"Kandidat enthält einen unzulässigen Dateityp: {relative}")
        snapshot[relative.as_posix()] = f"{mode & 0o7777:o}:{value}"
    return snapshot

def _sync_candidate_tree(root: Path) -> None:
    """Persist copied content and directory entries before publishing the journal."""
    def walk_error(exc: OSError) -> None:
        raise exc

    for directory, _subdirs, filenames in os.walk(root, topdown=False, onerror=walk_error, followlinks=False):
        folder = Path(directory)
        for name in filenames:
            path = folder / name
            mode = path.lstat().st_mode
            if stat.S_ISLNK(mode):
                continue
            if not stat.S_ISREG(mode):
                raise OSError(f"Nichtreguläre Kandidatendatei: {path}")
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            try:
                if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                    raise OSError(f"Kandidatendatei hat ihren Typ geändert: {path}")
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
        fsync_directory(folder)
    fsync_directory(root.parent)
