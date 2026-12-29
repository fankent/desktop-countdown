"""Custom-painted widgets for the control panel."""

from __future__ import annotations

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QEvent,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .core import Snapshot, TimerState, format_clock, progress_color


def _set_alpha(color: QColor, alpha: int) -> QColor:
    c = QColor(color)
    c.setAlpha(alpha)
    return c


# ---------------------------------------------------------------------------
# Title bar
# ---------------------------------------------------------------------------


class LogoMark(QWidget):
    """Small in-app version of the gradient-bar app icon."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(34, 34)
        # Let drags that start on the logo move the window through TitleBar.
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0.5, 0.5, 33, 33)

        bg = QLinearGradient(0, 0, 34, 34)
        bg.setColorAt(0.0, QColor("#26332B"))
        bg.setColorAt(1.0, QColor("#0D120F"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(rect, 10, 10)

        # Glowing progress bar in the middle.
        bar = QRectF(7, 13.5, 20, 6.5)
        grad = QLinearGradient(bar.left(), 0, bar.right(), 0)
        grad.setColorAt(0.0, QColor("#2ED573"))
        grad.setColorAt(0.5, QColor("#FFD43B"))
        grad.setColorAt(1.0, QColor("#FF4D4F"))
        p.setBrush(grad)
        p.drawRoundedRect(bar, 3.25, 3.25)

        # Faint remaining track after the fill.
        p.setBrush(QColor(255, 255, 255, 34))
        p.drawRoundedRect(QRectF(24.7, 15.0, 2.2, 3.5), 1.1, 1.1)

        p.setPen(QPen(QColor(255, 255, 255, 34), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, 10, 10)
        p.end()


class ChromeButton(QAbstractButton):
    """Minimise / close button with a minimal line icon."""

    def __init__(self, kind: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.kind = kind
        self._hover = False
        self.setFixedSize(30, 30)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setToolTip("最小化" if kind == "min" else "关闭")
        self.setAccessibleName(self.toolTip())

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if self._hover:
            bg = QColor(255, 93, 93, 58) if self.kind == "close" else QColor(255, 255, 255, 22)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(QRectF(0, 0, 30, 30), 9, 9)

        if self.kind == "close":
            color = QColor("#FFD2D2") if self._hover else QColor("#96A39B")
            p.setPen(QPen(color, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(10.6, 10.6), QPointF(19.4, 19.4))
            p.drawLine(QPointF(19.4, 10.6), QPointF(10.6, 19.4))
        else:
            color = QColor("#EDF3EE") if self._hover else QColor("#96A39B")
            p.setPen(QPen(color, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(9.5, 15.0), QPointF(20.5, 15.0))
        p.end()


class TitleBar(QWidget):
    """Draggable header: logo, product name, window buttons."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedHeight(36)
        self._drag_offset = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        layout.addWidget(LogoMark(), 0, Qt.AlignmentFlag.AlignVCenter)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(0)

        title = QLabel("桌面倒计时")
        title.setFont(theme.ui_font(16, QFont.Weight.DemiBold, 0.3))
        title.setStyleSheet(f"color: {theme.INK};")
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        subtitle = QLabel("DESKTOP COUNTDOWN")
        subtitle.setFont(theme.ui_font(8, QFont.Weight.DemiBold, 1.8))
        subtitle.setStyleSheet("color: #74827A;")
        subtitle.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        text_col.addWidget(title)
        text_col.addWidget(subtitle)
        layout.addLayout(text_col)
        layout.addStretch(1)

        self.min_button = ChromeButton("min", self)
        self.close_button = ChromeButton("close", self)
        layout.addWidget(self.min_button, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignVCenter)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.window().frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.window().move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_offset = None
        super().mouseReleaseEvent(event)


# ---------------------------------------------------------------------------
# Duration input
# ---------------------------------------------------------------------------


