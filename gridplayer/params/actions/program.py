"""The window and the program."""

from types import MappingProxyType

from gridplayer.utils import later

PROGRAM_ACTIONS = MappingProxyType(
    {
        "program.fullscreen": {
            "title": later.translate("Actions", "Fullscreen"),
            "key": "F",
            "icon": "fullscreen",
            "func": "window_state.toggle_fullscreen",
            "check_if": "window_state.is_fullscreen",
        },
        "program.minimize": {
            "title": later.translate("Actions", "Minimize"),
            "key": "Esc",
            "icon": "minimize",
            "func": "window_state.minimize",
        },
        "program.settings": {
            "title": later.translate("Actions", "Settings"),
            "key": "F6",
            "icon": "settings",
            "func": "settings.open",
        },
        "program.about": {
            "title": later.translate("Actions", "About"),
            "key": "F1",
            "icon": "about",
            "func": "dialogs.about",
        },
        "program.quit": {
            "title": later.translate("Actions", "Quit"),
            "key": "Q",
            "icon": "quit",
            "func": "window_state.quit",
        },
    }
)
