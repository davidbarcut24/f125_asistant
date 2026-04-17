"""Page protocol — each tab in the dashboard implements this interface."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from f125_assistant.gui.state import DashboardState


class Page(Protocol):
    def build(self, parent: int) -> None:
        """Create DPG widgets under *parent* container tag."""
        ...

    def update(self, state: DashboardState) -> None:
        """Called each frame to refresh widget values from *state*."""
        ...
