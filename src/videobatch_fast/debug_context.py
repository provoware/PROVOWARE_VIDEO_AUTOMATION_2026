from __future__ import annotations
import os
import threading
import traceback
from pathlib import Path
from types import TracebackType


def _safe_cwd() -> str:
    try:
        return str(Path.cwd())
    except OSError as exc:
        return f"<Arbeitsordner nicht mehr erreichbar: {exc}>"


def _trace_location(tb: TracebackType | None) -> str:
    if tb is None:
        return "Kein Python-Traceback verfügbar."
    frames = traceback.extract_tb(tb)
    if not frames:
        return "Kein Python-Traceback verfügbar."
    frame = frames[-1]
    return f"{frame.filename}:{frame.lineno} · {frame.name}()"


def _writable_directory(candidate: Path) -> Path | None:
    try:
        candidate.mkdir(parents=True, exist_ok=True)
        probe = candidate / f".write-test-{os.getpid()}-{threading.get_ident()}"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return candidate
    except OSError:
        return None
