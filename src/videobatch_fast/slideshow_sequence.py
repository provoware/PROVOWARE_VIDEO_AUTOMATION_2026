from __future__ import annotations

from datetime import datetime
from pathlib import Path
import random
import os
import selectors
import signal
import time
import subprocess
import sys
import stat
from typing import Iterable

from .exif_metadata import read_exif_dates

ORDER_MANUAL = "manual"
ORDER_ALPHABETICAL = "alphabetical"
ORDER_CAPTURE_DATE = "capture_date"
ORDER_RANDOM = "random"
ORDER_MODES = {ORDER_MANUAL, ORDER_ALPHABETICAL, ORDER_CAPTURE_DATE, ORDER_RANDOM}

_EXIF_DATE_TAGS = (36867, 36868, 306)  # DateTimeOriginal, DateTimeDigitized, DateTime
_EXIF_FORMATS = ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S")


def _capture_datetime(path: Path) -> datetime | None:
    tags = read_exif_dates(path)
    for tag in _EXIF_DATE_TAGS:
        for fmt in _EXIF_FORMATS:
            try:
                return datetime.strptime(tags.get(tag, ""), fmt)
            except ValueError:
                continue
    return _isolated_capture_datetime(path)


_PILLOW_WORKER = """
import resource
import sys
resource.setrlimit(resource.RLIMIT_AS, (256 * 1024**2, 256 * 1024**2))
resource.setrlimit(resource.RLIMIT_CPU, (2, 3))
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
from PIL import Image
from datetime import datetime
import warnings
warnings.simplefilter("error", Image.DecompressionBombWarning)
try:
    with Image.open(sys.argv[1]) as image:
        exif = image.getexif()
        for tag in (36867, 36868, 306):
            value = str(exif.get(tag, "")).strip().replace(chr(0), "")
            for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
                try:
                    print(datetime.strptime(value, fmt).isoformat())
                    sys.exit(0)
                except ValueError:
                    continue
except (OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
    pass
"""


def _isolated_capture_datetime(path: Path) -> datetime | None:
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            return None
        with subprocess.Popen(
            [sys.executable, "-I", "-c", _PILLOW_WORKER, str(path.absolute())],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, start_new_session=True,
        ) as process:
            deadline = time.monotonic() + 5
            output = bytearray()
            try:
                assert process.stdout is not None
                with selectors.DefaultSelector() as selector:
                    selector.register(process.stdout, selectors.EVENT_READ)
                    while True:
                        remaining = deadline - time.monotonic()
                        if remaining <= 0 or not selector.select(remaining):
                            return None
                        chunk = os.read(process.stdout.fileno(), 65 - len(output))
                        if not chunk:
                            break
                        output.extend(chunk)
                        if len(output) > 64:
                            return None
                if process.wait(timeout=max(0, deadline - time.monotonic())) != 0:
                    return None
                return datetime.fromisoformat(output.decode("ascii").strip())
            finally:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def capture_timestamp(path: Path) -> float:
    captured = _capture_datetime(path)
    if captured is not None:
        try:
            return captured.timestamp()
        except (OverflowError, OSError, ValueError):
            # Ungültige EXIF-Jahreszahlen dürfen die Diashow-Sortierung nicht abbrechen.
            pass
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def _existing_anchor(value: Path | str | None, candidates: list[Path]) -> Path | None:
    if value is None:
        return None
    target = Path(value)
    return target if target in candidates else None


def apply_anchors(
    paths: Iterable[Path],
    *,
    start_image: Path | str | None = None,
    end_image: Path | str | None = None,
) -> list[Path]:
    result = list(dict.fromkeys(Path(item) for item in paths))
    start = _existing_anchor(start_image, result)
    end = _existing_anchor(end_image, result)
    if start is not None:
        result.remove(start)
        result.insert(0, start)
    if end is not None and end != start:
        result.remove(end)
        result.append(end)
    return result


def order_images(
    paths: Iterable[Path],
    mode: str = ORDER_MANUAL,
    *,
    random_seed: int = 0,
    start_image: Path | str | None = None,
    end_image: Path | str | None = None,
) -> list[Path]:
    result = list(dict.fromkeys(Path(item) for item in paths))
    selected = mode if mode in ORDER_MODES else ORDER_MANUAL
    if selected == ORDER_ALPHABETICAL:
        result.sort(key=lambda path: (path.name.casefold(), str(path).casefold()))
    elif selected == ORDER_CAPTURE_DATE:
        result.sort(key=lambda path: (capture_timestamp(path), path.name.casefold()))
    elif selected == ORDER_RANDOM:
        random.Random(int(random_seed)).shuffle(result)
    return apply_anchors(result, start_image=start_image, end_image=end_image)


def reverse_images(
    paths: Iterable[Path],
    *,
    start_image: Path | str | None = None,
    end_image: Path | str | None = None,
) -> list[Path]:
    return apply_anchors(reversed(list(paths)), start_image=start_image, end_image=end_image)


def move_image(
    paths: Iterable[Path],
    source_index: int,
    target_index: int,
    *,
    start_image: Path | str | None = None,
    end_image: Path | str | None = None,
) -> list[Path]:
    result = list(paths)
    if not result:
        return result
    source = max(0, min(len(result) - 1, int(source_index)))
    target = max(0, min(len(result) - 1, int(target_index)))
    item = result.pop(source)
    result.insert(target, item)
    return apply_anchors(result, start_image=start_image, end_image=end_image)
