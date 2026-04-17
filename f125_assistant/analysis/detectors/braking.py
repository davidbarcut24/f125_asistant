"""Braking detector — state machine for brake point and pressure analysis."""

from __future__ import annotations

import logging
from enum import Enum, auto

from f125_assistant.config import cfg
from f125_assistant.models.events import LapEvent, Severity
from f125_assistant.models.lap import ReferenceLap
from f125_assistant.models.telemetry import TelemetrySample

log = logging.getLogger(__name__)

BRAKE_THRESHOLD = 0.10
TRAIL_THRESHOLD = 0.05


class BrakeState(Enum):
    COASTING = auto()
    BRAKING = auto()
    TRAIL_BRAKING = auto()


class BrakingDetector:
    """Emits BRAKE_EARLY / BRAKE_LATE / BRAKE_LIGHT events."""

    def __init__(self) -> None:
        self._state = BrakeState.COASTING
        self._brake_start_distance: float = 0.0
        self._peak_brake: float = 0.0

    def reset(self) -> None:
        self._state = BrakeState.COASTING
        self._brake_start_distance = 0.0
        self._peak_brake = 0.0

    def update(
        self,
        sample: TelemetrySample,
        reference: ReferenceLap,
    ) -> list[LapEvent]:
        events: list[LapEvent] = []
        brake = sample.brake

        if self._state == BrakeState.COASTING:
            if brake > BRAKE_THRESHOLD:
                self._state = BrakeState.BRAKING
                self._brake_start_distance = sample.lap_distance
                self._peak_brake = brake
                events.extend(self._check_brake_point(sample, reference))

        elif self._state == BrakeState.BRAKING:
            if brake > self._peak_brake:
                self._peak_brake = brake
            if brake < TRAIL_THRESHOLD:
                # Finished braking zone — check peak pressure
                events.extend(self._check_brake_pressure(sample, reference))
                self._state = BrakeState.COASTING
            elif brake < BRAKE_THRESHOLD:
                self._state = BrakeState.TRAIL_BRAKING

        elif self._state == BrakeState.TRAIL_BRAKING:
            if brake < TRAIL_THRESHOLD:
                events.extend(self._check_brake_pressure(sample, reference))
                self._state = BrakeState.COASTING
            elif brake > BRAKE_THRESHOLD:
                self._state = BrakeState.BRAKING
                if brake > self._peak_brake:
                    self._peak_brake = brake

        return events

    def _check_brake_point(
        self, sample: TelemetrySample, reference: ReferenceLap
    ) -> list[LapEvent]:
        result = reference.nearest_zone_for_distance(self._brake_start_distance)
        if result is None:
            return []
        _, zone = result
        ref_brake_start = zone.start_distance
        delta = self._brake_start_distance - ref_brake_start  # positive = player brakes later

        if delta < -cfg.brake_early_threshold_m:
            return [
                LapEvent(
                    event_type="BRAKE_EARLY",
                    severity=Severity.WARNING,
                    lap_distance=sample.lap_distance,
                    message=f"Braking {abs(delta):.0f}m EARLY at dist {sample.lap_distance:.0f}m",
                    delta_vs_reference=delta,
                )
            ]
        elif delta > cfg.brake_late_threshold_m:
            return [
                LapEvent(
                    event_type="BRAKE_LATE",
                    severity=Severity.WARNING,
                    lap_distance=sample.lap_distance,
                    message=f"Braking {delta:.0f}m LATE at dist {sample.lap_distance:.0f}m",
                    delta_vs_reference=delta,
                )
            ]
        return []

    def _check_brake_pressure(
        self, sample: TelemetrySample, reference: ReferenceLap
    ) -> list[LapEvent]:
        result = reference.nearest_zone_for_distance(self._brake_start_distance)
        if result is None:
            return []
        _, zone = result
        ref_peak = zone.peak_brake

        if ref_peak - self._peak_brake > cfg.brake_light_threshold:
            delta = self._peak_brake - ref_peak
            return [
                LapEvent(
                    event_type="BRAKE_LIGHT",
                    severity=Severity.INFO,
                    lap_distance=sample.lap_distance,
                    message=(
                        f"Light braking at dist {self._brake_start_distance:.0f}m "
                        f"(peak {self._peak_brake:.2f} vs ref {ref_peak:.2f})"
                    ),
                    delta_vs_reference=delta,
                )
            ]
        return []
