"""Accumulates TelemetrySamples into a completed Lap."""

from __future__ import annotations

import logging

from f125_assistant.models.lap import Lap
from f125_assistant.models.telemetry import TelemetrySample

log = logging.getLogger(__name__)


class LapBuilder:
    """Collects samples for the current lap and finalizes it on lap change."""

    def __init__(self) -> None:
        self._samples: list[TelemetrySample] = []
        self._lap_num: int = 0
        self._track_id: int = -1
        self._is_valid: bool = True
        self._is_pit: bool = False
        self._sector_times: list[int] = [0, 0, 0]

    def reset(self, lap_num: int, track_id: int) -> None:
        self._samples = []
        self._lap_num = lap_num
        self._track_id = track_id
        self._is_valid = True
        self._is_pit = False
        self._sector_times = [0, 0, 0]

    def add_sample(self, sample: TelemetrySample) -> None:
        self._samples.append(sample)

    def mark_invalid(self) -> None:
        self._is_valid = False

    def mark_pit(self) -> None:
        self._is_pit = True

    def set_sector_time(self, sector: int, time_ms: int) -> None:
        if 0 <= sector <= 2:
            self._sector_times[sector] = time_ms

    def finalize(self, lap_time_ms: int) -> Lap | None:
        if not self._samples:
            return None
        # Derive sector 2 time if sector 0 and 1 are known
        s0, s1, s2 = self._sector_times
        if lap_time_ms > 0 and s0 > 0 and s1 > 0 and s2 == 0:
            s2 = max(0, lap_time_ms - s0 - s1)
        lap = Lap(
            lap_num=self._lap_num,
            track_id=self._track_id,
            samples=list(self._samples),
            lap_time_ms=lap_time_ms,
            sector_times_ms=(s0, s1, s2),
            is_valid=self._is_valid,
            is_pit_lap=self._is_pit,
        )
        log.info(
            "Lap %d finalized: %.3fs valid=%s pit=%s samples=%d",
            self._lap_num,
            lap_time_ms / 1000,
            self._is_valid,
            self._is_pit,
            len(self._samples),
        )
        return lap
