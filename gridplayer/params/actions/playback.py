"""Playing, pausing and stopping, the speed, and what comes when a video ends."""

from types import MappingProxyType

from gridplayer.params.settings_fields import choices
from gridplayer.params.static import PICTURE_TIMES_SEC, VideoEndAction
from gridplayer.utils import later
from gridplayer.utils.command_helpers import AND, NOT

# the Show Pictures For menu's items, by their names in the keymap
_PICTURE_TIME_ITEMS = tuple(
    (f"Show Pictures For {seconds} s", seconds) for seconds in PICTURE_TIMES_SEC
)

PLAYBACK_ACTIONS = MappingProxyType(
    {
        "Play / Pause": {
            "title": (
                later.translate("Actions", "Play"),
                later.translate("Actions", "Pause"),
            ),
            "keys": ["Ctrl+Space", "Click"],
            "icon": ("play", "pause"),
            "toggle": ("is_active_param_set_to", "is_paused", False),
            "func": ("active", "play_pause"),
            "show_if": "is_active_pausable",
        },
        "Play / Pause [ALL]": {
            "title": later.translate("Actions", "Play / Pause"),
            # most keyboards' play / pause key comes as Media Play
            "keys": ["Space", "Media Play", "Toggle Media Play/Pause"],
            "icon": "play-pause",
            "func": "all_play_pause",
            "show_if": "is_any_videos_playable",
        },
        "Play [ALL]": {
            "title": later.translate("Actions", "Play"),
            "icon": "play",
            "func": "all_play",
            "show_if": "is_any_videos_playable",
        },
        "Pause [ALL]": {
            "title": later.translate("Actions", "Pause"),
            "key": "Media Pause",
            "icon": "pause",
            "func": "all_pause",
            "show_if": "is_any_videos_initialized",
        },
        "Stop": {
            "title": later.translate("Actions", "Stop"),
            "icon": "stop",
            "func": ("active", "stop_playback"),
            "show_if": "is_active_stoppable",
        },
        "Stop [ALL]": {
            "title": later.translate("Actions", "Stop"),
            "key": "Media Stop",
            "icon": "stop",
            "func": ("all", "stop_playback"),
            "show_if": "is_any_videos_stoppable",
        },
        "When Finished Loop File": {
            "title": later.translate("When Finished", "Loop This File"),
            "icon": "loop-single",
            "func": ("active", "set_end_action", VideoEndAction.LOOP_FILE),
            "check_if": (
                "is_active_param_set_to",
                "end_action",
                VideoEndAction.LOOP_FILE,
            ),
            "is_choice": True,
            "show_if": AND("is_active_playable", NOT("is_active_live")),
        },
        "When Finished Loop File [ALL]": {
            "title": later.translate("When Finished", "Loop This File"),
            "icon": "loop-single",
            "func": ("all", "set_end_action", VideoEndAction.LOOP_FILE),
            "show_if": "is_any_videos_playable_not_live",
        },
        "When Finished Next": {
            "title": later.translate("When Finished", "Play Next File"),
            "icon": "next-video-file",
            "func": ("active", "set_end_action", VideoEndAction.NEXT_FILE),
            "check_if": (
                "is_active_param_set_to",
                "end_action",
                VideoEndAction.NEXT_FILE,
            ),
            "is_choice": True,
            "show_if": "is_active_navigable",
        },
        "When Finished Next [ALL]": {
            "title": later.translate("When Finished", "Play Next File"),
            "icon": "next-video-file",
            "func": ("all", "set_end_action", VideoEndAction.NEXT_FILE),
            "show_if": "is_any_videos_navigable",
        },
        "When Finished Previous": {
            "title": later.translate("When Finished", "Play Previous File"),
            "icon": "previous-video-file",
            "func": ("active", "set_end_action", VideoEndAction.PREVIOUS_FILE),
            "check_if": (
                "is_active_param_set_to",
                "end_action",
                VideoEndAction.PREVIOUS_FILE,
            ),
            "is_choice": True,
            "show_if": "is_active_navigable",
        },
        "When Finished Previous [ALL]": {
            "title": later.translate("When Finished", "Play Previous File"),
            "icon": "previous-video-file",
            "func": ("all", "set_end_action", VideoEndAction.PREVIOUS_FILE),
            "show_if": "is_any_videos_navigable",
        },
        "When Finished Shuffle": {
            "title": later.translate("When Finished", "Play Random File"),
            "icon": "loop-dir-shuffle",
            "func": ("active", "set_end_action", VideoEndAction.SHUFFLE_FILE),
            "check_if": (
                "is_active_param_set_to",
                "end_action",
                VideoEndAction.SHUFFLE_FILE,
            ),
            "is_choice": True,
            "show_if": "is_active_navigable",
        },
        "When Finished Shuffle [ALL]": {
            "title": later.translate("When Finished", "Play Random File"),
            "icon": "loop-dir-shuffle",
            "func": ("all", "set_end_action", VideoEndAction.SHUFFLE_FILE),
            "show_if": "is_any_videos_navigable",
        },
        **{
            name: {
                "title": later.choice(choices.picture_times, seconds),
                "icon": "empty",
                "show_if": "is_active_still",
                "func": ("active", "still.set_time", seconds),
                "check_if": ("is_active_param_set_to", "picture_time_sec", seconds),
                "is_choice": True,
            }
            for name, seconds in _PICTURE_TIME_ITEMS
        },
        **{
            f"{name} [ALL]": {
                "title": later.choice(choices.picture_times, seconds),
                "icon": "empty",
                "show_if": "is_any_videos_still",
                "func": ("all", "still.set_time", seconds),
                "check_if": (
                    "is_all_videos_param_set_to",
                    "picture_time_sec",
                    seconds,
                ),
                "is_choice": True,
            }
            for name, seconds in _PICTURE_TIME_ITEMS
        },
        "Show Pictures For Other": {
            "title": later.translate("Show Pictures For", "Other…"),
            "keymap_title": later.translate("Show Pictures For", "Set Time"),
            "icon": "empty",
            "show_if": "is_active_still",
            "func": ("active", "still.time_dialog"),
            "check_if": ("active", "still.is_time_other"),
            "is_choice": True,
        },
        "Show Pictures For Other [ALL]": {
            "title": later.translate("Show Pictures For", "Other…"),
            "keymap_title": later.translate("Show Pictures For", "Set Time"),
            "icon": "empty",
            "show_if": "is_any_videos_still",
            "func": "all_set_picture_time",
        },
        "When Finished Pause": {
            "title": later.translate("When Finished", "Pause At Start"),
            "icon": "pause",
            "func": ("active", "set_end_action", VideoEndAction.PAUSE),
            "check_if": (
                "is_active_param_set_to",
                "end_action",
                VideoEndAction.PAUSE,
            ),
            "is_choice": True,
            "show_if": AND("is_active_playable", NOT("is_active_live")),
        },
        "When Finished Pause [ALL]": {
            "title": later.translate("When Finished", "Pause At Start"),
            "icon": "pause",
            "func": ("all", "set_end_action", VideoEndAction.PAUSE),
            "show_if": "is_any_videos_playable_not_live",
        },
        "When Finished Stop": {
            "title": later.translate("When Finished", "Stop"),
            "icon": "stop",
            "func": ("active", "set_end_action", VideoEndAction.STOP),
            "check_if": (
                "is_active_param_set_to",
                "end_action",
                VideoEndAction.STOP,
            ),
            "is_choice": True,
            "show_if": AND("is_active_playable", NOT("is_active_live")),
        },
        "When Finished Stop [ALL]": {
            "title": later.translate("When Finished", "Stop"),
            "icon": "stop",
            "func": ("all", "set_end_action", VideoEndAction.STOP),
            "show_if": "is_any_videos_playable_not_live",
        },
        "When Finished Close": {
            "title": later.translate("When Finished", "Close"),
            "icon": "close",
            "func": ("active", "set_end_action", VideoEndAction.CLOSE),
            "check_if": (
                "is_active_param_set_to",
                "end_action",
                VideoEndAction.CLOSE,
            ),
            "is_choice": True,
            "show_if": AND("is_active_playable", NOT("is_active_live")),
        },
        "When Finished Close [ALL]": {
            "title": later.translate("When Finished", "Close"),
            "icon": "close",
            "func": ("all", "set_end_action", VideoEndAction.CLOSE),
            "show_if": "is_any_videos_playable_not_live",
        },
        "Faster": {
            "title": later.translate("Actions", "Faster"),
            "key": "C",
            "icon": "speed-faster",
            "func": ("active", "manual_rate", "rate_increase"),
            "show_if": "is_active_seekable",
        },
        "Faster [ALL]": {
            "title": later.translate("Actions", "Faster"),
            "key": "Shift+C",
            "icon": "speed-faster",
            "func": ("all", "rate_increase"),
            "show_if": "is_any_videos_seekable",
        },
        "Slower": {
            "title": later.translate("Actions", "Slower"),
            "key": "X",
            "icon": "speed-slower",
            "func": ("active", "manual_rate", "rate_decrease"),
            "show_if": "is_active_seekable",
        },
        "Slower [ALL]": {
            "title": later.translate("Actions", "Slower"),
            "key": "Shift+X",
            "icon": "speed-slower",
            "func": ("all", "rate_decrease"),
            "show_if": "is_any_videos_seekable",
        },
        "Normal": {
            "title": later.translate("Actions", "Normal"),
            "key": "Z",
            "icon": "speed-reset",
            "func": ("active", "manual_rate", "rate_reset"),
            "show_if": "is_active_seekable",
        },
        "Normal [ALL]": {
            "title": later.translate("Actions", "Normal"),
            "key": "Shift+Z",
            "icon": "speed-reset",
            "func": ("all", "rate_reset"),
            "show_if": "is_any_videos_seekable",
        },
        "Pause Background Videos": {
            "title": later.translate(
                "Playlist Settings", "Pause background videos on single mode"
            ),
            "icon": "empty",
            "func": "toggle_pause_background_videos",
            "check_if": "is_pause_background_videos",
        },
        "Pause When Minimized": {
            "title": later.translate(
                "Playlist Settings", "Pause videos when minimized"
            ),
            "icon": "empty",
            "func": "toggle_pause_minimized",
            "check_if": "is_pause_minimized",
        },
    }
)
