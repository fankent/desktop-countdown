"""Launch the built CountdownBar.exe, verify it visually and let it quit itself.

Uses the COUNTDOWNBAR_DEMO_SECONDS / COUNTDOWNBAR_AUTO_QUIT_SECONDS /
COUNTDOWNBAR_CONFIG test hooks so the user's real preferences are untouched.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXE = ROOT / "dist" / "CountdownBar.exe"
SHOTS = ROOT / "screenshots"

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

from PIL import ImageGrab  # noqa: E402

user32 = ctypes.windll.user32


def find_main_window(title: str = "桌面倒计时") -> int:
    """Largest visible window with the app title.

    PyInstaller's onefile bootloader runs the real app in a child process, so
    matching by PID of ``Popen`` is unreliable. The overlay tool windows share
    the application title, hence the "largest area" rule picks the panel.
    """
    found: list[tuple[int, int]] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        buffer = ctypes.create_unicode_buffer(length + 2)
        user32.GetWindowTextW(hwnd, buffer, length + 2)
        if buffer.value == title:
            left, top, right, bottom = window_rect(hwnd)
            area = max(0, right - left) * max(0, bottom - top)
            found.append((area, int(hwnd)))
        return True

    user32.EnumWindows(callback, 0)
    if not found:
        return 0
    found.sort(reverse=True)
    return found[0][1]


def window_rect(hwnd: int) -> tuple[int, int, int, int]:
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return rect.left, rect.top, rect.right, rect.bottom


def sample_bar_pixel() -> tuple[int, int, int]:
    shot = ImageGrab.grab(all_screens=True)
    return shot.getpixel((24, 8))[:3]


def capture(tag: str, hwnd: int) -> tuple[int, int, int]:
    shot = ImageGrab.grab(all_screens=True)
    shot.save(SHOTS / f"exe_{tag}_desktop.png")
    shot.crop((0, 0, shot.width, 120)).save(SHOTS / f"exe_bar_{tag}.png")
    left, top, right, bottom = window_rect(hwnd)
    if bottom > top and right > left:
        shot.crop((left, top, right, bottom)).save(SHOTS / f"exe_{tag}_window.png")
    return shot.getpixel((24, 8))[:3]


def is_green(p: tuple[int, int, int]) -> bool:
    r, g, b = p
    return g > 160 and g - r > 50 and g - b > 50


def is_yellow(p: tuple[int, int, int]) -> bool:
    r, g, b = p
    return r > 200 and g > 150 and b < 120


def is_red(p: tuple[int, int, int]) -> bool:
    r, g, b = p
    return r > 200 and g < 150 and b < 120


def main() -> int:
    if not EXE.exists():
        print("missing exe:", EXE)
        return 1
    tmp_dir = Path(tempfile.mkdtemp(prefix="countdownbar_exe_"))
    env = dict(os.environ)
    env["COUNTDOWNBAR_CONFIG"] = str(tmp_dir / "settings.ini")
    env["COUNTDOWNBAR_DEMO_SECONDS"] = "9"
    env["COUNTDOWNBAR_AUTO_QUIT_SECONDS"] = "15.2"
    env.pop("COUNTDOWNBAR_DEMO_AUTO", None)

    SHOTS.mkdir(exist_ok=True)
    started = time.monotonic()
    proc = subprocess.Popen([str(EXE)], env=env, cwd=str(EXE.parent))
    hwnd = 0
    for _ in range(250):
        hwnd = find_main_window()
        if hwnd:
            break
        time.sleep(0.04)
    if not hwnd:
        print("FAIL: main window not found; exit code:", proc.poll())
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
        return 1
    print(f"window found after {time.monotonic() - started:.2f}s: hwnd={hwnd}, rect={window_rect(hwnd)}")

    failures: list[str] = []

    def check(ok: bool, message: str) -> None:
        print(f"  {'PASS' if ok else 'FAIL'}  {message}")
        if not ok:
            failures.append(message)

    # Demo starts 0.55 s after the window is constructed.
    t_window = time.monotonic()

    def wait_until(offset: float) -> None:
        wait = t_window + offset - time.monotonic()
        if wait > 0:
            time.sleep(wait)

    # green
    wait_until(1.55)
    p = capture("green", hwnd)
    print(f"  green   pixel@(24,8)={p} alive={proc.poll() is None}")
    check(is_green(p), "green phase: top-bar pixel is green")
    check(proc.poll() is None, "process alive during green phase")

    # yellow
    wait_until(5.55)
    p = capture("yellow", hwnd)
    print(f"  yellow  pixel@(24,8)={p} alive={proc.poll() is None}")
    check(is_yellow(p), "yellow phase: top-bar pixel is yellow")

    # red
    wait_until(8.75)
    p = capture("red", hwnd)
    print(f"  red     pixel@(24,8)={p} alive={proc.poll() is None}")
    check(is_red(p), "red phase: top-bar pixel is red")

    # flash: pulsing alpha means a single sample can land in a trough; take the
    # brightest sample across the flash window.
    wait_until(10.05)
    best = (0, 0, 0)
    for i in range(7):
        if i == 0:
            first = capture("flash", hwnd)
            candidate = first
        else:
            time.sleep(0.11)
            candidate = sample_bar_pixel()
        if sum(candidate) > sum(best):
            best = candidate
    print(f"  flash   best pixel@(24,8)={best} alive={proc.poll() is None}")
    check(is_red(best), "flash phase: top-bar pulses full-width red")

    # hidden again
    wait_until(12.90)
    p = capture("done", hwnd)
    print(f"  done    pixel@(24,8)={p} alive={proc.poll() is None}")
    check(not is_red(p) and not is_green(p), "done phase: overlay bar hidden (no green/red bar pixel)")

    # self-quit through the tray quit path (scheduled by the test hook)
    deadline = time.monotonic() + 9
    while proc.poll() is None and time.monotonic() < deadline:
        time.sleep(0.1)
    if proc.poll() is None:
        print("FAIL: process did not quit itself in time, terminating tree")
        failures.append("app did not exit through quit path")
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    else:
        print(f"  exit code: {proc.poll()}")
        check(proc.poll() == 0, "app exited cleanly with code 0")

    if failures:
        print(f"\nFAILED: {len(failures)} exe check(s)")
        return 1
    print("\nALL EXE CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
