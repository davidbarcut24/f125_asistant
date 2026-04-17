"""Shared dashboard state passed to all page objects each frame."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from f125_assistant.analysis.comparator import LapDelta
    from f125_assistant.models.events import CoachingCue
    from f125_assistant.models.lap import Lap, ReferenceLap
    from f125_assistant.models.telemetry import TelemetrySample


@dataclass
class DashboardState:
    latest_sample: TelemetrySample | None = None
    latest_delta: LapDelta | None = None
    active_cue: CoachingCue | None = None
    active_cue_time: float = 0.0
    has_reference: bool = False
    reference_time_ms: int = 0
    recording_reference: bool = True
    lap_history: list[Lap] = field(default_factory=list)
    best_lap_index: int = -1  # index into lap_history of current best
    selected_lap_index: int = -1  # index into lap_history for Lap Review
    reference_lap: ReferenceLap | None = None
    # Signals for inter-page navigation
    navigate_to_review: bool = False  # set True by History page to switch to Lap Review tab
