"""Pure countdown logic and color rules (no Qt / GUI dependencies)."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from enum import Enum
from typing import Callable

MAX_HOURS = 99
MAX_MINUTES = 59
MAX_SECONDS = 59

# Progress palette: green -> yellow -> red, interpolated in RGB.
GREEN = (46, 213, 115)   # #2ED573
YELLOW = (255, 212, 59)  # #FFD43B
RED = (255, 77, 79)      # #FF4D4F


class TimerState(Enum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    FINISHED = "finished"


@dataclass(frozen=True)
class Snapshot:
    """Immutable view of the timer at one instant."""

    state: TimerState
    total: float
    remaining: float
    elapsed_ratio: float
    remaining_ratio: float
    remaining_seconds: int


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def progress_color(elapsed_ratio: float) -> tuple[int, int, int]:
    """Map elapsed ratio in [0, 1] to an RGB color.

    0.00 -> green, 0.50 -> yellow, 1.00 -> red.
    Each half is interpolated linearly so the midpoint is exactly yellow.
    """
    t = clamp(float(elapsed_ratio))
    if t <= 0.5:
        k = t / 0.5
        start, end = GREEN, YELLOW
    else:
        k = (t - 0.5) / 0.5
        start, end = YELLOW, RED
    return tuple(int(round(_lerp(start[i], end[i], k))) for i in range(3))  # type: ignore[return-value]


def rgb_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*rgb)


def hms_to_seconds(hours: int, minutes: int, seconds: int) -> int:
    hours = max(0, min(MAX_HOURS, int(hours)))
    minutes = max(0, min(MAX_MINUTES, int(minutes)))
    seconds = max(0, min(MAX_SECONDS, int(seconds)))
    return hours * 3600 + minutes * 60 + seconds


def seconds_to_hms(total_seconds: int) -> tuple[int, int, int]:
    total = max(0, int(total_seconds))
    hours, rem = divmod(total, 3600)
    minutes, seconds = divmod(rem, 60)
    return hours, minutes, seconds


def _ceil_seconds(value: float) -> int:
    # The tiny epsilon stops exact values such as 1500.0000000001 from
    # displaying one second too many.
    if value <= 0:
        return 0
    return max(0, int(math.ceil(value - 1e-9)))


def format_clock(seconds: float, force_hours: bool = False) -> str:
    """Format seconds for display.

    Under one hour: ``MM:SS``. With hours (or ``force_hours``): ``H:MM:SS``.
    Fractions are rounded up, so a fresh 25 minute timer reads ``25:00`` and
    ``00:00`` is only shown once the countdown has really finished.
    """
    total = _ceil_seconds(float(seconds))
    hours, minutes, secs = seconds_to_hms(total)
    if hours > 0 or force_hours:
        return f"{hours:d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def format_dual_clock(seconds: float) -> str:
    """Always ``HH:MM:SS`` (used for placeholders / fixed-width measuring)."""
    total = _ceil_seconds(float(seconds))
    hours, minutes, secs = seconds_to_hms(total)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def describe_duration(seconds: float) -> str:
    """Human friendly Chinese duration, e.g. ``1 小时 5 分钟``."""
    total = _ceil_seconds(float(seconds))
    if total <= 0:
        return "未设置"
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    parts: list[str] = []
    if hours:
        parts.append(f"{hours} 小时")
    if minutes:
        parts.append(f"{minutes} 分钟")
    if secs or not parts:
        parts.append(f"{secs} 秒")
    return " ".join(parts)


class CountdownTimer:
    """Monotonic-clock countdown state machine.

    Time is kept in float seconds and derived from an injectable clock, which
    keeps the logic deterministic and easy to test without sleeping.
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._total = 0.0
        self._remaining = 0.0
        self._state = TimerState.IDLE
        self._started_at = 0.0
        self._accumulated = 0.0

    # -- properties -----------------------------------------------------
    @property
    def state(self) -> TimerState:
        return self._state

    @property
    def total(self) -> float:
        return self._total

    @property
    def is_active(self) -> bool:
        return self._state in (TimerState.RUNNING, TimerState.PAUSED)

    # -- commands -------------------------------------------------------
    def set_duration(self, seconds: float) -> None:
        """Configure a new duration. Only allowed while not actively timing."""
        if seconds <= 0:
            raise ValueError("duration must be greater than zero seconds")
        if self.is_active:
            raise RuntimeError("cannot change duration while timer is active")
        self._total = float(seconds)
        self._remaining = self._total
        self._accumulated = 0.0
        self._started_at = 0.0
        self._state = TimerState.IDLE

    def clear(self) -> None:
        """Remove the configured duration (used when inputs are all zero)."""
        if self.is_active:
            raise RuntimeError("cannot clear duration while timer is active")
        self._total = 0.0
        self._remaining = 0.0
        self._accumulated = 0.0
        self._started_at = 0.0
        self._state = TimerState.IDLE

    def start(self) -> bool:
        """Start from IDLE, or restart from FINISHED. No-op otherwise."""
        if self._state not in (TimerState.IDLE, TimerState.FINISHED):
            return False
        if self._total <= 0:
            return False
        self._accumulated = 0.0
        self._remaining = self._total
        self._started_at = self._clock()
        self._state = TimerState.RUNNING
        return True

    def pause(self) -> bool:
        if self._state is not TimerState.RUNNING:
            return False
        now = self._clock()
        self._accumulated += max(0.0, now - self._started_at)
        self._remaining = max(0.0, self._total - self._accumulated)
        if self._remaining <= 1e-9:
            self._remaining = 0.0
            self._accumulated = self._total
            self._state = TimerState.FINISHED
        else:
            self._state = TimerState.PAUSED
        return True

    def resume(self) -> bool:
        if self._state is not TimerState.PAUSED:
            return False
        self._started_at = self._clock()
        self._state = TimerState.RUNNING
        return True

    def reset(self) -> None:
        self._accumulated = 0.0
        self._remaining = self._total
        self._started_at = 0.0
        self._state = TimerState.IDLE

    # -- queries --------------------------------------------------------
    def snapshot(self) -> Snapshot:
        """Return the current state, promoting RUNNING -> FINISHED on expiry."""
        remaining = self._remaining
        state = self._state

        if state is TimerState.RUNNING:
            now = self._clock()
            elapsed = self._accumulated + max(0.0, now - self._started_at)
            if elapsed >= self._total - 1e-9:
                self._accumulated = self._total
                self._remaining = 0.0
                self._state = TimerState.FINISHED
                remaining = 0.0
                state = TimerState.FINISHED
            else:
                remaining = self._total - elapsed
                self._remaining = remaining

        total = self._total
        if total > 0:
            remaining = clamp(remaining, 0.0, total)
            remaining_ratio = remaining / total
        else:
            remaining = 0.0
            remaining_ratio = 0.0

        return Snapshot(
            state=state,
            total=total,
            remaining=remaining,
            elapsed_ratio=1.0 - remaining_ratio,
            remaining_ratio=remaining_ratio,
            remaining_seconds=_ceil_seconds(remaining),
        )
