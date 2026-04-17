"""Packet ID 6 — CarTelemetry (F1 23/25)."""

from __future__ import annotations

import struct
from dataclasses import dataclass

from f125_assistant.packets.header import HEADER_SIZE, PacketHeader

# Per-car telemetry (F1 23):
# uint16 speed              kph
# float  throttle           0.0-1.0
# float  steer              -1.0 to 1.0
# float  brake              0.0-1.0
# uint8  clutch             0-100
# int8   gear               -1=R, 0=N, 1-8
# uint16 engineRPM
# uint8  drs                0=off, 1=on
# uint8  revLightsPercent   0-100
# uint16 revLightsBitValue
# uint16 brakesTemperature[4]
# uint8  tyresSurfaceTemperature[4]
# uint8  tyresInnerTemperature[4]
# uint16 engineTemperature
# float  tyresPressure[4]
# uint8  surfaceType[4]

CAR_TELEM_FMT = "<HfffBbHBBH4H4B4BH4f4B"
CAR_TELEM_SIZE = struct.calcsize(CAR_TELEM_FMT)

NUM_CARS = 22


@dataclass(slots=True)
class CarTelemetryData:
    speed: int  # kph
    throttle: float
    steer: float
    brake: float
    clutch: int
    gear: int
    engine_rpm: int
    drs: int
    rev_lights_percent: int
    rev_lights_bit_value: int
    brakes_temperature: tuple[int, ...]
    tyres_surface_temperature: tuple[int, ...]
    tyres_inner_temperature: tuple[int, ...]
    engine_temperature: int
    tyres_pressure: tuple[float, ...]
    surface_type: tuple[int, ...]


@dataclass
class PacketCarTelemetry:
    header: PacketHeader
    player: CarTelemetryData
    mfd_panel_index: int = 0
    mfd_panel_index_secondary: int = 0
    suggested_gear: int = 0


def parse_car_telemetry(header: PacketHeader, data: bytes) -> PacketCarTelemetry | None:
    offset = HEADER_SIZE + header.player_car_index * CAR_TELEM_SIZE
    if len(data) < offset + CAR_TELEM_SIZE:
        return None
    fields = struct.unpack_from(CAR_TELEM_FMT, data, offset)
    # Re-pack array fields properly
    car = CarTelemetryData(
        speed=fields[0],
        throttle=fields[1],
        steer=fields[2],
        brake=fields[3],
        clutch=fields[4],
        gear=fields[5],
        engine_rpm=fields[6],
        drs=fields[7],
        rev_lights_percent=fields[8],
        rev_lights_bit_value=fields[9],
        brakes_temperature=fields[10:14],
        tyres_surface_temperature=fields[14:18],
        tyres_inner_temperature=fields[18:22],
        engine_temperature=fields[22],
        tyres_pressure=fields[23:27],
        surface_type=fields[27:31],
    )
    # After all cars: mfd_panel_index, mfd_panel_index_secondary, suggested_gear
    tail_offset = HEADER_SIZE + NUM_CARS * CAR_TELEM_SIZE
    mfd_panel = 0
    mfd_panel_secondary = 0
    suggested_gear = 0
    if len(data) >= tail_offset + 3:
        mfd_panel, mfd_panel_secondary, suggested_gear = struct.unpack_from(
            "<BBb", data, tail_offset
        )
    return PacketCarTelemetry(
        header=header,
        player=car,
        mfd_panel_index=mfd_panel,
        mfd_panel_index_secondary=mfd_panel_secondary,
        suggested_gear=suggested_gear,
    )