class ZeroPaddedSpinBox(QSpinBox):
    """Borderless spin box that always displays two digits (00-99)."""

    def __init__(self, maximum: int, parent: QWidget | None = None):
        super().__init__(parent)
        self.setRange(0, maximum)
        self.setWrapping(True)
        self.setAccelerated(True)
        self.setKeyboardTracking(False)
        self.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFrame(False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFont(theme.num_font(31, QFont.Weight.DemiBold))
        self.setFixedHeight(40)
        self.setCursor(QCursor(Qt.CursorShape.IBeamCursor))

        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Text, QColor(theme.INK))
        palette.setColor(QPalette.ColorRole.Highlight, QColor(85, 227, 164, 72))
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
        palette.setColor(QPalette.ColorRole.Base, QColor(0, 0, 0, 0))
        self.setPalette(palette)
        self.setStyleSheet(
            "QSpinBox { background: transparent; border: none; padding: 0px; "
            "color: #F3F6F2; selection-background-color: rgba(85, 227, 164, 30%); "
            "selection-color: #FFFFFF; } "
            "QSpinBox:disabled { color: #66736B; }"
        )

    def textFromValue(self, value: int) -> str:  # noqa: N802
        return f"{int(value):02d}"

    def valueFromText(self, text: str) -> int:  # noqa: N802
        digits = "".join(ch for ch in text if ch.isdigit())
        return int(digits) if digits else 0

    def focusInEvent(self, event) -> None:  # noqa: N802
        super().focusInEvent(event)
        # Select the whole value so typing immediately replaces it.
        QTimer.singleShot(0, self.selectAll)


