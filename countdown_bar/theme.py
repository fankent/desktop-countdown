"""Visual tokens shared by the control window and the desktop overlay."""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont

# Typography ---------------------------------------------------------------
UI_FONT = "Microsoft YaHei UI"
NUM_FONT = "Bahnschrift"

# Desktop progress bar geometry (logical pixels, following system DPI scaling)
BAR_HEIGHT_DEFAULT = 10
BAR_HEIGHT_MIN = 4
BAR_HEIGHT_MAX = 20

# Core palette -------------------------------------------------------------
INK = "#F3F6F2"
TEXT = "#C9D3CC"
MUTED = "#8A968F"
FAINT = "#5F6C65"

WINDOW_TOP = "#151B17"
WINDOW_BOTTOM = "#0B0E0C"

SURFACE = "#161C18"
SURFACE_HOVER = "#1C2520"
SURFACE_BORDER = QColor(255, 255, 255, 20)

ACCENT_GREEN = "#55E3A4"
ACCENT_GREEN_RGB = (85, 227, 164)
ACCENT_AMBER = "#FFD24D"
ACCENT_AMBER_RGB = (255, 210, 77)
ACCENT_RED = "#FF5D5D"
ACCENT_RED_RGB = (255, 93, 93)
ACCENT_NEUTRAL = "#9BA8A0"
ACCENT_NEUTRAL_RGB = (155, 168, 160)


def qcolor(rgb: tuple[int, int, int], alpha: int = 255) -> QColor:
    return QColor(rgb[0], rgb[1], rgb[2], alpha)


def ui_font(size: int, weight: QFont.Weight = QFont.Weight.Normal, spacing: float = 0.0) -> QFont:
    font = QFont(UI_FONT)
    font.setPixelSize(size)
    font.setWeight(weight)
    if spacing:
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    return font


def num_font(size: int, weight: QFont.Weight = QFont.Weight.DemiBold, spacing: float = 0.0) -> QFont:
    font = QFont(NUM_FONT)
    font.setPixelSize(size)
    font.setWeight(weight)
    if spacing:
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return font
