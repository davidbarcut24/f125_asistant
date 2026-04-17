"""Packet ID 2 — LapData (F1 23 and F1 25)."""

from __future__ import annotations

import logging
import struct
from dataclasses import dataclass

from f125_assistant.packets.header import HEADER_SIZE, PacketHeader

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# F1 23 / F1 24 layout
# Timing fields: uint16 ms + uint8 minutes (3 bytes each × 4 fields = 12 bytes)
# ---------------------------------------------------------------------------
# uint32 lastLapTimeInMS
# uint32 currentLapTimeInMS
# uint16 sector1TimeInMS  + uint8 sector1TimeMinutes
# uint16 sector2TimeInMS  + uint8 sector2TimeMinutes
# uint16 deltaToCarInFrontInMS + uint8 deltaToCarInFrontMinutes
# uint16 deltaToBestLapInMS    + uint8 deltaToBestLapMinutes
# float  lapDistance
# float  totalDistance
# float  safetyCarDelta
# uint8  carPosition / currentLapNum / pitStatus / numPitStops / sector
# uint8  currentLapInvalid / penalties / totalWarnings / cornerCuttingWarnings
# uint8  numUnservedDriveThroughPens / numUnservedStopGoPens / gridPosition
# uint8  driverStatus / resultStatus / pitLaneTimerActive
# uint16 pitLaneTimeInLaneInMS / pitStopTimerInMS
# uint8  pitStopShouldServePen

CAR_LAP_FMT_F123 = "<IIHBHBHBHBfffBBBBBBBBBBBBBBBHHB"
CAR_LAP_SIZE_F123 = struct.calcsize(CAR_LAP_FMT_F123)

# ---------------------------------------------------------------------------
# F1 25 layout  (confirmed from live packet dump 2026-04-08)
#
# F1 25 replaced the four (uint16 ms + uint8 min) timing pairs with
# five plain uint32 fields:
#   lastLapTimeInMS, currentLapTimeInMS,
#   sector1TimeInMS, sector2TimeInMS, sector3TimeInMS   ← NEW sector 3
# deltaToCarInFront and deltaToBestLap were removed from this struct.
# Total timing bytes: 5 × 4 = 20  (same as F1 23's 8 + 4×3 = 20).
# Floats then follow at byte +20 in same order: lapDist, totalDist, safetyCarDelta.
# ---------------------------------------------------------------------------
CAR_LAP_FMT_F125 = "<IIIIIfffBBBBBBBBBBBBBBBHHB"
CAR_LAP_SIZE_F125 = struct.calcsize(CAR_LAP_FMT_F125)

NUM_CARS = 22


@dataclass(slots=True)
class CarLapData:
    last_lap_time_ms: int
    current_lap_time_ms: int
    sector1_time_ms: int
    sector1_time_minutes: int  # always 0 in F1 25
    sector2_time_ms: int
    sector2_time_minutes: int  # always 0 in F1 25
    delta_to_car_in_front_ms: int
    delta_to_car_in_front_minutes: int  # always 0 in F1 25
    delta_to_best_lap_ms: int
    delta_to_best_lap_minutes: int  # always 0 in F1 25
    lap_distance: float
    total_distance: float
    safety_car_delta: float
    car_position: int
    current_lap_num: int
    pit_status: int
    num_pit_stops: int
    sector: int
    current_lap_invalid: int
    penalties: int
    total_warnings: int
    corner_cutting_warnings: int
    num_unserved_drive_through_pens: int
    num_unserved_stop_go_pens: int
    grid_position: int
    driver_status: int
    result_status: int
    pit_lane_timer_active: int
    pit_lane_time_in_lane_ms: int
    pit_stop_timer_ms: int
    pit_stop_should_serve_pen: int


@dataclass
class PacketLapData:
    header: PacketHeader
    player: CarLapData


def parse_lap_data(header: PacketHeader, data: bytes) -> PacketLapData | None:
    """F1 23 / F1 24 parser."""
    offset = HEADER_SIZE + header.player_car_index * CAR_LAP_SIZE_F123
    if len(data) < offset + CAR_LAP_SIZE_F123:
        return None
    fields = struct.unpack_from(CAR_LAP_FMT_F123, data, offset)
    return PacketLapData(header=header, player=CarLapData(*fields))


def parse_lap_data_f125(header: PacketHeader, data: bytes) -> PacketLapData | None:
    """F1 25 parser — timing fields are plain uint32 (no separate minutes byte)."""
    offset = HEADER_SIZE + header.player_car_index * CAR_LAP_SIZE_F125
    if len(data) < offset + CAR_LAP_SIZE_F125:
        return None
    f = struct.unpack_from(CAR_LAP_FMT_F125, data, offset)
    # f[0]: lastLapTimeInMS       f[1]: currentLapTimeInMS
    # f[2]: sector1TimeInMS       f[3]: sector2TimeInMS
    # f[4]: sector3TimeInMS (NEW — no deltaToCarInFront / deltaToBestLap here)
    # f[5]: lapDistance           f[6]: totalDistance     f[7]: safetyCarDelta
    # f[8]: carPosition  f[9]: currentLapNum  ... (15 uint8, 2 uint16, 1 uint8)
    car = CarLapData(
        last_lap_time_ms=f[0],
        current_lap_time_ms=f[1],
        sector1_time_ms=f[2],
        sector1_time_minutes=0,
        sector2_time_ms=f[3],
        sector2_time_minutes=0,
        delta_to_car_in_front_ms=0,
        delta_to_car_in_front_minutes=0,
        delta_to_best_lap_ms=0,
        delta_to_best_lap_minutes=0,
        lap_distance=f[5],
        total_distance=f[6],
        safety_car_delta=f[7],
        car_position=f[8],
        current_lap_num=f[9],
        pit_status=f[10],
        num_pit_stops=f[11],
        sector=f[12],
        current_lap_invalid=f[13],
        penalties=f[14],
        total_warnings=f[15],
        corner_cutting_warnings=f[16],
        num_unserved_drive_through_pens=f[17],
        num_unserved_stop_go_pens=f[18],
        grid_position=f[19],
        driver_status=f[20],
        result_status=f[21],
        pit_lane_timer_active=f[22],
        pit_lane_time_in_lane_ms=f[23],
        pit_stop_timer_ms=f[24],
        pit_stop_should_serve_pen=f[25],
    )
    return PacketLapData(header=header, player=car)
