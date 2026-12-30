from __future__ import annotations
from dataclasses import dataclass, field


@dataclass(slots=True)
class _ProgressState:
    started: float
    duration: float
    out_time: float = 0.0
    speed: str = ""
    frame: int | None = None
    fps: float | None = None
    last_progress: float = 0.0
    last_ticks: int = 0
    last_size: int = 0
    warned: bool = False
    watchdog_message: str = ""
    values: dict[str, str] = field(default_factory=dict)
