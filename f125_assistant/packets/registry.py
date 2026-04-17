"""Maps (game_year, packet_id) → parser function."""

from __future__ import annotations

from collections.abc import Callable

from f125_assistant.packets.car_telemetry import parse_car_telemetry
from f125_assistant.packets.header import PacketHeader
from f125_assistant.packets.lap_data import parse_lap_data, parse_lap_data_f125
from f125_assistant.packets.motion import parse_motion
from f125_assistant.packets.session import parse_session

Parser = Callable[[PacketHeader, bytes], object | None]

# Supported packet IDs
PACKET_MOTION = 0
PACKET_SESSION = 1
PACKET_LAP_DATA = 2
PACKET_CAR_TELEMETRY = 6

_PARSERS_F123: dict[int, Parser] = {
    PACKET_MOTION: parse_motion,
    PACKET_SESSION: parse_session,
    PACKET_LAP_DATA: parse_lap_data,
    PACKET_CAR_TELEMETRY: parse_car_telemetry,
}

# F1 25: LapData struct changed (uint32 timing fields, no minutes bytes)
_PARSERS_F125: dict[int, Parser] = {
    **_PARSERS_F123,
    PACKET_LAP_DATA: parse_lap_data_f125,
}

_REGISTRY: dict[int, dict[int, Parser]] = {
    23: _PARSERS_F123,
    24: _PARSERS_F123,
    25: _PARSERS_F125,
}

# IDs we care about (skip everything else immediately after peeking packet_id)
INTERESTING_PACKET_IDS = frozenset(_PARSERS_F123.keys())


def get_parser(game_year: int, packet_id: int) -> Parser | None:
    year_map = _REGISTRY.get(game_year, _PARSERS_F123)
    return year_map.get(packet_id)
