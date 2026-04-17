"""AnalysisEngine — runs all detectors per sample, emits LapEvents."""

from __future__ import annotations

import asyncio
import contextlib
import logging

from f125_assistant.analysis.comparator import LapDelta, compare
from f125_assistant.analysis.detectors.braking import BrakingDetector
from f125_assistant.analysis.detectors.throttle import ThrottleDetector
from f125_assistant.config import cfg
from f125_assistant.models.events import LapEvent, Severity
from f125_assistant.models.lap import ReferenceLap
from f125_assistant.models.telemetry import TelemetrySample
from f125_assistant.utils.ring_buffer import RingBuffer

log = logging.getLogger(__name__)

# Predictive message for each event type that might repeat at a zone
_PREDICTIVE_MESSAGE: dict[str, str] = {
    "BRAKE_LATE": "Brake earlier ahead",
    "BRAKE_EARLY": "Brake later ahead",
    "BRAKE_LIGHT": "Brake harder ahead",
}
_DEFAULT_PREDICTIVE = "Watch this corner"


class AnalysisEngine:
    """
    Reads TelemetrySamples from *sample_queue*, applies detectors against the
    current reference lap, pushes LapEvents to *event_queue*.

    Call set_reference() whenever the reference lap changes.
    Call reset_lap() at the start of each new lap.
    """

    def __init__(
        self,
        sample_queue: asyncio.Queue[TelemetrySample],
        event_queue: asyncio.Queue[LapEvent],
        delta_queue: asyncio.Queue[LapDelta],
    ) -> None:
        self._samples = sample_queue
        self._events = event_queue
        self._deltas = delta_queue

        self._reference: ReferenceLap | None = None
        self._braking = BrakingDetector()
        self._throttle = ThrottleDetector()

        # Smoothing buffers
        self._speed_buf = RingBuffer(cfg.ring_buffer_size)
        self._brake_buf = RingBuffer(cfg.ring_buffer_size)
        self._throttle_buf = RingBuffer(cfg.ring_buffer_size)

        # Predictive lookahead state
        # Zones where events were emitted this lap (for building history)
        self._zones_with_events: dict[int, str] = {}  # zone_id -> event_type
        # Zones with issues from last lap (used for predictive cues)
        self._problem_zones: dict[int, str] = {}  # zone_id -> event_type
        # Zones that already got a predictive APPROACHING_ZONE cue this lap
        self._approaching_fired: set[int] = set()

    def set_reference(self, reference: ReferenceLap | None) -> None:
        self._reference = reference
        self._braking.reset()
        self._throttle.reset()
        # Reset predictive state when reference changes
        self._problem_zones = {}
        self._zones_with_events = {}
        self._approaching_fired = set()
        log.info(
            "Reference lap set: track=%s time=%.3fs zones=%d",
            reference.lap.track_id if reference else "None",
            reference.lap.lap_time_ms / 1000 if reference else 0,
            len(reference.braking_zones) if reference else 0,
        )

    def reset_lap(self) -> None:
        """Call at the start of each new lap."""
        self._problem_zones = dict(self._zones_with_events)
        self._zones_with_events = {}
        self._approaching_fired = set()
        self._braking.reset()
        self._throttle.reset()

    async def run(self) -> None:
        while True:
            sample = await self._samples.get()
            try:
                self._process(sample)
            except Exception:
                log.exception("AnalysisEngine processing error")
            finally:
                self._samples.task_done()

    def _process(self, sample: TelemetrySample) -> None:
        self._speed_buf.push(sample.speed_kph)
        self._brake_buf.push(sample.brake)
        self._throttle_buf.push(sample.throttle)

        if self._reference is None:
            return

        # Smoothed sample for detectors
        smoothed = TelemetrySample(
            timestamp=sample.timestamp,
            session_time=sample.session_time,
            lap_distance=sample.lap_distance,
            lap_num=sample.lap_num,
            speed_kph=int(self._speed_buf.mean()),
            throttle=self._throttle_buf.mean(),
            brake=self._brake_buf.mean(),
            steer=sample.steer,
            gear=sample.gear,
            rpm=sample.rpm,
            drs=sample.drs,
            current_lap_time_ms=sample.current_lap_time_ms,
            sector=sample.sector,
            car_position=sample.car_position,
        )

        # Delta vs reference
        delta = compare(smoothed, self._reference)
        if delta is not None:
            with contextlib.suppress(asyncio.QueueFull):
                self._deltas.put_nowait(delta)

        # Run detectors
        events: list[LapEvent] = []
        events.extend(self._braking.update(smoothed, self._reference))
        events.extend(self._throttle.update(smoothed, self._reference))

        # Track which zones had issues for next-lap prediction
        for event in events:
            if self._reference.braking_zones:
                result = self._reference.nearest_zone_for_distance(event.lap_distance)
                if result is not None:
                    zone_id, _ = result
                    # Keep highest-priority event type per zone
                    existing = self._zones_with_events.get(zone_id)
                    if existing is None:
                        self._zones_with_events[zone_id] = event.event_type
            with contextlib.suppress(asyncio.QueueFull):
                self._events.put_nowait(event)

        # Predictive lookahead: warn about upcoming problem zones
        if self._reference.braking_zones and self._problem_zones:
            result = self._reference.zone_at_distance(smoothed.lap_distance, cfg.lookahead_m)
            if result is not None:
                zone_id, zone = result
                if (
                    zone_id in self._problem_zones
                    and zone_id not in self._approaching_fired
                    # Only fire when within predictive_offset_m of zone start
                    and zone.start_distance - smoothed.lap_distance <= cfg.predictive_offset_m
                ):
                    self._approaching_fired.add(zone_id)
                    prev_event_type = self._problem_zones[zone_id]
                    message = _PREDICTIVE_MESSAGE.get(prev_event_type, _DEFAULT_PREDICTIVE)
                    pred_event = LapEvent(
                        event_type="APPROACHING_ZONE",
                        severity=Severity.INFO,
                        lap_distance=smoothed.lap_distance,
                        message=message,
                        delta_vs_reference=float(zone_id),
                    )
                    with contextlib.suppress(asyncio.QueueFull):
                        self._events.put_nowait(pred_event)
