"""Unit tests for ReferenceLap and storage round-trip."""

from __future__ import annotations

import tempfile
import time

from f125_assistant.models.lap import Lap, ReferenceLap
from f125_assistant.models.telemetry import TelemetrySample
from f125_assistant.storage.reference import load_reference_sync, save_reference_sync


def make_lap(track_id: int = 1, lap_time_ms: int = 90000) -> Lap:
    samples = [
        TelemetrySample(
            timestamp=time.monotonic(),
            session_time=float(i),
            lap_distance=float(i * 10),
            lap_num=1,
            speed_kph=200 + i,
            throttle=1.0,
            brake=0.0,
            steer=0.0,
            gear=5,
            rpm=12000,
            drs=False,
            current_lap_time_ms=i * 1000,
            sector=0,
            car_position=1,
        )
        for i in range(50)
    ]
    return Lap(
        lap_num=1,
        track_id=track_id,
        samples=samples,
        lap_time_ms=lap_time_ms,
        sector_times_ms=(30000, 30000, 30000),
        is_valid=True,
        is_pit_lap=False,
    )


def test_reference_lap_lookup():
    lap = make_lap()
    ref = ReferenceLap.from_lap(lap, bucket_m=5)
    s = ref.sample_at_distance(50.0)
    assert s is not None
    assert abs(s.lap_distance - 50.0) <= 10.0  # within one bucket


def test_reference_lap_out_of_range():
    lap = make_lap()
    ref = ReferenceLap.from_lap(lap, bucket_m=5)
    # Far beyond track length
    assert ref.sample_at_distance(99999.0) is None


def test_storage_round_trip():
    lap = make_lap(track_id=42, lap_time_ms=85000)
    with tempfile.TemporaryDirectory() as tmpdir:
        save_reference_sync(lap, tmpdir)
        loaded = load_reference_sync(42, tmpdir)
    assert loaded is not None
    assert loaded.lap.lap_time_ms == 85000
    assert loaded.lap.track_id == 42
    assert len(loaded.lap.samples) == len(lap.samples)


def test_storage_missing_track():
    with tempfile.TemporaryDirectory() as tmpdir:
        result = load_reference_sync(999, tmpdir)
    assert result is None
