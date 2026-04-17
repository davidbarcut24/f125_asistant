"""Unit tests for packet parsing."""

from __future__ import annotations

import struct

from f125_assistant.packets.codec import decode_packet
from f125_assistant.packets.header import HEADER_FMT, parse_header


def make_header_bytes(
    packet_format: int = 2023,
    game_year: int = 23,
    game_major: int = 1,
    game_minor: int = 0,
    packet_version: int = 1,
    packet_id: int = 6,
    session_uid: int = 12345,
    session_time: float = 0.0,
    frame_id: int = 1,
    overall_frame: int = 1,
    player_index: int = 0,
    secondary_index: int = 255,
) -> bytes:
    return struct.pack(
        HEADER_FMT,
        packet_format,
        game_year,
        game_major,
        game_minor,
        packet_version,
        packet_id,
        session_uid,
        session_time,
        frame_id,
        overall_frame,
        player_index,
        secondary_index,
    )


def test_header_parse_basic():
    data = make_header_bytes(packet_id=6) + bytes(4096)
    header = parse_header(data)
    assert header is not None
    assert header.packet_id == 6
    assert header.game_year == 23
    assert header.player_car_index == 0


def test_header_too_short():
    assert parse_header(bytes(10)) is None


def test_decode_uninteresting_packet_id():
    # Packet ID 3 (event) should be skipped
    data = make_header_bytes(packet_id=3) + bytes(256)
    result = decode_packet(data, game_year=23)
    assert result is None


def test_decode_too_short():
    result = decode_packet(bytes(5), game_year=23)
    assert result is None
