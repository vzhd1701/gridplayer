"""A video as a whole: its file or address, its cell opened, closed or reloaded."""

from types import MappingProxyType

from gridplayer.utils import later

VIDEO_ACTIONS = MappingProxyType(
    {
        "video.track": {
            "title": later.translate("Actions", "Video Track"),
            "icon": "track",
            "show_if": "active_block.is_initialized",
            "menu_generator": "active_block.video_track_menu",
        },
        "video.screenshot": {
            "title": later.translate("Actions", "Take Screenshot"),
            "key": "Alt+S",
            "icon": "screenshot",
            "func": ("active_block.do", "screenshot.take"),
            "show_if": "active_block.has_video",
        },
        "video.screenshot.all": {
            "title": later.translate("Actions", "Take Screenshot"),
            "key": "Shift+Alt+S",
            "icon": "screenshot",
            # quiet: a failure is said on the video's own overlay, not in a
            # warning box per video
            "func": ("video_blocks.do", "screenshot.take", True),
            "show_if": "video_blocks.any_has_video",
        },
        "video.copy_file_name": {
            "title": later.translate("Actions", "Copy File Name"),
            "icon": "copy",
            "func": "locations.copy_active_file_name",
            "show_if": "locations.active_is_file",
        },
        "video.copy_file_path": {
            "title": later.translate("Actions", "Copy File Path"),
            "icon": "copy",
            "func": "locations.copy_active_file_path",
            "show_if": "locations.active_is_file",
        },
        "video.show_in_folder": {
            "title": later.translate("Actions", "Show in Folder"),
            "icon": "show-in-folder",
            "func": "locations.show_active_in_folder",
            "show_if": "locations.active_is_file",
        },
        "video.delete_file": {
            "title": later.translate("Actions", "Delete File"),
            "icon": "trash",
            "func": "delete_file.delete_active",
            "show_if": "delete_file.can_delete_active",
        },
        "video.copy_url": {
            "title": later.translate("Actions", "Copy URL"),
            "icon": "copy",
            "func": "locations.copy_active_url",
            "show_if": "locations.active_is_url",
        },
        "video.copy_url_at_current_time": {
            "title": later.translate("Actions", "Copy URL at Current Time"),
            "icon": "copy-url-time",
            "func": "locations.copy_active_url_at_time",
            "show_if": "locations.active_has_url_at_time",
        },
        "video.copy_paths_and_urls.all": {
            "title": later.translate("Actions", "Copy Paths and URLs"),
            "icon": "copy",
            "func": "locations.copy_all",
        },
        "video.open_in_browser": {
            "title": later.translate("Actions", "Open in Browser"),
            "icon": "open-in-browser",
            "func": "locations.open_active_url",
            "show_if": "locations.active_is_web_url",
        },
        "video.rename": {
            "title": later.translate("Actions", "Rename"),
            "key": "F4",
            "icon": "rename",
            "func": ("active_block.do", "rename"),
            "show_if": "active_block.is_playable",
        },
        "video.duplicate": {
            #: a verb: the video again, in a new cell
            "title": later.translate("Actions", "Duplicate"),
            "key": "Ctrl+D",
            "icon": "duplicate",
            "func": "duplicate.duplicate_active",
            "show_if": "duplicate.can_duplicate_active",
        },
        "video.reload": {
            "title": later.translate("Actions", "Reload"),
            "icon": "reload",
            "key": "F5",
            "func": ("active_block.do", "reload"),
        },
        "video.reload.all": {
            "title": later.translate("Actions", "Reload"),
            "icon": "reload",
            "key": "Shift+F5",
            "func": "video_blocks.reload",
        },
        "video.reopen_closed": {
            "title": later.translate("Actions", "Reopen Last Closed"),
            "key": "Ctrl+Shift+T",
            "icon": "reopen-closed",
            "func": "closed_videos.reopen",
            "enable_if": "closed_videos.has_any",
        },
        "video.recently_closed": {
            # the closes go straight into the Recently Closed menu, so this
            # title is never shown
            "title": later.translate("Actions", "Recently Closed"),
            "icon": "empty",
            "menu_generator": "closed_videos.menu",
            "is_menu_inline": True,
        },
        "video.close": {
            "title": later.translate("Actions", "Close"),
            "keys": ["Ctrl+W", "Ctrl+F4"],
            "icon": "close",
            "func": ("active_block.do", "close"),
        },
        "video.next_active": {
            "title": "Next Active",
            "key": "Tab",
            "func": "active_block.next",
        },
        "video.previous_active": {
            "title": "Previous Active",
            "key": "Shift+Tab",
            "func": "active_block.previous",
        },
    }
)
