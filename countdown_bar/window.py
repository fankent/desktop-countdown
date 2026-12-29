"""Control panel window and countdown orchestration."""

from __future__ import annotations

import math
import os
import time
from datetime import datetime, timedelta

from PySide6.QtCore import QPoint, QRectF, QSettings, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QCloseEvent,
    QFont,
    QGuiApplication,
    QIcon,
    QKeySequence,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QMenu,
    QStyle,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .core import (
    CountdownTimer,
    Snapshot,
    TimerState,
    describe_duration,
    format_clock,
    hms_to_seconds,
    progress_color,
    seconds_to_hms,
)
from .overlay import PILL_GAP, PILL_HEIGHT, RemainingPill, TopBarOverlay
from .resources import asset_path
from .settings import open_settings
from .sound import play_finish_chime
from .widgets import (
    ColonLabel,
    HeroPanel,
    OptionsStrip,
    PresetButton,
    PrimaryButton,
    SecondaryButton,
    TimeField,
    TitleBar,
)

SHADOW = 16
CARD_WIDTH = 476
WINDOW_WIDTH = CARD_WIDTH + SHADOW * 2
FLASH_DURATION = 2.4  # seconds
TICK_MS = 33
PRESET_SECONDS = (60, 300, 900, 1500, 2700, 3600)
PRESET_LABELS = ("1 分钟", "5 分钟", "15 分钟", "25 分钟", "45 分钟", "60 分钟")


def _read_int(settings: QSettings, key: str, default: int, low: int, high: int) -> int:
    try:
        value = int(settings.value(key, default))
    except (TypeError, ValueError):
        value = default
    return max(low, min(high, value))


def _read_bool(settings: QSettings, key: str, default: bool) -> bool:
    value = settings.value(key, default)
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


class CardWidget(QWidget):
    """Rounded dark card that hosts every control."""

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        outer = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        path = QPainterPath()
        path.addRoundedRect(outer, 26, 26)
        p.setClipPath(path)

        base = QLinearGradient(0.0, 0.0, 0.0, h)
        base.setColorAt(0.0, QColor(theme.WINDOW_TOP))
        base.setColorAt(1.0, QColor(theme.WINDOW_BOTTOM))
        p.fillRect(QRectF(0.0, 0.0, w, h), base)

        glow = QRadialGradient(w * 0.08, h * 0.02, max(w * 0.85, 420.0))
        glow.setColorAt(0.0, QColor(62, 221, 150, 26))
        glow.setColorAt(1.0, QColor(62, 221, 150, 0))
        p.fillRect(QRectF(0.0, 0.0, w, h), glow)

        warm = QRadialGradient(w * 0.98, h * 0.95, max(w * 0.75, 360.0))
        warm.setColorAt(0.0, QColor(255, 180, 70, 16))
        warm.setColorAt(1.0, QColor(255, 180, 70, 0))
        p.fillRect(QRectF(0.0, 0.0, w, h), warm)

        p.setClipPath(QPainterPath())
        p.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(outer, 26, 26)
        p.end()


