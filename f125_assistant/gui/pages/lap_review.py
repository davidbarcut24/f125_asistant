"""Lap Review page — racing line visualization + per-lap stats."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import dearpygui.dearpygui as dpg

from f125_assistant.gui import themes

if TYPE_CHECKING:
    from f125_assistant.gui.state import DashboardState
    from f125_assistant.models.lap import Lap

# ── Tags ──────────────────────────────────────────────────────────────────────
_PLOT = "_rev_plot"
_X_AXIS = "_rev_x"
_Y_AXIS = "_rev_y"
_SERIES_LINE = "_rev_line"
_SERIES_REF = "_rev_ref"
_LABEL_NONE = "_rev_none"
_LABEL_TITLE = "_rev_title"
_LABEL_TIME = "_rev_time"
_LABEL_S1 = "_rev_s1"
_LABEL_S2 = "_rev_s2"
_LABEL_S3 = "_rev_s3"
_LABEL_SPEED_AVG = "_rev_speed_avg"
_LABEL_SPEED_MAX = "_rev_speed_max"
_LABEL_THROTTLE_AVG = "_rev_throttle_avg"
_LABEL_BRAKE_AVG = "_rev_brake_avg"
_LABEL_NO_POS = "_rev_no_pos"

_SPEED_SLOW_KPH = 80.0  # below this → red
_SPEED_FAST_KPH = 250.0  # above this → green


def _fmt_time(ms: int) -> str:
    if ms <= 0:
        return "—"
    total_s = ms / 1000.0
    mins = int(total_s // 60)
    secs = total_s % 60
    return f"{mins}:{secs:06.3f}"


def _speed_color(speed: float) -> tuple[int, int, int, int]:
    """Interpolate from red (slow) to green (fast)."""
    t = max(0.0, min(1.0, (speed - _SPEED_SLOW_KPH) / (_SPEED_FAST_KPH - _SPEED_SLOW_KPH)))
    r = int(255 * (1.0 - t))
    g = int(209 * t)
    return (r, g, 0, 220)


class LapReviewPage:
    def __init__(self) -> None:
        self._current_lap_index = -1
        # Speed-colored scatter series tags (created per lap); DPG tags are int
        self._speed_series: list[Any] = []

    def build(self, parent: int) -> None:
        with dpg.group(parent=parent):
            dpg.add_spacer(height=8)
            dpg.add_text("Lap Review", color=themes.F1_RED)
            dpg.add_text(
                "Select a lap in the History tab to review it here.",
                color=themes.DIM,
                tag=_LABEL_NONE,
            )

            with dpg.group(tag="_rev_content", show=False):
                dpg.add_text("", tag=_LABEL_TITLE, color=themes.WHITE)
                dpg.add_spacer(height=4)
                dpg.add_separator()
                dpg.add_spacer(height=8)

                # ── Two-column layout ──────────────────────────────────────
                with dpg.group(horizontal=True):
                    # Left: racing line plot
                    with dpg.group(width=650):
                        dpg.add_text("Racing Line", color=themes.DIM)
                        dpg.add_text(
                            "No position data — drive a lap with motion packets enabled.",
                            tag=_LABEL_NO_POS,
                            color=themes.DIM,
                            show=False,
                        )
                        with dpg.plot(
                            tag=_PLOT,
                            height=500,
                            width=640,
                            equal_aspects=True,
                            show=False,
                        ):
                            dpg.add_plot_legend()
                            dpg.add_plot_axis(
                                dpg.mvXAxis, label="", tag=_X_AXIS, no_gridlines=True
                            )
                            dpg.add_plot_axis(
                                dpg.mvYAxis, label="", tag=_Y_AXIS, no_gridlines=True
                            )
                            # Reference lap overlay
                            dpg.add_line_series(
                                [],
                                [],
                                label="Reference",
                                parent=_Y_AXIS,
                                tag=_SERIES_REF,
                            )
                            # Player lap line (base, dim)
                            dpg.add_line_series(
                                [],
                                [],
                                label="Lap",
                                parent=_Y_AXIS,
                                tag=_SERIES_LINE,
                            )

                    # Right: stats panel
                    with dpg.group():
                        dpg.add_spacer(height=20)
                        dpg.add_text("Lap Time", color=themes.DIM)
                        dpg.add_text("—", tag=_LABEL_TIME, color=themes.WHITE)
                        dpg.add_spacer(height=10)

                        dpg.add_text("Sector Times", color=themes.DIM)
                        with dpg.group(horizontal=True):
                            dpg.add_text("S1:", color=themes.DIM)
                            dpg.add_text("—", tag=_LABEL_S1)
                        with dpg.group(horizontal=True):
                            dpg.add_text("S2:", color=themes.DIM)
                            dpg.add_text("—", tag=_LABEL_S2)
                        with dpg.group(horizontal=True):
                            dpg.add_text("S3:", color=themes.DIM)
                            dpg.add_text("—", tag=_LABEL_S3)
                        dpg.add_spacer(height=10)

                        dpg.add_text("Speed", color=themes.DIM)
                        with dpg.group(horizontal=True):
                            dpg.add_text("Avg:", color=themes.DIM)
                            dpg.add_text("—", tag=_LABEL_SPEED_AVG)
                        with dpg.group(horizontal=True):
                            dpg.add_text("Max:", color=themes.DIM)
                            dpg.add_text("—", tag=_LABEL_SPEED_MAX)
                        dpg.add_spacer(height=10)

                        dpg.add_text("Inputs", color=themes.DIM)
                        with dpg.group(horizontal=True):
                            dpg.add_text("Avg throttle:", color=themes.DIM)
                            dpg.add_text("—", tag=_LABEL_THROTTLE_AVG)
                        with dpg.group(horizontal=True):
                            dpg.add_text("Avg brake:  ", color=themes.DIM)
                            dpg.add_text("—", tag=_LABEL_BRAKE_AVG)

    def update(self, state: DashboardState) -> None:
        idx = state.selected_lap_index
        if idx < 0 or idx >= len(state.lap_history):
            return

        # Show the content group, hide the placeholder
        dpg.hide_item(_LABEL_NONE)
        dpg.show_item("_rev_content")

        # Only re-render if a new lap is selected
        if idx == self._current_lap_index:
            return
        self._current_lap_index = idx

        lap = state.lap_history[idx]
        self._render_lap(lap, state)

    def _render_lap(self, lap: Lap, state: DashboardState) -> None:
        # Title
        dpg.set_value(
            _LABEL_TITLE,
            f"Lap #{lap.lap_num}  —  {_fmt_time(lap.lap_time_ms)}",
        )

        # Stats
        dpg.set_value(_LABEL_TIME, _fmt_time(lap.lap_time_ms))
        s0, s1, s2 = lap.sector_times_ms
        dpg.set_value(_LABEL_S1, _fmt_time(s0))
        dpg.set_value(_LABEL_S2, _fmt_time(s1))
        dpg.set_value(_LABEL_S3, _fmt_time(s2))

        if lap.samples:
            kphs: list[float] = [float(s.speed_kph) for s in lap.samples]
            throttles = [s.throttle for s in lap.samples]
            brakes = [s.brake for s in lap.samples]
            dpg.set_value(_LABEL_SPEED_AVG, f"{sum(kphs) / len(kphs):.0f} kph")
            dpg.set_value(_LABEL_SPEED_MAX, f"{max(kphs):.0f} kph")
            dpg.set_value(_LABEL_THROTTLE_AVG, f"{sum(throttles) / len(throttles):.0%}")
            dpg.set_value(_LABEL_BRAKE_AVG, f"{sum(brakes) / len(brakes):.0%}")
        else:
            for lbl in (_LABEL_SPEED_AVG, _LABEL_SPEED_MAX, _LABEL_THROTTLE_AVG, _LABEL_BRAKE_AVG):
                dpg.set_value(lbl, "—")

        # Racing line
        xs = [s.world_x for s in lap.samples]
        zs = [s.world_z for s in lap.samples]
        has_position = any(x != 0.0 or z != 0.0 for x, z in zip(xs, zs, strict=True))

        if not has_position:
            dpg.hide_item(_PLOT)
            dpg.show_item(_LABEL_NO_POS)
            return

        dpg.show_item(_PLOT)
        dpg.hide_item(_LABEL_NO_POS)

        # Remove old speed-colored series
        for tag in self._speed_series:
            if dpg.does_item_exist(tag):
                dpg.delete_item(tag)
        self._speed_series.clear()

        # Base line (dim grey)
        dpg.set_value(_SERIES_LINE, [xs, zs])

        # Reference lap overlay
        if state.reference_lap is not None and state.reference_lap.lap.samples:
            rxs = [s.world_x for s in state.reference_lap.lap.samples]
            rzs = [s.world_z for s in state.reference_lap.lap.samples]
            if any(x != 0.0 or z != 0.0 for x, z in zip(rxs, rzs, strict=True)):
                dpg.set_value(_SERIES_REF, [rxs, rzs])
            else:
                dpg.set_value(_SERIES_REF, [[], []])
        else:
            dpg.set_value(_SERIES_REF, [[], []])

        # Speed-colored scatter overlay — group into ~20 colour buckets
        speeds: list[float] = [float(s.speed_kph) for s in lap.samples]
        _render_speed_scatter(xs, zs, speeds, _Y_AXIS, self._speed_series)

        dpg.fit_axis_data(_X_AXIS)
        dpg.fit_axis_data(_Y_AXIS)


def _render_speed_scatter(
    xs: list[float],
    zs: list[float],
    speeds: list[float],
    y_axis: str,
    out_tags: list[Any],
) -> None:
    """Draw scatter points colored by speed using bucketed series."""
    if not xs:
        return

    n_buckets = 20
    min_s = min(speeds)
    max_s = max(speeds)
    if max_s <= min_s:
        return

    bucket_width = (max_s - min_s) / n_buckets

    # Group points by speed bucket
    buckets: dict[int, tuple[list[float], list[float]]] = {}
    for x, z, spd in zip(xs, zs, speeds, strict=True):
        b = min(int((spd - min_s) / bucket_width), n_buckets - 1)
        if b not in buckets:
            buckets[b] = ([], [])
        buckets[b][0].append(x)
        buckets[b][1].append(z)

    for b, (bx, bz) in buckets.items():
        mid_speed = min_s + (b + 0.5) * bucket_width
        color = _speed_color(mid_speed)
        tag = dpg.add_scatter_series(bx, bz, parent=y_axis)
        out_tags.append(tag)
        # Apply per-series color via theme
        with dpg.theme() as series_theme, dpg.theme_component(dpg.mvScatterSeries):
            dpg.add_theme_color(dpg.mvPlotCol_MarkerFill, color, category=dpg.mvThemeCat_Plots)
            dpg.add_theme_color(dpg.mvPlotCol_MarkerOutline, color, category=dpg.mvThemeCat_Plots)
            dpg.add_theme_style(dpg.mvPlotStyleVar_MarkerSize, 2, category=dpg.mvThemeCat_Plots)
        dpg.bind_item_theme(tag, series_theme)
