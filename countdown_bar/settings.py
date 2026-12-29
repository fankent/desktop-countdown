"""Persistent preferences stored in a small INI file under %APPDATA%."""

from __future__ import annotations

import os

from PySide6.QtCore import QSettings

ORGANIZATION = "CountdownBar"
APPLICATION = "CountdownBar"


def open_settings(path: str | None = None) -> QSettings:
    """Open user settings.

    ``COUNTDOWNBAR_CONFIG`` or an explicit path can redirect the file, which
    keeps automated tests away from the user's real preferences.
    """
    override = path or os.environ.get("COUNTDOWNBAR_CONFIG")
    if override:
        return QSettings(override, QSettings.Format.IniFormat)
    return QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope, ORGANIZATION, APPLICATION)
