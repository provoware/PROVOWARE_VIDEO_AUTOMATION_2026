from __future__ import annotations
import fcntl
import os
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator


PREVIEW_CACHE_SUBDIR = "previews"
PREVIEW_CACHE_MAX_BYTES = 1024 * 1024 * 1024
PREVIEW_CACHE_MAX_FILES = 2_000
PREVIEW_CACHE_MIN_FILE_BYTES = 100
PREVIEW_CACHE_TEMP_SUFFIX = ".partial"
PREVIEW_CACHE_STATUS_FILE = ".last-prune"
PREVIEW_CACHE_LOCK_SUBDIR = ".locks"
PREVIEW_CACHE_LOCK_TIMEOUT_SECONDS = 35.0
PREVIEW_CACHE_STALE_PARTIAL_SECONDS = 120.0
_CACHE_KEY_LENGTH = 24
_CACHE_KEY_CHARS = frozenset("0123456789abcdef")

class PreviewError(RuntimeError):
    pass


def _is_cache_key(value: str) -> bool:
    return len(value) == _CACHE_KEY_LENGTH and all(
        character in _CACHE_KEY_CHARS for character in value
    )


def _is_managed_preview(path: Path) -> bool:
    return path.suffix.lower() == ".png" and _is_cache_key(path.stem)


def _is_managed_partial(path: Path) -> bool:
    name = path.name
    if not name.startswith(".") or not name.endswith(PREVIEW_CACHE_TEMP_SUFFIX):
        return False
    body = name[1 : -len(PREVIEW_CACHE_TEMP_SUFFIX)]
    key, separator, process_id = body.partition(".png.")
    return bool(separator) and _is_cache_key(key) and process_id.isdigit()


def _cache_entries(directory: Path) -> list[tuple[Path, int, int]]:
    entries: list[tuple[Path, int, int]] = []
    try:
        candidates = tuple(directory.iterdir())
    except OSError:
        return entries
    for path in candidates:
        if not _is_managed_preview(path) or not path.is_file():
            continue
        try:
            stat = path.stat()
        except OSError:
            continue
        entries.append((path, stat.st_size, stat.st_atime_ns))
    return entries


def _record_prune(directory: Path) -> str:
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    marker = directory / PREVIEW_CACHE_STATUS_FILE
    temporary = marker.with_name(
        f".{marker.name}.{os.getpid()}.{threading.get_ident()}{PREVIEW_CACHE_TEMP_SUFFIX}"
    )
    try:
        temporary.write_text(stamp, encoding="utf-8")
        os.replace(temporary, marker)
    except OSError:
        temporary.unlink(missing_ok=True)
    return stamp


def _read_last_prune(directory: Path) -> str:
    try:
        return (directory / PREVIEW_CACHE_STATUS_FILE).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


@contextmanager
def preview_generation_lock(
    target: Path,
    *,
    timeout_seconds: float = PREVIEW_CACHE_LOCK_TIMEOUT_SECONDS,
) -> Iterator[None]:
    """Serialize generation for one cache key across threads and Kubuntu processes."""
    lock_directory = target.parent / PREVIEW_CACHE_LOCK_SUBDIR
    lock_path = lock_directory / f"{target.stem}.lock"
    timeout = max(0.0, float(timeout_seconds))
    try:
        lock_directory.mkdir(parents=True, exist_ok=True)
        handle = lock_path.open("a+b")
    except OSError as exc:
        raise PreviewError("Die Vorschau-Sperre konnte nicht sicher vorbereitet werden.") from exc

    deadline = time.monotonic() + timeout
    acquired = False
    try:
        while True:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
                break
            except BlockingIOError as exc:
                if time.monotonic() >= deadline:
                    raise PreviewError(
                        "Die identische Vorschau wird bereits erzeugt. Bitte erneut versuchen."
                    ) from exc
                time.sleep(0.05)
            except OSError as exc:
                raise PreviewError("Die Vorschau-Sperre konnte nicht aktiviert werden.") from exc
        yield
    finally:
        if acquired:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
        handle.close()


def _touch_cache_hit(path: Path) -> None:
    try:
        now = time.time_ns()
        stat = path.stat()
        if now - stat.st_atime_ns >= 60_000_000_000:
            os.utime(path, ns=(now, stat.st_mtime_ns))
    except OSError:
        pass
