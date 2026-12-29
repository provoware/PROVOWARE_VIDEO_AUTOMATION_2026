from __future__ import annotations

import json
import hashlib
import math
from functools import lru_cache
from dataclasses import dataclass, asdict
from pathlib import Path
from collections import OrderedDict
from threading import Lock
from operator import mul

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QImageReader

from .preview_service import MAX_PREVIEW_FILE_BYTES, MAX_PREVIEW_PIXELS

from .registry import PROJECT_ROOT, load_json


@dataclass(frozen=True, slots=True)
class VisualComparison:
    scenario_id: str
    passed: bool
    mean_difference: float
    dhash_distance: int
    baseline: str
    actual: str
    message: str


def _read_image(path: Path) -> QImage:
    if not path.is_file() or path.stat().st_size > MAX_PREVIEW_FILE_BYTES:
        raise ValueError(f"Ungültige Bilddatei: {path}")
    reader = QImageReader(str(path))
    size = reader.size()
    if not size.isValid() or size.width() * size.height() > MAX_PREVIEW_PIXELS:
        raise ValueError(f"Ungültige Bilddimensionen: {path}")
    image = reader.read()
    if image.isNull():
        raise ValueError(f"Bild nicht lesbar: {path}")
    return image


def _resize(image: QImage, width: int, height: int, *, smooth: bool = True) -> QImage:
    return image.scaled(width, height, Qt.AspectRatioMode.IgnoreAspectRatio,
                        Qt.TransformationMode.SmoothTransformation if smooth
                        else Qt.TransformationMode.FastTransformation)


def _rgb(image: QImage) -> bytes:
    rgb = image.convertToFormat(QImage.Format.Format_RGB888)
    stride = rgb.bytesPerLine()
    width = rgb.width() * 3
    data = rgb.constBits()
    return b"".join(data[y*stride:y*stride+width] for y in range(rgb.height()))


_FILTER_BITS = 22


def _lanczos(value: float) -> float:
    if value == 0:
        return 1.0
    if abs(value) >= 3:
        return 0.0
    angle = math.pi * value
    return (math.sin(angle) / angle) * (math.sin(angle / 3) / (angle / 3))


@lru_cache(maxsize=32)
def _filter_weights(source: int, target: int) -> tuple:
    scale = source / target
    stretch = max(1.0, scale)
    support = 3.0 * stretch
    rows = []
    for index in range(target):
        center = (index + 0.5) * scale
        start = max(0, int(center - support + 0.5))
        end = min(source, int(center + support + 0.5))
        weights = [_lanczos((pixel - center + 0.5) / stretch)
                   for pixel in range(start, end)]
        total = sum(weights)
        scaled = [weight / total * (1 << _FILTER_BITS) for weight in weights]
        rows.append((start, tuple(int(v + 0.5 if v >= 0 else v - 0.5)
                                  for v in scaled)))
    return tuple(rows)


def _dot(values: bytes, coeff: tuple) -> int:
    # Python 3.12+ provides a native integer dot product without intermediate lists.
    native = getattr(math, "sumprod", None)
    return native(values, coeff) if native is not None else sum(map(mul, values, coeff))


def _filtered(values: bytes, weights: tuple) -> bytes:
    return bytes(max(0, min(255, (_dot(values[start:start+len(coeff)], coeff)
                                + (1 << (_FILTER_BITS - 1))) >> _FILTER_BITS))
                 for start, coeff in weights)


def _luminance(rgb: bytes) -> bytes:
    @lru_cache(maxsize=4096)
    def channel(r: int, g: int, b: int) -> int:
        return (19595*r + 38470*g + 7471*b + 32768) >> 16

    return bytes(map(channel, rgb[::3], rgb[1::3], rgb[2::3]))


def _legacy_hash_pixels(image: QImage, width: int, height: int) -> bytes:
    return _hash_pixels_rgb(_rgb(image), image.width(), image.height(), width, height)


def _hash_pixels_rgb(rgb: bytes, sw: int, sh: int, width: int, height: int) -> bytes:
    # Preserve the historical luminance and separable Lanczos rounding
    # rather than changing the meaning of the registered dHash threshold.
    # Repeated UI colors benefit from a bounded per-image lookup; exact
    # integer luminance is retained for every color, including photographs.
    gray = _luminance(rgb)
    if sw != width:
        horizontal = _filter_weights(sw, width)
        gray = b"".join(_filtered(gray[y*sw:(y+1)*sw], horizontal)
                        for y in range(sh))
    if sh == height:
        return gray
    vertical = _filter_weights(sh, height)
    columns = [_filtered(gray[x::width], vertical) for x in range(width)]
    return bytes(columns[x][y] for y in range(height) for x in range(width))


_HASH_CACHE: OrderedDict[tuple[bytes, int, int, int], int] = OrderedDict()
_HASH_CACHE_LOCK = Lock()


def _dhash(image: QImage, size: int = 8) -> int:
    rgb = _rgb(image)
    key = (hashlib.sha256(rgb).digest(), image.width(), image.height(), size)
    with _HASH_CACHE_LOCK:
        if key in _HASH_CACHE:
            _HASH_CACHE.move_to_end(key)
            return _HASH_CACHE[key]
    pixels = _hash_pixels_rgb(rgb, image.width(), image.height(), size+1, size)
    value = 0
    for row in range(size):
        for col in range(size):
            offset = row * (size+1) + col
            value = (value << 1) | int(pixels[offset] > pixels[offset+1])
    with _HASH_CACHE_LOCK:
        _HASH_CACHE[key] = value
        _HASH_CACHE.move_to_end(key)
        while len(_HASH_CACHE) > 256:
            _HASH_CACHE.popitem(last=False)
    return value


