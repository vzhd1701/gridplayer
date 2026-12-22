"""The window and the program."""

from types import MappingProxyType

from gridplayer.utils import later

PROGRAM_ACTIONS = MappingProxyType(
    {
        "Fullscreen": {
            "title": later.translate("Actions", "Fullscreen"),
            "key": "F",
            "icon": "fullscreen",
            "func": "fullscreen",
            "check_if": "is_fullscreen",
        },
        "Minimize": {
            "title": later.translate("Actions", "Minimize"),
            "key": "Esc",
            "icon": "minimize",
            "func": "minimize",
        },
        "Settings": {
            "title": later.translate("Actions", "Settings"),
            "key": "F6",
            "icon": "settings",
            "func": "settings",
        },
        "About": {
            "title": later.translate("Actions", "About"),
            "key": "F1",
            "icon": "about",
            "func": "about",
        },
        "Quit": {
            "title": later.translate("Actions", "Quit"),
            "key": "Q",
            "icon": "quit",
            "func": "quit",
        },
        "Next Active": {
            "title": "Next Active",
            "key": "Tab",
            "func": "next_active",
        },
        "Previous Active": {
            "title": "Previous Active",
            "key": "Shift+Tab",
            "func": "previous_active",
        },
    }
)
