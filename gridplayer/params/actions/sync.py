"""Keeping videos together: seeks, offsets, zoom, pause and speed."""

from types import MappingProxyType

from gridplayer.params.static import SeekSyncMode
from gridplayer.utils.qt import translate

SYNC_ACTIONS = MappingProxyType(
    {
        "Seek Others (Percent)": {
            "title": translate("Actions", "Sync By Percent"),
            "icon": "seek-sync-percent",
            "func": ("active", "sync_others_percent"),
            "show_if": "is_active_seekable",
        },
        "Seek Others (Timecode)": {
            "title": translate("Actions", "Sync By Timecode"),
            "icon": "seek-sync-time",
            "func": ("active", "sync_others_time"),
            "show_if": "is_active_seekable",
        },
        "Sync Others (Zoom and Position)": {
            "title": translate("Actions", "Zoom and Position"),
            "icon": "zoom",
            "func": ("active", "view.sync_others"),
            "show_if": "is_active_has_video",
        },
        "Offset: %v": {
            "title": "{}: %v".format(translate("Actions", "Offset")),
            "keymap_title": translate("Actions", "Set Sync Offset"),
            "icon": "empty",
            "func": ("active", "sync.offset_dialog"),
            "value_getter": ("active", "sync.get_offset"),
            "show_if": "is_active_seekable",
        },
        "Offset +1 Frame": {
            #: in the Sync Offset menu: the video a frame on, the others staying
            "title": translate("Actions", "+1 Frame"),
            "keymap_title": translate("Actions", "Sync Offset +1 Frame"),
            "icon": "empty",
            "func": ("active", "sync.shift_offset_frames", 1),
            "show_if": "is_active_seekable",
        },
        "Offset -1 Frame": {
            #: in the Sync Offset menu: the video a frame back, the others staying
            "title": translate("Actions", "-1 Frame"),
            "keymap_title": translate("Actions", "Sync Offset -1 Frame"),
            "icon": "empty",
            "func": ("active", "sync.shift_offset_frames", -1),
            "show_if": "is_active_seekable",
        },
        "Offset +0.1 s": {
            #: in the Sync Offset menu; "s" is short for seconds
            "title": translate("Actions", "+0.1 s"),
            "keymap_title": translate("Actions", "Sync Offset +0.1 s"),
            "icon": "empty",
            "func": ("active", "sync.shift_offset", 100),
            "show_if": "is_active_seekable",
        },
        "Offset -0.1 s": {
            #: in the Sync Offset menu; "s" is short for seconds
            "title": translate("Actions", "-0.1 s"),
            "keymap_title": translate("Actions", "Sync Offset -0.1 s"),
            "icon": "empty",
            "func": ("active", "sync.shift_offset", -100),
            "show_if": "is_active_seekable",
        },
        "Offset +1 s": {
            #: in the Sync Offset menu; "s" is short for seconds
            "title": translate("Actions", "+1 s"),
            "keymap_title": translate("Actions", "Sync Offset +1 s"),
            "icon": "empty",
            "func": ("active", "sync.shift_offset", 1000),
            "show_if": "is_active_seekable",
        },
        "Offset -1 s": {
            #: in the Sync Offset menu; "s" is short for seconds
            "title": translate("Actions", "-1 s"),
            "keymap_title": translate("Actions", "Sync Offset -1 s"),
            "icon": "empty",
            "func": ("active", "sync.shift_offset", -1000),
            "show_if": "is_active_seekable",
        },
        "Offset Reset": {
            "title": translate("Actions", "Reset"),
            "keymap_title": translate("Actions", "Reset Sync Offset"),
            "icon": "empty",
            "func": ("active", "sync.reset_offset"),
            "show_if": "is_active_seekable",
        },
        "Seek Sync (Disabled)": {
            "title": translate("Seek Sync", "Disabled"),
            "icon": "empty",
            "func": ("set_seek_sync_mode", SeekSyncMode.DISABLED),
            "check_if": ("is_seek_sync_mode_set_to", SeekSyncMode.DISABLED),
            "is_choice": True,
        },
        "Seek Sync (Percent)": {
            "title": translate("Seek Sync", "Sync By Percent"),
            "icon": "seek-sync-percent",
            "func": ("set_seek_sync_mode", SeekSyncMode.PERCENT),
            "check_if": ("is_seek_sync_mode_set_to", SeekSyncMode.PERCENT),
            "is_choice": True,
        },
        "Seek Sync (Timecode)": {
            "title": translate("Seek Sync", "Sync By Timecode"),
            "icon": "seek-sync-time",
            "func": ("set_seek_sync_mode", SeekSyncMode.TIMECODE),
            "check_if": ("is_seek_sync_mode_set_to", SeekSyncMode.TIMECODE),
            "is_choice": True,
        },
        "Line Up Here": {
            #: in the Sync menu: what every video shows now is the same moment
            "title": translate("Sync", "Line Up Here"),
            "icon": "sync-line-up",
            "func": "line_up_offsets",
            "enable_if": "is_line_up_possible",
        },
        "Clear Offsets": {
            "title": translate("Sync", "Clear Sync Offsets"),
            "icon": "sync-clear-offsets",
            "func": "clear_offsets",
            "enable_if": "has_offsets",
        },
        "Sync Zoom and Position": {
            "title": translate("Sync", "Zoom and Position"),
            "icon": "zoom",
            "func": "toggle_view_sync",
            "check_if": "is_view_sync",
        },
        "Sync Play / Pause": {
            # as in the Parameters window's Jump card
            "title": translate("Video Parameters", "Play / Pause"),
            "icon": "play-pause",
            "func": "toggle_pause_sync",
            "check_if": "is_pause_sync",
        },
        "Sync Speed": {
            "title": translate("Sync", "Speed"),
            "icon": "speed",
            "func": "toggle_rate_sync",
            "check_if": "is_rate_sync",
        },
    }
)
