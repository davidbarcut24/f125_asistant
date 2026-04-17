"""Unit tests for FeedbackEngine — grouping, conflict resolution, scoring, messages."""

from __future__ import annotations

import asyncio
import time

import pytest

from f125_assistant.feedback.engine import FeedbackEngine, _format_message
from f125_assistant.models.events import CoachingCue, LapEvent, Severity
from f125_assistant.models.lap import Lap, ReferenceLap
from f125_assistant.models.telemetry import TelemetrySample

# ── Helpers ──────────────────────────────────────────────────────────────────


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


def make_engine() -> tuple[FeedbackEngine, asyncio.Queue[CoachingCue]]:
    event_queue: asyncio.Queue[LapEvent] = asyncio.Queue()
    output_queue: asyncio.Queue[CoachingCue] = asyncio.Queue()
    return FeedbackEngine(event_queue, output_queue), output_queue


def make_reference_with_zones(zone_starts: list[float]) -> ReferenceLap:
    """Reference lap with braking zones at each start distance."""
    samples = []
    for start in zone_starts:
        for dist, br in [(max(0, start - 5), 0.0), (start, 0.9), (start + 30, 0.02)]:
            samples.append(
                TelemetrySample(
                    timestamp=time.monotonic(),
                    session_time=0.0,
                    lap_distance=dist,
                    lap_num=1,
                    speed_kph=200,
                    throttle=1.0 - br,
                    brake=br,
                    steer=0.0,
                    gear=5,
                    rpm=12000,
                    drs=False,
                    current_lap_time_ms=0,
                    sector=0,
                    car_position=1,
                )
            )
    lap = Lap(
        lap_num=1,
        track_id=1,
        samples=samples,
        lap_time_ms=90000,
        sector_times_ms=(30000, 30000, 30000),
        is_valid=True,
        is_pit_lap=False,
    )
    return ReferenceLap.from_lap(lap, bucket_m=5)


def drain(output: asyncio.Queue[CoachingCue]) -> list[CoachingCue]:
    cues = []
    while not output.empty():
        cues.append(output.get_nowait())
    return cues


# ── Step 1: Zone-based grouping ──────────────────────────────────────────────


def test_same_zone_events_grouped_into_one_cue():
    """BRAKE_EARLY and BRAKE_LIGHT for the same zone produce only one cue."""
    engine, output = make_engine()
    ref = make_reference_with_zones([300.0])
    engine.set_reference(ref)

    engine._on_event(make_event("BRAKE_EARLY", 280.0, delta=-25.0))
    engine._on_event(make_event("BRAKE_LIGHT", 320.0, delta=-0.3))  # same zone
    engine._flush()

    assert output.qsize() == 1


def test_different_zones_produce_separate_cues():
    """Events at two different zones auto-flush between groups."""
    engine, output = make_engine()
    ref = make_reference_with_zones([300.0, 700.0])
    engine.set_reference(ref)

    engine._on_event(make_event("BRAKE_EARLY", 280.0, delta=-25.0))
    # Zone 1 event causes zone 0 to auto-flush
    engine._on_event(make_event("BRAKE_LATE", 720.0, delta=20.0))
    engine._flush()

    assert output.qsize() == 2


def test_throttle_events_bypass_buffer():
    """Throttle events are processed immediately, not buffered."""
    engine, output = make_engine()

    engine._on_event(make_event("THROTTLE_LIFT", 400.0))
    # No flush needed — throttle is emitted immediately
    assert output.qsize() == 1


# ── Step 2: Conflict resolution ───────────────────────────────────────────────


def test_early_vs_late_dominant_wins():
    """BRAKE_EARLY (30m) beats BRAKE_LATE (10m) when clearly dominant."""
    engine, output = make_engine()

    events = [
        make_event("BRAKE_EARLY", 280.0, delta=-30.0),
        make_event("BRAKE_LATE", 290.0, delta=10.0),
    ]
    resolved = engine._resolve_conflicts(events)
    types = [e.event_type for e in resolved]
    assert "BRAKE_EARLY" in types
    assert "BRAKE_LATE" not in types


