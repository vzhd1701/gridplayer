"""The window and the program."""

from types import MappingProxyType

from gridplayer.utils.qt import translate

PROGRAM_ACTIONS = MappingProxyType(
    {
        "Fullscreen": {
            "title": translate("Actions", "Fullscreen"),
            "key": "F",
            "icon": "fullscreen",
            "func": "fullscreen",
            "check_if": "is_fullscreen",
        },
        "Minimize": {
            "title": translate("Actions", "Minimize"),
            "key": "Esc",
            "icon": "minimize",
            "func": "minimize",
        },
        "Settings": {
            "title": translate("Actions", "Settings"),
            "key": "F6",
            "icon": "settings",
            "func": "settings",
        },
        "About": {
            "title": translate("Actions", "About"),
            "key": "F1",
            "icon": "about",
            "func": "about",
        },
        "Quit": {
            "title": translate("Actions", "Quit"),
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
