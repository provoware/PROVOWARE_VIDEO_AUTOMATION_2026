from __future__ import annotations

import json
import math
import stat
import subprocess
from pathlib import Path
from typing import Any

from .models import PairJob
from .probe import ffmpeg_path, ffprobe_path


def _positive_duration(raw: Any) -> float | None:
    try:
        value = float(raw)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if math.isfinite(value) and value > 0 else None


def _decoded_duration(progress: str) -> float | None:
    # Only the terminal progress block proves that decoding reached the end.
    values: dict[str, str] = {}
    for line in progress.splitlines():
        key, separator, value = line.partition("=")
        if separator:
            values[key] = value
        if key == "progress":
            if value == "end":
                micros = _positive_duration(values.get("out_time_us"))
                return micros / 1_000_000 if micros is not None else None
            values.clear()
    return None


def _decode_output(path: Path, duration: float) -> tuple[bool, str]:
    binary = ffmpeg_path()
    if not binary:
        return False, "FFmpeg fehlt für die vollständige Dekodierprüfung."
    timeout = max(45.0, min(900.0, 60.0 + duration * 0.75))
    command = [
        binary,
        "-hide_banner",
        "-v",
        "error",
        "-xerror",
        "-nostdin",
        "-nostats",
        "-abort_on",
        "empty_output+empty_output_stream",
        "-progress",
        "pipe:1",
        "-i",
        str(path),
        "-map",
        "0:v:0",
        "-map",
        "0:a:0",
        "-f",
        "null",
        "-",
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            errors="replace",
        )
    except subprocess.TimeoutExpired:
        return False, f"Die vollständige Dekodierprüfung überschritt {timeout:.0f} Sekunden."
    except OSError as exc:
        return False, f"Die vollständige Dekodierprüfung konnte nicht gestartet werden: {exc}"
    if result.returncode != 0 or result.stderr.strip():
        details = (result.stderr or result.stdout or "unbekannter Dekodierfehler").strip().splitlines()
        return False, f"Dekodierfehler: {(details[-1] if details else 'unbekannt')[:400]}"
    decoded = _decoded_duration(result.stdout)
    if decoded is None:
        return False, "Der Abschluss der vollständigen Dekodierung konnte nicht bestätigt werden."
    if decoded < duration * 0.94 or decoded > duration * 1.08 + 0.5:
        return False, f"Dekodierte Dauer weicht ab ({decoded:.1f} statt {duration:.1f} Sekunden)."
    return True, "vollständig dekodiert"


def verify_output(path: Path, job: PairJob, mode: str = "Schnell") -> tuple[bool, str]:
    try:
        info = path.stat()
    except OSError:
        return False, "Ausgabedatei fehlt oder ist nicht erreichbar."
    if not stat.S_ISREG(info.st_mode) or info.st_size == 0:
        return False, "Ausgabedatei ist leer oder keine reguläre Datei."
    binary = ffprobe_path()
    if not binary:
        return False, "FFprobe fehlt."
    entries = "format=duration:stream=codec_type,codec_name,width,height,duration"
    try:
        result = subprocess.run(
            [binary, "-v", "error", "-show_entries", entries, "-of", "json", str(path)],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
            errors="replace",
        )
        if result.stderr.strip():
            return False, "FFprobe meldet einen Fehler in der Ausgabedatei."
        payload = json.loads(result.stdout or "{}")
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return False, "Die Ausgabedatei konnte nicht geprüft werden."
    if not isinstance(payload, dict) or not isinstance(payload.get("streams"), list):
        return False, "Die Ausgabedatei konnte nicht geprüft werden."
    streams = [stream for stream in payload["streams"] if isinstance(stream, dict)]
    kinds = {stream.get("codec_type") for stream in streams}
    if not {"audio", "video"}.issubset(kinds):
        return False, "Audio- oder Videostream fehlt."
    container = payload.get("format")
    duration = _positive_duration(container.get("duration")) if isinstance(container, dict) else None
    expected = job.audio_info.duration or 0
    if duration is None:
        return False, "Die Ausgabedauer ist ungültig."
    if expected and duration < max(0.2, expected * 0.94):
        return False, f"Die Ausgabe ist zu kurz ({duration:.1f} statt {expected:.1f} Sekunden)."
    if expected and duration > expected * 1.08 + 0.5:
        return False, f"Die Ausgabe ist unerwartet lang ({duration:.1f} statt {expected:.1f} Sekunden)."
    stream_durations = [_positive_duration(stream.get("duration")) for stream in streams]
    known_stream_durations = [value for value in stream_durations if value is not None]
    if len(known_stream_durations) >= 2 and max(known_stream_durations) - min(known_stream_durations) > max(1.0, duration * 0.03):
        return False, "Audio- und Videostream enden deutlich unterschiedlich."
    if mode == "Vollständig":
        decoded, decode_message = _decode_output(path, max(duration, expected))
        if not decoded:
            return False, decode_message
        return True, f"Video und Audio vorhanden · Dauer {duration:.1f} Sekunden · {decode_message}."
    return True, f"Video und Audio vorhanden · Dauer {duration:.1f} Sekunden."
