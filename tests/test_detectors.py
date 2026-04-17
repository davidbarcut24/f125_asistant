"""Unit tests for braking and throttle detectors."""

from __future__ import annotations

import time

from f125_assistant.analysis.detectors.braking import BrakingDetector
from f125_assistant.analysis.detectors.throttle import ThrottleDetector
from f125_assistant.models.lap import Lap, ReferenceLap
from f125_assistant.models.telemetry import TelemetrySample


def make_sample(
    distance: float,
    speed: int = 200,
    throttle: float = 1.0,
    brake: float = 0.0,
    lap_time_ms: int = 30000,
) -> TelemetrySample:
    return TelemetrySample(
        timestamp=time.monotonic(),
        session_time=0.0,
        lap_distance=distance,
        lap_num=1,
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


def make_reference_lap(brake_start: float = 300.0, track_length: float = 500.0) -> ReferenceLap:
    """Reference: full throttle until brake_start, then braking."""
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


def test_brake_early_detection():
    """Player brakes 30m before reference — should emit BRAKE_EARLY."""
    ref = make_reference_lap(brake_start=300.0)
    detector = BrakingDetector()

    events = []
    # Approach: full throttle until 270m, then hard brake
    for d in range(0, 270, 5):
        s = make_sample(distance=float(d), throttle=1.0, brake=0.0)
        events.extend(detector.update(s, ref))

    # Now brake at 270 (30m early)
    s_brake = make_sample(distance=270.0, throttle=0.0, brake=0.9)
    events.extend(detector.update(s_brake, ref))

    brake_early = [e for e in events if e.event_type == "BRAKE_EARLY"]
    assert len(brake_early) >= 1
    assert brake_early[0].delta_vs_reference < -15.0  # at least 15m early


def test_brake_late_detection():
    """Player brakes 30m after reference — should emit BRAKE_LATE."""
    ref = make_reference_lap(brake_start=300.0)
    detector = BrakingDetector()

    events = []
    for d in range(0, 330, 5):
        s = make_sample(distance=float(d), throttle=1.0, brake=0.0)
        events.extend(detector.update(s, ref))

    # Brake at 330 (30m late)
    s_brake = make_sample(distance=330.0, throttle=0.0, brake=0.9)
    events.extend(detector.update(s_brake, ref))

    brake_late = [e for e in events if e.event_type == "BRAKE_LATE"]
    assert len(brake_late) >= 1
    assert brake_late[0].delta_vs_reference > 15.0


def test_throttle_lift_detection():
    """Player lifts throttle on a 200m straight where reference is at 100%."""
    ref = make_reference_lap(brake_start=500.0)  # no braking in range
    detector = ThrottleDetector()

    events = []
    # Reference full throttle, player lifts at 100m
    for d in range(0, 400, 5):
        s = make_sample(distance=float(d), throttle=0.70, brake=0.0)
        events.extend(detector.update(s, ref))

    # Force state transition by going past the straight
    s_end = make_sample(distance=400.0, throttle=1.0, brake=0.5)
    events.extend(detector.update(s_end, ref))

    lift_events = [e for e in events if e.event_type == "THROTTLE_LIFT"]
    assert len(lift_events) >= 1


def test_no_false_brake_event_on_track():
    """No braking events when player matches reference."""
    ref = make_reference_lap(brake_start=300.0)
    detector = BrakingDetector()

    events = []
    for d in range(0, 300, 5):
        s = make_sample(distance=float(d), throttle=1.0, brake=0.0)
        events.extend(detector.update(s, ref))

    # Brake exactly at reference point
    s_brake = make_sample(distance=300.0, throttle=0.0, brake=0.9)
    events.extend(detector.update(s_brake, ref))

    early = [e for e in events if e.event_type == "BRAKE_EARLY"]
    late = [e for e in events if e.event_type == "BRAKE_LATE"]
    assert len(early) == 0
    assert len(late) == 0
