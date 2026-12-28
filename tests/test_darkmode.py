from types import SimpleNamespace

import pytest
from PyQt6.QtCore import Qt

from gridplayer.params import theme
from gridplayer.params.static import ColorScheme
from gridplayer.settings import Settings
from gridplayer.utils.theme import darkmode


@pytest.mark.parametrize(
    ("scheme", "is_system_dark", "is_dark"),
    [
        (ColorScheme.LIGHT, True, False),
        (ColorScheme.DARK, False, True),
        (ColorScheme.SYSTEM, True, True),
        (ColorScheme.SYSTEM, False, False),
    ],
    ids=[
        "light_setting_ignores_system",
        "dark_setting_ignores_system",
        "system_follows_dark_os",
        "system_follows_light_os",
    ],
)
def test_is_dark_mode(monkeypatch, scheme, is_system_dark, is_dark):
    Settings().set("player/color_scheme", scheme)
    monkeypatch.setattr(darkmode, "is_system_dark_mode", lambda: is_system_dark)

    assert darkmode.is_dark_mode() is is_dark


@pytest.mark.parametrize(
    ("scheme", "applied"),
    [(ColorScheme.DARK, []), (ColorScheme.SYSTEM, [True])],
    ids=["skipped_when_manual", "applies_when_system"],
)
def test_on_system_theme_changed(monkeypatch, scheme, applied):
    called = []
    Settings().set("player/color_scheme", scheme)
    monkeypatch.setattr(theme, "apply_theme", lambda app=None: called.append(True))

    theme.on_system_theme_changed()

    assert called == applied


def test_system_asked_once_until_the_theme_is_applied_again(monkeypatch):
    asked = []

    def color_scheme():
        asked.append(True)
        return Qt.ColorScheme.Dark

    Settings().set("player/color_scheme", ColorScheme.SYSTEM)
    monkeypatch.setattr(darkmode.env, "IS_LINUX", False)
    hints = SimpleNamespace(colorScheme=color_scheme)
    monkeypatch.setattr(
        darkmode, "QGuiApplication", SimpleNamespace(styleHints=lambda: hints)
    )
    # nothing to put the theme on: only what it asks again
    monkeypatch.setattr(theme.QApplication, "instance", lambda: None)
    darkmode.is_system_dark_mode.cache_clear()

    try:
        assert darkmode.is_dark_mode() is True
        assert darkmode.is_dark_mode() is True
        assert len(asked) == 1

        theme.apply_theme()

        assert darkmode.is_dark_mode() is True
        assert len(asked) == 2
    finally:
        darkmode.is_system_dark_mode.cache_clear()


@pytest.mark.parametrize(
    ("qt_says", "dark"),
    [
        (Qt.ColorScheme.Dark, True),
        (Qt.ColorScheme.Light, False),
        # high contrast, or nothing known
        (Qt.ColorScheme.Unknown, False),
    ],
)
def test_windows_and_macos_system_scheme_is_qts(monkeypatch, qt_says, dark):
    monkeypatch.setattr(darkmode.env, "IS_LINUX", False)
    hints = SimpleNamespace(colorScheme=lambda: qt_says)
    monkeypatch.setattr(
        darkmode, "QGuiApplication", SimpleNamespace(styleHints=lambda: hints)
    )
    darkmode.is_system_dark_mode.cache_clear()

    try:
        assert darkmode.is_system_dark_mode() is dark
    finally:
        darkmode.is_system_dark_mode.cache_clear()


@pytest.mark.parametrize(("is_linux", "watched"), [(True, True), (False, False)])
def test_own_watcher_on_linux_alone(monkeypatch, is_linux, watched):
    """Elsewhere init_app hears a switch from Qt's colorSchemeChanged."""

    import gridplayer.utils.theme.darkmode_linux as darkmode_linux

    monkeypatch.setattr(darkmode.env, "IS_LINUX", is_linux)
    monkeypatch.setattr(
        darkmode_linux, "LinuxThemeWatcher", lambda callback, parent: "watcher"
    )

    assert (darkmode.watch_system_theme(lambda: None) == "watcher") is watched
