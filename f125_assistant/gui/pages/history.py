"""History page — table of all completed laps this session."""

from __future__ import annotations

from typing import TYPE_CHECKING

import dearpygui.dearpygui as dpg

from f125_assistant.gui import themes

if TYPE_CHECKING:
    from f125_assistant.gui.state import DashboardState

_TABLE = "_hist_table"


def _fmt_time(ms: int) -> str:
    if ms <= 0:
        return "—"
    total_s = ms / 1000.0
    mins = int(total_s // 60)
    secs = total_s % 60
    return f"{mins}:{secs:06.3f}"


# Cache shared theme tags — created once after dpg context exists
_th_green: int = 0
_th_red: int = 0
_th_dim: int = 0


def _ensure_themes() -> None:
    global _th_green, _th_red, _th_dim
    if not _th_green:
        _th_green = themes.text_theme(themes.GREEN)
        _th_red = themes.text_theme(themes.RED)
        _th_dim = themes.text_theme(themes.DIM)


class HistoryPage:
    def __init__(self) -> None:
        self._displayed_count = 0
        self._tab_bar_tag: int = 0  # set by GuiPresenter so we can switch tabs
        self._review_tab_tag: int = 0

    def set_tab_refs(self, tab_bar: int, review_tab: int) -> None:
        self._tab_bar_tag = tab_bar
        self._review_tab_tag = review_tab

    def build(self, parent: int) -> None:
        _ensure_themes()
        with dpg.group(parent=parent):
            dpg.add_spacer(height=8)
            dpg.add_text("Lap History", color=themes.F1_RED)
            dpg.add_text(
                "All laps from the current session. Click 'Review' to inspect any lap in detail.",
                color=themes.DIM,
            )
            dpg.add_spacer(height=8)
            dpg.add_separator()
            dpg.add_spacer(height=8)

            with dpg.table(
                tag=_TABLE,
                header_row=True,
                borders_innerH=True,
                borders_outerH=True,
                borders_outerV=True,
                borders_innerV=True,
                row_background=True,
                resizable=True,
                scrollY=True,
                height=-1,
            ):
                dpg.add_table_column(label="#", width_fixed=True, init_width_or_weight=40)
                dpg.add_table_column(label="Lap", width_fixed=True, init_width_or_weight=50)
                dpg.add_table_column(label="Time")
                dpg.add_table_column(label="S1")
                dpg.add_table_column(label="S2")
                dpg.add_table_column(label="S3")
                dpg.add_table_column(label="Valid", width_fixed=True, init_width_or_weight=55)
                dpg.add_table_column(label="", width_fixed=True, init_width_or_weight=65)

    def update(self, state: DashboardState) -> None:
        _ensure_themes()
        count = len(state.lap_history)
        if count == self._displayed_count:
            return

        # Rebuild table rows
        dpg.delete_item(_TABLE, children_only=True, slot=1)

        for idx, lap in enumerate(state.lap_history):
            s0, s1, s2 = lap.sector_times_ms
            is_best = idx == state.best_lap_index
            is_valid = lap.is_valid and not lap.is_pit_lap

            with dpg.table_row(parent=_TABLE):
                dpg.add_text(str(idx + 1))
                dpg.add_text(str(lap.lap_num))
                t = dpg.add_text(_fmt_time(lap.lap_time_ms))
                if is_best:
                    dpg.bind_item_theme(t, _th_green)
                dpg.add_text(_fmt_time(s0))
                dpg.add_text(_fmt_time(s1))
                dpg.add_text(_fmt_time(s2))
                valid_str = "Yes" if is_valid else ("Pit" if lap.is_pit_lap else "No")
                v = dpg.add_text(valid_str)
                if not is_valid:
                    dpg.bind_item_theme(v, _th_dim)

                # Review button
                dpg.add_button(
                    label="Review" if not is_best else "Review*",
                    callback=self._make_select_cb(idx, state),
                    width=55,
                )

        self._displayed_count = count

    def _make_select_cb(self, idx: int, state: DashboardState) -> object:
        def cb(sender: int, app_data: object) -> None:
            state.selected_lap_index = idx
            state.navigate_to_review = True

        return cb
