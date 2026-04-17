"""Distance-aligned comparison between current lap and a reference lap."""

from __future__ import annotations

from dataclasses import dataclass

from f125_assistant.config import cfg
from f125_assistant.models.lap import ReferenceLap
from f125_assistant.models.telemetry import TelemetrySample


@dataclass
class LapDelta:
    speed_delta: float  # kph; positive = faster than reference
    time_delta_ms: float  # ms; positive = slower than reference (behind)
    reference_speed: int
    reference_throttle: float
    reference_brake: float
    reference_lap_time_ms: int


def compare(
    sample: TelemetrySample,
    reference: ReferenceLap,
) -> LapDelta | None:
    """Return delta metrics vs reference at the same lap_distance, or None if no reference sample."""
    ref_sample = reference.sample_at_distance(sample.lap_distance, cfg.reference_bucket_m)
    if ref_sample is None:
        return None

    speed_delta = sample.speed_kph - ref_sample.speed_kph
    time_delta_ms = sample.current_lap_time_ms - ref_sample.current_lap_time_ms

    return LapDelta(
        speed_delta=speed_delta,
        time_delta_ms=time_delta_ms,
        reference_speed=ref_sample.speed_kph,
        reference_throttle=ref_sample.throttle,
        reference_brake=ref_sample.brake,
        reference_lap_time_ms=ref_sample.current_lap_time_ms,
    )
