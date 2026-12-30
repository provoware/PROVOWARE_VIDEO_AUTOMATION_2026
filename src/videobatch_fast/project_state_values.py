from __future__ import annotations
from typing import Any


def _normalize_paths(values: Any) -> list[str]:
    if not isinstance(values, list):
        return []
    result: list[str] = []
    for item in values:
        value = str(item).strip()
        if value and value not in result:
            result.append(value)
    return result


def _bounded_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        result = int(value)
    except (TypeError, ValueError):
        return default
    return result if minimum <= result <= maximum else default


def _bounded_tenth(value: Any) -> float:
    try:
        selected = float(value)
    except (ValueError, TypeError):
        return 1.0
    if not 0 <= selected <= 5:
        return 1.0
    return round(selected, 1)
