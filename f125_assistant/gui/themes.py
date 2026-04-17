"""Shared Dear PyGui color constants and theme builders."""

from __future__ import annotations

import dearpygui.dearpygui as dpg

# ── Colors (RGBA tuples) ──────────────────────────────────────────────────────
WHITE = (255, 255, 255, 255)
GREEN = (0, 209, 102, 255)  # #00d166 — ahead delta / throttle
RED = (255, 68, 68, 255)  # #ff4444 — behind delta / brake
CYAN = (0, 188, 212, 255)  # #00bcd4 — upcoming cue (APPROACHING_ZONE)
YELLOW = (255, 193, 7, 255)  # #ffc107 — reactive cue
DIM = (120, 120, 140, 255)  # dim labels and idle text
BG = (26, 26, 46, 255)  # #1a1a2e — dark background
FRAME_BG = (40, 40, 60, 255)  # slightly lighter for frames/bars
BORDER = (60, 60, 80, 255)
F1_RED = (225, 6, 0, 255)  # #e10600 — F1 brand red
GREY = (80, 80, 100, 255)  # dim grey for reference line overlays


def text_theme(color: tuple[int, int, int, int]) -> int:
    with dpg.theme() as theme, dpg.theme_component(dpg.mvText):
        dpg.add_theme_color(dpg.mvThemeCol_Text, color)
    return int(theme)


def bar_theme(color: tuple[int, int, int, int]) -> int:
    with dpg.theme() as theme, dpg.theme_component(dpg.mvProgressBar):
        dpg.add_theme_color(dpg.mvThemeCol_PlotHistogram, color)
        dpg.add_theme_color(dpg.mvThemeCol_FrameBg, (40, 40, 60, 255))
    return int(theme)


def global_theme() -> int:
    with dpg.theme() as theme, dpg.theme_component(dpg.mvAll):
        dpg.add_theme_color(dpg.mvThemeCol_WindowBg, BG)
        dpg.add_theme_color(dpg.mvThemeCol_Text, WHITE)
        dpg.add_theme_color(dpg.mvThemeCol_FrameBg, FRAME_BG)
        dpg.add_theme_color(dpg.mvThemeCol_Border, BORDER)
        dpg.add_theme_color(dpg.mvThemeCol_ScrollbarBg, BG)
        dpg.add_theme_color(dpg.mvThemeCol_Tab, (40, 40, 65, 255))
        dpg.add_theme_color(dpg.mvThemeCol_TabHovered, (60, 60, 90, 255))
        dpg.add_theme_color(dpg.mvThemeCol_TabActive, (80, 80, 120, 255))
        dpg.add_theme_style(dpg.mvStyleVar_WindowPadding, 16, 12)
        dpg.add_theme_style(dpg.mvStyleVar_ItemSpacing, 10, 6)
        dpg.add_theme_style(dpg.mvStyleVar_FrameRounding, 4)
        dpg.add_theme_style(dpg.mvStyleVar_FramePadding, 8, 4)
        dpg.add_theme_style(dpg.mvStyleVar_TabRounding, 4)
    return int(theme)
