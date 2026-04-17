"""Core telemetry sample dataclass."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class TelemetrySample:
    timestamp: float  # time.monotonic()
    session_time: float  # packet header session_time
    lap_distance: float  # metres from start/finish
    lap_num: int
    speed_kph: int
    throttle: float  # 0.0–1.0
    brake: float  # 0.0–1.0
    steer: float  # -1.0 to 1.0
    gear: int  # -1=R, 0=N, 1–8
    rpm: int
    drs: bool
    current_lap_time_ms: int
    sector: int  # 0, 1, 2
    car_position: int
    world_x: float = 0.0  # world position X (metres), from Packet 0
    world_z: float = 0.0  # world position Z (metres), from Packet 0
