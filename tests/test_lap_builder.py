"""Unit tests for LapBuilder."""

from __future__ import annotations

import time

from f125_assistant.models.telemetry import TelemetrySample
from f125_assistant.session.lap_builder import LapBuilder


def make_sample(distance: float, lap_num: int = 1) -> TelemetrySample:
    return TelemetrySample(
        timestamp=time.monotonic(),
        session_time=0.0,
        lap_distance=distance,
        lap_num=lap_num,
        speed_kph=200,
        throttle=1.0,
        brake=0.0,
        steer=0.0,
        gear=5,
        rpm=12000,
        drs=False,
        current_lap_time_ms=30000,
        sector=0,
        car_position=1,
    )


def test_finalize_empty():
    builder = LapBuilder()
    builder.reset(lap_num=1, track_id=5)
    assert builder.finalize(lap_time_ms=90000) is None


def test_finalize_with_samples():
    builder = LapBuilder()
    builder.reset(lap_num=1, track_id=5)
    for d in range(0, 500, 10):
        builder.add_sample(make_sample(float(d)))
    lap = builder.finalize(lap_time_ms=90000)
    assert lap is not None
    assert lap.lap_time_ms == 90000
    assert len(lap.samples) == 50
    assert lap.is_valid is True
    assert lap.is_pit_lap is False


def test_mark_invalid():
    builder = LapBuilder()
    builder.reset(lap_num=2, track_id=5)
    builder.add_sample(make_sample(100.0))
    builder.mark_invalid()
    lap = builder.finalize(lap_time_ms=95000)
    assert lap is not None
    assert lap.is_valid is False


def test_mark_pit():
    builder = LapBuilder()
    builder.reset(lap_num=3, track_id=5)
    builder.add_sample(make_sample(200.0))
    builder.mark_pit()
    lap = builder.finalize(lap_time_ms=120000)
    assert lap is not None
    assert lap.is_pit_lap is True
