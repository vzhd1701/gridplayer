"""Keeping videos together: seeks, offsets, zoom, pause and speed."""

from types import MappingProxyType

from gridplayer.params.static import SeekSyncMode
from gridplayer.utils import later

SYNC_ACTIONS = MappingProxyType(
    {
        "sync.seek_others.percent": {
            "title": later.translate("Actions", "Sync By Percent"),
            "icon": "seek-sync-percent",
            "func": ("active", "sync_others_percent"),
            "show_if": "is_active_seekable",
        },
        "sync.seek_others.timecode": {
            "title": later.translate("Actions", "Sync By Timecode"),
            "icon": "seek-sync-time",
            "func": ("active", "sync_others_time"),
            "show_if": "is_active_seekable",
        },
        "sync.view_others": {
            "title": later.translate("Actions", "Zoom and Position"),
            "icon": "zoom",
            "func": ("active", "view.sync_others"),
            "show_if": "is_active_has_video",
        },
        "sync.offset.set": {
            "title": later.fill("{}: %v", later.translate("Actions", "Offset")),
            "keymap_title": later.translate("Actions", "Set Sync Offset"),
            "icon": "empty",
            "func": ("active", "sync.offset_dialog"),
            "value_getter": ("active", "sync.get_offset"),
            "show_if": "is_active_seekable",
        },
        "sync.offset.forward.1_frame": {
            #: in the Sync Offset menu: the video a frame on, the others staying
            "title": later.translate("Actions", "+1 Frame"),
            "keymap_title": later.translate("Actions", "Sync Offset +1 Frame"),
            "icon": "empty",
            "func": ("active", "sync.shift_offset_frames", 1),
            "show_if": "is_active_seekable",
        },
        "sync.offset.back.1_frame": {
            #: in the Sync Offset menu: the video a frame back, the others staying
            "title": later.translate("Actions", "-1 Frame"),
            "keymap_title": later.translate("Actions", "Sync Offset -1 Frame"),
            "icon": "empty",
            "func": ("active", "sync.shift_offset_frames", -1),
            "show_if": "is_active_seekable",
        },
        "sync.offset.forward.100_ms": {
            #: in the Sync Offset menu; "s" is short for seconds
            "title": later.translate("Actions", "+0.1 s"),
            "keymap_title": later.translate("Actions", "Sync Offset +0.1 s"),
            "icon": "empty",
            "func": ("active", "sync.shift_offset", 100),
            "show_if": "is_active_seekable",
        },
        "sync.offset.back.100_ms": {
            #: in the Sync Offset menu; "s" is short for seconds
            "title": later.translate("Actions", "-0.1 s"),
            "keymap_title": later.translate("Actions", "Sync Offset -0.1 s"),
            "icon": "empty",
            "func": ("active", "sync.shift_offset", -100),
            "show_if": "is_active_seekable",
        },
        "sync.offset.forward.1_s": {
            #: in the Sync Offset menu; "s" is short for seconds
            "title": later.translate("Actions", "+1 s"),
            "keymap_title": later.translate("Actions", "Sync Offset +1 s"),
            "icon": "empty",
            "func": ("active", "sync.shift_offset", 1000),
            "show_if": "is_active_seekable",
        },
        "sync.offset.back.1_s": {
            #: in the Sync Offset menu; "s" is short for seconds
            "title": later.translate("Actions", "-1 s"),
            "keymap_title": later.translate("Actions", "Sync Offset -1 s"),
            "icon": "empty",
            "func": ("active", "sync.shift_offset", -1000),
            "show_if": "is_active_seekable",
        },
        "sync.offset.reset": {
            "title": later.translate("Actions", "Reset"),
            "keymap_title": later.translate("Actions", "Reset Sync Offset"),
            "icon": "empty",
            "func": ("active", "sync.reset_offset"),
            "show_if": "is_active_seekable",
        },
        "sync.seek.off": {
            "title": later.translate("Seek Sync", "Disabled"),
            "icon": "empty",
            "func": ("set_seek_sync_mode", SeekSyncMode.DISABLED),
            "check_if": ("is_seek_sync_mode_set_to", SeekSyncMode.DISABLED),
            "is_choice": True,
        },
        "sync.seek.percent": {
            "title": later.translate("Seek Sync", "Sync By Percent"),
            "icon": "seek-sync-percent",
            "func": ("set_seek_sync_mode", SeekSyncMode.PERCENT),
            "check_if": ("is_seek_sync_mode_set_to", SeekSyncMode.PERCENT),
            "is_choice": True,
        },
        "sync.seek.timecode": {
            "title": later.translate("Seek Sync", "Sync By Timecode"),
            "icon": "seek-sync-time",
            "func": ("set_seek_sync_mode", SeekSyncMode.TIMECODE),
            "check_if": ("is_seek_sync_mode_set_to", SeekSyncMode.TIMECODE),
            "is_choice": True,
        },
        "sync.offset.line_up": {
            #: in the Sync menu: what every video shows now is the same moment
            "title": later.translate("Sync", "Line Up Here"),
            "icon": "sync-line-up",
            "func": "line_up_offsets",
            "enable_if": "is_line_up_possible",
        },
        "sync.offset.clear_all": {
            "title": later.translate("Sync", "Clear Sync Offsets"),
            "icon": "sync-clear-offsets",
            "func": "clear_offsets",
            "enable_if": "has_offsets",
        },
        "sync.view": {
            "title": later.translate("Sync", "Zoom and Position"),
            "icon": "zoom",
            "func": "toggle_view_sync",
            "check_if": "is_view_sync",
        },
        "sync.play_pause": {
            # as in the Parameters window's Jump card
            "title": later.translate("Video Parameters", "Play / Pause"),
            "icon": "play-pause",
            "func": "toggle_pause_sync",
            "check_if": "is_pause_sync",
        },
        "sync.speed": {
            "title": later.translate("Sync", "Speed"),
            "icon": "speed",
            "func": "toggle_rate_sync",
            "check_if": "is_rate_sync",
        },
    }
)
