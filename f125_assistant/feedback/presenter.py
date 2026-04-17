"""Presenter protocol — structural interface for ConsolePresenter and GuiPresenter."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from f125_assistant.models.lap import Lap


class Presenter(Protocol):
    """Structural interface that both ConsolePresenter and GuiPresenter satisfy."""

    def set_reference_info(self, lap_time_ms: int) -> None: ...

    def set_recording_reference(self) -> None: ...

    def on_lap_completed(self, is_valid: bool) -> None: ...

    def on_lap_stored(self, lap: Lap, is_best: bool) -> None: ...

    async def run(self) -> None: ...
