"""A cell's list: what it does at its end, and when a video of it fails."""

from types import MappingProxyType

from gridplayer.params.static import ListEndAction, ListFailAction
from gridplayer.utils import later
from gridplayer.utils.command_helpers import AND

LISTS_ACTIONS = MappingProxyType(
    {
        "List": {
            "title": later.translate("Actions", "List…"),
            "icon": "list",
            "func": "manage_list",
            "show_if": "is_active_video_set",
        },
        "Leave the List": {
            "title": later.translate("Actions", "Leave the List"),
            "icon": "empty",
            "func": ("active", "navigation.leave_list"),
            "show_if": "is_active_list_cell",
        },
        "List End Start Over": {
            "title": later.translate("Lists", "Start Over"),
            "icon": "loop-dir",
            "func": (
                "active",
                "navigation.set_list_end_action",
                ListEndAction.START_OVER,
            ),
            "check_if": (
                "is_active_param_set_to",
                "list_end_action",
                ListEndAction.START_OVER,
            ),
            "is_choice": True,
            "show_if": "is_active_list_cell",
        },
        "List End Start Over [ALL]": {
            "title": later.translate("Lists", "Start Over"),
            "icon": "loop-dir",
            "func": ("all", "navigation.set_list_end_action", ListEndAction.START_OVER),
            "show_if": "is_any_videos_list_cell",
        },
        "List End Pause": {
            "title": later.translate("Lists", "Pause At Start"),
            "icon": "pause",
            "func": ("active", "navigation.set_list_end_action", ListEndAction.PAUSE),
            "check_if": (
                "is_active_param_set_to",
                "list_end_action",
                ListEndAction.PAUSE,
            ),
            "is_choice": True,
            "show_if": "is_active_list_cell",
        },
        "List End Pause [ALL]": {
            "title": later.translate("Lists", "Pause At Start"),
            "icon": "pause",
            "func": ("all", "navigation.set_list_end_action", ListEndAction.PAUSE),
            "show_if": "is_any_videos_list_cell",
        },
        "List End Stop": {
            "title": later.translate("Lists", "Stop"),
            "icon": "stop",
            "func": ("active", "navigation.set_list_end_action", ListEndAction.STOP),
            "check_if": (
                "is_active_param_set_to",
                "list_end_action",
                ListEndAction.STOP,
            ),
            "is_choice": True,
            "show_if": "is_active_list_cell",
        },
        "List End Stop [ALL]": {
            "title": later.translate("Lists", "Stop"),
            "icon": "stop",
            "func": ("all", "navigation.set_list_end_action", ListEndAction.STOP),
            "show_if": "is_any_videos_list_cell",
        },
        "List End Close": {
            "title": later.translate("Lists", "Close"),
            "icon": "close",
            "func": ("active", "navigation.set_list_end_action", ListEndAction.CLOSE),
            "check_if": (
                "is_active_param_set_to",
                "list_end_action",
                ListEndAction.CLOSE,
            ),
            "is_choice": True,
            "show_if": "is_active_list_cell",
        },
        "List End Close [ALL]": {
            "title": later.translate("Lists", "Close"),
            "icon": "close",
            "func": ("all", "navigation.set_list_end_action", ListEndAction.CLOSE),
            "show_if": "is_any_videos_list_cell",
        },
        "When Video Fails Show Error": {
            "title": later.translate("When Video Fails", "Show Error"),
            "icon": "error",
            "func": ("active", "recovery.set_fail_action", ListFailAction.SHOW_ERROR),
            "check_if": (
                "is_active_param_set_to",
                "list_fail_action",
                ListFailAction.SHOW_ERROR,
            ),
            "is_choice": True,
            "show_if": "is_active_list_cell",
        },
        "When Video Fails Show Error [ALL]": {
            "title": later.translate("When Video Fails", "Show Error"),
            "icon": "error",
            "func": ("all", "recovery.set_fail_action", ListFailAction.SHOW_ERROR),
            "show_if": "is_any_videos_list_cell",
        },
        "When Video Fails Play Next": {
            "title": later.translate("When Video Fails", "Play Next"),
            "icon": "next-video-file",
            "func": ("active", "recovery.set_fail_action", ListFailAction.PLAY_NEXT),
            "check_if": (
                "is_active_param_set_to",
                "list_fail_action",
                ListFailAction.PLAY_NEXT,
            ),
            "is_choice": True,
            "show_if": "is_active_list_cell",
        },
        "When Video Fails Play Next [ALL]": {
            "title": later.translate("When Video Fails", "Play Next"),
            "icon": "next-video-file",
            "func": ("all", "recovery.set_fail_action", ListFailAction.PLAY_NEXT),
            "show_if": "is_any_videos_list_cell",
        },
        "When Video Fails Next After: %v": {
            "title": later.fill(
                "{}: %v", later.translate("When Video Fails", "Next After")
            ),
            "keymap_title": later.translate("When Video Fails", "Set Next After"),
            "icon": "empty",
            "func": ("active", "recovery.fail_wait_dialog"),
            "value_getter": ("active", "recovery.get_fail_wait"),
            "show_if": AND(
                "is_active_list_cell",
                (
                    "is_active_param_set_to",
                    "list_fail_action",
                    ListFailAction.PLAY_NEXT,
                ),
            ),
        },
        "When Video Fails Next After [ALL]": {
            "title": later.translate("When Video Fails", "Set Next After"),
            "icon": "empty",
            "func": "all_set_list_fail_wait",
            "show_if": "is_any_videos_list_cell",
        },
        "Lists in Playlist": {
            "title": later.translate("Actions", "Lists in Playlist…"),
            "icon": "list",
            "func": "lists_in_playlist",
        },
    }
)
