"""Automated end-to-end smoke test and screenshot capture.

Runs the real window on the desktop with an isolated settings file, drives a
short countdown, verifies the overlay / tray / drag behaviour and writes
reference screenshots into ``screenshots/``.

Usage:  .venv\\Scripts\\python.exe tools\\smoke_test.py
"""

from __future__ import annotations

import ctypes
import os
import sys
import tempfile
import time
import traceback
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_TMP = tempfile.mkdtemp(prefix="countdownbar_")
CONFIG_PATH = str(Path(_TMP) / "settings.ini")
os.environ["COUNTDOWNBAR_CONFIG"] = CONFIG_PATH
os.environ.pop("COUNTDOWNBAR_DEMO_SECONDS", None)
os.environ.pop("COUNTDOWNBAR_AUTO_QUIT_SECONDS", None)

from PIL import ImageGrab  # noqa: E402
from PySide6.QtCore import QEvent, QPoint, QPointF, QSettings, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QGuiApplication, QMouseEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QSystemTrayIcon  # noqa: E402

from countdown_bar import theme  # noqa: E402
from countdown_bar.app import create_application  # noqa: E402
from countdown_bar.core import TimerState, progress_color  # noqa: E402
from countdown_bar.overlay import PILL_GAP, PILL_HEIGHT  # noqa: E402
from countdown_bar.settings import open_settings  # noqa: E402
from countdown_bar.window import CountdownWindow  # noqa: E402

SHOTS = ROOT / "screenshots"
GWL_EXSTYLE = -20
WS_EX_TOPMOST = 0x00000008
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def window_from_point(x: int, y: int) -> int:
    user32 = ctypes.windll.user32
    user32.WindowFromPoint.argtypes = [POINT]
    user32.WindowFromPoint.restype = wintypes.HWND
    return int(user32.WindowFromPoint(POINT(int(x), int(y))) or 0)


def ex_style(hwnd: int) -> int:
    user32 = ctypes.windll.user32
    get_long = user32.GetWindowLongPtrW
    get_long.restype = ctypes.c_ssize_t
    get_long.argtypes = [wintypes.HWND, ctypes.c_int]
    return int(get_long(hwnd, GWL_EXSTYLE)) & 0xFFFFFFFF


