"""Live telemetry page — speed, throttle/brake bars, coaching cue, time delta."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

import dearpygui.dearpygui as dpg

from f125_assistant.gui import themes

if TYPE_CHECKING:
    from f125_assistant.gui.state import DashboardState

_CUE_ACTIVE_SECS = 4.0


class LivePage:
    """Renders the real-time telemetry panel."""

    def build(self, parent: int) -> None:
        self._th_green = themes.text_theme(themes.GREEN)
        self._th_red = themes.text_theme(themes.RED)
        self._th_cyan = themes.text_theme(themes.CYAN)
        self._th_yellow = themes.text_theme(themes.YELLOW)
        self._th_dim = themes.text_theme(themes.DIM)
        self._th_throttle = themes.bar_theme(themes.GREEN)
        self._th_brake = themes.bar_theme(themes.RED)

        with dpg.group(parent=parent):
            dpg.add_spacer(height=8)

            # ── Telemetry row ─────────────────────────────────────────────
            with dpg.group(horizontal=True):
                dpg.add_text("LAP", color=themes.DIM)
                dpg.add_text("—", tag="_live_lap")
                dpg.add_spacer(width=24)
                dpg.add_text("DIST", color=themes.DIM)
                dpg.add_text("—", tag="_live_dist")
                dpg.add_spacer(width=24)
                dpg.add_text("SPEED", color=themes.DIM)
                dpg.add_text("—", tag="_live_speed")
                dpg.add_spacer(width=24)
                dpg.add_text("GEAR", color=themes.DIM)
                dpg.add_text("—", tag="_live_gear")
                dpg.add_spacer(width=32)
                dpg.add_text("DELTA", color=themes.DIM)
                dpg.add_text("—", tag="_live_delta")

            dpg.add_spacer(height=14)
            dpg.add_separator()
            dpg.add_spacer(height=10)

            # ── Throttle bar ──────────────────────────────────────────────
            with dpg.group(horizontal=True):
                dpg.add_text("THROTTLE", color=themes.DIM)
                dpg.add_progress_bar(
                    tag="_live_throttle_bar", default_value=0.0, width=-90, height=16
                )
                dpg.bind_item_theme("_live_throttle_bar", self._th_throttle)
                dpg.add_text("0%", tag="_live_throttle_lbl")

            dpg.add_spacer(height=4)

            # ── Brake bar ─────────────────────────────────────────────────
            with dpg.group(horizontal=True):
                dpg.add_text("BRAKE   ", color=themes.DIM)
                dpg.add_progress_bar(
                    tag="_live_brake_bar", default_value=0.0, width=-90, height=16
                )
                dpg.bind_item_theme("_live_brake_bar", self._th_brake)
                dpg.add_text("0%", tag="_live_brake_lbl")

            dpg.add_spacer(height=20)
            dpg.add_separator()
            dpg.add_spacer(height=20)

            # ── Coaching cue (large) ──────────────────────────────────────
            dpg.add_text(
                "Waiting for telemetry...",
                tag="_live_cue",
                color=themes.DIM,
                indent=16,
                wrap=1150,
            )

            dpg.add_spacer(height=20)
            dpg.add_separator()
            dpg.add_spacer(height=6)

            # ── Status bar ────────────────────────────────────────────────
            dpg.add_text("Starting...", tag="_live_status", color=themes.DIM, indent=4)

    def update(self, state: DashboardState) -> None:
        s = state.latest_sample
        d = state.latest_delta
        now = time.monotonic()

        if s is not None:
            gear_str = str(s.gear) if s.gear > 0 else ("R" if s.gear == -1 else "N")
            dpg.set_value("_live_lap", str(s.lap_num))
            dpg.set_value("_live_dist", f"{s.lap_distance:.0f} m")
            dpg.set_value("_live_speed", f"{s.speed_kph} kph")
            dpg.set_value("_live_gear", gear_str)
            dpg.set_value("_live_throttle_bar", s.throttle)
            dpg.set_value("_live_brake_bar", s.brake)
            dpg.set_value("_live_throttle_lbl", f"{s.throttle:.0%}")
            dpg.set_value("_live_brake_lbl", f"{s.brake:.0%}")

        if d is not None and state.has_reference:
            ms = d.time_delta_ms
            sign = "+" if ms >= 0 else ""
            dpg.set_value("_live_delta", f"{sign}{ms / 1000:.3f}s")
            dpg.bind_item_theme("_live_delta", self._th_red if ms > 0 else self._th_green)
        else:
            dpg.set_value("_live_delta", "—")
            dpg.bind_item_theme("_live_delta", self._th_dim)

        cue = state.active_cue
        cue_expired = cue is None or (now - state.active_cue_time >= _CUE_ACTIVE_SECS)
        if cue is not None and not cue_expired:
            dpg.set_value("_live_cue", cue.message)
            is_upcoming = cue.event_type == "APPROACHING_ZONE"
            dpg.bind_item_theme("_live_cue", self._th_cyan if is_upcoming else self._th_yellow)
        elif state.recording_reference:
            dpg.set_value(
                "_live_cue", "Recording reference lap — drive a clean lap to enable coaching"
            )
            dpg.bind_item_theme("_live_cue", self._th_dim)
        elif s is None:
            dpg.set_value("_live_cue", "Waiting for telemetry...")
            dpg.bind_item_theme("_live_cue", self._th_dim)
        else:
            dpg.set_value("_live_cue", "")

        if state.has_reference:
            ref_s = state.reference_time_ms / 1000
            mins = int(ref_s // 60)
            secs = ref_s % 60
            status = f"Receiving telemetry  |  Reference: {mins}:{secs:06.3f}"
        elif state.recording_reference:
            status = "Recording reference lap..."
        else:
            status = "Waiting for telemetry..."
        dpg.set_value("_live_status", status)
