"""Distance-based linear interpolation helpers."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from f125_assistant.models.telemetry import TelemetrySample


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def interpolate_at_distance(
    samples: list[TelemetrySample],
    distance: float,
) -> TelemetrySample | None:
    """Return a linearly interpolated sample at *distance* metres."""
    if not samples:
        return None
    if distance <= samples[0].lap_distance:
        return samples[0]
    if distance >= samples[-1].lap_distance:
        return samples[-1]

    # Binary search for the surrounding pair
    lo, hi = 0, len(samples) - 1
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if samples[mid].lap_distance <= distance:
            lo = mid
        else:
            hi = mid

    a, b = samples[lo], samples[hi]
    span = b.lap_distance - a.lap_distance
    if span == 0:
        return a
    t = (distance - a.lap_distance) / span

    # Import here to avoid circular

    from f125_assistant.models.telemetry import TelemetrySample

    return TelemetrySample(
        timestamp=lerp(a.timestamp, b.timestamp, t),
        session_time=lerp(a.session_time, b.session_time, t),
        lap_distance=distance,
        lap_num=a.lap_num,
        speed_kph=int(lerp(a.speed_kph, b.speed_kph, t)),
        throttle=lerp(a.throttle, b.throttle, t),
        brake=lerp(a.brake, b.brake, t),
        steer=lerp(a.steer, b.steer, t),
        gear=a.gear,
        rpm=int(lerp(a.rpm, b.rpm, t)),
        drs=a.drs,
        current_lap_time_ms=int(lerp(a.current_lap_time_ms, b.current_lap_time_ms, t)),
        sector=a.sector,
        car_position=a.car_position,
    )
