"""Unit tests for distance-aligned lap comparator."""

from __future__ import annotations

import pytest

from f125_assistant.analysis.comparator import LapDelta, compare
from tests.conftest import make_reference_lap, make_sample


def test_returns_none_when_distance_not_in_reference() -> None:
    ref = make_reference_lap(brake_start=300.0, track_length=500.0)
    sample = make_sample(distance=9999.0)  # way beyond reference
    result = compare(sample, ref)
    assert result is None


def test_positive_speed_delta_when_faster() -> None:
    ref = make_reference_lap(brake_start=400.0, track_length=500.0)
    # At distance 100 reference speed is 200 kph; driver is faster
    sample = make_sample(distance=100.0, speed=250)
    result = compare(sample, ref)
    assert result is not None
    assert result.speed_delta == pytest.approx(50.0)


def test_negative_speed_delta_when_slower() -> None:
    ref = make_reference_lap(brake_start=400.0, track_length=500.0)
    sample = make_sample(distance=100.0, speed=150)
    result = compare(sample, ref)
    assert result is not None
    assert result.speed_delta == pytest.approx(-50.0)


def test_time_delta_ms_positive_when_behind_reference() -> None:
    ref = make_reference_lap(brake_start=400.0, track_length=500.0)
    # Reference sample at distance 100 has current_lap_time_ms=30000 (default)
    sample = make_sample(distance=100.0, lap_time_ms=31000)
    result = compare(sample, ref)
    assert result is not None
    assert result.time_delta_ms == pytest.approx(1000.0)


def test_zero_delta_at_matching_distance_and_time() -> None:
    ref = make_reference_lap(brake_start=400.0, track_length=500.0)
    sample = make_sample(distance=100.0, speed=200, lap_time_ms=30000)
    result = compare(sample, ref)
    assert result is not None
    assert result.speed_delta == pytest.approx(0.0)
    assert result.time_delta_ms == pytest.approx(0.0)


def test_result_type_is_lap_delta() -> None:
    ref = make_reference_lap()
    sample = make_sample(distance=50.0)
    result = compare(sample, ref)
    assert isinstance(result, LapDelta)


def test_reference_fields_come_from_reference_lap() -> None:
    ref = make_reference_lap(brake_start=400.0, track_length=500.0)
    # At distance 50 the reference is still on throttle (before brake_start=400)
    sample = make_sample(distance=50.0)
    result = compare(sample, ref)
    assert result is not None
    assert result.reference_throttle == pytest.approx(1.0)
    assert result.reference_brake == pytest.approx(0.0)
    assert result.reference_speed == 200
