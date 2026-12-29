"""Desktop overlay widgets.

* ``TopBarOverlay`` — full-width progress bar pinned to the top of the usable
  desktop, 4–20 px tall (10 px by default), click-through and never activated.
* ``RemainingPill`` — compact capsule below the bar. It is interactive: drag it
  anywhere inside the desktop workspace, double-click it to open the main
  window. It still never steals keyboard focus on a single click.
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QCursor,
    QColor,
    QFont,
    QFontMetricsF,
    QGuiApplication,
    QLinearGradient,
    QPainter,
    QPen,
)
from PySide6.QtWidgets import QWidget

from . import theme
from .core import RED, progress_color
from .theme import BAR_HEIGHT_DEFAULT, BAR_HEIGHT_MAX, BAR_HEIGHT_MIN

BAR_HEIGHT = BAR_HEIGHT_DEFAULT  # backwards-compatible alias for the default
PILL_HEIGHT = 30
PILL_GAP = 6

_GWL_EXSTYLE = -20
_WS_EX_TRANSPARENT = 0x00000020
_WS_EX_TOOLWINDOW = 0x00000080
_WS_EX_LAYERED = 0x00080000
_WS_EX_NOACTIVATE = 0x08000000


def _apply_overlay_window_styles(widget: QWidget, click_through: bool = True) -> None:
    """Apply native extended styles to an overlay window.

    Always applied: layered, tool window (hidden from Alt+Tab), no-activate
    (clicking never pulls focus away from the user's current app).
    ``click_through=True`` additionally sets ``WS_EX_TRANSPARENT`` so every
    mouse event passes to the window underneath.
    """
    if sys.platform != "win32":
        return
    try:
        user32 = ctypes.windll.user32
        if hasattr(user32, "GetWindowLongPtrW"):
            get_long = user32.GetWindowLongPtrW
            set_long = user32.SetWindowLongPtrW
            get_long.restype = ctypes.c_ssize_t
            get_long.argtypes = [wintypes.HWND, ctypes.c_int]
            set_long.restype = ctypes.c_ssize_t
            set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        else:  # pragma: no cover - only on 32-bit Windows
            get_long = user32.GetWindowLongW
            set_long = user32.SetWindowLongW
            get_long.restype = ctypes.c_long
            get_long.argtypes = [wintypes.HWND, ctypes.c_int]
            set_long.restype = ctypes.c_long
            set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]

        hwnd = int(widget.winId())
        style = get_long(hwnd, _GWL_EXSTYLE)
        wanted = style | _WS_EX_LAYERED | _WS_EX_TOOLWINDOW | _WS_EX_NOACTIVATE
        if click_through:
            wanted |= _WS_EX_TRANSPARENT
        else:
            wanted &= ~_WS_EX_TRANSPARENT
        if wanted != style:
            set_long(hwnd, _GWL_EXSTYLE, wanted)
            # SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED
            user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)
    except Exception:
        # Overlay still works as a normal topmost window if this ever fails.
        pass


class _OverlayWindow(QWidget):
    def __init__(self, click_through: bool = True) -> None:
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        if click_through:
            flags |= Qt.WindowType.WindowTransparentForInput
        super().__init__(None, flags)
        self._click_through = click_through
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        if click_through:
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        _apply_overlay_window_styles(self, click_through=self._click_through)


class TopBarOverlay(_OverlayWindow):
    """Full-width progress bar pinned to the top edge of the primary workspace."""

    def __init__(self) -> None:
        super().__init__(click_through=True)
        self._remaining_ratio = 1.0
        self._color = QColor(*progress_color(0.0))
        self._flash: float | None = None
        self.setFixedHeight(BAR_HEIGHT_DEFAULT)
        self.setAccessibleName("倒计时进度条")

    def set_progress(self, remaining_ratio: float, elapsed_ratio: float) -> None:
        self._flash = None
        self._remaining_ratio = max(0.0, min(1.0, float(remaining_ratio)))
        self._color = QColor(*progress_color(elapsed_ratio))
        self.update()

    def set_flash(self, alpha: float) -> None:
        """Show the whole bar in pulsing red when the countdown finishes."""
        self._flash = max(0.0, min(1.0, float(alpha)))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        w, h = self.width(), self.height()

        # Dark track: keeps the bar readable on any wallpaper.
        p.fillRect(0, 0, w, h, QColor(11, 15, 13, 238))

        if self._flash is not None:
            alpha = int(round(255 * self._flash))
            p.fillRect(0, 0, w, h, QColor(RED[0], RED[1], RED[2], alpha))
            p.fillRect(0, 0, w, 1, QColor(255, 255, 255, 36))
            return

        fill_w = int(round(w * self._remaining_ratio))
        if self._remaining_ratio > 0.0:
            fill_w = max(1, min(w, fill_w))

        if fill_w > 0:
            gradient = QLinearGradient(0.0, 0.0, 0.0, float(h))
            gradient.setColorAt(0.0, self._color.lighter(117))
            gradient.setColorAt(0.45, self._color)
            gradient.setColorAt(1.0, self._color.darker(112))
            p.fillRect(0, 0, fill_w, h, gradient)

            if fill_w < w:
                # Soft light gathering towards the moving edge.
                spread = min(max(12, h * 2), fill_w, 32)
                glow = QLinearGradient(float(fill_w - spread), 0.0, float(fill_w), 0.0)
                glow.setColorAt(0.0, QColor(255, 255, 255, 0))
                glow.setColorAt(1.0, QColor(255, 255, 255, 64))
                p.fillRect(fill_w - spread, 0, spread, h, glow)
                # Crisp leading edge, scaled with bar thickness.
                edge_w = 2 if h >= 6 else 1
                p.fillRect(fill_w - edge_w, 0, edge_w, h, QColor(255, 255, 255, 185))

        # Quarter marks: dark over the fill, light over the empty track.
        if w >= 220:
            tick_w = 1 if h < 14 else 2
            for fraction in (0.25, 0.5, 0.75):
                x = int(round(w * fraction)) - tick_w // 2
                if x <= 0 or x >= w - tick_w:
                    continue
                p.fillRect(x, 0, tick_w, h, QColor(0, 0, 0, 62) if x < fill_w else QColor(255, 255, 255, 22))

        # Subtle top sheen and bottom shadow for a finished, physical edge.
        p.fillRect(0, 0, w, 1, QColor(255, 255, 255, 26))
        p.fillRect(0, h - 1, w, 1, QColor(0, 0, 0, 92))


class RemainingPill(_OverlayWindow):
    """Draggable capsule showing e.g. ``● 剩余 24:59``.

    Single click does nothing and never activates the window or steals focus
    from the current application. Dragging moves the capsule and emits
    ``drag_finished`` so the owner can persist the position. Double-clicking
    emits ``double_clicked`` to bring the control panel back.
    """

    drag_finished = Signal()
    double_clicked = Signal()

    def __init__(self) -> None:
        super().__init__(click_through=False)
        self._text = "剩余 25:00"
        self._rgb = theme.ACCENT_GREEN_RGB
        self._finished = False
        self._hover = False
        self._dragging = False
        self._drag_offset = None
        self._press_global = None
        self._drag_moved = False
        self._drag_area = None
        self.setFixedHeight(PILL_HEIGHT)
        self.setFont(theme.ui_font(12, QFont.Weight.DemiBold, 0.2))
        self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))
        self.setToolTip("按住拖动调整位置 · 双击打开主窗口")
        self.setAccessibleName("剩余时间")
        self._recalc_width()

    def _recalc_width(self, reserve_text: str | None = None) -> None:
        fm = QFontMetricsF(self.font())
        width = fm.horizontalAdvance(self._text)
        if reserve_text:
            width = max(width, fm.horizontalAdvance(reserve_text))
        self.setFixedWidth(int(11 + 6 + 7 + width + 14))

    def set_content(
        self,
        text: str,
        rgb: tuple[int, int, int],
        reserve_text: str | None = None,
        finished: bool = False,
    ) -> None:
        self._text = text
        self._rgb = rgb
        self._finished = finished
        self._recalc_width(None if finished else reserve_text)
        self.update()

    # -- interaction ----------------------------------------------------
    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def hideEvent(self, event) -> None:  # noqa: N802
        # Never keep a stale drag/hover state if hidden mid-interaction.
        self._hover = False
        self._dragging = False
        self._drag_offset = None
        self._press_global = None
        self._drag_moved = False
        self._drag_area = None
        self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))
        super().hideEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_global = event.globalPosition().toPoint()
            self._drag_offset = self._press_global - self.frameGeometry().topLeft()
            self._drag_moved = False
            self._dragging = True
            self._drag_area = QGuiApplication.primaryScreen().availableGeometry()
            self.setCursor(QCursor(Qt.CursorShape.ClosedHandCursor))
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._dragging and self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            global_pos = event.globalPosition().toPoint()
            if not self._drag_moved:
                # Small dead zone keeps double-clicks from nudging the capsule.
                if (global_pos - self._press_global).manhattanLength() < 3:
                    event.accept()
                    return
                self._drag_moved = True
            target = global_pos - self._drag_offset
            area = self._drag_area or QGuiApplication.primaryScreen().availableGeometry()
            x = max(area.x(), min(area.x() + area.width() - self.width(), target.x()))
            y = max(area.y(), min(area.y() + area.height() - self.height(), target.y()))
            self.move(x, y)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            moved = self._drag_moved
            self._dragging = False
            self._drag_moved = False
            self._drag_offset = None
            self._press_global = None
            self._drag_area = None
            self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))
            self.update()
            if moved:
                self.drag_finished.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            self._drag_moved = False
            self._drag_offset = None
            self._press_global = None
            self._drag_area = None
            self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))
            self.update()
            self.double_clicked.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        active = self._hover or self._dragging

        if self._finished:
            background = QColor(45, 20, 22, 248) if active else QColor(41, 19, 21, 246)
            border = QColor(255, 108, 108, 150 if active else 128)
        else:
            background = QColor(20, 27, 22, 250) if active else QColor(13, 18, 15, 246)
            border = QColor(255, 255, 255, 92 if active else 36)
        p.setPen(QPen(border, 1.0))
        p.setBrush(background)
        p.drawRoundedRect(rect, 14.0, 14.0)

        dot_x, dot_y = 15.0, h / 2.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self._rgb[0], self._rgb[1], self._rgb[2], 48))
        p.drawEllipse(QPointF(dot_x, dot_y), 6.0, 6.0)
        p.setBrush(QColor(*self._rgb))
        p.drawEllipse(QPointF(dot_x, dot_y), 3.1, 3.1)

        p.setPen(QColor("#F2F6F3"))
        p.setFont(self.font())
        fm = QFontMetricsF(self.font())
        baseline = (h - fm.height()) / 2.0 + fm.ascent()
        p.drawText(QPointF(25.0, baseline), self._text)
        p.end()
