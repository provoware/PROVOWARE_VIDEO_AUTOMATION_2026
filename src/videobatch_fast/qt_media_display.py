from __future__ import annotations
from datetime import datetime
from pathlib import Path


def media_size_text(size: int) -> str:
    value = float(max(0, size))
    units = ("B", "KB", "MB", "GB", "TB")
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} TB"


def media_path_display_text(path: Path) -> str:
    try:
        stat = path.stat()
        changed = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M")
        return f"{path.name}\n{media_size_text(stat.st_size)} · geändert {changed}"
    except OSError:
        return f"{path.name}\nGröße / Änderungsdatum nicht verfügbar"


def media_path_sort_key(path: Path, mode: str) -> tuple[object, ...]:
    try:
        stat = path.stat()
        modified = float(stat.st_mtime)
        size = int(stat.st_size)
    except OSError:
        modified = 0.0
        size = -1
    stable = (path.name.casefold(), str(path).casefold())
    if mode == "modified":
        return (-modified, *stable)
    if mode == "size":
        return (-size, *stable)
    return stable
