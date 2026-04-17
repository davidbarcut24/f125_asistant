"""Lap coaching events."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Severity(StrEnum):
    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


@dataclass(slots=True)
class LapEvent:
    event_type: str  # BRAKE_EARLY, BRAKE_LATE, THROTTLE_LIFT, etc.
    severity: str  # Severity value
    lap_distance: float
    message: str
    delta_vs_reference: float | None = None


@dataclass(slots=True)
class BrakingZone:
    """A braking zone identified from a reference lap."""

    start_distance: float  # lap_distance where brake > 0.10 begins
    end_distance: float  # lap_distance where brake < 0.05 ends
    peak_brake: float  # max brake pressure in zone
    entry_speed: int  # speed_kph at zone start


@dataclass(slots=True)
class CoachingCue:
    """A single prioritized coaching message to display."""

    message: str  # Short, actionable: "Brake earlier!" / "Stay on throttle"
    priority: int  # 0 = highest priority
    zone_id: int  # braking zone index (-1 for non-corner events)
    lap_distance: float
    event_type: str  # original event type, for debug/history
