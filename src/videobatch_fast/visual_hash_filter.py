from __future__ import annotations
import math
from functools import lru_cache
from operator import mul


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
