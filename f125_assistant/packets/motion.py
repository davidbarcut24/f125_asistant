"""Packet ID 0 — Motion (F1 23/25) — player car only (Phase 4)."""

from __future__ import annotations

import struct
from dataclasses import dataclass

from f125_assistant.packets.header import HEADER_SIZE, PacketHeader

# Per-car motion (F1 23):
# float worldPositionX, worldPositionY, worldPositionZ
# float worldVelocityX, worldVelocityY, worldVelocityZ
# int16 worldForwardDirX, worldForwardDirY, worldForwardDirZ
# int16 worldRightDirX, worldRightDirY, worldRightDirZ
# float gForceLateral, gForceLongitudinal, gForceVertical
# float yaw, pitch, roll

CAR_MOTION_FMT = "<ffffffhhhhhhffffff"
# Simpler packed form: 6 floats (pos+vel) + 6 int16 (forward+right dirs) + 6 floats (g-force+orientation)
CAR_MOTION_FMT2 = "<6f6h6f"
CAR_MOTION_SIZE = struct.calcsize(CAR_MOTION_FMT2)

NUM_CARS = 22


@dataclass(slots=True)
class CarMotionData:
    world_position_x: float
    world_position_y: float
    world_position_z: float
    world_velocity_x: float
    world_velocity_y: float
    world_velocity_z: float
    world_forward_dir_x: int
    world_forward_dir_y: int
    world_forward_dir_z: int
    world_right_dir_x: int
    world_right_dir_y: int
    world_right_dir_z: int
    g_force_lateral: float
    g_force_longitudinal: float
    g_force_vertical: float
    yaw: float
    pitch: float
    roll: float


@dataclass
class PacketMotion:
    header: PacketHeader
    player: CarMotionData


def parse_motion(header: PacketHeader, data: bytes) -> PacketMotion | None:
    offset = HEADER_SIZE + header.player_car_index * CAR_MOTION_SIZE
    if len(data) < offset + CAR_MOTION_SIZE:
        return None
    fields = struct.unpack_from(CAR_MOTION_FMT2, data, offset)
    return PacketMotion(header=header, player=CarMotionData(*fields))