class TimeField(QFrame):
    """Card holding one zero-padded spin box and its unit caption."""

    valueChanged = Signal(int)

    def __init__(self, caption: str, maximum: int, parent: QWidget | None = None):
        super().__init__(parent)
        self._focused = False
        self._hovered = False
        self.setFixedHeight(86)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 13, 4, 9)
        layout.setSpacing(0)

        self.spin = ZeroPaddedSpinBox(maximum, self)
        self.spin.setToolTip("直接输入，或使用滚轮 / 上下方向键调整")
        self.spin.installEventFilter(self)
        self.spin.valueChanged.connect(self.valueChanged)

        self.caption = QLabel(caption)
        self.caption.setFont(theme.ui_font(11, QFont.Weight.Normal, 0.6))
        self.caption.setStyleSheet("QLabel { color: #87948C; } QLabel:disabled { color: #536058; }")
        self.caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.caption.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        layout.addWidget(self.spin)
        layout.addWidget(self.caption)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if watched is self.spin:
            if event.type() == QEvent.Type.FocusIn:
                self._focused = True
                self.update()
            elif event.type() == QEvent.Type.FocusOut:
                self._focused = False
                self.update()
        return super().eventFilter(watched, event)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        # Clicking the card (not just the digits) focuses the editor.
        if event.button() == Qt.MouseButton.LeftButton:
            self.spin.setFocus(Qt.FocusReason.MouseFocusReason)
            event.accept()
            return
        super().mousePressEvent(event)

    def value(self) -> int:
        return self.spin.value()

    def set_value(self, value: int) -> None:
        self.spin.setValue(int(value))

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0.75, 0.75, self.width() - 1.5, self.height() - 1.5)

        fill = QLinearGradient(0, 0, 0, self.height())
        if self.isEnabled():
            fill.setColorAt(0.0, QColor("#19211C"))
            fill.setColorAt(1.0, QColor("#131915"))
        else:
            fill.setColorAt(0.0, QColor("#151B17"))
            fill.setColorAt(1.0, QColor("#111612"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(rect, 15, 15)

        if not self.isEnabled():
            border = QColor(255, 255, 255, 12)
            width = 1.0
        elif self._focused:
            border = QColor(96, 231, 172, 235)
            width = 1.5
            # Soft outer halo to make the active field unmistakable.
            p.setPen(QPen(QColor(85, 227, 164, 48), 3.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0), 15, 15)
        elif self._hovered:
            border = QColor(255, 255, 255, 46)
            width = 1.0
        else:
            border = QColor(255, 255, 255, 20)
            width = 1.0

        p.setPen(QPen(border, width))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, 15, 15)
        p.end()


class ColonLabel(QLabel):
    """Typographic colon between the time fields."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(":", parent)
        self.setFont(theme.num_font(25, QFont.Weight.DemiBold))
        self.setStyleSheet("color: #6D7B73; padding-bottom: 21px;")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedWidth(10)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)


# ---------------------------------------------------------------------------
# Buttons and toggles
# ---------------------------------------------------------------------------


class PresetButton(QPushButton):
    def __init__(self, text: str, parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setCheckable(True)
        self.setFixedHeight(32)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFont(theme.ui_font(12, QFont.Weight.Medium, 0.2))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(
            """
            QPushButton {
                background-color: #151B18;
                border: 1px solid rgba(255, 255, 255, 7%);
                border-radius: 16px;
                color: #B9C5BD;
                padding: 0px 2px;
            }
            QPushButton:hover {
                background-color: #1B2420;
                border-color: rgba(255, 255, 255, 19%);
                color: #EFF4F0;
            }
            QPushButton:pressed {
                background-color: #121814;
            }
            QPushButton:checked {
                background-color: rgba(85, 227, 164, 14%);
                border-color: rgba(85, 227, 164, 62%);
                color: #8EF0C0;
            }
            QPushButton:checked:hover {
                background-color: rgba(85, 227, 164, 20%);
            }
            QPushButton:disabled {
                background-color: #111613;
                border-color: rgba(255, 255, 255, 4%);
                color: #4C5851;
            }
            """
        )


class PrimaryButton(QPushButton):
    """Gradient call-to-action with a small vector play / pause glyph."""

    def __init__(self, text: str = "开始倒计时", icon: str = "play", parent: QWidget | None = None):
        super().__init__(parent)
        self._label = text
        self._icon = icon
        self._hover = 0.0
        self.setFixedHeight(56)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFont(theme.ui_font(16, QFont.Weight.DemiBold, 0.4))
        self.setAccessibleName(text)

        self._hover_anim = QPropertyAnimation(self, b"hoverLevel", self)
        self._hover_anim.setDuration(170)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.pressed.connect(self.update)
        self.released.connect(self.update)

    def _get_hover(self) -> float:
        return self._hover

    def _set_hover(self, value: float) -> None:
        self._hover = float(value)
        self.update()

    hoverLevel = Property(float, _get_hover, _set_hover)

    def set_content(self, label: str, icon: str) -> None:
        if label != self._label or icon != self._icon:
            self._label = label
            self._icon = icon
            self.setAccessibleName(label)
            self.update()

    def _animate_hover(self, target: float) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(target)
        self._hover_anim.start()

    def enterEvent(self, event) -> None:  # noqa: N802
        if self.isEnabled():
            self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._animate_hover(0.0)
        super().leaveEvent(event)

    def changeEvent(self, event) -> None:  # noqa: N802
        if event.type() == QEvent.Type.EnabledChange and not self.isEnabled():
            self._hover_anim.stop()
            self._hover = 0.0
        super().changeEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        font = self.font()

        if not self.isEnabled():
            rect = QRectF(2.0, 2.0, w - 4.0, h - 4.0)
            p.setPen(QPen(QColor(255, 255, 255, 14), 1.0))
            p.setBrush(QColor("#1A211D"))
            p.drawRoundedRect(rect, 16, 16)
            self._draw_content(p, font, w, h, QColor("#5E6B63"), offset=0)
            p.end()
            return

        hover = self._hover
        down = self.isDown()
        glow_alpha = int(46 * hover)
        if glow_alpha:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(85, 227, 164, glow_alpha))
            p.drawRoundedRect(QRectF(0.0, 0.0, w, h), 18, 18)

        rect = QRectF(2.5, 2.5, w - 5.0, h - 5.0 - (1.0 if down else 0.0))
        left = QColor(74, 226, 163).lighter(int(100 + 8 * hover))
        right = QColor(216, 245, 107).lighter(int(100 + 7 * hover))
        if down:
            left = left.darker(108)
            right = right.darker(108)
        grad = QLinearGradient(rect.left(), 0.0, rect.right(), 0.0)
        grad.setColorAt(0.0, left)
        grad.setColorAt(1.0, right)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad)
        p.drawRoundedRect(rect, 15.5, 15.5)

        # Thin luminous top edge for a tactile, glassy finish.
        edge = QPainterPath()
        edge.addRoundedRect(rect, 15.5, 15.5)
        p.save()
        p.setClipPath(edge)
        p.setPen(QPen(QColor(255, 255, 255, 70), 1.0))
        p.drawLine(QPointF(rect.left() + 16, rect.top() + 0.8), QPointF(rect.right() - 16, rect.top() + 0.8))
        p.restore()

        self._draw_content(p, font, w, h, QColor("#08150F"), offset=1 if down else 0)
        p.end()

    def _draw_content(self, p: QPainter, font: QFont, w: int, h: int, color: QColor, offset: int) -> None:
        p.setFont(font)
        metrics = QFontMetricsF(font)
        text_w = metrics.horizontalAdvance(self._label)
        icon_w = 12.0
        gap = 9.0
        total = icon_w + gap + text_w
        x = (w - total) / 2.0
        cy = h / 2.0 + offset - (1.0 if self.isDown() else 0.0)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)

        if self._icon == "pause":
            p.drawRoundedRect(QRectF(x + 0.5, cy - 6.5, 3.6, 13.0), 1.5, 1.5)
            p.drawRoundedRect(QRectF(x + 6.4, cy - 6.5, 3.6, 13.0), 1.5, 1.5)
        else:
            path = QPainterPath()
            path.moveTo(x + 1.0, cy - 6.6)
            path.lineTo(x + 11.0, cy)
            path.lineTo(x + 1.0, cy + 6.6)
            path.closeSubpath()
            p.setPen(QPen(color, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.setBrush(color)
            p.drawPath(path)

        p.setPen(color)
        baseline = (h - metrics.height()) / 2.0 + metrics.ascent() + offset - (1.0 if self.isDown() else 0.0)
        p.drawText(QPointF(x + icon_w + gap, baseline), self._label)


class SecondaryButton(QPushButton):
    def __init__(self, text: str = "重置", parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setFixedHeight(56)
        self.setFixedWidth(106)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFont(theme.ui_font(14, QFont.Weight.Medium, 0.3))
        self._danger = False
        self._apply_style()

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            QPushButton {
                background-color: #171E1A;
                border: 1px solid rgba(255, 255, 255, 11%);
                border-radius: 16px;
                color: #C7D2CB;
            }
            QPushButton:hover {
                background-color: #1D2621;
                border-color: rgba(255, 255, 255, 24%);
                color: #F3F7F4;
            }
            QPushButton:pressed {
                background-color: #131915;
            }
            QPushButton[danger="true"]:hover {
                background-color: rgba(255, 93, 93, 10%);
                border-color: rgba(255, 93, 93, 46%);
                color: #FFC4C4;
            }
            QPushButton:disabled {
                background-color: #121714;
                border-color: rgba(255, 255, 255, 5%);
                color: #4D5952;
            }
            """
        )

    def set_danger(self, danger: bool) -> None:
        if danger != self._danger:
            self._danger = danger
            self.setProperty("danger", "true" if danger else "false")
            self.style().unpolish(self)
            self.style().polish(self)
            self.update()


