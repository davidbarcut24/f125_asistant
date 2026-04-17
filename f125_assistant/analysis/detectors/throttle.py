"""Throttle detector — lift on straights, slow pickup after braking."""

from __future__ import annotations

import logging
from enum import Enum, auto

from f125_assistant.config import cfg
from f125_assistant.models.events import LapEvent, Severity
from f125_assistant.models.lap import ReferenceLap
from f125_assistant.models.telemetry import TelemetrySample

log = logging.getLogger(__name__)


class ThrottleState(Enum):
    NORMAL = auto()
    WATCHING_LIFT = auto()  # reference is at full throttle, player has lifted
    WATCHING_PICKUP = auto()  # after brake release, timing pickup vs reference


class ThrottleDetector:
    """Emits THROTTLE_LIFT / THROTTLE_SLOW_PICKUP events."""

    def __init__(self) -> None:
        self._state = ThrottleState.NORMAL
        self._lift_start_distance: float = 0.0
        self._pickup_player_start: float = 0.0
        self._pickup_ref_start: float = 0.0
        self._prev_brake: float = 0.0

    def reset(self) -> None:
        self._state = ThrottleState.NORMAL
        self._lift_start_distance = 0.0
        self._pickup_player_start = 0.0
        self._pickup_ref_start = 0.0
        self._prev_brake = 0.0

    def update(
        self,
        sample: TelemetrySample,
        reference: ReferenceLap,
    ) -> list[LapEvent]:
        events: list[LapEvent] = []
        ref_sample = reference.sample_at_distance(sample.lap_distance, cfg.reference_bucket_m)
        if ref_sample is None:
            self._prev_brake = sample.brake
            return []

        events.extend(self._check_lift(sample, ref_sample))
        events.extend(self._check_pickup(sample, ref_sample))

        self._prev_brake = sample.brake
        return events

    def _check_lift(self, sample: TelemetrySample, ref_sample: TelemetrySample) -> list[LapEvent]:
        """Flag if player lifts where reference is at full throttle on a long straight."""
        ref_full = ref_sample.throttle >= cfg.throttle_partial_threshold
        player_lifted = sample.throttle < cfg.throttle_lift_threshold
        on_brake = sample.brake > 0.05

        if self._state == ThrottleState.WATCHING_LIFT:
            if not ref_full or on_brake:
                dist_covered = sample.lap_distance - self._lift_start_distance
                if dist_covered >= cfg.throttle_lift_straight_min_m:
                    self._state = ThrottleState.NORMAL
                    return [
                        LapEvent(
                            event_type="THROTTLE_LIFT",
                            severity=Severity.WARNING,
                            lap_distance=self._lift_start_distance,
                            message=(
                                f"Throttle lift over {dist_covered:.0f}m straight "
                                f"at dist {self._lift_start_distance:.0f}m"
                            ),
                        )
                    ]
                self._state = ThrottleState.NORMAL
        else:
            if ref_full and player_lifted and not on_brake:
                self._state = ThrottleState.WATCHING_LIFT
                self._lift_start_distance = sample.lap_distance

        return []

    def _check_pickup(
        self, sample: TelemetrySample, ref_sample: TelemetrySample
    ) -> list[LapEvent]:
        """Flag if player reaches full throttle much later than reference after braking."""
        was_braking = self._prev_brake > 0.10
        now_not_braking = sample.brake <= 0.10
        player_full = sample.throttle >= cfg.throttle_partial_threshold

        if self._state == ThrottleState.WATCHING_PICKUP:
            if player_full:
                delta = sample.lap_distance - self._pickup_player_start
                ref_delta = ref_sample.lap_distance - self._pickup_ref_start
                self._state = ThrottleState.NORMAL
                if delta - ref_delta > cfg.throttle_slow_pickup_m:
                    return [
                        LapEvent(
                            event_type="THROTTLE_SLOW_PICKUP",
                            severity=Severity.INFO,
                            lap_distance=sample.lap_distance,
                            message=(
                                f"Slow throttle pickup at dist {self._pickup_player_start:.0f}m "
                                f"({delta:.0f}m vs ref {max(ref_delta, 0):.0f}m)"
                            ),
                            delta_vs_reference=delta - max(ref_delta, 0),
                        )
                    ]
        else:
            if was_braking and now_not_braking and not player_full:
                self._state = ThrottleState.WATCHING_PICKUP
                self._pickup_player_start = sample.lap_distance
                self._pickup_ref_start = ref_sample.lap_distance

        return []
