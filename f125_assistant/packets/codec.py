"""Version-aware packet dispatch: raw bytes → typed parsed packet."""

from __future__ import annotations

from f125_assistant.packets.header import HEADER_SIZE, parse_header
from f125_assistant.packets.registry import INTERESTING_PACKET_IDS, get_parser

# Packet ID byte offset within raw data
# Header layout: uint16(2) + uint8*4 = offset 6
_PACKET_ID_OFFSET = 6


def decode_packet(data: bytes, game_year: int) -> object | None:
    """Parse raw bytes into a typed packet, or return None if uninteresting/malformed."""
    if len(data) < HEADER_SIZE:
        return None

    # Fast path: peek packet_id before full header parse
    packet_id = data[_PACKET_ID_OFFSET]
    if packet_id not in INTERESTING_PACKET_IDS:
        return None

    header = parse_header(data)
    if header is None:
        return None

    # Auto-detect from the packet itself; fall back to caller's config value
    parser = get_parser(header.game_year or game_year, packet_id)
    if parser is None:
        return None

    try:
        return parser(header, data)
    except Exception:
        return None