def test_early_vs_late_within_10m_both_discarded():
    """BRAKE_EARLY (20m) vs BRAKE_LATE (20m) → too close, both discarded."""
    engine, output = make_engine()

    events = [
        make_event("BRAKE_EARLY", 280.0, delta=-20.0),
        make_event("BRAKE_LATE", 285.0, delta=20.0),
    ]
    resolved = engine._resolve_conflicts(events)
    types = [e.event_type for e in resolved]
    assert "BRAKE_EARLY" not in types
    assert "BRAKE_LATE" not in types


def test_no_conflict_passes_through():
    """Events with no EARLY/LATE conflict are returned unchanged."""
    engine, output = make_engine()

    events = [
        make_event("BRAKE_EARLY", 280.0, delta=-25.0),
        make_event("BRAKE_LIGHT", 320.0, delta=-0.3),
    ]
    resolved = engine._resolve_conflicts(events)
    assert len(resolved) == 2


def test_conflicting_cues_no_output_when_tied():
    """Tied EARLY vs LATE conflict results in no cue emitted."""
    engine, output = make_engine()

    engine._on_event(make_event("BRAKE_EARLY", 280.0, delta=-20.0))
    engine._on_event(make_event("BRAKE_LATE", 285.0, delta=20.0))
    engine._flush()

    assert output.qsize() == 0


# ── Step 3: Scoring ──────────────────────────────────────────────────────────


def test_higher_delta_wins_scoring():
    """Between two events at the same zone, larger delta wins."""
    engine, output = make_engine()

    # BRAKE_EARLY -30m vs BRAKE_LIGHT -0.2 (×100 = 20) — BRAKE_EARLY should win
    events = [
        make_event("BRAKE_EARLY", 280.0, delta=-30.0),
        make_event("BRAKE_LIGHT", 310.0, delta=-0.2),
    ]
    engine._on_event(events[0])
    engine._on_event(events[1])
    engine._flush()

    cues = drain(output)
    assert len(cues) == 1
    assert cues[0].event_type == "BRAKE_EARLY"


def test_consistency_bonus_promotes_repeated_issue():
    """Same issue at the same zone last lap gains +15 consistency bonus."""
    engine, output = make_engine()
    ref = make_reference_with_zones([300.0])
    engine.set_reference(ref)

    # Simulate last lap: BRAKE_LIGHT was emitted for zone 0
    engine._zone_last_event_type = {0: "BRAKE_LIGHT"}

    # This lap: BRAKE_LIGHT (20 pts delta) vs BRAKE_EARLY (18 pts delta, no history)
    # Without bonus: BRAKE_EARLY (20 sev + 18 delta + 8 pri = 46) vs
    #                BRAKE_LIGHT (10 sev + 20 delta + 2 pri = 32)
    # With consistency bonus: BRAKE_LIGHT = 32 + 15 = 47 → wins
    events = [
        make_event("BRAKE_EARLY", 280.0, Severity.WARNING, delta=-18.0),
        make_event("BRAKE_LIGHT", 310.0, Severity.INFO, delta=-0.20),  # 0.20×100=20 pts
    ]
    engine._on_event(events[0])
    engine._on_event(events[1])
    engine._flush()

    cues = drain(output)
    assert len(cues) == 1
    assert cues[0].event_type == "BRAKE_LIGHT"


# ── Step 4: One message per corner per lap ────────────────────────────────────


