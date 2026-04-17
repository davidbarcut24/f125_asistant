"""Dear PyGui presenter — multi-page F1 Telemetry Coach dashboard."""

from __future__ import annotations

import asyncio
import contextlib
import time
from typing import TYPE_CHECKING

import dearpygui.dearpygui as dpg

from f125_assistant.config import cfg
from f125_assistant.gui import themes
from f125_assistant.gui.pages.history import HistoryPage
from f125_assistant.gui.pages.lap_review import LapReviewPage
from f125_assistant.gui.pages.live import LivePage
from f125_assistant.gui.pages.progress import ProgressPage
from f125_assistant.gui.state import DashboardState
from f125_assistant.models.events import CoachingCue

if TYPE_CHECKING:
    from f125_assistant.analysis.comparator import LapDelta
    from f125_assistant.models.lap import Lap
    from f125_assistant.models.telemetry import TelemetrySample

_WIN = "main_win"
_TAB_BAR = "_tab_bar"
_TAB_LIVE = "_tab_live"
_TAB_REVIEW = "_tab_review"
_TAB_HISTORY = "_tab_history"
_TAB_PROGRESS = "_tab_progress"

_CUE_ACTIVE_SECS = 4.0
_RENDER_HZ = 60.0


class GuiPresenter:
    """
    Tab-based Dear PyGui dashboard.

    Tabs:
      - Live:       real-time telemetry (speed, throttle/brake, coaching cue, delta)
      - Lap Review: racing line + stats for a selected lap
      - History:    table of all completed laps
      - Progress:   lap time trend chart

    Interface is identical to ConsolePresenter — __main__.py can swap
    between them without touching anything else.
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

        self._state = DashboardState()

        self._live_page = LivePage()
        self._history_page = HistoryPage()
        self._progress_page = ProgressPage()
        self._review_page = LapReviewPage()

    # ── Public interface (mirrors ConsolePresenter) ────────────────────────────

    def set_reference_info(self, lap_time_ms: int) -> None:
        self._state.has_reference = True
        self._state.reference_time_ms = lap_time_ms
        self._state.recording_reference = False

    def set_recording_reference(self) -> None:
        self._state.recording_reference = True
        self._state.has_reference = False

    def on_lap_completed(self, is_valid: bool) -> None:
        pass

    def on_lap_stored(self, lap: Lap, is_best: bool) -> None:
        self._state.lap_history.append(lap)
        if is_best:
            self._state.best_lap_index = len(self._state.lap_history) - 1

    # ── Queue drain ────────────────────────────────────────────────────────────

    def _drain_queues(self) -> None:
        with contextlib.suppress(asyncio.QueueEmpty):
            while True:
                self._state.latest_sample = self._samples.get_nowait()
                self._samples.task_done()

        with contextlib.suppress(asyncio.QueueEmpty):
            while True:
                self._state.latest_delta = self._deltas.get_nowait()
                self._deltas.task_done()

        with contextlib.suppress(asyncio.QueueEmpty):
            while True:
                cue = self._feedback.get_nowait()
                self._feedback.task_done()
                self._update_cue(cue)

    def _update_cue(self, cue: CoachingCue) -> None:
        now = time.monotonic()
        current = self._state.active_cue
        expired = current is None or (now - self._state.active_cue_time >= _CUE_ACTIVE_SECS)
        higher = current is not None and cue.priority <= current.priority
        if expired or higher:
            self._state.active_cue = cue
            self._state.active_cue_time = now

    # ── GUI setup ──────────────────────────────────────────────────────────────

    def _setup_gui(self) -> None:
        dpg.create_context()

        global_th = themes.global_theme()
        dpg.bind_theme(global_th)

        dpg.create_viewport(
            title="F1 Telemetry Coach",
            width=cfg.gui_width,
            height=cfg.gui_height,
        )
        dpg.setup_dearpygui()

        with dpg.window(tag=_WIN, no_close=True, no_title_bar=True):
            # Header
            dpg.add_text("  F1 TELEMETRY COACH", color=themes.F1_RED)
            dpg.add_separator()
            dpg.add_spacer(height=4)

            with dpg.tab_bar(tag=_TAB_BAR):
                with dpg.tab(label="Live", tag=_TAB_LIVE):
                    self._live_page.build(parent=dpg.last_container())

                with dpg.tab(label="Lap Review", tag=_TAB_REVIEW):
                    self._review_page.build(parent=dpg.last_container())

                with dpg.tab(label="History", tag=_TAB_HISTORY):
                    self._history_page.build(parent=dpg.last_container())

                with dpg.tab(label="Progress", tag=_TAB_PROGRESS):
                    self._progress_page.build(parent=dpg.last_container())

        dpg.set_primary_window(_WIN, True)
        dpg.show_viewport()

    # ── Main async loop ────────────────────────────────────────────────────────

    async def run(self) -> None:
        self._setup_gui()
        frame_interval = 1.0 / _RENDER_HZ

        while dpg.is_dearpygui_running():
            self._drain_queues()

            # Handle inter-page navigation signal
            if self._state.navigate_to_review:
                self._state.navigate_to_review = False
                dpg.set_value(_TAB_BAR, _TAB_REVIEW)

            # Update all pages (they skip work if nothing changed)
            self._live_page.update(self._state)
            self._history_page.update(self._state)
            self._progress_page.update(self._state)
            self._review_page.update(self._state)

            dpg.render_dearpygui_frame()
            await asyncio.sleep(frame_interval)

        dpg.destroy_context()
        # Window closed — cancel all sibling tasks for clean shutdown
        for task in asyncio.all_tasks():
            if task is not asyncio.current_task():
                task.cancel()
