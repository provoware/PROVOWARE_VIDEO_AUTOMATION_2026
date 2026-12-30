from __future__ import annotations
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    code: str
    title: str
    message: str
    solution: str
    blocking: bool = True
    actions: tuple[str, ...] = ()
