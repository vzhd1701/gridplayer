"""A cell's list: what it does at its end, and when a video of it fails."""

from types import MappingProxyType

from gridplayer.params.static import ListEndAction, ListFailAction
from gridplayer.utils import later
from gridplayer.utils.command_helpers import AND

LISTS_ACTIONS = MappingProxyType(
    {
        "lists.manage": {
            "title": later.translate("Actions", "List…"),
            "icon": "list",
            "func": "lists.manage",
            "show_if": "lists.can_manage",
        },
        "lists.leave": {
            "title": later.translate("Actions", "Leave the List"),
            "icon": "empty",
            "func": ("active_block.do", "navigation.leave_list"),
            "show_if": "lists.active_has_list",
        },
        "lists.at_end.start_over": {
            "title": later.translate("Lists", "Start Over"),
            "icon": "loop-dir",
            "func": (
                "active_block.do",
                "navigation.set_list_end_action",
                ListEndAction.START_OVER,
            ),
            "check_if": (
                "active_block.has_param",
                "list_end_action",
                ListEndAction.START_OVER,
            ),
            "is_choice": True,
            "show_if": "lists.active_has_list",
        },
        "lists.at_end.start_over.all": {
            "title": later.translate("Lists", "Start Over"),
            "icon": "loop-dir",
            "func": (
                "video_blocks.do",
                "navigation.set_list_end_action",
                ListEndAction.START_OVER,
            ),
            "show_if": "lists.any_has_list",
        },
        "lists.at_end.pause": {
            "title": later.translate("Lists", "Pause At Start"),
            "icon": "pause",
            "func": (
                "active_block.do",
                "navigation.set_list_end_action",
                ListEndAction.PAUSE,
            ),
            "check_if": (
                "active_block.has_param",
                "list_end_action",
                ListEndAction.PAUSE,
            ),
            "is_choice": True,
            "show_if": "lists.active_has_list",
        },
        "lists.at_end.pause.all": {
            "title": later.translate("Lists", "Pause At Start"),
            "icon": "pause",
            "func": (
                "video_blocks.do",
                "navigation.set_list_end_action",
                ListEndAction.PAUSE,
            ),
            "show_if": "lists.any_has_list",
        },
        "lists.at_end.stop": {
            "title": later.translate("Lists", "Stop"),
            "icon": "stop",
            "func": (
                "active_block.do",
                "navigation.set_list_end_action",
                ListEndAction.STOP,
            ),
            "check_if": (
                "active_block.has_param",
                "list_end_action",
                ListEndAction.STOP,
            ),
            "is_choice": True,
            "show_if": "lists.active_has_list",
        },
        "lists.at_end.stop.all": {
            "title": later.translate("Lists", "Stop"),
            "icon": "stop",
            "func": (
                "video_blocks.do",
                "navigation.set_list_end_action",
                ListEndAction.STOP,
            ),
            "show_if": "lists.any_has_list",
        },
        "lists.at_end.close": {
            "title": later.translate("Lists", "Close"),
            "icon": "close",
            "func": (
                "active_block.do",
                "navigation.set_list_end_action",
                ListEndAction.CLOSE,
            ),
            "check_if": (
                "active_block.has_param",
                "list_end_action",
                ListEndAction.CLOSE,
            ),
            "is_choice": True,
            "show_if": "lists.active_has_list",
        },
        "lists.at_end.close.all": {
            "title": later.translate("Lists", "Close"),
            "icon": "close",
            "func": (
                "video_blocks.do",
                "navigation.set_list_end_action",
                ListEndAction.CLOSE,
            ),
            "show_if": "lists.any_has_list",
        },
        "lists.when_video_fails.show_error": {
            "title": later.translate("When Video Fails", "Show Error"),
            "icon": "error",
            "func": (
                "active_block.do",
                "recovery.set_fail_action",
                ListFailAction.SHOW_ERROR,
            ),
            "check_if": (
                "active_block.has_param",
                "list_fail_action",
                ListFailAction.SHOW_ERROR,
            ),
            "is_choice": True,
            "show_if": "lists.active_has_list",
        },
        "lists.when_video_fails.show_error.all": {
            "title": later.translate("When Video Fails", "Show Error"),
            "icon": "error",
            "func": (
                "video_blocks.do",
                "recovery.set_fail_action",
                ListFailAction.SHOW_ERROR,
            ),
            "show_if": "lists.any_has_list",
        },
        "lists.when_video_fails.play_next": {
            "title": later.translate("When Video Fails", "Play Next"),
            "icon": "next-video-file",
            "func": (
                "active_block.do",
                "recovery.set_fail_action",
                ListFailAction.PLAY_NEXT,
            ),
            "check_if": (
                "active_block.has_param",
                "list_fail_action",
                ListFailAction.PLAY_NEXT,
            ),
            "is_choice": True,
            "show_if": "lists.active_has_list",
        },
        "lists.when_video_fails.play_next.all": {
            "title": later.translate("When Video Fails", "Play Next"),
            "icon": "next-video-file",
            "func": (
                "video_blocks.do",
                "recovery.set_fail_action",
                ListFailAction.PLAY_NEXT,
            ),
            "show_if": "lists.any_has_list",
        },
        "lists.when_video_fails.wait": {
            "title": later.fill(
                "{}: %v", later.translate("When Video Fails", "Next After")
            ),
            "keymap_title": later.translate("When Video Fails", "Set Next After"),
            "icon": "empty",
            "func": ("active_block.do", "recovery.fail_wait_dialog"),
            "value_getter": ("active_block.ask", "recovery.get_fail_wait"),
            "show_if": AND(
                "lists.active_has_list",
                (
                    "active_block.has_param",
                    "list_fail_action",
                    ListFailAction.PLAY_NEXT,
                ),
            ),
        },
        "lists.when_video_fails.wait.all": {
            "title": later.translate("When Video Fails", "Set Next After"),
            "icon": "empty",
            "func": "video_blocks.ask_list_fail_wait",
            "show_if": "lists.any_has_list",
        },
        "lists.in_playlist": {
            "title": later.translate("Actions", "Lists in Playlist…"),
            "icon": "list",
            "func": "lists.in_playlist",
        },
    }
)
