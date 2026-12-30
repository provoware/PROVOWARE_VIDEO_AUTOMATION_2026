from __future__ import annotations
import hashlib
import traceback
from pathlib import Path
from types import TracebackType
from .event_logging import safe_text


def _portable_source_path(filename: str) -> str:
    text = safe_text(filename, 2000)
    try:
        parts = Path(text).parts
    except (OSError, ValueError):
        return text
    for marker in ("src", "tests", "scripts"):
        if marker in parts:
            index = parts.index(marker)
            return Path(*parts[index:]).as_posix()
    return Path(text).name or text


def _trace_details(tb: TracebackType | None) -> tuple[str, int, str]:
    if tb is None:
        return "<unknown>", 0, "<unknown>"
    frames = traceback.extract_tb(tb)
    if not frames:
        return "<unknown>", 0, "<unknown>"
    frame = frames[-1]
    return (
        _portable_source_path(frame.filename),
        int(frame.lineno),
        safe_text(frame.name, 240),
    )


def _fingerprint(
    *,
    exception_type: str,
    message: str,
    source_file: str,
    source_function: str,
) -> str:
    canonical = "\n".join((exception_type, message, source_file, source_function))
    return hashlib.sha256(canonical.encode("utf-8", errors="replace")).hexdigest()[:24]
