"""Playing, pausing and stopping, the speed, and what comes when a video ends."""

from types import MappingProxyType

from gridplayer.params.settings_fields import choices
from gridplayer.params.static import PICTURE_TIMES_SEC, PLAY_TIMES_SEC, VideoEndAction
from gridplayer.utils import later
from gridplayer.utils.command_helpers import AND, NOT

# the Show Pictures For menu's items, by their ids
PICTURE_TIME_ITEMS = tuple(
    (
        "playback.picture_time." + (f"{seconds}_s" if seconds else "keep_showing"),
        seconds,
    )
    for seconds in PICTURE_TIMES_SEC
)

# and the Play Each Video For menu's
PLAY_TIME_ITEMS = tuple(
    (
        "playback.play_time." + (f"{seconds}_s" if seconds else "whole_video"),
        seconds,
    )
    for seconds in PLAY_TIMES_SEC
)

PLAYBACK_ACTIONS = MappingProxyType(
    {
        "playback.play_pause": {
            "title": (
                later.translate("Actions", "Play"),
                later.translate("Actions", "Pause"),
            ),
            "keys": ["Ctrl+Space", "Click"],
            "icon": ("play", "pause"),
            "toggle": ("active_block.has_param", "is_paused", False),
            "func": ("active_block.do", "play_pause"),
            "show_if": "active_block.is_pausable",
        },
        "playback.play_pause.all": {
            "title": later.translate("Actions", "Play / Pause"),
            # most keyboards' play / pause key comes as Media Play
            "keys": ["Space", "Media Play", "Toggle Media Play/Pause"],
            "icon": "play-pause",
            "func": "video_blocks.play_pause",
            "show_if": "video_blocks.any_is_playable",
        },
        "playback.play.all": {
            "title": later.translate("Actions", "Play"),
            "icon": "play",
            "func": "video_blocks.play",
            "show_if": "video_blocks.any_is_playable",
        },
        "playback.pause.all": {
            "title": later.translate("Actions", "Pause"),
            "key": "Media Pause",
            "icon": "pause",
            "func": "video_blocks.pause",
            "show_if": "video_blocks.any_is_initialized",
        },
        "playback.stop": {
            "title": later.translate("Actions", "Stop"),
            "icon": "stop",
            "func": ("active_block.do", "stop_playback"),
            "show_if": "active_block.is_stoppable",
        },
        "playback.stop.all": {
            "title": later.translate("Actions", "Stop"),
            "key": "Media Stop",
            "icon": "stop",
            "func": ("video_blocks.do", "stop_playback"),
            "show_if": "video_blocks.any_is_stoppable",
        },
        "playback.when_finished.loop_file": {
            "title": later.translate("When Finished", "Loop This File"),
            "icon": "loop-single",
            "func": ("active_block.do", "ending.set_action", VideoEndAction.LOOP_FILE),
            "check_if": (
                "active_block.has_param",
                "end_action",
                VideoEndAction.LOOP_FILE,
            ),
            "is_choice": True,
            "show_if": AND("active_block.is_playable", NOT("active_block.is_live")),
        },
        "playback.when_finished.loop_file.all": {
            "title": later.translate("When Finished", "Loop This File"),
            "icon": "loop-single",
            "func": ("video_blocks.do", "ending.set_action", VideoEndAction.LOOP_FILE),
            "show_if": "video_blocks.any_is_playable_not_live",
        },
        "playback.when_finished.next_file": {
            "title": later.translate("When Finished", "Play Next File"),
            "icon": "next-video-file",
            "func": ("active_block.do", "ending.set_action", VideoEndAction.NEXT_FILE),
            "check_if": (
                "active_block.has_param",
                "end_action",
                VideoEndAction.NEXT_FILE,
            ),
            "is_choice": True,
            "show_if": "active_block.is_navigable",
        },
        "playback.when_finished.next_file.all": {
            "title": later.translate("When Finished", "Play Next File"),
            "icon": "next-video-file",
            "func": ("video_blocks.do", "ending.set_action", VideoEndAction.NEXT_FILE),
            "show_if": "video_blocks.any_is_navigable",
        },
        "playback.when_finished.previous_file": {
            "title": later.translate("When Finished", "Play Previous File"),
            "icon": "previous-video-file",
            "func": (
                "active_block.do",
                "ending.set_action",
                VideoEndAction.PREVIOUS_FILE,
            ),
            "check_if": (
                "active_block.has_param",
                "end_action",
                VideoEndAction.PREVIOUS_FILE,
            ),
            "is_choice": True,
            "show_if": "active_block.is_navigable",
        },
        "playback.when_finished.previous_file.all": {
            "title": later.translate("When Finished", "Play Previous File"),
            "icon": "previous-video-file",
            "func": (
                "video_blocks.do",
                "ending.set_action",
                VideoEndAction.PREVIOUS_FILE,
            ),
            "show_if": "video_blocks.any_is_navigable",
        },
        "playback.when_finished.random_file": {
            "title": later.translate("When Finished", "Play Random File"),
            "icon": "loop-dir-shuffle",
            "func": (
                "active_block.do",
                "ending.set_action",
                VideoEndAction.SHUFFLE_FILE,
            ),
            "check_if": (
                "active_block.has_param",
                "end_action",
                VideoEndAction.SHUFFLE_FILE,
            ),
            "is_choice": True,
            "show_if": "active_block.is_navigable",
        },
        "playback.when_finished.random_file.all": {
            "title": later.translate("When Finished", "Play Random File"),
            "icon": "loop-dir-shuffle",
            "func": (
                "video_blocks.do",
                "ending.set_action",
                VideoEndAction.SHUFFLE_FILE,
            ),
            "show_if": "video_blocks.any_is_navigable",
        },
        **{
            name: {
                "title": later.choice(choices.picture_times, seconds),
                "icon": "empty",
                "show_if": "active_block.is_still",
                "func": ("active_block.do", "still.set_time", seconds),
                "check_if": ("active_block.has_param", "picture_time_sec", seconds),
                "is_choice": True,
            }
            for name, seconds in PICTURE_TIME_ITEMS
        },
        **{
            f"{name}.all": {
                "title": later.choice(choices.picture_times, seconds),
                "icon": "empty",
                "show_if": "video_blocks.any_is_still",
                "func": ("video_blocks.do", "still.set_time", seconds),
                "check_if": (
                    "video_blocks.all_have_param",
                    "picture_time_sec",
                    seconds,
                ),
                "is_choice": True,
            }
            for name, seconds in PICTURE_TIME_ITEMS
        },
        "playback.picture_time.other": {
            "title": later.translate("Show Pictures For", "Other…"),
            "keymap_title": later.translate("Show Pictures For", "Set Time"),
            "icon": "empty",
            "show_if": "active_block.is_still",
            "func": ("active_block.do", "still.time_dialog"),
            "check_if": ("active_block.ask", "still.is_time_other"),
            "is_choice": True,
        },
        "playback.picture_time.other.all": {
            "title": later.translate("Show Pictures For", "Other…"),
            "keymap_title": later.translate("Show Pictures For", "Set Time"),
            "icon": "empty",
            "show_if": "video_blocks.any_is_still",
            "func": "video_blocks.ask_picture_time",
        },
        **{
            name: {
                "title": later.choice(choices.play_times, seconds),
                "icon": "empty",
                "show_if": "active_block.is_navigable",
                "func": ("active_block.do", "rotation.set_time", seconds),
                "check_if": ("active_block.has_param", "play_time_sec", seconds),
                "is_choice": True,
            }
            for name, seconds in PLAY_TIME_ITEMS
        },
        **{
            f"{name}.all": {
                "title": later.choice(choices.play_times, seconds),
                "icon": "empty",
                "show_if": "video_blocks.any_is_navigable",
                "func": ("video_blocks.do", "rotation.set_time", seconds),
                "check_if": ("video_blocks.all_have_param", "play_time_sec", seconds),
                "is_choice": True,
            }
            for name, seconds in PLAY_TIME_ITEMS
        },
        "playback.play_time.other": {
            "title": later.translate("Play Time", "Other…"),
            "keymap_title": later.translate("Play Time", "Set Time"),
            "icon": "empty",
            "show_if": "active_block.is_navigable",
            "func": ("active_block.do", "rotation.time_dialog"),
            "check_if": ("active_block.ask", "rotation.is_time_other"),
            "is_choice": True,
        },
        "playback.play_time.other.all": {
            "title": later.translate("Play Time", "Other…"),
            "keymap_title": later.translate("Play Time", "Set Time"),
            "icon": "empty",
            "show_if": "video_blocks.any_is_navigable",
            "func": "video_blocks.ask_play_time",
        },
        "playback.when_finished.pause": {
            "title": later.translate("When Finished", "Pause At Start"),
            "icon": "pause",
            "func": ("active_block.do", "ending.set_action", VideoEndAction.PAUSE),
            "check_if": (
                "active_block.has_param",
                "end_action",
                VideoEndAction.PAUSE,
            ),
            "is_choice": True,
            "show_if": AND("active_block.is_playable", NOT("active_block.is_live")),
        },
        "playback.when_finished.pause.all": {
            "title": later.translate("When Finished", "Pause At Start"),
            "icon": "pause",
            "func": ("video_blocks.do", "ending.set_action", VideoEndAction.PAUSE),
            "show_if": "video_blocks.any_is_playable_not_live",
        },
        "playback.when_finished.stop": {
            "title": later.translate("When Finished", "Stop"),
            "icon": "stop",
            "func": ("active_block.do", "ending.set_action", VideoEndAction.STOP),
            "check_if": (
                "active_block.has_param",
                "end_action",
                VideoEndAction.STOP,
            ),
            "is_choice": True,
            "show_if": AND("active_block.is_playable", NOT("active_block.is_live")),
        },
        "playback.when_finished.stop.all": {
            "title": later.translate("When Finished", "Stop"),
            "icon": "stop",
            "func": ("video_blocks.do", "ending.set_action", VideoEndAction.STOP),
            "show_if": "video_blocks.any_is_playable_not_live",
        },
        "playback.when_finished.close": {
            "title": later.translate("When Finished", "Close"),
            "icon": "close",
            "func": ("active_block.do", "ending.set_action", VideoEndAction.CLOSE),
            "check_if": (
                "active_block.has_param",
                "end_action",
                VideoEndAction.CLOSE,
            ),
            "is_choice": True,
            "show_if": AND("active_block.is_playable", NOT("active_block.is_live")),
        },
        "playback.when_finished.close.all": {
            "title": later.translate("When Finished", "Close"),
            "icon": "close",
            "func": ("video_blocks.do", "ending.set_action", VideoEndAction.CLOSE),
            "show_if": "video_blocks.any_is_playable_not_live",
        },
        "playback.speed.up": {
            "title": later.translate("Actions", "Faster"),
            "key": "C",
            "icon": "speed-faster",
            "func": ("active_block.do", "manual_rate", "rate_increase"),
            "show_if": "active_block.is_seekable",
        },
        "playback.speed.up.all": {
            "title": later.translate("Actions", "Faster"),
            "key": "Shift+C",
            "icon": "speed-faster",
            "func": ("video_blocks.do", "rate_increase"),
            "show_if": "video_blocks.any_is_seekable",
        },
        "playback.speed.down": {
            "title": later.translate("Actions", "Slower"),
            "key": "X",
            "icon": "speed-slower",
            "func": ("active_block.do", "manual_rate", "rate_decrease"),
            "show_if": "active_block.is_seekable",
        },
        "playback.speed.down.all": {
            "title": later.translate("Actions", "Slower"),
            "key": "Shift+X",
            "icon": "speed-slower",
            "func": ("video_blocks.do", "rate_decrease"),
            "show_if": "video_blocks.any_is_seekable",
        },
        "playback.speed.reset": {
            "title": later.translate("Actions", "Normal"),
            "key": "Z",
            "icon": "speed-reset",
            "func": ("active_block.do", "manual_rate", "rate_reset"),
            "show_if": "active_block.is_seekable",
        },
        "playback.speed.reset.all": {
            "title": later.translate("Actions", "Normal"),
            "key": "Shift+Z",
            "icon": "speed-reset",
            "func": ("video_blocks.do", "rate_reset"),
            "show_if": "video_blocks.any_is_seekable",
        },
        "playback.pause_background_videos": {
            "title": later.translate(
                "Playlist Settings", "Pause background videos on single mode"
            ),
            "icon": "empty",
            "func": "single_mode.toggle_pause_background_videos",
            "check_if": "single_mode.is_pause_background_videos",
        },
        "playback.pause_when_minimized": {
            "title": later.translate(
                "Playlist Settings", "Pause videos when minimized"
            ),
            "icon": "empty",
            "func": "window_state.toggle_pause_minimized",
            "check_if": "window_state.is_pause_minimized",
        },
    }
)