class ToggleOption(QWidget):
    """Animated switch with an inline caption; click anywhere to flip."""

    toggled = Signal(bool)

    def __init__(self, caption: str, checked: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self._caption = caption
        self._checked = bool(checked)
        self._knob = 1.0 if checked else 0.0
        self._hover = False
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedHeight(26)
        self.setFont(theme.ui_font(12, QFont.Weight.Medium, 0.2))
        self.setAccessibleName(caption)
        self.setToolTip(caption)

        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _get_knob(self) -> float:
        return self._knob

    def _set_knob(self, value: float) -> None:
        self._knob = float(value)
        self.update()

    knob = Property(float, _get_knob, _set_knob)

    def sizeHint(self) -> QSize:  # noqa: N802
        fm = QFontMetricsF(self.font())
        return QSize(int(36 + 9 + fm.horizontalAdvance(self._caption) + 2), 26)

    def isChecked(self) -> bool:  # noqa: N802
        return self._checked

    def setChecked(self, checked: bool, animate: bool = True) -> None:  # noqa: N802
        checked = bool(checked)
        if checked == self._checked:
            return
        self._checked = checked
        target = 1.0 if checked else 0.0
        if animate and self.isVisible():
            self._anim.stop()
            self._anim.setStartValue(self._knob)
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self._knob = target
            self.update()
        self.toggled.emit(checked)

    def toggle(self) -> None:
        self.setChecked(not self._checked)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.toggle()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = max(0.0, min(1.0, self._knob))

        track = QRectF(0.0, (self.height() - 18) / 2.0, 36.0, 18.0)
        off_c = QColor("#2A342E")
        on_c = QColor("#55E3A4")
        track_color = QColor(
            int(off_c.red() + (on_c.red() - off_c.red()) * t),
            int(off_c.green() + (on_c.green() - off_c.green()) * t),
            int(off_c.blue() + (on_c.blue() - off_c.blue()) * t),
        )
        p.setPen(QPen(QColor(255, 255, 255, 20), 1.0))
        p.setBrush(track_color)
        p.drawRoundedRect(track, 9, 9)

        knob_off = QColor("#B8C5BC")
        knob_on = QColor("#0C1A13")
        knob_color = QColor(
            int(knob_off.red() + (knob_on.red() - knob_off.red()) * t),
            int(knob_off.green() + (knob_on.green() - knob_off.green()) * t),
            int(knob_off.blue() + (knob_on.blue() - knob_off.blue()) * t),
        )
        cx = 9.0 + 18.0 * t
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(knob_color)
        p.drawEllipse(QPointF(cx, self.height() / 2.0), 6.4, 6.4)

        if self._hover or self._checked:
            text_color = QColor("#EDF3EE")
        else:
            text_color = QColor("#AEBAB2")
        p.setPen(text_color)
        p.setFont(self.font())
        fm = QFontMetricsF(self.font())
        baseline = (self.height() - fm.height()) / 2.0 + fm.ascent()
        p.drawText(QPointF(45.0, baseline), self._caption)
        p.end()


class OptionsStrip(QFrame):
    """Rounded panel with two preference rows: toggles and bar height."""

    def __init__(self, bar_height: int = theme.BAR_HEIGHT_DEFAULT, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedHeight(83)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 5, 14, 5)
        root.setSpacing(0)

        top_row = QWidget(self)
        top_row.setFixedHeight(36)
        top_layout = QHBoxLayout(top_row)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(0)
        self.show_remaining = ToggleOption("显示剩余时间悬浮窗", True, top_row)
        self.show_remaining.setToolTip("显示或隐藏桌面上的剩余时间胶囊；计时中也可随时切换（Ctrl+H）")
        self.sound = ToggleOption("结束提示音", True, top_row)
        top_layout.addWidget(self.show_remaining, 0, Qt.AlignmentFlag.AlignVCenter)
        top_layout.addStretch(1)
        top_layout.addWidget(self.sound, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addWidget(top_row)

        divider = QFrame(self)
        divider.setFixedHeight(1)
        divider.setStyleSheet("background-color: rgba(255, 255, 255, 9%); border: none;")
        root.addWidget(divider)

        bottom_row = QWidget(self)
        bottom_row.setFixedHeight(36)
        bottom_layout = QHBoxLayout(bottom_row)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        bottom_layout.setSpacing(10)

        height_caption = QLabel("进度条高度", bottom_row)
        height_caption.setFont(theme.ui_font(12, QFont.Weight.Medium, 0.2))
        height_caption.setStyleSheet("color: #A9B6AE;")

        self.height_slider = QSlider(Qt.Orientation.Horizontal, bottom_row)
        self.height_slider.setRange(theme.BAR_HEIGHT_MIN, theme.BAR_HEIGHT_MAX)
        self.height_slider.setSingleStep(1)
        self.height_slider.setPageStep(2)
        self.height_slider.setValue(int(bar_height))
        self.height_slider.setFixedHeight(24)
        self.height_slider.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.height_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.height_slider.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.height_slider.setToolTip(
            f"拖动滑块调节顶部进度条高度（{theme.BAR_HEIGHT_MIN}–{theme.BAR_HEIGHT_MAX} px），立即生效"
        )
        self.height_slider.setAccessibleName("进度条高度")
        self.height_slider.setStyleSheet(
            """
            QSlider {
                background: transparent;
            }
            QSlider::groove:horizontal {
                height: 4px;
                background: #28332D;
                border-radius: 2px;
            }
            QSlider::sub-page:horizontal {
                height: 4px;
                border-radius: 2px;
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3FE0A0, stop:1 #CFF36C);
            }
            QSlider::add-page:horizontal {
                height: 4px;
                border-radius: 2px;
                background: #28332D;
            }
            QSlider::handle:horizontal {
                width: 14px;
                height: 14px;
                margin: -5px 0px;
                border-radius: 7px;
                background: #F3F8F4;
            }
            QSlider::handle:horizontal:hover {
                background: #FFFFFF;
            }
            """
        )

        self.height_value = QLabel(f"{int(bar_height)} px", bottom_row)
        self.height_value.setFont(theme.num_font(12, QFont.Weight.DemiBold, 0.3))
        self.height_value.setStyleSheet("color: #ECF3EE;")
        self.height_value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.height_value.setFixedWidth(44)

        bottom_layout.addWidget(height_caption, 0, Qt.AlignmentFlag.AlignVCenter)
        bottom_layout.addWidget(self.height_slider, 1, Qt.AlignmentFlag.AlignVCenter)
        bottom_layout.addWidget(self.height_value, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addWidget(bottom_row)

    def bar_height(self) -> int:
        return int(self.height_slider.value())

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        p.setPen(QPen(QColor(255, 255, 255, 12), 1.0))
        p.setBrush(QColor(17, 23, 19, 215))
        p.drawRoundedRect(rect, 13, 13)
        p.end()


# ---------------------------------------------------------------------------
# Hero panel
# ---------------------------------------------------------------------------


class StatusPill(QWidget):
    """Colored status chip with a softly pulsing indicator dot."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._text = "就绪"
        self._rgb = theme.ACCENT_NEUTRAL_RGB
        self._pulse = 0.0
        self._pulsing = False
        self.setFixedHeight(28)
        self.setFont(theme.ui_font(12, QFont.Weight.DemiBold, 0.3))
        self._update_width()

    def _update_width(self) -> None:
        fm = QFontMetricsF(self.font())
        self.setFixedWidth(int(11 + 6 + 7 + fm.horizontalAdvance(self._text) + 13))

    def set_state(self, text: str, rgb: tuple[int, int, int], pulsing: bool = False) -> None:
        if text != self._text:
            self._text = text
            self._update_width()
        self._rgb = rgb
        self._pulsing = pulsing
        if not pulsing:
            self._pulse = 0.0
        self.update()

    def set_pulse(self, value: float) -> None:
        self._pulse = max(0.0, min(1.0, value))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        p.setPen(QPen(theme.qcolor(self._rgb, 72), 1.0))
        p.setBrush(theme.qcolor(self._rgb, 26))
        p.drawRoundedRect(rect, 13.5, 13.5)

        dot_x, dot_y = 14.0, self.height() / 2.0
        if self._pulsing:
            halo = QColor(self._rgb[0], self._rgb[1], self._rgb[2], int(24 + 56 * self._pulse))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(halo)
            p.drawEllipse(QPointF(dot_x, dot_y), 6.2, 6.2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.qcolor(self._rgb, 255))
        p.drawEllipse(QPointF(dot_x, dot_y), 3.1, 3.1)

        p.setPen(theme.qcolor(self._rgb, 255))
        p.setFont(self.font())
        fm = QFontMetricsF(self.font())
        baseline = (self.height() - fm.height()) / 2.0 + fm.ascent()
        p.drawText(QPointF(24.0, baseline), self._text)
        p.end()


class ProgressPreview(QWidget):
    """In-panel mirror of the desktop progress bar."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._ratio = 1.0
        self._color = QColor(*progress_color(0.0))
        self._flash: float | None = None
        self.setFixedHeight(10)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_progress(self, ratio: float, color: tuple[int, int, int]) -> None:
        self._flash = None
        self._ratio = max(0.0, min(1.0, float(ratio)))
        self._color = QColor(*color)
        self.update()

    def set_flash(self, alpha: float) -> None:
        self._flash = max(0.0, min(1.0, float(alpha)))
        self.update()

    def clear_flash(self) -> None:
        if self._flash is not None:
            self._flash = None
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        radius = h / 2.0

        # Track
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#212B25"))
        p.drawRoundedRect(QRectF(0.0, 0.0, w, h), radius, radius)
        p.setPen(QPen(QColor(255, 255, 255, 14), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), radius - 0.5, radius - 0.5)

        if self._flash is not None:
            color = theme.qcolor(theme.ACCENT_RED_RGB, int(255 * self._flash))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(QRectF(0.0, 0.0, w, h), radius, radius)
            p.end()
            return

        if self._ratio > 0.0:
            fill_w = max(h, w * self._ratio)
            fill_rect = QRectF(0.0, 0.0, min(w, fill_w), h)
            grad = QLinearGradient(0.0, 0.0, 0.0, h)
            grad.setColorAt(0.0, self._color.lighter(114))
            grad.setColorAt(0.55, self._color)
            grad.setColorAt(1.0, self._color.darker(110))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(grad)
            p.drawRoundedRect(fill_rect, radius, radius)

            # White glint at the moving edge (skipped when the bar is very thin).
            if h >= 8.0 and fill_w > h + 6.0 and fill_w < w - 2.0:
                inset = max(2.0, h * 0.28)
                glint_w = max(1.6, min(2.2, h * 0.18))
                p.setBrush(QColor(255, 255, 255, 165))
                p.drawRoundedRect(
                    QRectF(fill_w - inset - 1.0 - glint_w, inset, glint_w, h - inset * 2.0),
                    glint_w / 2.0,
                    glint_w / 2.0,
                )
        p.end()


class HeroPanel(QFrame):
    """Main readout: status, big clock, mirrored bar."""

    HERO_BASE_HEIGHT = 198

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._accent = QColor(255, 255, 255, 20)
        self._bar_height = theme.BAR_HEIGHT_DEFAULT
        self.setFixedHeight(self.HERO_BASE_HEIGHT)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 17, 22, 15)
        layout.setSpacing(0)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        self.status = StatusPill(self)
        self.meta = QLabel("总时长 25 分钟")
        self.meta.setFont(theme.ui_font(11, QFont.Weight.Normal, 0.2))
        self.meta.setStyleSheet("color: #7F8C84;")
        self.meta.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.status, 0, Qt.AlignmentFlag.AlignVCenter)
        top.addStretch(1)
        top.addWidget(self.meta, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(top)

        layout.addSpacing(4)

        self.clock = QLabel("25:00")
        self.clock.setFont(theme.num_font(72, QFont.Weight.DemiBold, 0.8))
        self.clock.setStyleSheet(f"color: {theme.INK};")
        self.clock.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.clock.setFixedHeight(96)
        layout.addWidget(self.clock)

        layout.addSpacing(2)
        self.preview = ProgressPreview(self)
        layout.addWidget(self.preview)
        layout.addSpacing(8)

        captions = QHBoxLayout()
        captions.setContentsMargins(0, 0, 0, 0)
        captions.setSpacing(0)
        self.caption_left = QLabel("桌面顶部预览 · 高 10 px")
        self.caption_left.setFont(theme.ui_font(10, QFont.Weight.Normal, 0.2))
        self.caption_left.setStyleSheet("color: #6E7C74;")
        right = QLabel(
            '<span style="color:#2ED573;">●</span> 绿'
            '&nbsp;&nbsp;<span style="color:#FFD43B;">●</span> 黄'
            '&nbsp;&nbsp;<span style="color:#FF4D4F;">●</span> 红'
        )
        right.setFont(theme.ui_font(10, QFont.Weight.Normal, 0.2))
        right.setStyleSheet("color: #6E7C74;")
        right.setTextFormat(Qt.TextFormat.RichText)
        captions.addWidget(self.caption_left)
        captions.addStretch(1)
        captions.addWidget(right)
        layout.addLayout(captions)

    def set_bar_height(self, height: int) -> None:
        """Match the preview thickness to the real desktop bar (4–20 px)."""
        height = max(theme.BAR_HEIGHT_MIN, min(theme.BAR_HEIGHT_MAX, int(height)))
        self._bar_height = height
        self.preview.setFixedHeight(height)
        self.preview.updateGeometry()
        self.setFixedHeight(self.HERO_BASE_HEIGHT + (height - theme.BAR_HEIGHT_DEFAULT))
        self.caption_left.setText(f"桌面顶部预览 · 高 {height} px")
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        outer = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        path = QPainterPath()
        path.addRoundedRect(outer, 20, 20)
        p.setClipPath(path)

        # Base gradient
        base = QLinearGradient(0.0, 0.0, 0.0, h)
        base.setColorAt(0.0, QColor("#19221D"))
        base.setColorAt(1.0, QColor("#101511"))
        p.fillRect(QRectF(0, 0, w, h), base)

        # Ambient glows: mint top-left, warm amber bottom-right.
        glow1 = QRadialGradient(QPointF(w * 0.06, h * 0.02), max(w * 0.72, 220))
        glow1.setColorAt(0.0, QColor(66, 224, 153, 44))
        glow1.setColorAt(1.0, QColor(66, 224, 153, 0))
        p.fillRect(QRectF(0, 0, w, h), glow1)

        glow2 = QRadialGradient(QPointF(w * 0.96, h * 0.98), max(w * 0.62, 200))
        glow2.setColorAt(0.0, QColor(255, 186, 72, 26))
        glow2.setColorAt(1.0, QColor(255, 186, 72, 0))
        p.fillRect(QRectF(0, 0, w, h), glow2)

        # Faint dial rings on the right for a quiet technical motif.
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 7), 1.0))
        cx, cy = w - 8.0, h * 0.40
        for radius in (92.0, 124.0, 158.0):
            p.drawEllipse(QPointF(cx, cy), radius, radius)
        p.setClipPath(QPainterPath())

        # State-tinted border.
        p.setPen(QPen(self._accent, 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(outer, 20, 20)
        p.end()

    def render(self, snapshot: Snapshot, meta: str, pulse: float = 0.0, flash: float | None = None) -> None:
        state = snapshot.state
        if state is TimerState.RUNNING:
            pill_text, rgb = "计时中", theme.ACCENT_GREEN_RGB
            accent = QColor(85, 227, 164, 54)
        elif state is TimerState.PAUSED:
            pill_text, rgb = "已暂停", theme.ACCENT_AMBER_RGB
            accent = QColor(255, 210, 77, 52)
        elif state is TimerState.FINISHED:
            pill_text, rgb = "时间到", theme.ACCENT_RED_RGB
            accent = QColor(255, 93, 93, 62)
        else:
            pill_text, rgb = "就绪", theme.ACCENT_NEUTRAL_RGB
            accent = QColor(255, 255, 255, 20)

        self.status.set_state(pill_text, rgb, pulsing=(state is TimerState.RUNNING))
        if state is TimerState.RUNNING:
            self.status.set_pulse(pulse)

        text = format_clock(snapshot.remaining)
        if self.clock.text() != text:
            self.clock.setText(text)
        if self.meta.text() != meta:
            self.meta.setText(meta)

        if flash is not None:
            self.preview.set_flash(flash)
        else:
            self.preview.set_progress(snapshot.remaining_ratio, progress_color(snapshot.elapsed_ratio))

        if accent != self._accent:
            self._accent = accent
            self.update()
