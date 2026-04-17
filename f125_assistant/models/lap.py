"""Lap and ReferenceLap dataclasses."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from f125_assistant.models.events import BrakingZone
    from f125_assistant.models.telemetry import TelemetrySample

_BRAKE_START_THRESHOLD = 0.10
_BRAKE_END_THRESHOLD = 0.05


@dataclass
class Lap:
    lap_num: int
    track_id: int
    samples: list[TelemetrySample] = field(default_factory=list)
    lap_time_ms: int = 0
    sector_times_ms: tuple[int, int, int] = (0, 0, 0)
    is_valid: bool = True
    is_pit_lap: bool = False


@dataclass
class ReferenceLap:
    """Distance-bucketed reference lap for O(1) lookups, with pre-computed braking zones."""

    lap: Lap
    # bucket_m → sample index
    distance_index: dict[int, int] = field(default_factory=dict)
    # Pre-computed braking zones for fast lookup
    braking_zones: list[BrakingZone] = field(default_factory=list)

    @classmethod
    def from_lap(cls, lap: Lap, bucket_m: int = 5) -> ReferenceLap:
        index: dict[int, int] = {}
        for i, sample in enumerate(lap.samples):
            bucket = int(sample.lap_distance // bucket_m) * bucket_m
            if bucket not in index:
                index[bucket] = i
        zones = cls._compute_braking_zones(lap)
        return cls(lap=lap, distance_index=index, braking_zones=zones)

    @staticmethod
    def _compute_braking_zones(lap: Lap) -> list[BrakingZone]:
        from f125_assistant.models.events import BrakingZone

        zones: list[BrakingZone] = []
        in_zone = False
        zone_start = 0.0
        zone_start_speed = 0
        peak = 0.0
        for s in lap.samples:
            if not in_zone and s.brake >= _BRAKE_START_THRESHOLD:
                in_zone = True
                zone_start = s.lap_distance
                zone_start_speed = s.speed_kph
                peak = s.brake
            elif in_zone:
                if s.brake > peak:
                    peak = s.brake
                if s.brake < _BRAKE_END_THRESHOLD:
                    zones.append(
                        BrakingZone(
                            start_distance=zone_start,
                            end_distance=s.lap_distance,
                            peak_brake=peak,
                            entry_speed=zone_start_speed,
                        )
                    )
                    in_zone = False
        # Close any zone still open at lap end
        if in_zone and lap.samples:
            zones.append(
                BrakingZone(
                    start_distance=zone_start,
                    end_distance=lap.samples[-1].lap_distance,
                    peak_brake=peak,
                    entry_speed=zone_start_speed,
                )
            )
        return zones

    def sample_at_distance(self, distance: float, bucket_m: int = 5) -> TelemetrySample | None:
        bucket = int(distance // bucket_m) * bucket_m
        idx = self.distance_index.get(bucket)
        if idx is None:
            return None
        return self.lap.samples[idx]

    def zone_at_distance(
        self, distance: float, lookahead_m: float
    ) -> tuple[int, BrakingZone] | None:
        """Return (index, zone) for the first upcoming zone within lookahead_m ahead."""
        best: tuple[int, BrakingZone] | None = None
        for i, zone in enumerate(self.braking_zones):
            if distance < zone.start_distance <= distance + lookahead_m and (
                best is None or zone.start_distance < best[1].start_distance
            ):
                best = (i, zone)
        return best

    def nearest_zone_for_distance(
        self, distance: float, window_m: float = 100.0
    ) -> tuple[int, BrakingZone] | None:
        """Return (index, zone) for the zone whose start is nearest to distance, within window_m."""
        best: tuple[int, BrakingZone] | None = None
        best_dist = window_m
        for i, zone in enumerate(self.braking_zones):
            d = abs(zone.start_distance - distance)
            if d < best_dist:
                best_dist = d
                best = (i, zone)
        return best