def truthy(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def send_mouse_event(widget, event_type, local, global_pos, button, buttons) -> None:
    QApplication.instance().sendEvent(
        widget,
        QMouseEvent(event_type, local, global_pos, button, buttons, Qt.KeyboardModifier.NoModifier),
    )


class SmokeTest:
    def __init__(self) -> None:
        self.app: QApplication = create_application(sys.argv)
        self.win = CountdownWindow()
        self.failures: list[str] = []
        self.checks = 0
        self.dpr = 1.0
        self.area = None
        self.base_win_h = 0
        self.base_hero_h = 0
        self.t0 = 0.0
        self.paused_snap = None

    # -- assertions / logging ------------------------------------------
    def check(self, condition: bool, message: str) -> None:
        self.checks += 1
        if condition:
            print(f"  PASS  {message}")
        else:
            print(f"  FAIL  {message}")
            self.failures.append(message)

    def abort(self, where: str) -> None:
        print(f"!! FAILED in {where}: {len(self.failures)} failed check(s)")
        for item in self.failures:
            print("   -", item)
        self.app.exit(1)

    def step(self, fn):
        def wrapped() -> None:
            try:
                fn()
            except Exception:
                traceback.print_exc()
                self.failures.append(f"exception in {fn.__name__}")
                self.abort(fn.__name__)

        return wrapped

    def schedule_at_elapsed(self, target: float, fn) -> None:
        wait_ms = max(0, int((self.t0 + target - time.monotonic()) * 1000))
        QTimer.singleShot(wait_ms, self.step(fn))

    # -- screenshots ----------------------------------------------------
    def capture(self, tag: str, keep_desktop: bool = False) -> None:
        SHOTS.mkdir(exist_ok=True)
        shot = ImageGrab.grab(all_screens=True)
        if keep_desktop:
            shot.save(SHOTS / f"desktop_{tag}.png")
        geo = self.win.frameGeometry()
        x = int(round(geo.x() * self.dpr))
        y = int(round(geo.y() * self.dpr))
        w = int(round(geo.width() * self.dpr))
        h = int(round(geo.height() * self.dpr))
        shot.crop((x, y, x + w, y + h)).save(SHOTS / f"{tag}.png")
        # Top strip: bar + remaining-time pill.
        strip = shot.crop((0, 0, shot.width, min(shot.height, 240)))
        strip.save(SHOTS / f"bar_{tag}.png")
        print(f"  saved screenshots: {tag}.png, bar_{tag}.png, desktop={keep_desktop}")

    # -- steps ----------------------------------------------------------
    def start(self) -> None:
        screen = QGuiApplication.primaryScreen()
        self.dpr = screen.devicePixelRatio()
        self.area = screen.availableGeometry()
        self.win.show()
        self.win.raise_()
        self.win.activateWindow()
        QTimer.singleShot(950, self.step(self.step_idle))
        QTimer.singleShot(75000, self.step(self.step_timeout))

    def step_timeout(self) -> None:
        self.failures.append("test timed out")
        self.abort("timeout")

    def step_idle(self) -> None:
        print("[step] idle, tray menu, bar-height slider")
        w = self.win
        self.check(w.timer.state is TimerState.IDLE, "initially IDLE")
        self.check(w.hour_field.value() == 0 and w.minute_field.value() == 25 and w.second_field.value() == 0, "default 25:00 loaded")
        self.check(w.hero.clock.text() == "25:00", f"hero shows 25:00 (got {w.hero.clock.text()})")
        self.check(w.primary_button.isEnabled(), "primary enabled")
        self.check(not w.secondary_button.isEnabled(), "secondary disabled while idle")
        self.check(not w.overlay.isVisible() and not w.pill.isVisible(), "overlays hidden while idle")
        self.check(not w.hour_field.spin.hasFocus(), "no spin box focused at launch")
        self.check(w.overlay._click_through and not w.pill._click_through, "bar is click-through, pill is interactive")

        # -- system tray ------------------------------------------------
        self.check(w.tray_available, "system tray available")
        if w.tray_available:
            self.check(w.tray.isVisible(), "tray icon visible")
            self.check(w.tray.toolTip() == "桌面倒计时 · 就绪（25:00）", f"tray tooltip: {w.tray.toolTip()!r}")
            self.check(w.tray_open_action.text() == "打开主窗口" and w.tray_open_action.isEnabled(), "tray has '打开主窗口'")
            self.check(w.tray_primary_action.text() == "开始倒计时" and w.tray_primary_action.isEnabled(), "tray primary action mirrors start")
            self.check(w.tray_secondary_action.text() == "结束并重置" and not w.tray_secondary_action.isEnabled(), "tray secondary disabled while idle")
            self.check(w.tray_reset_pill_action.text() == "剩余时间归位" and not w.tray_reset_pill_action.isEnabled(), "tray reset-pill disabled by default")
            self.check(w.tray_quit_action.text() == "退出桌面倒计时" and w.tray_quit_action.isEnabled(), "tray has explicit quit action")
            self.check(w.title_bar.close_button.toolTip() == "隐藏到托盘", "close button now means hide-to-tray")
            self.check(w.tray_pill_action is not None and w.tray_pill_action.text() == "显示剩余时间悬浮窗", "tray has pill visibility switch")
            self.check(w.tray_pill_action.isCheckable() and w.tray_pill_action.isChecked(), "tray pill switch is checkable and on by default")
            self.check(w.tray_pill_action.isChecked() == w.options.show_remaining.isChecked(), "tray switch mirrors panel switch at launch")
        self.capture("idle", keep_desktop=True)
        self.base_win_h = w.height()
        self.base_hero_h = w.hero.height()

        # -- adjustable bar height (idle) -------------------------------
        slider = w.options.height_slider
        self.check((slider.minimum(), slider.maximum(), slider.value()) == (theme.BAR_HEIGHT_MIN, theme.BAR_HEIGHT_MAX, 10), "height slider range 4–20, default 10")
        self.check(w.overlay.height() == 10 and w.hero.preview.height() == 10, "default bar/preview height is 10 px")

        slider.setValue(20)
        QTest.qWait(160)
        print(f"  height 20 -> bar={w.overlay.height()}, preview={w.hero.preview.height()}, hero={w.hero.height()}, window={w.height()}")
        self.check(w.bar_height == 20 and w.overlay.height() == 20, "slider raises desktop bar to 20 px")
        self.check(w.hero.preview.height() == 20 and w.hero.height() == self.base_hero_h + 10, "hero preview grows with the bar")
        self.check(w.hero.caption_left.text() == "桌面顶部预览 · 高 20 px", f"hero caption reflects height ({w.hero.caption_left.text()})")
        self.check(w.options.height_value.text() == "20 px", "height value label shows 20 px")
        self.check(w.height() == self.base_win_h + 10, "window relayouts without clipping")

        slider.setValue(4)
        QTest.qWait(160)
        print(f"  height 4  -> bar={w.overlay.height()}, preview={w.hero.preview.height()}, hero={w.hero.height()}, window={w.height()}")
        self.check(w.bar_height == 4 and w.overlay.height() == 4 and w.hero.preview.height() == 4, "slider lowers bar to 4 px minimum")
        self.check(w.hero.caption_left.text() == "桌面顶部预览 · 高 4 px" and w.options.height_value.text() == "4 px", "captions follow 4 px")
        self.check(w.height() == self.base_win_h - 6, "window shrinks for a thinner preview")

        slider.setValue(10)
        QTest.qWait(160)
        self.check(w.bar_height == 10 and w.overlay.height() == 10 and w.height() == self.base_win_h, "height returns to 10 px default")
        self.check(w.hero.preview.height() == 10 and w.options.height_value.text() == "10 px", "preview value label restored")

        # Change duration through the real fields (0h 0m 6s).
        w.hour_field.set_value(0)
        w.minute_field.set_value(0)
        w.second_field.set_value(6)
        self.check(w.hero.clock.text() == "00:06", "fields drive hero clock to 00:06")
        self.check(all(not b.isChecked() for b in w.preset_buttons), "no preset checked for custom 6 s")
        self.check(w.tray.toolTip() == "桌面倒计时 · 就绪（00:06）", f"tray tooltip follows idle duration ({w.tray.toolTip()!r})")
        QTimer.singleShot(120, self.step(self.step_start))

    def step_start(self) -> None:
        print("[step] start 6 s countdown")
        self.win.primary_button.click()
        self.t0 = time.monotonic()
        self.check(self.win.timer.state is TimerState.RUNNING, "clicking primary starts RUNNING")
        self.schedule_at_elapsed(0.55, self.step_green)

    def _bar_checks(self, default_layout: bool = True) -> None:
        w = self.win
        area = self.area
        dpr = self.dpr
        bh = w.bar_height
        self.check(w.overlay.isVisible(), "overlay bar visible")
        self.check(w.overlay.height() == bh, f"overlay height {w.overlay.height()} logical px == {bh}")
        self.check(
            w.overlay.geometry().getRect() == (area.x(), area.y(), area.width(), bh),
            f"overlay spans usable desktop top: {w.overlay.geometry().getRect()}",
        )
        self.check(area.y() == 0, "default bottom taskbar: workspace starts at physical screen top (y=0)")
        self.check(abs(w.overlay.geometry().height() * dpr - bh * dpr) < 1e-6, f"physical bar height {w.overlay.height() * dpr:g} px at {dpr:g}x scaling")
        self.check(w.pill.isVisible(), "remaining pill visible")
        pill_geo = w.pill.geometry()
        if default_layout:
            expected_x = area.x() + (area.width() - pill_geo.width()) // 2
            expected_y = area.y() + bh + PILL_GAP
            self.check(
                pill_geo.x() == expected_x and pill_geo.y() == expected_y and pill_geo.height() == PILL_HEIGHT,
                f"pill centred {PILL_GAP} px under bar: {pill_geo.getRect()}",
            )

        # Bar: topmost, layered, tool window, no-activate AND click-through.
        hwnd = int(w.overlay.winId())
        style = ex_style(hwnd)
        self.check(bool(style & WS_EX_TRANSPARENT), "bar: WS_EX_TRANSPARENT set (click-through)")
        self.check(bool(style & WS_EX_NOACTIVATE), "bar: WS_EX_NOACTIVATE set (never steals focus)")
        self.check(bool(style & WS_EX_TOOLWINDOW), "bar: WS_EX_TOOLWINDOW set (hidden from Alt+Tab)")
        self.check(bool(style & WS_EX_TOPMOST), "bar: WS_EX_TOPMOST set")
        self.check(bool(style & WS_EX_LAYERED), "bar: WS_EX_LAYERED set")
        bar_hit = window_from_point(int((area.x() + area.width() * 0.25) * dpr), int((area.y() + max(2.0, bh / 2.0)) * dpr))
        self.check(bar_hit != hwnd and bar_hit != 0, f"WindowFromPoint inside bar passes through (hit={bar_hit}, bar={hwnd})")

        # Pill: interactive (no WS_EX_TRANSPARENT), still no-activate & topmost.
        pill_hwnd = int(w.pill.winId())
        pstyle = ex_style(pill_hwnd)
        self.check(not (pstyle & WS_EX_TRANSPARENT), "pill: WS_EX_TRANSPARENT NOT set (interactive)")
        self.check(bool(pstyle & WS_EX_NOACTIVATE), "pill: WS_EX_NOACTIVATE set (single click does not steal focus)")
        self.check(bool(pstyle & WS_EX_TOOLWINDOW) and bool(pstyle & WS_EX_TOPMOST) and bool(pstyle & WS_EX_LAYERED), "pill: tool/topmost/layered styles set")
        pill_hit = window_from_point(int(pill_geo.center().x() * dpr), int(pill_geo.center().y() * dpr))
        self.check(pill_hit == pill_hwnd, f"WindowFromPoint inside pill hits the pill (hit={pill_hit}, pill={pill_hwnd})")

    def step_green(self) -> None:
        print("[step] green phase + live bar thickness")
        w = self.win
        elapsed = time.monotonic() - self.t0
        snap = w.timer.snapshot()
        print(f"  elapsed={elapsed:.2f}s remaining={snap.remaining:.2f}s remaining_ratio={snap.remaining_ratio:.3f}")
        self.check(snap.elapsed_ratio < 0.25, "green capture occurs in first quarter")
        self._bar_checks(default_layout=True)
        self.check(w.pill._text.startswith("剩余 00:0"), f"pill text: {w.pill._text}")
        self.check(not w.minute_field.isEnabled() and not w.second_field.isEnabled(), "duration fields locked while running")
        self.check(w.primary_button._label == "暂停", "primary label is 暂停 while running")
        self.check(w.secondary_button.text() == "结束" and w.secondary_button.isEnabled(), "secondary says 结束 while running")
        self.check(w.tray_primary_action.text() == "暂停" and w.tray_secondary_action.isEnabled(), "tray actions mirror running state")
        self.check(w.tray.toolTip().startswith("桌面倒计时 · 计时中，剩余 "), f"tray tooltip while running: {w.tray.toolTip()!r}")
        self.check(w.pill.cursor().shape() == Qt.CursorShape.OpenHandCursor, "pill shows open-hand cursor")
        self.check("拖动" in w.pill.toolTip() and "双击" in w.pill.toolTip(), "pill tooltip explains drag + double-click")
        self.capture("green", keep_desktop=True)

        # Live height change while the timer is running.
        w.options.height_slider.setValue(18)
        QTest.qWait(180)
        print(f"  live height 18 -> bar={w.overlay.height()}, pill_y={w.pill.y()}, preview={w.hero.preview.height()}, window={w.height()}")
        self.check(w.bar_height == 18 and w.overlay.height() == 18 and w.overlay.geometry().height() == 18, "height changes live on the visible bar")
        self.check(w.overlay.geometry().getRect() == (self.area.x(), self.area.y(), self.area.width(), 18), "live overlay geometry uses usable workspace width")
        self.check(w.pill.y() == self.area.y() + 18 + PILL_GAP, "default pill re-anchors below the thicker bar")
        self.check(w.hero.preview.height() == 18 and w.hero.caption_left.text() == "桌面顶部预览 · 高 18 px", "hero preview tracks live height")
        self.check(w.options.height_value.text() == "18 px", "slider readout shows 18 px")
        self.check(w.height() == self.base_win_h + 8, "window grows by the preview delta")
        self.check(w.timer.state is TimerState.RUNNING and w.overlay.isVisible(), "timer keeps running during height change")
        self.capture("green_thick", keep_desktop=True)

        w.options.height_slider.setValue(10)
        QTest.qWait(180)
        self.check(w.bar_height == 10 and w.overlay.height() == 10 and w.pill.y() == self.area.y() + 10 + PILL_GAP, "bar and default pill restored to 10 px layout")
        self.check(w.height() == self.base_win_h and w.hero.preview.height() == 10, "window and preview restored to base height")
        self.schedule_at_elapsed(3.3, self.step(self.step_yellow))

    def step_yellow(self) -> None:
        print("[step] yellow phase (~55%)")
        w = self.win
        snap = w.timer.snapshot()
        print(f"  elapsed={time.monotonic() - self.t0:.2f}s remaining={snap.remaining:.2f}s elapsed_ratio={snap.elapsed_ratio:.3f} color={progress_color(snap.elapsed_ratio)}")
        self.check(0.42 <= snap.elapsed_ratio <= 0.70, f"mid capture around half (got {snap.elapsed_ratio:.3f})")
        self.check(w.overlay.isVisible(), "overlay still visible mid-run")
        self.capture("yellow", keep_desktop=False)
        self.schedule_at_elapsed(5.45, self.step(self.step_red))

    def step_red(self) -> None:
        print("[step] red phase (~90%)")
        w = self.win
        snap = w.timer.snapshot()
        print(f"  elapsed={time.monotonic() - self.t0:.2f}s remaining={snap.remaining:.2f}s elapsed_ratio={snap.elapsed_ratio:.3f} color={progress_color(snap.elapsed_ratio)}")
        self.check(snap.state is TimerState.RUNNING and snap.elapsed_ratio >= 0.80, f"late capture in red zone (ratio={snap.elapsed_ratio:.3f})")
        self.capture("red", keep_desktop=False)
        self.schedule_at_elapsed(6.50, self.step(self.step_flash))

    def step_flash(self) -> None:
        print("[step] finish / red flash")
        w = self.win
        snap = w.timer.snapshot()
        print(f"  elapsed={time.monotonic() - self.t0:.2f}s state={snap.state.value} flash_active={w._flash_active} alpha={w._flash_alpha}")
        self.check(snap.state is TimerState.FINISHED, "timer reached FINISHED")
        self.check(w._flash_active, "flash animation active")
        self.check(w.overlay.isVisible() and w.overlay._flash is not None, "overlay in flash mode")
        self.check(w.pill._text == "时间到", f"pill text is 时间到 (got {w.pill._text})")
        self.check(w.primary_button._label == "重新开始", "primary label becomes 重新开始")
        self.check(w.hero.clock.text() == "00:00", "hero clock reaches 00:00")
        self.check(w.hero.status._text == "时间到", "hero status shows 时间到")
        self.check(w.minute_field.isEnabled() and w.second_field.isEnabled(), "duration fields re-enabled after finish")
        self.check(w.tray_primary_action.text() == "重新开始" and w.tray.toolTip() == "桌面倒计时 · 时间到", "tray mirrors finished state")
        self.capture("flash", keep_desktop=True)
        self.schedule_at_elapsed(9.3, self.step(self.step_finished))

    def step_finished(self) -> None:
        print("[step] finished (flash ended)")
        w = self.win
        self.check(not w._flash_active, "flash ended")
        self.check(not w.overlay.isVisible() and not w.pill.isVisible(), "overlays hidden after flash")
        self.check(w.hero.clock.text() == "00:00", "finished hero shows 00:00")
        self.capture("finished", keep_desktop=False)

        # Restart, pause, verify frozen time, resume, then reset.
        w.primary_button.click()
        self.check(w.timer.state is TimerState.RUNNING, "重新开始 restarts RUNNING")
        QTimer.singleShot(500, self.step(self.step_pause))

    def step_pause(self) -> None:
        print("[step] pause")
        w = self.win
        w.primary_button.click()
        self.paused_snap = w.timer.snapshot()
        self.check(self.paused_snap.state is TimerState.PAUSED, "clicking 暂停 enters PAUSED")
        self.check(w.primary_button._label == "继续计时", "primary label is 继续计时 when paused")
        self.check(w.secondary_button.text() == "重置", "secondary label is 重置 when paused")
        self.check(not w.secondary_button._danger, "reset button not danger-styled when paused")
        self.check(w.overlay.isVisible() and w.overlay._flash is None, "bar stays visible (not flashing) while paused")
        self.check(w.pill._text.startswith("已暂停 "), f"pill text shows paused: {w.pill._text}")
        self.check(w.pill._rgb == theme.ACCENT_AMBER_RGB, "pill dot turns amber while paused")
        self.check(not w.minute_field.isEnabled(), "duration fields locked while paused")
        self.check(w.tray_primary_action.text() == "继续计时" and w.tray.toolTip().startswith("桌面倒计时 · 已暂停，剩余 "), "tray mirrors paused state")
        QTest.qWait(180)  # allow the compositor to paint the paused frame
        self.capture("paused", keep_desktop=False)
        QTimer.singleShot(520, self.step(self.step_paused_later))

    def step_paused_later(self) -> None:
        print("[step] still paused after 0.7 s")
        w = self.win
        snap = w.timer.snapshot()
        drift = abs(snap.remaining - self.paused_snap.remaining)
        print(f"  paused remaining={self.paused_snap.remaining:.3f}s, after wait={snap.remaining:.3f}s, drift={drift:.4f}s")
        self.check(snap.state is TimerState.PAUSED, "still PAUSED")
        self.check(drift < 1e-6, "remaining time does not move while paused")
        self.check(w.overlay.isVisible(), "bar still visible during pause")
        w.primary_button.click()
        self.check(w.timer.state is TimerState.RUNNING, "继续计时 resumes")
        self.check(w.pill._text.startswith("剩余 "), "pill text returns to 剩余 after resume")
        self.check(w.tray_primary_action.text() == "暂停", "tray primary action back to 暂停 after resume")
        QTimer.singleShot(300, self.step(self.step_reset))

    def step_reset(self) -> None:
        print("[step] reset")
        w = self.win
        w.secondary_button.click()
        self.check(w.timer.state is TimerState.IDLE, "secondary click resets to IDLE")
        self.check(not w.overlay.isVisible() and not w.pill.isVisible(), "overlays hidden after reset")
        self.check(w.hero.clock.text() == "00:06", "reset restores configured 00:06")
        self.check(w.primary_button._label == "开始倒计时" and w.primary_button.isEnabled(), "primary back to 开始倒计时")
        self.check(not w.secondary_button.isEnabled(), "secondary disabled after reset")
        self.check(w.second_field.isEnabled() and w.minute_field.isEnabled(), "fields editable after reset")
        self.check(w.tray.toolTip() == "桌面倒计时 · 就绪（00:06）" and not w.tray_secondary_action.isEnabled(), "tray returns to idle state")
        QTimer.singleShot(120, self.step(self.step_typing))

    def step_typing(self) -> None:
        print("[step] keyboard input in spin boxes")
        w = self.win
        spin = w.minute_field.spin
        spin.setFocus(Qt.FocusReason.MouseFocusReason)
        QTest.qWait(60)  # let selectAll run
        QTest.keyClicks(spin.lineEdit(), "07")
        QTest.keyClick(spin, Qt.Key.Key_Return)
        QTest.qWait(80)
        print(f"  typed '07' -> value={spin.value()}, text={spin.text()!r}, hero={w.hero.clock.text()!r}, total={w.timer.total}")
        self.check(spin.value() == 7, "typing 07 commits value 7")
        self.check(spin.text() == "07", "spin displays zero-padded 07")
        self.check(w.hero.clock.text() == "07:06", f"hero shows 07:06 (got {w.hero.clock.text()})")
        self.check(not any(b.isChecked() for b in w.preset_buttons), "preset selection cleared for custom time")

        # All-zero duration should disable start and prompt the user.
        w.hour_field.set_value(0)
        w.minute_field.set_value(0)
        w.second_field.set_value(0)
        self.check(w.timer.state is TimerState.IDLE and w.timer.total == 0, "zero inputs clear the timer")
        self.check(not w.primary_button.isEnabled() and not w.tray_primary_action.isEnabled(), "start disabled at 00:00:00 (panel + tray)")
        self.check(w.hero.clock.text() == "00:00" and w.hero.meta.text() == "请设置倒计时时长", "zero state shows prompt")
        self.check(w.tray.toolTip() == "桌面倒计时 · 请设置时长", "tray tooltip prompts for a duration")
        w.primary_button.click()
        self.check(w.timer.state is TimerState.IDLE and not w.overlay.isVisible(), "clicking disabled start does nothing")

        # Preset button.
        w.preset_buttons[3].click()  # 25 分钟
        QTest.qWait(60)
        self.check((w.hour_field.value(), w.minute_field.value(), w.second_field.value()) == (0, 25, 0), "25 分钟 preset fills fields")
        self.check(w.preset_buttons[3].isChecked() and w.hero.clock.text() == "25:00", "25 分钟 preset checked, hero 25:00")
        self.check(w.primary_button.isEnabled(), "start enabled again")
        QTimer.singleShot(120, self.step(self.step_toggle))

    def step_toggle(self) -> None:
        print("[step] remaining-time toggle")
        w = self.win
        w.second_field.set_value(3)
        w.options.show_remaining.toggle()  # off
        self.check(not w.options.show_remaining.isChecked(), "show-remaining toggled off")
        w.primary_button.click()
        QTest.qWait(350)
        self.check(w.overlay.isVisible(), "bar visible with pill disabled")
        self.check(not w.pill.isVisible(), "pill hidden when option is off")
        w.options.show_remaining.toggle()  # on while running
        QTest.qWait(350)
        self.check(w.pill.isVisible(), "pill appears immediately when option turned on mid-run")
        self.check(w.pill._text.startswith("剩余 "), f"pill content current: {w.pill._text}")
        self._bar_checks(default_layout=True)
        w.options.show_remaining.toggle()  # off again
        QTest.qWait(120)
        self.check(w.overlay.isVisible() and not w.pill.isVisible(), "pill hides immediately when option turned off mid-run")
        w.options.show_remaining.toggle()  # restore on
        QTest.qWait(60)

        # --- panel switch, tray switch and Ctrl+H stay in sync ----------
        w.tray_pill_action.trigger()  # off via tray menu, mid-run
        QTest.qWait(80)
        self.check(not w.tray_pill_action.isChecked() and not w.options.show_remaining.isChecked(), "tray switch turns off and syncs the panel switch")
        self.check(w.overlay.isVisible() and not w.pill.isVisible(), "tray switch hides only the pill, not the top bar")
        w.tray_pill_action.trigger()  # on again
        QTest.qWait(80)
        self.check(w.tray_pill_action.isChecked() and w.options.show_remaining.isChecked() and w.pill.isVisible(), "tray switch turns the pill back on")
        w.activateWindow()
        QTest.keyClick(w, Qt.Key.Key_H, Qt.KeyboardModifier.ControlModifier)
        QTest.qWait(80)
        self.check(not w.options.show_remaining.isChecked() and not w.tray_pill_action.isChecked() and not w.pill.isVisible(), "Ctrl+H hides the pill and syncs the tray switch")
        QTest.keyClick(w, Qt.Key.Key_H, Qt.KeyboardModifier.ControlModifier)
        QTest.qWait(80)
        self.check(w.options.show_remaining.isChecked() and w.tray_pill_action.isChecked() and w.pill.isVisible(), "Ctrl+H shows the pill again")
        saved = QSettings(CONFIG_PATH, QSettings.Format.IniFormat)
        self.check(truthy(saved.value("options/show_remaining", True)), "pill visibility persisted to isolated INI")

        w.secondary_button.click()
        self.check(w.timer.state is TimerState.IDLE and not w.overlay.isVisible(), "reset after toggle test")
        QTimer.singleShot(120, self.step(self.step_space))

    def step_space(self) -> None:
        print("[step] space shortcut")
        w = self.win
        w.setFocus(Qt.FocusReason.OtherFocusReason)
        QTest.qWait(80)
        QTest.keyClick(w, Qt.Key.Key_Space)
        QTest.qWait(120)
        self.check(w.timer.state is TimerState.RUNNING, f"Space starts countdown (state={w.timer.state.value})")
        if w.timer.state is TimerState.RUNNING:
            QTest.keyClick(w, Qt.Key.Key_Space)
            QTest.qWait(120)
            self.check(w.timer.state is TimerState.PAUSED, f"Space pauses countdown (state={w.timer.state.value})")
            QTest.keyClick(w, Qt.Key.Key_Space)
            QTest.qWait(120)
            self.check(w.timer.state is TimerState.RUNNING, f"Space resumes countdown (state={w.timer.state.value})")
        w.secondary_button.click()
        self.check(w.timer.state is TimerState.IDLE and not w.overlay.isVisible(), "reset after shortcut test")
        QTimer.singleShot(150, self.step(self.step_minimize_start))

    def step_minimize_start(self) -> None:
        print("[step] finish while minimized")
        w = self.win
        w.hour_field.set_value(0)
        w.minute_field.set_value(0)
        w.second_field.set_value(1)
        w.primary_button.click()
        QTest.qWait(160)
        self.check(w.timer.state is TimerState.RUNNING and w.overlay.isVisible(), "1 s countdown running")
        w.showMinimized()
        QTest.qWait(150)
        print("  minimized state:", w.isMinimized(), "overlay visible:", w.overlay.isVisible())
        self.check(w.isMinimized(), "window is minimized while countdown runs")
        self.check(w.overlay.isVisible(), "overlay stays visible while window is minimized")
        QTimer.singleShot(1250, self.step(self.step_minimize_done))

    def step_minimize_done(self) -> None:
        w = self.win
        self.check(w.timer.state is TimerState.FINISHED, "minimized countdown finished")
        self.check(not w.isMinimized(), "window restored automatically on finish")
        self.check(w._flash_active and w.overlay.isVisible(), "red flash visible on restore")
        QTest.qWait(150)
        w.secondary_button.click()
        self.check(w.timer.state is TimerState.IDLE and not w.overlay.isVisible(), "reset after minimized-finish test")
        QTimer.singleShot(220, self.step(self.step_pill))

    def step_pill(self) -> None:
        print("[step] draggable remaining pill + hide-to-tray + tray actions")
        w = self.win
        area = self.area
        w.hour_field.set_value(0)
        w.minute_field.set_value(0)
        w.second_field.set_value(30)
        w.primary_button.click()
        QTest.qWait(380)
        self.check(w.timer.state is TimerState.RUNNING and w.overlay.isVisible() and w.pill.isVisible(), "30 s countdown running with pill")
        self._bar_checks(default_layout=True)

        # --- drag the pill by (160, 120) logical px --------------------
        before = w.pill.pos()
        local = QPointF(w.pill.width() / 2.0, PILL_HEIGHT / 2.0)
        g0 = QPointF(w.pill.mapToGlobal(QPoint(int(local.x()), int(local.y()))))
        g1 = QPointF(g0.x() + 160.0, g0.y() + 120.0)
        send_mouse_event(w.pill, QEvent.Type.MouseButtonPress, local, g0, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton)
        self.check(w.pill._dragging and w.pill.cursor().shape() == Qt.CursorShape.ClosedHandCursor, "pressing the pill enters drag mode with closed-hand cursor")
        send_mouse_event(w.pill, QEvent.Type.MouseMove, QPointF(local.x() + 160.0, local.y() + 120.0), g1, Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton)
        send_mouse_event(w.pill, QEvent.Type.MouseButtonRelease, QPointF(local.x() + 160.0, local.y() + 120.0), g1, Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton)
        QTest.qWait(120)
        after = w.pill.pos()
        print(f"  pill moved from ({before.x()}, {before.y()}) to ({after.x()}, {after.y()})")
        self.check((after.x() - before.x(), after.y() - before.y()) == (160, 120), "dragging the pill moves it freely by (160, 120)")
        self.check(w._pill_custom_pos, "pill position marked as custom after drag")
        self.check(w.pill.cursor().shape() == Qt.CursorShape.OpenHandCursor, "cursor returns to open-hand after release")
        self.check(w.tray_reset_pill_action.isEnabled(), "tray '剩余时间归位' becomes enabled after dragging")
        self.check(w.timer.state is TimerState.RUNNING, "countdown continues while dragging")
        QTest.qWait(150)
        self.capture("pill_custom", keep_desktop=True)

        # --- bar height change must not move the custom capsule --------
        x0, y0 = w.pill.x(), w.pill.y()
        w.options.height_slider.setValue(16)
        QTest.qWait(180)
        self.check(w.overlay.height() == 16, "bar thickens live while pill is custom-positioned")
        self.check((w.pill.x(), w.pill.y()) == (x0, y0), "custom pill keeps its own position when bar height changes")
        self.capture("pill_custom_thick", keep_desktop=False)
        w.options.height_slider.setValue(10)
        QTest.qWait(160)
        self.check(w.overlay.height() == 10 and (w.pill.x(), w.pill.y()) == (x0, y0), "custom pill unaffected when bar returns to 10 px")

        # --- closing the panel hides to tray, timer & overlays continue -
        w.close()
        QTest.qWait(200)
        self.check(not w.isVisible(), "clicking close hides panel to tray instead of quitting")
        self.check(w.tray_available and w.tray.isVisible(), "tray icon remains after hiding panel")
        self.check(w.timer.state is TimerState.RUNNING and w.overlay.isVisible() and w.pill.isVisible(), "countdown, bar and pill keep running while hidden in tray")
        self.check(w.tray.toolTip().startswith("桌面倒计时 · 计时中，剩余 "), f"tray tooltip shows remaining time: {w.tray.toolTip()!r}")

        # --- tray visibility switch works while the panel is hidden -----
        w.tray_pill_action.trigger()
        QTest.qWait(120)
        self.check(not w.isVisible() and w.timer.state is TimerState.RUNNING, "tray switch does not reopen the hidden panel")
        self.check(w.overlay.isVisible() and not w.pill.isVisible(), "tray switch hides only the pill while the panel is in the tray")
        self.check(not w.options.show_remaining.isChecked(), "panel switch reflects the tray change even while hidden")
        w.tray_pill_action.trigger()
        QTest.qWait(120)
        self.check(w.pill.isVisible() and w.pill.x() == x0 and w.pill.y() == y0, "tray switch restores the pill at its custom position")

        # --- tray pause / resume while the panel is hidden -------------
        w.tray_primary_action.trigger()
        QTest.qWait(200)
        self.check(w.timer.state is TimerState.PAUSED, "tray action pauses the hidden countdown")
        self.check(w.tray_primary_action.text() == "继续计时" and w.tray_secondary_action.isEnabled(), "tray menu relabels to 继续计时")
        self.check(w.tray.toolTip().startswith("桌面倒计时 · 已暂停，剩余 "), f"tray tooltip shows paused: {w.tray.toolTip()!r}")
        self.check(w.pill._text.startswith("已暂停 ") and w.pill.x() == x0 and w.pill.y() == y0, "custom pill keeps top-left anchor on pause")
        w.tray_primary_action.trigger()
        QTest.qWait(220)
        self.check(w.timer.state is TimerState.RUNNING and w.pill._text.startswith("剩余 "), "tray action resumes the countdown")
        self.check(w.pill.x() == x0 and w.pill.y() == y0, "custom pill keeps its position after resume")

        # --- double-click the pill to open the main window -------------
        gp = QPointF(w.pill.mapToGlobal(QPoint(w.pill.width() // 2, PILL_HEIGHT // 2)))
        send_mouse_event(w.pill, QEvent.Type.MouseButtonDblClick, local, gp, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton)
        QTest.qWait(300)
        self.check(w.isVisible() and not w.isMinimized(), "double-clicking the pill opens the main window")
        self.check(w.timer.state is TimerState.RUNNING and w._pill_custom_pos, "double-click does not disturb timer or pill position")

        # --- reopen via tray menu and via tray icon click --------------
        w.close()
        QTest.qWait(200)
        self.check(not w.isVisible(), "panel hidden again")
        w.tray_open_action.trigger()
        QTest.qWait(250)
        self.check(w.isVisible() and not w.isMinimized(), "tray '打开主窗口' action shows the panel")
        w.close()
        QTest.qWait(200)
        w.tray.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
        QTest.qWait(250)
        self.check(w.isVisible(), "clicking the tray icon (Trigger) shows the panel")

        # --- tray reset pill position ----------------------------------
        w.tray_reset_pill_action.trigger()
        QTest.qWait(180)
        pill_geo = w.pill.geometry()
        exp_x = area.x() + (area.width() - pill_geo.width()) // 2
        exp_y = area.y() + w.bar_height + PILL_GAP
        self.check(not w._pill_custom_pos and not w.tray_reset_pill_action.isEnabled(), "tray '剩余时间归位' clears custom position")
        self.check((pill_geo.x(), pill_geo.y()) == (exp_x, exp_y), f"pill recentred under bar after reset: {pill_geo.getRect()}")
        saved = QSettings(CONFIG_PATH, QSettings.Format.IniFormat)
        self.check(not truthy(saved.value("position/pill_custom", False)), "custom-position flag cleared in isolated INI")

        w.secondary_button.click()
        QTest.qWait(120)
        self.check(w.timer.state is TimerState.IDLE and not w.overlay.isVisible() and not w.pill.isVisible(), "reset after pill/tray test")
        QTimer.singleShot(180, self.step(self.step_drag))

    def step_drag(self) -> None:
        print("[step] title-bar drag")
        w = self.win
        bar = w.title_bar
        before = w.pos()
        local = QPointF(180, 18)
        global_start = bar.mapToGlobal(QPoint(180, 18))
        send_mouse_event(bar, QEvent.Type.MouseButtonPress, local, QPointF(global_start), Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton)
        global_end = QPointF(global_start.x() + 80, global_start.y() + 50)
        send_mouse_event(bar, QEvent.Type.MouseMove, QPointF(local.x() + 80, local.y() + 50), global_end, Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton)
        moved = w.pos()
        send_mouse_event(bar, QEvent.Type.MouseButtonRelease, QPointF(local.x() + 80, local.y() + 50), global_end, Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton)
        self.check((moved.x() - before.x(), moved.y() - before.y()) == (80, 50), f"dragging title bar moves window by (80, 50); got ({moved.x() - before.x()}, {moved.y() - before.y()})")
        w.move(before)  # restore
        QTimer.singleShot(180, self.step(self.step_finalize))

    def step_finalize(self) -> None:
        print("[step] persistence + tray quit")
        w = self.win
        w.preset_buttons[3].click()  # leave 25:00 saved for the default config
        w.options.sound.toggle()
        self.check(not w.options.sound.isChecked(), "sound toggle flips")
        w.options.sound.toggle()
        self.check(w.options.sound.isChecked(), "sound toggle flips back")
        w.options.height_slider.setValue(10)
        QTest.qWait(100)
        w.settings.sync()
        saved = QSettings(CONFIG_PATH, QSettings.Format.IniFormat)
        keys = ("duration/hours", "duration/minutes", "duration/seconds", "options/show_remaining", "options/sound", "options/bar_height", "position/pill_custom")
        print("  saved settings:", {k: saved.value(k) for k in keys})
        self.check(str(saved.value("duration/minutes")) == "25", "duration persisted to isolated INI")
        self.check(str(saved.value("options/bar_height")) == "10", "bar height persisted to isolated INI")
        self.check(not truthy(saved.value("position/pill_custom", False)), "pill reset state persisted")
        self.check(w.options.show_remaining.isChecked() and w.options.sound.isChecked(), "toggles restored true at end")
        self.check(w.tray_primary_action.text() == "开始倒计时" and not w.tray_secondary_action.isEnabled(), "tray idle actions final state")
        self.check(not w.tray_reset_pill_action.isEnabled(), "tray reset-pill disabled final state")
        self.check(w.tray_pill_action.isChecked() == w.options.show_remaining.isChecked(), "tray switch matches panel switch at shutdown")

        if self.failures:
            self.abort("finalize")
            return
        # Quit through the tray action, exercising the real shutdown path.
        QTimer.singleShot(250, w.tray_quit_action.trigger)

    def step_restore_session(self) -> None:
        """Launch a second window from a seeded INI to verify startup restore."""
        print("[step] restore persisted preferences in a fresh window")
        seed_path = Path(tempfile.mkdtemp(prefix="countdownbar_restore_")) / "settings.ini"
        seed = QSettings(str(seed_path), QSettings.Format.IniFormat)
        seed.setValue("duration/hours", 0)
        seed.setValue("duration/minutes", 1)
        seed.setValue("duration/seconds", 30)
        seed.setValue("options/show_remaining", False)
        seed.setValue("options/sound", False)
        seed.setValue("options/bar_height", 14)
        seed.setValue("position/pill_custom", True)
        seed.setValue("position/pill_dx", 320)
        seed.setValue("position/pill_dy", 180)
        seed.sync()

        win = CountdownWindow(open_settings(str(seed_path)))
        win.show()
        win.raise_()
        win.activateWindow()
        try:
            QTest.qWait(550)
            self.check(win.bar_height == 14 and win.overlay.height() == 14 and win.hero.preview.height() == 14, "saved 14 px height restored on launch (overlay + preview)")
            self.check(win.options.height_slider.value() == 14 and win.options.height_value.text() == "14 px", "slider and readout restored")
            self.check(win.hero.caption_left.text() == "桌面顶部预览 · 高 14 px", "hero caption restored")
            self.check(abs(win.height() - (self.base_win_h + 4)) <= 1, f"window height follows restored thickness ({win.height()} vs {self.base_win_h + 4})")
            self.check(not win.options.show_remaining.isChecked() and not win.options.sound.isChecked(), "saved toggle states restored")
            self.check(win.tray_pill_action is not None and not win.tray_pill_action.isChecked(), "tray switch restores the saved off state")
            self.check(win.tray_pill_action.isChecked() == win.options.show_remaining.isChecked(), "restored tray switch mirrors restored panel switch")
            self.check(win._pill_custom_pos and win._pill_dx == 320 and win._pill_dy == 180, "saved custom pill offset loaded")
            self.check(win.tray_available and win.tray_reset_pill_action.isEnabled(), "tray reset-pill enabled for saved custom position")
            self.check(win.timer.total == 90 and win.hero.clock.text() == "01:30", "saved duration 01:30 restored")
            self.check(win.tray.toolTip() == "桌面倒计时 · 就绪（01:30）", f"tray tooltip restored ({win.tray.toolTip()!r})")
            win.primary_button.click()
            QTest.qWait(350)
            self.check(win.overlay.isVisible() and win.overlay.height() == 14, "restored 14 px overlay height applied when countdown starts")
            self.check(win.overlay.geometry().getRect() == (self.area.x(), self.area.y(), self.area.width(), 14), f"restored overlay geometry: {win.overlay.geometry().getRect()}")
            self.check(win.pill.geometry().getRect() == (self.area.x() + 320, self.area.y() + 180, win.pill.width(), PILL_HEIGHT), f"pill starts at saved custom position: {win.pill.geometry().getRect()}")
            self.check(not win.pill.isVisible(), "remaining pill hidden on start because show_remaining was saved off")
            QTest.qWait(120)
        finally:
            win._quitting = True
            win._shutdown()
            win.deleteLater()
            QTest.qWait(100)

    def run(self) -> int:
        self.start()
        code = self.app.exec()
        if code == 0 and not self.failures:
            try:
                self.step_restore_session()
            except Exception:
                traceback.print_exc()
                self.failures.append("exception in step_restore_session")
        if self.failures:
            print(f"!! FAILED: {len(self.failures)} check(s)")
            for item in self.failures:
                print("   -", item)
            code = 1
        elif code == 0:
            print(f"\nALL {self.checks} CHECKS PASSED")
        # Best-effort cleanup of overlay windows if the loop exited abnormally.
        try:
            self.win.overlay.close()
            self.win.pill.close()
        except Exception:
            pass
        return code


def main() -> int:
    test = SmokeTest()
    return test.run()


if __name__ == "__main__":
    sys.exit(main())
