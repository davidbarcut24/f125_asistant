"""Progress page — lap time trend chart across the session."""

from __future__ import annotations

from typing import TYPE_CHECKING

import dearpygui.dearpygui as dpg

from f125_assistant.gui import themes

if TYPE_CHECKING:
    from f125_assistant.gui.state import DashboardState

_PLOT = "_prog_plot"
_X_AXIS = "_prog_x"
_Y_AXIS = "_prog_y"
_SERIES_LAP = "_prog_series_lap"
_SERIES_BEST = "_prog_series_best"
_SERIES_S1 = "_prog_series_s1"
_SERIES_S2 = "_prog_series_s2"
_SERIES_S3 = "_prog_series_s3"
_LABEL_EMPTY = "_prog_empty"


class ProgressPage:
    def __init__(self) -> None:
        self._displayed_count = 0

    def build(self, parent: int) -> None:
        with dpg.group(parent=parent):
            dpg.add_spacer(height=8)
            dpg.add_text("Lap Progression", color=themes.F1_RED)
            dpg.add_text(
                "Lap times over the session. Valid laps only. Dashed line = current best.",
                color=themes.DIM,
            )
            dpg.add_spacer(height=8)
            dpg.add_separator()
            dpg.add_spacer(height=8)

            dpg.add_text(
                "No laps recorded yet — complete a lap to see your progression.",
                tag=_LABEL_EMPTY,
                color=themes.DIM,
                indent=16,
            )

            with dpg.plot(
                tag=_PLOT,
                label="Lap Times",
                height=-1,
                width=-1,
                show=False,
            ):
                dpg.add_plot_legend()
                dpg.add_plot_axis(dpg.mvXAxis, label="Lap #", tag=_X_AXIS)
                dpg.add_plot_axis(dpg.mvYAxis, label="Lap Time (s)", tag=_Y_AXIS)

                dpg.add_line_series([], [], label="Lap Time", parent=_Y_AXIS, tag=_SERIES_LAP)
                dpg.add_line_series([], [], label="Best", parent=_Y_AXIS, tag=_SERIES_BEST)
                dpg.add_line_series([], [], label="S1", parent=_Y_AXIS, tag=_SERIES_S1)
                dpg.add_line_series([], [], label="S2", parent=_Y_AXIS, tag=_SERIES_S2)
                dpg.add_line_series([], [], label="S3", parent=_Y_AXIS, tag=_SERIES_S3)

    def update(self, state: DashboardState) -> None:
        count = len(state.lap_history)
        if count == self._displayed_count:
            return
        self._displayed_count = count

        # Filter to valid, non-pit laps only
        valid_laps = [
            (i, lap)
            for i, lap in enumerate(state.lap_history)
            if lap.is_valid and not lap.is_pit_lap and lap.lap_time_ms > 0
        ]

        if not valid_laps:
            dpg.show_item(_LABEL_EMPTY)
            dpg.hide_item(_PLOT)
            return

        dpg.hide_item(_LABEL_EMPTY)
        dpg.show_item(_PLOT)

        lap_nums = [float(i + 1) for i, _ in valid_laps]
        lap_times = [lap.lap_time_ms / 1000.0 for _, lap in valid_laps]
        s1_times = [lap.sector_times_ms[0] / 1000.0 for _, lap in valid_laps]
        s2_times = [lap.sector_times_ms[1] / 1000.0 for _, lap in valid_laps]
        s3_times = [lap.sector_times_ms[2] / 1000.0 for _, lap in valid_laps]

        best = min(lap_times)
        best_line = [best] * len(lap_nums)

        dpg.set_value(_SERIES_LAP, [lap_nums, lap_times])
        dpg.set_value(_SERIES_BEST, [lap_nums, best_line])

        # Only show sector times if we have non-zero data
        if any(t > 0 for t in s1_times):
            dpg.set_value(_SERIES_S1, [lap_nums, s1_times])
            dpg.set_value(_SERIES_S2, [lap_nums, s2_times])
            dpg.set_value(_SERIES_S3, [lap_nums, s3_times])
        else:
            dpg.set_value(_SERIES_S1, [[], []])
            dpg.set_value(_SERIES_S2, [[], []])
            dpg.set_value(_SERIES_S3, [[], []])

        dpg.fit_axis_data(_X_AXIS)
        dpg.fit_axis_data(_Y_AXIS)