class CountdownWindow(QWidget):
    """Frameless control panel plus the top-of-screen overlay owner."""

    def __init__(self, settings: QSettings | None = None):
        super().__init__(
            None,
            Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle("桌面倒计时")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._initial_focus_done = False
        icon_path = asset_path("app.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        self.settings = settings or open_settings()
        self._quitting = False
        self._tray_hint_shown = False
        self.tray: QSystemTrayIcon | None = None
        self.tray_available = False
        self._tray_tooltip = ""
        self.tray_menu: QMenu | None = None
        self._icon_path = asset_path("app.ico")
        self._flash_active = False
        self._flash_alpha: float | None = None
        self._flash_started_at = 0.0
        self._run_started_at = 0.0
        self._inputs_enabled: bool | None = None
        self._screen = None
        # Guards the two-way sync between the panel switch and the tray action.
        self._syncing_pill_toggle = False

        # -- load preferences -------------------------------------------
        self._initial_h = _read_int(self.settings, "duration/hours", 0, 0, 99)
        self._initial_m = _read_int(self.settings, "duration/minutes", 25, 0, 59)
        self._initial_s = _read_int(self.settings, "duration/seconds", 0, 0, 59)
        self._initial_show_remaining = _read_bool(self.settings, "options/show_remaining", True)
        self._initial_sound = _read_bool(self.settings, "options/sound", True)
        self._initial_bar_height = _read_int(
            self.settings,
            "options/bar_height",
            theme.BAR_HEIGHT_DEFAULT,
            theme.BAR_HEIGHT_MIN,
            theme.BAR_HEIGHT_MAX,
        )
        self.bar_height = self._initial_bar_height

        # Remaining pill position: default is centred just below the bar;
        # once dragged it is stored as (dx, dy) relative to the workspace origin.
        self._pill_custom_pos = _read_bool(self.settings, "position/pill_custom", False)
        self._pill_dx = _read_int(self.settings, "position/pill_dx", 0, -20000, 20000)
        self._pill_dy = _read_int(self.settings, "position/pill_dy", 0, -20000, 20000)

        self.timer = CountdownTimer()
        initial_total = hms_to_seconds(self._initial_h, self._initial_m, self._initial_s)
        if initial_total > 0:
            self.timer.set_duration(initial_total)

        # -- overlay windows (created once, hidden until a timer starts) --
        self.overlay = TopBarOverlay()
        self.overlay.setFixedHeight(self.bar_height)  # honour saved thickness from launch
        self.pill = RemainingPill()

        # -- timers -------------------------------------------------------
        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(TICK_MS)
        self._tick_timer.timeout.connect(self._on_tick)

        self._flash_timer = QTimer(self)
        self._flash_timer.setInterval(TICK_MS)
        self._flash_timer.timeout.connect(self._on_flash_tick)

        # -- UI -----------------------------------------------------------
        self._build_ui()
        self._configure_initial_values()
        self._connect_signals()
        self._setup_tray()

        self._bind_screen(QGuiApplication.primaryScreen())
        gui_app = QGuiApplication.instance()
        gui_app.primaryScreenChanged.connect(self._on_primary_screen_changed)
        gui_app.screenAdded.connect(self._on_screens_changed)
        gui_app.screenRemoved.connect(self._on_screens_changed)

        self._center_on_screen()
        self._render(self.timer.snapshot())

        # Optional self-demo hook used by the automated smoke test.
        demo = os.environ.get("COUNTDOWNBAR_DEMO_SECONDS", "").strip()
        if demo:
            try:
                seconds = int(demo)
            except ValueError:
                seconds = 0
            if seconds > 0:
                QTimer.singleShot(550, lambda: self._start_demo(seconds))

        # Optional test hook: quit cleanly after N seconds (used by tools/test_exe.py).
        auto_quit = os.environ.get("COUNTDOWNBAR_AUTO_QUIT_SECONDS", "").strip()
        if auto_quit:
            try:
                delay_ms = max(100, int(float(auto_quit) * 1000))
            except ValueError:
                delay_ms = 0
            if delay_ms > 0:
                QTimer.singleShot(delay_ms, self._quit_app)

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(SHADOW, SHADOW, SHADOW, SHADOW)
        root.setSpacing(0)

        self.card = CardWidget(self)
        self.card.setFixedWidth(CARD_WIDTH)
        root.addWidget(self.card)

        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(26, 20, 26, 18)
        layout.setSpacing(0)
        self._card_layout = layout

        # Title bar
        self.title_bar = TitleBar(self.card)
        layout.addWidget(self.title_bar)
        layout.addSpacing(16)

        # Hero readout mirrors the real desktop bar, including its height.
        self.hero = HeroPanel(self.card)
        self.hero.set_bar_height(self.bar_height)
        layout.addWidget(self.hero)
        layout.addSpacing(16)

        # Duration section header
        section_row = QHBoxLayout()
        section_row.setContentsMargins(0, 0, 0, 0)
        section_row.setSpacing(0)
        section_label = QLabel("倒计时时长")
        section_label.setFont(theme.ui_font(13, QFont.Weight.DemiBold, 0.4))
        section_label.setStyleSheet("color: #E7EEE9;")
        section_hint = QLabel("最长 99:59:59")
        section_hint.setFont(theme.ui_font(10, QFont.Weight.Normal, 0.2))
        section_hint.setStyleSheet("color: #6B7870;")
        section_row.addWidget(section_label, 0, Qt.AlignmentFlag.AlignVCenter)
        section_row.addStretch(1)
        section_row.addWidget(section_hint, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(section_row)
        layout.addSpacing(8)

        # Hour / minute / second cards
        fields_row = QHBoxLayout()
        fields_row.setContentsMargins(0, 0, 0, 0)
        fields_row.setSpacing(6)
        self.hour_field = TimeField("小时", 99, self.card)
        self.minute_field = TimeField("分钟", 59, self.card)
        self.second_field = TimeField("秒", 59, self.card)
        self.fields = (self.hour_field, self.minute_field, self.second_field)
        for index, field in enumerate(self.fields):
            if index:
                fields_row.addWidget(ColonLabel(self.card))
            fields_row.addWidget(field, 1)
        layout.addLayout(fields_row)
        layout.addSpacing(14)

        # Presets
        preset_head = QHBoxLayout()
        preset_head.setContentsMargins(0, 0, 0, 0)
        preset_head.setSpacing(0)
        preset_title = QLabel("快捷预设")
        preset_title.setFont(theme.ui_font(11, QFont.Weight.DemiBold, 0.4))
        preset_title.setStyleSheet("color: #B4C0B8;")
        preset_hint = QLabel("点击即应用")
        preset_hint.setFont(theme.ui_font(10, QFont.Weight.Normal, 0.2))
        preset_hint.setStyleSheet("color: #627067;")
        preset_head.addWidget(preset_title, 0, Qt.AlignmentFlag.AlignVCenter)
        preset_head.addStretch(1)
        preset_head.addWidget(preset_hint, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(preset_head)
        layout.addSpacing(8)

        presets_row = QHBoxLayout()
        presets_row.setContentsMargins(0, 0, 0, 0)
        presets_row.setSpacing(6)
        self.preset_group = QButtonGroup(self)
        self.preset_group.setExclusive(True)
        self.preset_buttons: list[PresetButton] = []
        for seconds, label in zip(PRESET_SECONDS, PRESET_LABELS):
            button = PresetButton(label, self.card)
            button.setToolTip(f"将倒计时设为 {label}")
            self.preset_group.addButton(button, seconds)
            self.preset_buttons.append(button)
            presets_row.addWidget(button, 1)
        layout.addLayout(presets_row)
        layout.addSpacing(16)

        # Primary / secondary actions
        actions_row = QHBoxLayout()
        actions_row.setContentsMargins(0, 0, 0, 0)
        actions_row.setSpacing(10)
        self.primary_button = PrimaryButton("开始倒计时", "play", self.card)
        self.primary_button.setToolTip("空格键：开始 / 暂停 / 继续")
        self.secondary_button = SecondaryButton("重置", self.card)
        self.secondary_button.setToolTip("Ctrl+R：结束并重置")
        actions_row.addWidget(self.primary_button, 1)
        actions_row.addWidget(self.secondary_button, 0)
        layout.addLayout(actions_row)
        layout.addSpacing(12)

        # Options: toggles + adjustable desktop bar height
        self.options = OptionsStrip(self.bar_height, self.card)
        self.options.show_remaining.setChecked(self._initial_show_remaining, animate=False)
        self.options.sound.setChecked(self._initial_sound, animate=False)
        layout.addWidget(self.options)
        layout.addSpacing(8)

        # Footer
        footer = QLabel("主屏顶部置顶  ·  高度可调  ·  悬浮窗可拖动  ·  Ctrl+H 显隐")
        footer.setFont(theme.ui_font(10, QFont.Weight.Normal, 0.35))
        footer.setStyleSheet("color: #5C6961;")
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(footer)

        # Lock the size to the natural height of the content.
        layout.activate()
        card_height = layout.sizeHint().height()
        self.card.setFixedHeight(card_height)
        self.setFixedSize(WINDOW_WIDTH, card_height + SHADOW * 2)

    def _relayout_window_height(self) -> None:
        """Resize the card when the hero preview changes thickness."""
        self._card_layout.activate()
        card_height = self._card_layout.sizeHint().height()
        if card_height == self.card.height() and self.height() == card_height + SHADOW * 2:
            return
        self.card.setFixedHeight(card_height)
        self.setFixedSize(WINDOW_WIDTH, card_height + SHADOW * 2)
        self._clamp_window_to_screen()

    def _clamp_window_to_screen(self) -> None:
        screen = self._screen or QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        x = max(area.x(), min(area.x() + area.width() - self.width(), self.x()))
        y = max(area.y(), min(area.y() + area.height() - self.height(), self.y()))
        if (x, y) != (self.x(), self.y()):
            self.move(x, y)

    def _configure_initial_values(self) -> None:
        self.hour_field.set_value(self._initial_h)
        self.minute_field.set_value(self._initial_m)
        self.second_field.set_value(self._initial_s)
        self._sync_presets(hms_to_seconds(self._initial_h, self._initial_m, self._initial_s))

    def _connect_signals(self) -> None:
        self.title_bar.min_button.clicked.connect(self.showMinimized)
        self.title_bar.close_button.clicked.connect(self.close)

        for field in self.fields:
            field.valueChanged.connect(self._on_inputs_changed)

        self.preset_group.idClicked.connect(self._on_preset_clicked)
        self.primary_button.clicked.connect(self._on_primary_clicked)
        self.secondary_button.clicked.connect(self._on_secondary_clicked)

        self.options.show_remaining.toggled.connect(self._set_pill_enabled)
        self.options.sound.toggled.connect(self._on_sound_toggled)
        self.options.height_slider.valueChanged.connect(self._on_bar_height_changed)

        self.pill.double_clicked.connect(self._bring_to_front)
        self.pill.drag_finished.connect(self._on_pill_drag_finished)

        self._space_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        self._space_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._space_shortcut.activated.connect(self._on_primary_clicked)

        self._reset_shortcut = QShortcut(QKeySequence("Ctrl+R"), self)
        self._reset_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._reset_shortcut.activated.connect(self._on_secondary_clicked)

        self._pill_shortcut = QShortcut(QKeySequence("Ctrl+H"), self)
        self._pill_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._pill_shortcut.activated.connect(self._toggle_pill_shortcut)

    # ------------------------------------------------------------------
    # Paint: soft drop shadow around the card
    # ------------------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.card.geometry())
        p.setPen(Qt.PenStyle.NoPen)
        for spread in range(SHADOW, 0, -1):
            frac = spread / SHADOW
            alpha = int(28 * (1.0 - frac) ** 1.7) + 1
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(rect.adjusted(-spread, -spread + 3, spread, spread + 4), 26 + spread, 26 + spread)
        p.end()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if not self._initial_focus_done:
            self._initial_focus_done = True
            # Qt automatically focuses the first spin box; move focus to the
            # window instead so the launch state looks calm (no teal selection).
            QTimer.singleShot(0, lambda: self.setFocus(Qt.FocusReason.OtherFocusReason))

    # ------------------------------------------------------------------
    # Screen binding / overlay positioning
    # ------------------------------------------------------------------
    def _bind_screen(self, screen) -> None:
        if screen is None or screen is self._screen:
            return
        if self._screen is not None:
            try:
                self._screen.geometryChanged.disconnect(self._on_screen_geometry_changed)
            except (RuntimeError, TypeError):
                pass
        self._screen = screen
        screen.geometryChanged.connect(self._on_screen_geometry_changed)

    def _on_primary_screen_changed(self, screen) -> None:
        self._bind_screen(screen)
        self._position_overlays()
        self._center_on_screen()

    def _on_screens_changed(self, *_args) -> None:
        screen = QGuiApplication.primaryScreen()
        self._bind_screen(screen)
        self._position_overlays()

    def _on_screen_geometry_changed(self, *_args) -> None:
        self._position_overlays()

    def _position_overlays(self) -> None:
        screen = self._screen or QGuiApplication.primaryScreen()
        if screen is None:
            return
        # Use the usable desktop area so the bar sits at the top of the
        # workspace and never covers a taskbar docked at the top or sides.
        # With the default bottom taskbar this is simply the screen top (y=0).
        area = screen.availableGeometry()
        self.overlay.setGeometry(area.x(), area.y(), area.width(), self.bar_height)

        pill_w = self.pill.width()
        pill_h = PILL_HEIGHT
        if self._pill_custom_pos:
            # Keep the dragged top-left position (relative to the workspace
            # origin) and simply clamp it so the capsule can never be lost
            # off-screen when the width shrinks/grows or the display changes.
            x = area.x() + self._pill_dx
            y = area.y() + self._pill_dy
            x = max(area.x(), min(area.x() + area.width() - pill_w, x))
            y = max(area.y(), min(area.y() + area.height() - pill_h, y))
            self._pill_dx = x - area.x()
            self._pill_dy = y - area.y()
        else:
            x = area.x() + (area.width() - pill_w) // 2
            y = area.y() + self.bar_height + PILL_GAP
        self.pill.setGeometry(x, y, pill_w, pill_h)

    def _center_on_screen(self) -> None:
        screen = self._screen or QGuiApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        size = self.size()
        x = avail.x() + (avail.width() - size.width()) // 2
        y = avail.y() + (avail.height() - size.height()) // 2
        self.move(QPoint(x, y))

    # ------------------------------------------------------------------
    # Input handling
    # ------------------------------------------------------------------
    def _read_hms(self) -> tuple[int, int, int]:
        return self.hour_field.value(), self.minute_field.value(), self.second_field.value()

    def _set_fields(self, hours: int, minutes: int, seconds: int) -> None:
        for field, value in zip(self.fields, (hours, minutes, seconds)):
            field.spin.blockSignals(True)
            field.set_value(value)
            field.spin.blockSignals(False)

    def _sync_presets(self, total: int) -> None:
        self.preset_group.setExclusive(False)
        for button, seconds in zip(self.preset_buttons, PRESET_SECONDS):
            button.setChecked(total > 0 and total == seconds)
        self.preset_group.setExclusive(True)

    def _save_duration(self, hours: int, minutes: int, seconds: int) -> None:
        self.settings.setValue("duration/hours", int(hours))
        self.settings.setValue("duration/minutes", int(minutes))
        self.settings.setValue("duration/seconds", int(seconds))

    def _on_inputs_changed(self, *_args) -> None:
        if self.timer.is_active:
            return
        self._apply_inputs()

    def _apply_inputs(self) -> None:
        """Commit the three fields as the new idle duration."""
        hours, minutes, seconds = self._read_hms()
        total = hms_to_seconds(hours, minutes, seconds)
        self._cancel_flash()
        if total > 0:
            self.timer.set_duration(total)
        else:
            self.timer.clear()
        self._save_duration(hours, minutes, seconds)
        self._sync_presets(total)
        self._render(self.timer.snapshot())

    def _on_preset_clicked(self, seconds: int) -> None:
        if self.timer.is_active:
            return
        hours, minutes, secs = seconds_to_hms(seconds)
        self._set_fields(hours, minutes, secs)
        self._apply_inputs()

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def _start_demo(self, seconds: int) -> None:
        seconds = max(1, min(99 * 3600 + 59 * 60 + 59, int(seconds)))
        hours, minutes, secs = seconds_to_hms(seconds)
        self._set_fields(hours, minutes, secs)
        self._apply_inputs()
        self._on_primary_clicked()

    def _on_primary_clicked(self) -> None:
        state = self.timer.state
        if state is TimerState.IDLE:
            if self.timer.start():
                self._run_started_at = time.monotonic()
                self._begin_running()
        elif state is TimerState.RUNNING:
            self._pause()
        elif state is TimerState.PAUSED:
            if self.timer.resume():
                self._run_started_at = time.monotonic()
                self._begin_running()
        elif state is TimerState.FINISHED:
            self._cancel_flash()
            if self.timer.start():
                self._run_started_at = time.monotonic()
                self._begin_running()

    def _on_secondary_clicked(self) -> None:
        if self.timer.state is TimerState.IDLE:
            return
        self._stop_timers()
        self._flash_active = False
        self._flash_alpha = None
        self.timer.reset()
        self.overlay.hide()
        self.pill.hide()
        self._render(self.timer.snapshot())

    def _begin_running(self) -> None:
        snap = self.timer.snapshot()
        if snap.state is TimerState.FINISHED:
            self._finish()
            return

        self._render_overlay(snap, paused=False)
        self._position_overlays()

        if not self.overlay.isVisible():
            self.overlay.show()
        self.overlay.raise_()
        self._apply_pill_visibility()

        if not self._tick_timer.isActive():
            self._tick_timer.start()
        self._render(snap, pulse=0.5)

    def _pause(self) -> None:
        self.timer.pause()
        snap = self.timer.snapshot()
        self._tick_timer.stop()
        if snap.state is TimerState.FINISHED:
            self._finish()
            return
        self._render_overlay(snap, paused=True)
        self._apply_pill_visibility()
        self._render(snap)

    def _finish(self) -> None:
        self._tick_timer.stop()
        snap = self.timer.snapshot()
        if snap.state is not TimerState.FINISHED:
            return

        self._render(snap, flash=1.0)
        self._enter_flash()
        play_finish_chime(self.options.sound.isChecked())
        self._bring_to_front()

    def _enter_flash(self) -> None:
        self._flash_active = True
        self._flash_started_at = time.monotonic()
        self.overlay.set_flash(1.0)
        self.pill.set_content("时间到", theme.ACCENT_RED_RGB, reserve_text=None, finished=True)
        self._position_overlays()
        if not self.overlay.isVisible():
            self.overlay.show()
        self.overlay.raise_()
        self._apply_pill_visibility()
        self._flash_timer.start()

    def _cancel_flash(self) -> None:
        self._flash_timer.stop()
        was_active = self._flash_active
        self._flash_active = False
        self._flash_alpha = None
        if was_active:
            self.overlay.hide()
            self.pill.hide()

    def _stop_timers(self) -> None:
        self._tick_timer.stop()
        self._flash_timer.stop()

    # ------------------------------------------------------------------
    # Live updates
    # ------------------------------------------------------------------
    def _pill_placeholder(self, prefix: str) -> str:
        return prefix + ("88:88:88" if self.timer.total >= 3600 else "88:88")

    def _render_overlay(self, snap: Snapshot, paused: bool) -> None:
        self.overlay.set_progress(snap.remaining_ratio, snap.elapsed_ratio)
        width_before = self.pill.width()
        if paused:
            self.pill.set_content(
                "已暂停 " + format_clock(snap.remaining),
                theme.ACCENT_AMBER_RGB,
                reserve_text=self._pill_placeholder("已暂停 "),
                finished=False,
            )
        else:
            self.pill.set_content(
                "剩余 " + format_clock(snap.remaining),
                progress_color(snap.elapsed_ratio),
                reserve_text=self._pill_placeholder("剩余 "),
                finished=False,
            )
        if self.pill.width() != width_before:
            self._position_overlays()

    def _on_tick(self) -> None:
        snap = self.timer.snapshot()
        if snap.state is TimerState.FINISHED:
            self._finish()
            return
        pulse = 0.5 + 0.5 * math.sin((time.monotonic() - self._run_started_at) * 2.0 * math.pi * 1.15)
        self._render_overlay(snap, paused=False)
        self._render(snap, pulse=pulse)

    def _on_flash_tick(self) -> None:
        elapsed = time.monotonic() - self._flash_started_at
        t = elapsed / FLASH_DURATION
        if t >= 1.0:
            self._flash_timer.stop()
            self._flash_active = False
            self._flash_alpha = None
            self.overlay.hide()
            self.pill.hide()
            self._render(self.timer.snapshot())
            return

        fade = min(1.0, (1.0 - t) / 0.08)
        alpha = (0.32 + 0.68 * (0.5 + 0.5 * math.cos(t * 2.0 * math.pi * 3.0))) * fade
        self._flash_alpha = alpha
        self.overlay.set_flash(alpha)
        self._render(self.timer.snapshot(), flash=alpha)

    def _meta_for(self, snap: Snapshot) -> str:
        state = snap.state
        if state is TimerState.IDLE:
            if snap.total > 0:
                return f"总时长 {describe_duration(snap.total)}"
            return "请设置倒计时时长"
        if state is TimerState.RUNNING:
            finish_at = datetime.now() + timedelta(seconds=snap.remaining_seconds)
            return f"预计 {finish_at.strftime('%H:%M')} 结束"
        if state is TimerState.PAUSED:
            return "计时已暂停"
        return "本次计时完成"

    def _render(self, snap: Snapshot, pulse: float = 0.0, flash: float | None = None) -> None:
        self.hero.render(snap, self._meta_for(snap), pulse=pulse, flash=flash)
        self._apply_controls(snap)
        self._update_tray(snap)

    def _apply_controls(self, snap: Snapshot) -> None:
        state = snap.state
        editable = state in (TimerState.IDLE, TimerState.FINISHED)
        if self._inputs_enabled != editable:
            self._inputs_enabled = editable
            for field in self.fields:
                field.setEnabled(editable)
            for button in self.preset_buttons:
                button.setEnabled(editable)

        if state is TimerState.IDLE:
            primary_label, primary_icon, primary_enabled = "开始倒计时", "play", snap.total > 0
            secondary_label, secondary_enabled, secondary_danger = "重置", False, False
        elif state is TimerState.RUNNING:
            primary_label, primary_icon, primary_enabled = "暂停", "pause", True
            secondary_label, secondary_enabled, secondary_danger = "结束", True, True
        elif state is TimerState.PAUSED:
            primary_label, primary_icon, primary_enabled = "继续计时", "play", True
            secondary_label, secondary_enabled, secondary_danger = "重置", True, False
        else:
            primary_label, primary_icon, primary_enabled = "重新开始", "play", True
            secondary_label, secondary_enabled, secondary_danger = "重置", True, False

        self.primary_button.set_content(primary_label, primary_icon)
        self.primary_button.setEnabled(primary_enabled)
        if self.secondary_button.text() != secondary_label:
            self.secondary_button.setText(secondary_label)
        self.secondary_button.setEnabled(secondary_enabled)
        self.secondary_button.set_danger(secondary_danger)

    # ------------------------------------------------------------------
    # Preference toggles
    # ------------------------------------------------------------------
    def _set_pill_enabled(self, checked: bool) -> None:
        """Single entry point for the panel switch, the tray item and Ctrl+H.

        Keeps all three controls in sync (guarded against signal feedback),
        persists the choice and applies it to the floating window immediately.
        """
        checked = bool(checked)
        if self._syncing_pill_toggle:
            return
        self._syncing_pill_toggle = True
        try:
            if self.options.show_remaining.isChecked() != checked:
                self.options.show_remaining.setChecked(checked)
            if self.tray_pill_action is not None and self.tray_pill_action.isChecked() != checked:
                self.tray_pill_action.setChecked(checked)
            self.settings.setValue("options/show_remaining", checked)
            self._apply_pill_visibility()
        finally:
            self._syncing_pill_toggle = False

    def _apply_pill_visibility(self) -> None:
        """The pill is shown only when enabled *and* an overlay is active."""
        enabled = self.options.show_remaining.isChecked()
        active = self.overlay.isVisible() or self._flash_active
        if enabled and active and not self._quitting:
            self._position_overlays()
            if not self.pill.isVisible():
                self.pill.show()
            self.pill.raise_()
        else:
            self.pill.hide()

    def _toggle_pill_shortcut(self) -> None:
        self.options.show_remaining.toggle()

    def _on_sound_toggled(self, checked: bool) -> None:
        self.settings.setValue("options/sound", bool(checked))

    def _on_bar_height_changed(self, value: int) -> None:
        height = max(theme.BAR_HEIGHT_MIN, min(theme.BAR_HEIGHT_MAX, int(value)))
        if height == self.bar_height:
            return
        self.bar_height = height
        self.hero.set_bar_height(height)
        self.options.height_value.setText(f"{height} px")
        self.overlay.setFixedHeight(height)
        self._relayout_window_height()
        self._position_overlays()
        self.settings.setValue("options/bar_height", height)

    # ------------------------------------------------------------------
    # Draggable remaining-time capsule
    # ------------------------------------------------------------------
    def _on_pill_drag_finished(self) -> None:
        screen = self._screen or QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        self._pill_custom_pos = True
        self._pill_dx = int(self.pill.x() - area.x())
        self._pill_dy = int(self.pill.y() - area.y())
        self.settings.setValue("position/pill_custom", True)
        self.settings.setValue("position/pill_dx", self._pill_dx)
        self.settings.setValue("position/pill_dy", self._pill_dy)
        if self.tray_reset_pill_action is not None:
            self.tray_reset_pill_action.setEnabled(True)

    def _reset_pill_position(self) -> None:
        self._pill_custom_pos = False
        self._pill_dx = 0
        self._pill_dy = 0
        self.settings.setValue("position/pill_custom", False)
        self.settings.remove("position/pill_dx")
        self.settings.remove("position/pill_dy")
        if self.tray_reset_pill_action is not None:
            self.tray_reset_pill_action.setEnabled(False)
        self._position_overlays()

    # ------------------------------------------------------------------
    # System tray
    # ------------------------------------------------------------------
    def _setup_tray(self) -> None:
        self.tray_open_action = None
        self.tray_primary_action = None
        self.tray_secondary_action = None
        self.tray_pill_action = None
        self.tray_reset_pill_action = None
        self.tray_quit_action = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.title_bar.close_button.setToolTip("关闭")
            self.title_bar.close_button.setAccessibleName("关闭")
            return

        if os.path.exists(self._icon_path):
            icon = QIcon(self._icon_path)
        else:
            icon = self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)

        self.tray = QSystemTrayIcon(icon, self)
        menu = QMenu(self)
        menu.setFont(theme.ui_font(12, QFont.Weight.Normal, 0.2))
        menu.setStyleSheet(
            """
            QMenu {
                background-color: #151B18;
                border: 1px solid rgba(255, 255, 255, 16%);
                padding: 6px;
                color: #D6E0D9;
            }
            QMenu::item {
                background-color: transparent;
                padding: 7px 28px 7px 12px;
                border-radius: 5px;
            }
            QMenu::item:selected {
                background-color: rgba(85, 227, 164, 16%);
                color: #FFFFFF;
            }
            QMenu::item:disabled {
                color: #59665E;
            }
            QMenu::separator {
                height: 1px;
                background: rgba(255, 255, 255, 9%);
                margin: 5px 8px;
            }
            QMenu::indicator {
                width: 13px;
                height: 13px;
            }
            QMenu::indicator:non-exclusive:checked {
                background-color: #55E3A4;
                border: 1px solid #55E3A4;
                border-radius: 3px;
            }
            QMenu::indicator:non-exclusive:unchecked {
                background-color: transparent;
                border: 1px solid rgba(255, 255, 255, 35%);
                border-radius: 3px;
            }
            """
        )

        self.tray_open_action = menu.addAction("打开主窗口")
        self.tray_open_action.triggered.connect(self._show_main_window)
        self.tray_primary_action = menu.addAction("开始倒计时")
        self.tray_primary_action.triggered.connect(self._on_primary_clicked)
        self.tray_secondary_action = menu.addAction("结束并重置")
        self.tray_secondary_action.triggered.connect(self._on_secondary_clicked)
        menu.addSeparator()
        self.tray_pill_action = menu.addAction("显示剩余时间悬浮窗")
        self.tray_pill_action.setCheckable(True)
        self.tray_pill_action.setChecked(self.options.show_remaining.isChecked())
        self.tray_pill_action.setToolTip("显示或隐藏桌面上的剩余时间胶囊（Ctrl+H）")
        self.tray_pill_action.toggled.connect(self._set_pill_enabled)
        self.tray_reset_pill_action = menu.addAction("剩余时间归位")
        self.tray_reset_pill_action.triggered.connect(self._reset_pill_position)
        self.tray_reset_pill_action.setEnabled(self._pill_custom_pos)
        menu.addSeparator()
        self.tray_quit_action = menu.addAction("退出桌面倒计时")
        self.tray_quit_action.triggered.connect(self._quit_app)

        self.tray_menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.setToolTip("桌面倒计时")
        self.tray.show()
        self.tray_available = True
        self.title_bar.close_button.setToolTip("隐藏到托盘")
        self.title_bar.close_button.setAccessibleName("隐藏到托盘")

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._show_main_window()

    def _update_tray(self, snap: Snapshot) -> None:
        if self.tray is None:
            return
        state = snap.state
        if state is TimerState.IDLE:
            primary_label, primary_enabled = "开始倒计时", snap.total > 0
        elif state is TimerState.RUNNING:
            primary_label, primary_enabled = "暂停", True
        elif state is TimerState.PAUSED:
            primary_label, primary_enabled = "继续计时", True
        else:
            primary_label, primary_enabled = "重新开始", True

        if self.tray_primary_action.text() != primary_label:
            self.tray_primary_action.setText(primary_label)
        self.tray_primary_action.setEnabled(primary_enabled)
        self.tray_secondary_action.setEnabled(state is not TimerState.IDLE)
        reset_enabled = bool(self._pill_custom_pos)
        if self.tray_reset_pill_action.isEnabled() != reset_enabled:
            self.tray_reset_pill_action.setEnabled(reset_enabled)

        if state is TimerState.IDLE:
            if snap.total > 0:
                tooltip = f"桌面倒计时 · 就绪（{format_clock(snap.total)}）"
            else:
                tooltip = "桌面倒计时 · 请设置时长"
        elif state is TimerState.RUNNING:
            tooltip = f"桌面倒计时 · 计时中，剩余 {format_clock(snap.remaining)}"
        elif state is TimerState.PAUSED:
            tooltip = f"桌面倒计时 · 已暂停，剩余 {format_clock(snap.remaining)}"
        else:
            tooltip = "桌面倒计时 · 时间到"

        if tooltip != self._tray_tooltip:
            self._tray_tooltip = tooltip
            self.tray.setToolTip(tooltip)

    # ------------------------------------------------------------------
    # Window visibility / shutdown
    # ------------------------------------------------------------------
    def _show_main_window(self) -> None:
        if self.isMinimized():
            self.showNormal()
        if not self.isVisible():
            self.show()
        self.raise_()
        self.activateWindow()

    def _bring_to_front(self) -> None:
        self._show_main_window()
        if not self.isActiveWindow():
            QApplication.alert(self, 0)

    def _shutdown(self) -> None:
        self._stop_timers()
        self.overlay.hide()
        self.pill.hide()
        hours, minutes, seconds = self._read_hms()
        self._save_duration(hours, minutes, seconds)
        self.settings.setValue("options/bar_height", int(self.bar_height))
        self.settings.sync()
        if self.tray is not None:
            self.tray.hide()

    def _quit_app(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        self._shutdown()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if self._quitting:
            event.accept()
            return
        if self.tray_available and self.tray is not None:
            # The close button hides the panel to the tray; the timer, overlay
            # and tray stay alive. Quit explicitly from the tray menu.
            event.ignore()
            self.hide()
            hours, minutes, seconds = self._read_hms()
            self._save_duration(hours, minutes, seconds)
            self.settings.sync()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                try:
                    self.tray.showMessage(
                        "已隐藏到托盘",
                        "倒计时与顶部进度条会继续运行。点击托盘图标可打开主窗口，右键可暂停或退出。",
                        QSystemTrayIcon.MessageIcon.Information,
                        2800,
                    )
                except Exception:
                    pass
            return
        self._quitting = True
        self._shutdown()
        event.accept()
        app = QApplication.instance()
        if app is not None:
            app.quit()
