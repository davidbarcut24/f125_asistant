"""Unit tests for AnalysisEngine — smoothing, detector dispatch, predictive lookahead."""

from __future__ import annotations

import asyncio

import pytest

from f125_assistant.analysis.comparator import LapDelta
from f125_assistant.analysis.engine import AnalysisEngine
from f125_assistant.config import cfg
from f125_assistant.models.events import LapEvent
from f125_assistant.models.lap import ReferenceLap
from f125_assistant.models.telemetry import TelemetrySample
from tests.conftest import make_reference_lap, make_sample


def make_engine(
    reference: ReferenceLap | None = None,
) -> tuple[AnalysisEngine, asyncio.Queue[LapEvent], asyncio.Queue[LapDelta]]:
    sample_queue: asyncio.Queue[TelemetrySample] = asyncio.Queue()
    event_queue: asyncio.Queue[LapEvent] = asyncio.Queue()
    delta_queue: asyncio.Queue[LapDelta] = asyncio.Queue()
    eng = AnalysisEngine(sample_queue, event_queue, delta_queue)
    if reference is not None:
        eng.set_reference(reference)
    return eng, event_queue, delta_queue


# ── Smoothing ────────────────────────────────────────────────────────────────


def test_process_without_reference_emits_nothing() -> None:
    eng, event_q, delta_q = make_engine()
    eng._process(make_sample(distance=100.0))
    assert event_q.empty()
    assert delta_q.empty()


def test_process_with_reference_emits_delta() -> None:
    ref = make_reference_lap()
    eng, _, delta_q = make_engine(reference=ref)
    # Distance 50 is within reference range
    eng._process(make_sample(distance=50.0))
    assert not delta_q.empty()
    delta = delta_q.get_nowait()
    assert isinstance(delta, LapDelta)


def test_smoothing_averages_speed_over_ring_buffer() -> None:
    """Speed sent to detectors is a moving average, not raw."""
    ref = make_reference_lap(brake_start=400.0)
    eng, _, delta_q = make_engine(reference=ref)
    # Push several samples with varying speeds — delta should use smoothed speed
    for speed in [100, 200, 300]:
        eng._process(make_sample(distance=50.0, speed=speed))

    # Last delta should use smoothed speed (~200 avg) not raw 300
    deltas = []
    while not delta_q.empty():
        deltas.append(delta_q.get_nowait())
    last_delta = deltas[-1]
    # Reference at dist 50 is 200 kph; smoothed = avg(100, 200, 300) = 200
    assert last_delta.speed_delta == pytest.approx(0.0, abs=5.0)


# ── Reset lap ────────────────────────────────────────────────────────────────


def test_reset_lap_carries_zones_into_problem_zones() -> None:
    ref = make_reference_lap(brake_start=300.0)
    eng, _, _ = make_engine(reference=ref)
    # Simulate that zone 0 had an event this lap
    eng._zones_with_events[0] = "BRAKE_LATE"
    eng.reset_lap()
    assert eng._problem_zones == {0: "BRAKE_LATE"}
    assert eng._zones_with_events == {}
    assert eng._approaching_fired == set()


def test_reset_lap_clears_approaching_fired() -> None:
    ref = make_reference_lap()
    eng, _, _ = make_engine(reference=ref)
    eng._approaching_fired.add(2)
    eng.reset_lap()
    assert eng._approaching_fired == set()


# ── Predictive lookahead ─────────────────────────────────────────────────────


def test_predictive_cue_fires_when_approaching_problem_zone() -> None:
    ref = make_reference_lap(brake_start=300.0)
    eng, event_q, _ = make_engine(reference=ref)

    # Manually seed a problem zone (zone 0 at ~300m)
    eng._problem_zones[0] = "BRAKE_LATE"

    # Approach within predictive_offset_m of zone 0 start (~300m)
    approach_dist = ref.braking_zones[0].start_distance - cfg.predictive_offset_m + 1.0
    eng._process(make_sample(distance=approach_dist))

    events = []
    while not event_q.empty():
        events.append(event_q.get_nowait())

    approaching = [e for e in events if e.event_type == "APPROACHING_ZONE"]
    assert len(approaching) == 1
    assert "earlier" in approaching[0].message.lower()


def test_predictive_cue_fires_only_once_per_zone_per_lap() -> None:
    ref = make_reference_lap(brake_start=300.0)
    eng, event_q, _ = make_engine(reference=ref)
    eng._problem_zones[0] = "BRAKE_LATE"

    approach_dist = ref.braking_zones[0].start_distance - cfg.predictive_offset_m + 1.0
    # Process same position twice
    eng._process(make_sample(distance=approach_dist))
    eng._process(make_sample(distance=approach_dist + 1.0))

    events: list[LapEvent] = []
    while not event_q.empty():
        events.append(event_q.get_nowait())
    approaching = [e for e in events if e.event_type == "APPROACHING_ZONE"]
    assert len(approaching) == 1


def test_no_predictive_cue_when_no_problem_zones() -> None:
    ref = make_reference_lap(brake_start=300.0)
    eng, event_q, _ = make_engine(reference=ref)
    # No problem zones seeded

    approach_dist = ref.braking_zones[0].start_distance - 50.0
    eng._process(make_sample(distance=approach_dist))

    events: list[LapEvent] = []
    while not event_q.empty():
        events.append(event_q.get_nowait())
    approaching = [e for e in events if e.event_type == "APPROACHING_ZONE"]
    assert len(approaching) == 0
