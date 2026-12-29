"""Re-capture README images from the application's own widgets.

Unlike a desktop screen grab, this never captures the user's browser tabs,
wallpaper or any other window: every pixel comes from a widget rendered by
this application and is composited onto a neutral background.

Run from the project root:
    .venv\\Scripts\\python.exe tools\\capture_readme_assets.py

Outputs the README shots plus the bar_*.png strips consumed by
tools/make_readme_assets.py, then regenerates the two composite images.
"""

from __future__ import annotations

import math
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("COUNTDOWNBAR_CONFIG", str(Path(tempfile.mkdtemp()) / "capture.ini"))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from PySide6.QtCore import QPoint, QTimer  # noqa: E402
from PySide6.QtGui import QImage  # noqa: E402

from countdown_bar import theme  # noqa: E402
from countdown_bar.app import create_application  # noqa: E402
from countdown_bar.core import Snapshot, TimerState  # noqa: E402
from countdown_bar.overlay import PILL_GAP  # noqa: E402
from countdown_bar.window import CountdownWindow  # noqa: E402

SHOTS = ROOT / "screenshots"
STRIP_W, STRIP_H = 1768, 84
BG = (12, 16, 14)
NEUTRAL_DESKTOP = (235, 238, 236)


def qpixmap_to_pil(pm) -> Image.Image:
    """QPixmap -> independent RGBA PIL image."""
    qimg = pm.toImage().convertToFormat(QImage.Format.Format_RGBA8888)
    return Image.fromqimage(qimg).copy().convert("RGBA")


def snapshot(state: TimerState, total: float, remaining: float) -> Snapshot:
    return Snapshot(
        state=state,
        total=total,
        remaining=remaining,
        elapsed_ratio=(total - remaining) / total,
        remaining_ratio=remaining / total,
        remaining_seconds=math.ceil(remaining),
    )


def save_window_shot(w, app, filename: str) -> None:
    im = qpixmap_to_pil(w.grab())
    canvas = Image.new("RGBA", im.size, BG + (255,))
    canvas.alpha_composite(im)
    canvas.convert("RGB").save(SHOTS / filename)


def save_strip(w, filename: str) -> None:
    """Neutral desktop strip: real top bar + real capsule, no other content."""
    bar = qpixmap_to_pil(w.overlay.grab())
    dpr = bar.height / max(1, w.overlay.height())
    bar = bar.resize((STRIP_W, bar.height), Image.Resampling.LANCZOS)
    strip = Image.new("RGBA", (STRIP_W, STRIP_H), NEUTRAL_DESKTOP + (255,))
    strip.alpha_composite(bar, (0, 0))
    if w.options.show_remaining.isChecked():
        pill = qpixmap_to_pil(w.pill.grab())
        x = (STRIP_W - pill.width) // 2
        y = round((w.bar_height + PILL_GAP) * dpr)
        strip.alpha_composite(pill, (x, y))
    strip.convert("RGB").save(SHOTS / filename)


def set_state(w, app, state: TimerState, total: float, remaining: float, paused: bool = False) -> None:
    snap = snapshot(state, total, remaining)
    w._render_overlay(snap, paused=paused)
    w._position_overlays()
    if not w.overlay.isVisible():
        w.overlay.show()
    w.overlay.raise_()
    if not w.pill.isVisible():
        w.pill.show()
    w.pill.raise_()
    w._render(snap, pulse=0.5 if state is TimerState.RUNNING else 0.0)
    app.processEvents()


def set_flash(w, app) -> None:
    snap = snapshot(TimerState.FINISHED, 6, 0)
    w.overlay.set_flash(1.0)
    w.pill.set_content("时间到", theme.ACCENT_RED_RGB, reserve_text=None, finished=True)
    w._position_overlays()
    if not w.overlay.isVisible():
        w.overlay.show()
    w.pill.show()
    w._render(snap, flash=1.0)
    app.processEvents()


def menu_shot(w, app) -> Image.Image:
    w.tray_menu.popup(QPoint(1100, 420))
    app.processEvents()
    im = qpixmap_to_pil(w.tray_menu.grab())
    w.tray_menu.close()
    app.processEvents()
    return im


def flatten(im: Image.Image) -> Image.Image:
    canvas = Image.new("RGBA", im.size, BG + (255,))
    canvas.alpha_composite(im)
    return canvas.convert("RGB")


def save_tray_shots(w, app) -> None:
    on = menu_shot(w, app)
    w.tray_pill_action.setChecked(False)
    app.processEvents()
    off = menu_shot(w, app)
    w.tray_pill_action.setChecked(True)
    app.processEvents()

    flatten(on).save(SHOTS / "tray_menu.png")

    title_font = ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc", 18)
    label_font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 14)
    gap = 16
    width = on.width * 2 + gap * 3
    height = 50 + on.height + 40
    canvas = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(canvas)
    draw.text((gap, 10), "托盘菜单 · 悬浮窗显隐开关", font=title_font, fill=(230, 240, 233))
    canvas.paste(flatten(on), (gap, 50))
    canvas.paste(flatten(off), (on.width + gap * 2, 50))
    draw.text((gap + 6, 50 + on.height + 10), "显示：绿色实心", font=label_font, fill=(111, 231, 172))
    draw.text((on.width + gap * 2 + 6, 50 + on.height + 10), "隐藏：空心", font=label_font, fill=(160, 175, 165))
    canvas.save(SHOTS / "tray_toggle_states.png")


def capture(app, w) -> None:
    SHOTS.mkdir(exist_ok=True)

    # 1. Idle control panel
    set_state(w, app, TimerState.IDLE, 1500, 1500)
    save_window_shot(w, app, "idle.png")

    # 2. Full green bar (default 10 px)
    set_state(w, app, TimerState.RUNNING, 6, 6)
    save_strip(w, "bar_green.png")

    # 3. 18 px bar while running
    w.options.height_slider.setValue(18)
    app.processEvents()
    set_state(w, app, TimerState.RUNNING, 6, 6)
    save_strip(w, "bar_green_thick.png")
    save_window_shot(w, app, "green_thick.png")
    w.options.height_slider.setValue(10)
    app.processEvents()

    # 4. Half elapsed -> yellow
    set_state(w, app, TimerState.RUNNING, 6, 3)
    save_strip(w, "bar_yellow.png")
    save_window_shot(w, app, "yellow.png")

    # 5. Near the end -> red
    set_state(w, app, TimerState.RUNNING, 6, 0.6)
    save_strip(w, "bar_red.png")

    # 6. Paused (amber capsule)
    set_state(w, app, TimerState.PAUSED, 6, 3, paused=True)
    save_strip(w, "bar_paused.png")
    save_window_shot(w, app, "paused.png")

    # 7. Finished / full-width red flash
    set_flash(w, app)
    save_strip(w, "bar_flash.png")
    save_window_shot(w, app, "finished.png")

    # 8. Tray menu, checked and unchecked
    save_tray_shots(w, app)

    # 9. Compose the two comparison images from the clean strips
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from make_readme_assets import main as compose_main

    compose_main()

    w._quit_app()


def main() -> None:
    app = create_application(sys.argv)
    w = CountdownWindow()
    w.show()
    QTimer.singleShot(700, lambda: capture(app, w))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
