"""PacketHeader — first 29 bytes of every F1 UDP packet."""

from __future__ import annotations

import struct
from dataclasses import dataclass

# F1 23/25 header layout (29 bytes)
# uint16 packetFormat      (game year, e.g. 2023)
# uint8  gameYear          (last 2 digits, e.g. 23)
# uint8  gameMajorVersion
# uint8  gameMinorVersion
# uint8  packetVersion
# uint8  packetId
# uint64 sessionUID
# float  sessionTime
# uint32 frameIdentifier
# uint32 overallFrameIdentifier
# uint8  playerCarIndex
# uint8  secondaryPlayerCarIndex

HEADER_FMT = "<HBBBBBQfIIBB"
HEADER_SIZE = struct.calcsize(HEADER_FMT)  # 29 bytes


@dataclass(slots=True)
class PacketHeader:
    packet_format: int  # 2023 / 2024 / 2025
    game_year: int  # 23 / 24 / 25
    game_major_version: int
    game_minor_version: int
    packet_version: int
    packet_id: int
    session_uid: int
    session_time: float
    frame_identifier: int
    overall_frame_identifier: int
    player_car_index: int
    secondary_player_car_index: int


def parse_header(data: bytes) -> PacketHeader | None:
    if len(data) < HEADER_SIZE:
        return None
    fields = struct.unpack_from(HEADER_FMT, data, 0)
    return PacketHeader(*fields)
