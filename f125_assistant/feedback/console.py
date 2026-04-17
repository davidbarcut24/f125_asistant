"""Console output using the rich library."""

from __future__ import annotations

import asyncio
import logging
import time

from rich import box
from rich.console import Console
from rich.live import Live
from rich.table import Table
from rich.text import Text

from f125_assistant.analysis.comparator import LapDelta
from f125_assistant.config import cfg
from f125_assistant.models.events import CoachingCue
from f125_assistant.models.lap import Lap
from f125_assistant.models.telemetry import TelemetrySample

log = logging.getLogger(__name__)

console = Console()

_CUE_ACTIVE_SECS = 4.0  # seconds before the active cue clears


class ConsolePresenter:
    """
    Renders a live telemetry dashboard with exactly ONE coaching instruction
    visible at any time.

    Replacement rule: a new cue replaces the current one only if it has equal
    or higher priority (lower priority number).  Lower-priority cues are
    silently discarded while something more important is showing.

    Reads from:
      - *sample_queue*: latest TelemetrySample
      - *delta_queue*:  latest LapDelta
      - *feedback_queue*: CoachingCue
    """

    def __init__(
        self,
        sample_queue: asyncio.Queue[TelemetrySample],
        delta_queue: asyncio.Queue[LapDelta],
        feedback_queue: asyncio.Queue[CoachingCue],
    ) -> None:
        self._samples = sample_queue
        self._deltas = delta_queue
        self._feedback = feedback_queue

        self._latest_sample: TelemetrySample | None = None
        self._latest_delta: LapDelta | None = None

        self._active_cue: CoachingCue | None = None
        self._active_cue_time: float = 0.0

        self._has_reference = False
        self._reference_time_ms = 0
        self._recording_reference = True

    def set_reference_info(self, lap_time_ms: int) -> None:
        self._has_reference = True
        self._reference_time_ms = lap_time_ms
        self._recording_reference = False

    def set_recording_reference(self) -> None:
        self._recording_reference = True
        self._has_reference = False

    def on_lap_completed(self, is_valid: bool) -> None:
        pass  # kept for API compatibility

    def on_lap_stored(self, lap: Lap, is_best: bool) -> None:
        pass  # terminal mode doesn't track lap history

    async def run(self) -> None:
        with Live(
            self._build_panel(), console=console, refresh_per_second=10, screen=False
        ) as live:
            last_render = time.monotonic()
            while True:
                try:
                    while True:
                        self._latest_sample = self._samples.get_nowait()
                        self._samples.task_done()
                except asyncio.QueueEmpty:
                    pass

                try:
                    while True:
                        self._latest_delta = self._deltas.get_nowait()
                        self._deltas.task_done()
                except asyncio.QueueEmpty:
                    pass

                try:
                    while True:
                        cue = self._feedback.get_nowait()
                        self._feedback.task_done()
                        self._on_new_cue(cue)
                except asyncio.QueueEmpty:
                    pass

                now = time.monotonic()
                if now - last_render >= 1.0 / cfg.telemetry_update_hz:
                    live.update(self._build_panel())
                    last_render = now

                await asyncio.sleep(0.01)

    # ── Replacement rule ─────────────────────────────────────────────────────

    def _on_new_cue(self, cue: CoachingCue) -> None:
        current = self._active_cue
        now = time.monotonic()

        current_expired = current is None or (now - self._active_cue_time >= _CUE_ACTIVE_SECS)
        new_is_higher = current is not None and cue.priority <= current.priority

        if current_expired or new_is_higher:
            self._active_cue = cue
            self._active_cue_time = now
        # else: discard — something more important is already showing

    # ── Rendering ────────────────────────────────────────────────────────────

    def _build_panel(self) -> Table:
        root = Table.grid(padding=(0, 1))
        root.add_column()

        # Telemetry header
        telem = Table(
            title="F1 Telemetry Coach",
            box=box.SIMPLE_HEAD,
            show_header=True,
            header_style="bold white",
            min_width=60,
        )
        telem.add_column("Lap", justify="right", style="cyan")
        telem.add_column("Dist", justify="right", style="cyan")
        telem.add_column("Speed", justify="right", style="green")
        telem.add_column("Gear", justify="center", style="white")
        telem.add_column("Throttle", justify="right", style="green")
        telem.add_column("Brake", justify="right", style="red")
        telem.add_column("Delta", justify="right")

        if self._latest_sample:
            s = self._latest_sample
            telem.add_row(
                str(s.lap_num),
                f"{s.lap_distance:.0f}m",
                f"{s.speed_kph} kph",
                str(s.gear) if s.gear > 0 else ("R" if s.gear == -1 else "N"),
                f"{s.throttle:.0%}",
                f"{s.brake:.0%}",
                self._format_delta(),
            )
        else:
            status = (
                "Recording reference lap..."
                if self._recording_reference
                else "Waiting for telemetry..."
            )
            telem.add_row("—", "—", "—", "—", "—", "—", Text(status, style="dim"))

        root.add_row(telem)

        # Single coaching instruction
        now = time.monotonic()
        if self._active_cue is not None and (now - self._active_cue_time) < _CUE_ACTIVE_SECS:
            is_upcoming = self._active_cue.event_type == "APPROACHING_ZONE"
            style = "bold cyan" if is_upcoming else "bold yellow"
            root.add_row(Text(f"  {self._active_cue.message}", style=style))
        elif self._recording_reference:
            root.add_row(
                Text(
                    "  Recording reference lap — drive a clean lap to enable coaching",
                    style="dim italic",
                )
            )
        else:
            self._active_cue = None  # ensure expired cue is cleared

        return root

    def _format_delta(self) -> Text:
        if self._latest_delta is None or not self._has_reference:
            return Text("—", style="dim")
        ms = self._latest_delta.time_delta_ms
        sign = "+" if ms >= 0 else ""
        style = "red" if ms > 0 else "green"
        return Text(f"{sign}{ms / 1000:.3f}s", style=style)
