"""The window and the program."""

from types import MappingProxyType

from gridplayer.utils import later

PROGRAM_ACTIONS = MappingProxyType(
    {
        "program.fullscreen": {
            "title": later.translate("Actions", "Fullscreen"),
            "key": "F",
            "icon": "fullscreen",
            "func": "fullscreen",
            "check_if": "is_fullscreen",
        },
        "program.minimize": {
            "title": later.translate("Actions", "Minimize"),
            "key": "Esc",
            "icon": "minimize",
            "func": "minimize",
        },
        "program.settings": {
            "title": later.translate("Actions", "Settings"),
            "key": "F6",
            "icon": "settings",
            "func": "settings",
        },
        "program.about": {
            "title": later.translate("Actions", "About"),
            "key": "F1",
            "icon": "about",
            "func": "about",
        },
        "program.quit": {
            "title": later.translate("Actions", "Quit"),
            "key": "Q",
            "icon": "quit",
            "func": "quit",
        },
    }
)
