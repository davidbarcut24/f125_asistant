"""Shared pytest fixtures and helpers for F1 assistant tests."""

from __future__ import annotations

import time

import pytest

from f125_assistant.models.events import LapEvent, Severity
from f125_assistant.models.lap import Lap, ReferenceLap
from f125_assistant.models.telemetry import TelemetrySample


def make_sample(
    distance: float,
    speed: int = 200,
    throttle: float = 1.0,
    brake: float = 0.0,
    lap_time_ms: int = 30000,
    lap_num: int = 1,
    track_id: int = 1,
) -> TelemetrySample:
    return TelemetrySample(
        timestamp=time.monotonic(),
        session_time=0.0,
        lap_distance=distance,
        lap_num=lap_num,
        speed_kph=speed,
        throttle=throttle,
        brake=brake,
        steer=0.0,
        gear=5,
        rpm=12000,
        drs=False,
        current_lap_time_ms=lap_time_ms,
        sector=0,
        car_position=1,
    )


def make_lap(
    samples: list[TelemetrySample],
    lap_time_ms: int = 90000,
    track_id: int = 1,
    lap_num: int = 1,
    is_valid: bool = True,
    is_pit_lap: bool = False,
) -> Lap:
    return Lap(
        lap_num=lap_num,
        track_id=track_id,
        samples=samples,
        lap_time_ms=lap_time_ms,
        sector_times_ms=(30000, 30000, 30000),
        is_valid=is_valid,
        is_pit_lap=is_pit_lap,
    )


def make_reference_lap(brake_start: float = 300.0, track_length: float = 500.0) -> ReferenceLap:
    """Reference lap: full throttle until brake_start, then braking at 0.9."""
    samples = []
    for d in range(0, int(track_length) + 1, 5):
        dist = float(d)
        is_braking = dist >= brake_start
        samples.append(
            make_sample(
                distance=dist,
                throttle=0.0 if is_braking else 1.0,
                brake=0.9 if is_braking else 0.0,
            )
        )
    lap = make_lap(samples)
    return ReferenceLap.from_lap(lap, bucket_m=5)


def make_event(
    event_type: str,
    distance: float,
    severity: str = Severity.WARNING,
    delta: float | None = None,
    message: str = "test",
) -> LapEvent:
    return LapEvent(
        event_type=event_type,
        severity=severity,
        lap_distance=distance,
        message=message,
        delta_vs_reference=delta,
    )


@pytest.fixture
def reference_lap() -> ReferenceLap:
    return make_reference_lap()
