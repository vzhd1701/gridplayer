"""The app's own settings changed in the Settings window reach what goes by
them at once: the window's title, the log, the shortcuts, the recent list, the
screen kept on, the tray's icon and the colours."""

import logging

from PyQt6.QtGui import QPalette
from PyQt6.QtWidgets import QApplication

from gridplayer.params.static import ColorScheme
from gridplayer.settings import Settings
from gridplayer.utils.system.keepawake import KeepAwakeMode

SETTINGS = {
    "player/color_scheme": ColorScheme.DARK,
    "player/tray_icon": False,
    "logging/log_level": logging.WARNING,
}

ACTION = "playback.play_pause"


def _shortcuts(d) -> list[str]:
    return [key.toString() for key in d.managers.actions.by_id[ACTION].shortcuts()]


def _background() -> int:
    return QApplication.palette().color(QPalette.ColorRole.Window).lightness()


def scenario(d):
    d.open(d.media.feature)
    d.wait_for_cell("feature.mkv")
    screensaver = d.managers.screensaver

    d.wait_until(lambda: "feature" in d.player.windowTitle(), "named in the title")
    d.change_setting("player/video_title_in_window", False)
    d.check("no longer", "feature" not in d.player.windowTitle())
    d.change_setting("player/video_title_in_window", True)
    d.check("named again", "feature" in d.player.windowTitle())

    d.change_setting("logging/log_level", logging.INFO)
    d.check("the log's level", logging.getLogger().level == logging.INFO)

    before = _shortcuts(d)
    keymap = Settings().get("player/keymap")
    d.change_setting("player/keymap", type(keymap)({ACTION: ["Ctrl+Alt+J"]}))
    d.check("a new shortcut", _shortcuts(d) == ["Ctrl+Alt+J"], _shortcuts(d))
    d.change_setting("player/keymap", keymap)
    d.check("the old ones again", _shortcuts(d) == before, _shortcuts(d))

    d.check("in the recent list", d.ask("recent_list.has_videos"))
    d.change_setting("player/recent_list_enabled", False)
    d.check("cleared once off", not d.ask("recent_list.has_videos"))

    d.wait_until(
        lambda: screensaver.keepawake.mode is KeepAwakeMode.SCREEN, "the screen kept on"
    )
    d.change_setting("player/inhibit_screensaver", False)
    d.check("left to go off", screensaver.keepawake.mode is KeepAwakeMode.NONE)

    d.change_setting("player/tray_icon", True)
    d.check("an icon in the tray", d.managers.tray._icon is not None)
    d.change_setting("player/tray_icon", False)
    d.check("gone from it", d.managers.tray._icon is None)

    d.check("dark", _background() < 128, _background())
    d.change_setting("player/color_scheme", ColorScheme.LIGHT)
    d.check("light at once", _background() > 128, _background())