def _hamming(left: int, right: int) -> int:
    return (left ^ right).bit_count()


def _difference(left: QImage, right: QImage) -> bytes:
    if left.size() != right.size():
        right = _resize(right, left.width(), left.height())
    return bytes(abs(a-b) for a,b in zip(_rgb(left), _rgb(right), strict=True))


def _mean_difference(left: QImage, right: QImage) -> float:
    diff = _difference(left, right)
    return sum(diff) / (len(diff) * 255.0)


def compare_visual(scenario_id: str, baseline: Path, actual: Path) -> VisualComparison:
    registry = load_json("registries/VISUAL_REGRESSION_REGISTRY.json")
    policy = registry.get("policy", {})
    maximum_mean = float(policy.get("maximum_mean_difference", 0.035))
    maximum_hash = int(policy.get("maximum_dhash_distance", 10))
    if not baseline.is_file():
        return VisualComparison(scenario_id, False, 1.0, 64, str(baseline), str(actual), "Referenzbild fehlt. Kandidat darf nicht automatisch akzeptiert werden.")
    if not actual.is_file():
        return VisualComparison(scenario_id, False, 1.0, 64, str(baseline), str(actual), "Aktuelles Bildschirmbild fehlt.")
    try:
        base_image, actual_image = _read_image(baseline), _read_image(actual)
        mean = _mean_difference(base_image, actual_image)
        distance = _hamming(_dhash(base_image), _dhash(actual_image))
    except (OSError, ValueError) as exc:
        return VisualComparison(scenario_id, False, 1.0, 64, str(baseline), str(actual), str(exc))
    passed = mean <= maximum_mean and distance <= maximum_hash
    message = "Visuelle Referenz bestanden." if passed else f"Abweichung zu groß: Mittelwert {mean:.4f}, dHash {distance}."
    return VisualComparison(scenario_id, passed, mean, distance, str(baseline), str(actual), message)


def write_visual_report(results: list[VisualComparison], target: Path, contract_errors: list[str] | None = None) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    errors = list(contract_errors or [])
    payload = {
        "schema_version": 1,
        "passed": all(result.passed for result in results) and not errors,
        "contract_errors": errors,
        "results": [asdict(result) for result in results],
    }
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return target


def validate_reference_palette(image_path: Path | None = None) -> list[str]:
    registry = load_json("registries/VISUAL_REGRESSION_REGISTRY.json")
    path = image_path or PROJECT_ROOT / str(registry.get("reference_image"))
    if not path.is_file():
        return [f"Designreferenz fehlt: {path}"]
    errors: list[str] = []
    try:
        image = _read_image(path)
    except (OSError, ValueError) as exc:
        return [str(exc)]
    width, height = image.width(), image.height()
    if width < 700 or height < 600:
        errors.append(f"Designreferenz ist unerwartet klein: {width}x{height}")
    pixels = _rgb(_resize(image, 160, 140))
    dark_pixels = sum(sum(pixels[i:i+3]) < 150 for i in range(0,len(pixels),3))
    if dark_pixels < 0.45 * 160 * 140:
        errors.append("Designreferenz besitzt nicht den erwarteten dunklen Grundcharakter.")
    return errors


def validate_semantic_colors(image_path: Path, tolerance: int = 8, minimum_pixels: int = 80, expected_colors: list[str] | None = None) -> list[str]:
    registry = load_json("registries/VISUAL_REGRESSION_REGISTRY.json")
    expected = expected_colors if expected_colors is not None else registry.get("policy", {}).get("required_semantic_colors", [])
    errors: list[str] = []
    try:
        data = _rgb(_resize(_read_image(image_path), 640, 360, smooth=False))
    except (OSError, ValueError) as exc:
        return [str(exc)]
    pixels = list(zip(data[::3], data[1::3], data[2::3], strict=True))
    for value in expected:
        raw = str(value).lstrip("#")
        target = tuple(int(raw[index:index + 2], 16) for index in (0, 2, 4))
        count = sum(1 for pixel in pixels if all(abs(pixel[channel] - target[channel]) <= tolerance for channel in range(3)))
        if count < minimum_pixels:
            errors.append(f"Semantische Farbe {value} fehlt oder ist zu schwach sichtbar ({count} Pixel).")
    return errors


def create_difference_image(baseline: Path, actual: Path, target: Path) -> Path:
    if target.resolve() in (baseline.resolve(), actual.resolve()) or (
        target.exists() and any(target.samefile(path) for path in (baseline, actual))
    ):
        raise ValueError("Differenzbild darf keine Eingabedatei überschreiben.")
    base, current = _read_image(baseline), _read_image(actual)
    data = _difference(base, current).translate(bytes(min(255, v*4) for v in range(256)))
    enhanced = QImage(data, base.width(), base.height(), base.width()*3,
                      QImage.Format.Format_RGB888).copy()
    target.parent.mkdir(parents=True, exist_ok=True)
    if not enhanced.save(str(target)):
        raise OSError(f"Differenzbild konnte nicht gespeichert werden: {target}")
    return target