def test_zone_fired_once_per_lap():
    """Same zone does not produce a second cue in the same lap."""
    engine, output = make_engine()
    ref = make_reference_with_zones([300.0])
    engine.set_reference(ref)

    engine._on_event(make_event("BRAKE_EARLY", 280.0, delta=-25.0))
    engine._flush()
    assert output.qsize() == 1

    # Second event for same zone, same lap
    engine._on_event(make_event("BRAKE_LIGHT", 315.0, delta=-0.3))
    engine._flush()
    assert output.qsize() == 1  # no new cue


def test_reset_lap_clears_zone_cooldown():
    """After reset_lap(), the same zone fires again."""
    engine, output = make_engine()
    ref = make_reference_with_zones([300.0])
    engine.set_reference(ref)

    engine._on_event(make_event("BRAKE_EARLY", 280.0, delta=-25.0))
    engine._flush()
    engine.reset_lap()

    engine._on_event(make_event("BRAKE_EARLY", 280.0, delta=-25.0))
    engine._flush()
    assert output.qsize() == 2


def test_zone_history_carries_forward_on_reset():
    """reset_lap() moves this lap's event types into zone_last_event_type."""
    engine, output = make_engine()
    ref = make_reference_with_zones([300.0])
    engine.set_reference(ref)

    engine._on_event(make_event("BRAKE_LATE", 315.0, delta=22.0))
    engine._flush()
    engine.reset_lap()

    assert engine._zone_last_event_type.get(0) == "BRAKE_LATE"


# ── Step 5: Magnitude-aware messages ──────────────────────────────────────────


@pytest.mark.parametrize(
    "event_type,delta,expected",
    [
        ("BRAKE_LATE", -20.0, "Brake slightly earlier"),
        ("BRAKE_LATE", -35.0, "Brake significantly earlier"),
        ("BRAKE_LATE", -60.0, "Brake much earlier"),
        ("BRAKE_EARLY", -20.0, "Brake slightly later"),
        ("BRAKE_EARLY", -55.0, "Brake much later"),
        ("BRAKE_LIGHT", -0.2, "Brake slightly harder"),  # 0.20×100=20
        ("BRAKE_LIGHT", -0.4, "Brake significantly harder"),
        ("BRAKE_LIGHT", -0.6, "Brake much harder"),
        ("THROTTLE_SLOW_PICKUP", 35.0, "Get on power significantly sooner"),
        ("THROTTLE_LIFT", None, "Stay on throttle"),  # no magnitude slot
    ],
)
def test_message_magnitude(event_type, delta, expected):
    assert _format_message(event_type, delta, "fallback") == expected


def test_unknown_event_type_is_dropped():
    engine, output = make_engine()
    engine._on_event(make_event("UNKNOWN_EVENT", 300.0))
    engine._flush()
    assert output.qsize() == 0


# ── Corner labels ─────────────────────────────────────────────────────────────


def test_auto_numbered_label_when_no_override():
    """Without an override file, zones are labelled T1, T2, …"""
    engine, output = make_engine()
    ref = make_reference_with_zones([300.0, 700.0])
    engine.set_reference(ref)  # no override file for track_id=1

    engine._on_event(make_event("BRAKE_EARLY", 280.0, delta=-25.0))
    engine._flush()

    cue = output.get_nowait()
    assert cue.message.startswith("T1:")


def test_override_label_replaces_auto_number(tmp_path, monkeypatch):
    """A track_corners JSON file replaces T-numbers with named corners."""
    import json

    corners_dir = tmp_path / "track_corners"
    corners_dir.mkdir()
    (corners_dir / "1.json").write_text(json.dumps(["Eau Rouge", "Les Combes"]))

    import f125_assistant.feedback.engine as eng_mod

    monkeypatch.setattr(eng_mod, "_CORNER_DIR", str(corners_dir))

    engine, output = make_engine()
    ref = make_reference_with_zones([300.0])
    engine.set_reference(ref)

    engine._on_event(make_event("BRAKE_EARLY", 280.0, delta=-25.0))
    engine._flush()

    cue = output.get_nowait()
    assert cue.message.startswith("Eau Rouge:")
