"""Application bootstrap for the desktop countdown tool."""

from __future__ import annotations

import ctypes
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

from . import theme
from .window import CountdownWindow


def _set_windows_app_id() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CountdownBar.DesktopCountdown.1")
    except Exception:
        pass


def create_application(argv: list[str] | None = None) -> QApplication:
    """Create (or return) the configured QApplication."""
    _set_windows_app_id()

    # Keep fractional scaling (e.g. 125%, 150%) pixel-accurate instead of
    # rounding it, so the 10 px bar stays consistent with the layout.
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    existing = QApplication.instance()
    app = existing if existing is not None else QApplication(list(argv if argv is not None else sys.argv))
    app.setApplicationName("桌面倒计时")
    app.setApplicationDisplayName("桌面倒计时")
    app.setOrganizationName("CountdownBar")
    # Closing the panel hides it to the tray; _quit_app() performs the real
    # shutdown explicitly, so the last-window-closed heuristic must stay off.
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    app.setFont(theme.ui_font(12))
    app.setStyleSheet(
        """
        QToolTip {
            background-color: #1C2520;
            color: #EAF0EB;
            border: 1px solid #34423A;
            padding: 5px 8px;
            font-family: "Microsoft YaHei UI";
            font-size: 12px;
        }
        """
    )
    return app


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    app = create_application(argv)
    window = CountdownWindow()
    window.show()
    return app.exec()
