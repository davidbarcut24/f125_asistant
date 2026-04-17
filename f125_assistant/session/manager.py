"""SessionManager — merges parsed packets, tracks lap lifecycle, emits TelemetrySamples."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from typing import TYPE_CHECKING

from f125_assistant.models.lap import Lap
from f125_assistant.models.session import SessionPhase, SessionState
from f125_assistant.models.telemetry import TelemetrySample
from f125_assistant.packets.car_telemetry import PacketCarTelemetry
from f125_assistant.packets.lap_data import PacketLapData
from f125_assistant.packets.motion import PacketMotion
from f125_assistant.packets.session import PacketSession
from f125_assistant.session.lap_builder import LapBuilder

if TYPE_CHECKING:
    pass

log = logging.getLogger(__name__)

# Maximum distance jump (metres) to consider as a wrap-around (lap complete)
LAP_RESET_DISTANCE_THRESHOLD = 100.0


class SessionManager:
    """
    Consumes parsed packets from *in_queue*, emits:
      - TelemetrySample to *sample_queue*
      - Lap (completed) to *lap_queue*
    """

    def __init__(
        self,
        in_queue: asyncio.Queue[object],
        sample_queue: asyncio.Queue[TelemetrySample],
        lap_queue: asyncio.Queue[Lap],
    ) -> None:
        self._in = in_queue
        self._samples = sample_queue
        self._laps = lap_queue

        self._state = SessionState()
        self._builder = LapBuilder()
        self._builder_initialized = False

        # Pending partial packets keyed by frame_identifier
        self._pending_lap: dict[int, PacketLapData] = {}
        self._pending_telem: dict[int, PacketCarTelemetry] = {}
        self._pending_motion: dict[int, PacketMotion] = {}

        # Merge window: discard frame pairs older than this many frames
        self._merge_window = 10

        self._prev_lap_distance: float = -1.0
        self._prev_sector: int = 0

    async def run(self) -> None:
        while True:
            packet = await self._in.get()
            try:
                self._dispatch(packet)
            except Exception:
                log.exception("SessionManager dispatch error")
            finally:
                self._in.task_done()

    def _dispatch(self, packet: object) -> None:
        if isinstance(packet, PacketSession):
            self._handle_session(packet)
        elif isinstance(packet, PacketLapData):
            self._handle_lap_data(packet)
        elif isinstance(packet, PacketCarTelemetry):
            self._handle_car_telemetry(packet)
        elif isinstance(packet, PacketMotion):
            self._handle_motion(packet)

    def _handle_session(self, pkt: PacketSession) -> None:
        hdr = pkt.header
        if hdr.session_uid != self._state.session_uid:
            log.info("New session UID %d (was %d)", hdr.session_uid, self._state.session_uid)
            self._state = SessionState(session_uid=hdr.session_uid, track_id=pkt.track_id)
            self._builder_initialized = False
            self._pending_lap.clear()
            self._pending_telem.clear()
            self._pending_motion.clear()
            self._prev_lap_distance = -1.0
            self._prev_sector = 0
        elif pkt.track_id != self._state.track_id:
            self._state.track_id = pkt.track_id
            log.info("Track changed to %d", pkt.track_id)

    def _handle_lap_data(self, pkt: PacketLapData) -> None:
        frame = pkt.header.frame_identifier
        self._pending_lap[frame] = pkt
        self._try_merge(frame)
        self._evict_old_pending(frame)

    def _handle_car_telemetry(self, pkt: PacketCarTelemetry) -> None:
        frame = pkt.header.frame_identifier
        self._pending_telem[frame] = pkt
        self._try_merge(frame)
        self._evict_old_pending(frame)

    def _handle_motion(self, pkt: PacketMotion) -> None:
        frame = pkt.header.frame_identifier
        self._pending_motion[frame] = pkt
        self._try_merge(frame)
        self._evict_old_pending(frame)

    def _try_merge(self, frame: int) -> None:
        lap_pkt = self._pending_lap.get(frame)
        telem_pkt = self._pending_telem.get(frame)
        if lap_pkt is None or telem_pkt is None:
            return

        # Both required packets arrived — merge and emit
        self._pending_lap.pop(frame)
        self._pending_telem.pop(frame)
        # Motion is optional enrichment — use if available, remove if present
        motion_pkt = self._pending_motion.pop(frame, None)

        lap = lap_pkt.player
        telem = telem_pkt.player
        hdr = lap_pkt.header

        # --- Lap change detection ---
        new_lap_num = lap.current_lap_num
        dist = lap.lap_distance

        if not self._builder_initialized:
            self._builder.reset(new_lap_num, self._state.track_id)
            self._builder_initialized = True
            self._state.current_lap_num = new_lap_num

        if new_lap_num != self._state.current_lap_num:
            # Lap number changed → finalize previous lap
            finished_lap = self._builder.finalize(lap.last_lap_time_ms)
            if finished_lap is not None:
                with contextlib.suppress(asyncio.QueueFull):
                    self._laps.put_nowait(finished_lap)

            self._state.current_lap_num = new_lap_num
            self._builder.reset(new_lap_num, self._state.track_id)
            self._prev_lap_distance = -1.0
            self._prev_sector = 0

        # Ignore backward distance jumps (resets within a lap, not lap boundary)
        if (
            self._prev_lap_distance >= 0
            and dist < self._prev_lap_distance - LAP_RESET_DISTANCE_THRESHOLD
            and new_lap_num == self._state.current_lap_num
        ):
            log.debug(
                "Distance jumped backward %.1f→%.1f, ignoring", self._prev_lap_distance, dist
            )
            self._prev_lap_distance = dist
            return

        self._prev_lap_distance = dist

        # --- Sector time capture ---
        current_sector = lap.sector
        if current_sector != self._prev_sector:
            if current_sector == 1 and self._prev_sector == 0:
                self._builder.set_sector_time(0, lap.sector1_time_ms)
            elif current_sector == 2 and self._prev_sector == 1:
                self._builder.set_sector_time(1, lap.sector2_time_ms)
            self._prev_sector = current_sector

        # Pit status
        if lap.pit_status > 0:
            self._builder.mark_pit()
            self._state.session_phase = SessionPhase.PIT
        else:
            if self._state.session_phase == SessionPhase.PIT:
                self._state.session_phase = SessionPhase.ACTIVE

        # Invalid lap
        if lap.current_lap_invalid:
            self._builder.mark_invalid()

        # World position from motion packet (if available)
        world_x = motion_pkt.player.world_position_x if motion_pkt is not None else 0.0
        world_z = motion_pkt.player.world_position_z if motion_pkt is not None else 0.0

        sample = TelemetrySample(
            timestamp=time.monotonic(),
            session_time=hdr.session_time,
            lap_distance=dist,
            lap_num=new_lap_num,
            speed_kph=telem.speed,
            throttle=telem.throttle,
            brake=telem.brake,
            steer=telem.steer,
            gear=telem.gear,
            rpm=telem.engine_rpm,
            drs=bool(telem.drs),
            current_lap_time_ms=lap.current_lap_time_ms,
            sector=lap.sector,
            car_position=lap.car_position,
            world_x=world_x,
            world_z=world_z,
        )

        self._builder.add_sample(sample)

        with contextlib.suppress(asyncio.QueueFull):
            self._samples.put_nowait(sample)

    def _evict_old_pending(self, current_frame: int) -> None:
        cutoff = current_frame - self._merge_window
        stale = [f for f in self._pending_lap if f < cutoff]
        for f in stale:
            self._pending_lap.pop(f, None)
        stale = [f for f in self._pending_telem if f < cutoff]
        for f in stale:
            self._pending_telem.pop(f, None)
        stale = [f for f in self._pending_motion if f < cutoff]
        for f in stale:
            self._pending_motion.pop(f, None)
