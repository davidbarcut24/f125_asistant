"""Packet ID 1 — Session (F1 23/25) — minimal parse for track_id."""

from __future__ import annotations

import struct
from dataclasses import dataclass

from f125_assistant.packets.header import HEADER_SIZE, PacketHeader

# We only need weather + trackId from this packet.
# Layout (F1 23, partial):
# uint8  weather
# int8   trackTemperature
# int8   airTemperature
# uint8  totalLaps
# uint16 trackLength
# uint8  sessionType
# int8   trackId          <-- offset 7 from after header

SESSION_PARTIAL_FMT = "<BBbbHBb"
SESSION_PARTIAL_SIZE = struct.calcsize(SESSION_PARTIAL_FMT)


@dataclass
class PacketSession:
    header: PacketHeader
    weather: int
    track_temperature: int
    air_temperature: int
    total_laps: int
    track_length: int
    session_type: int
    track_id: int


def parse_session(header: PacketHeader, data: bytes) -> PacketSession | None:
    offset = HEADER_SIZE
    if len(data) < offset + SESSION_PARTIAL_SIZE:
        return None
    fields = struct.unpack_from(SESSION_PARTIAL_FMT, data, offset)
    return PacketSession(
        header=header,
        weather=fields[0],
        track_temperature=fields[1],
        air_temperature=fields[2],
        total_laps=fields[3],
        track_length=fields[4],
        session_type=fields[5],
        track_id=fields[6],
    )
