"""Session state models."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto


class SessionPhase(Enum):
    UNKNOWN = auto()
    ACTIVE = auto()
    PIT = auto()
    FINISHED = auto()


@dataclass
class SessionState:
    session_uid: int = 0
    track_id: int = -1
    session_phase: SessionPhase = SessionPhase.UNKNOWN
    current_lap_num: int = 0
    is_spectating: bool = False
