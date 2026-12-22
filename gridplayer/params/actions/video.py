"""A video as a whole: its file or address, its cell opened, closed or reloaded."""

from types import MappingProxyType

from gridplayer.utils import later

VIDEO_ACTIONS = MappingProxyType(
    {
        "Take Screenshot": {
            "title": later.translate("Actions", "Take Screenshot"),
            "key": "Alt+S",
            "icon": "screenshot",
            "func": ("active", "screenshot.take"),
            "show_if": "is_active_has_video",
        },
        "Take Screenshot [ALL]": {
            "title": later.translate("Actions", "Take Screenshot"),
            "key": "Shift+Alt+S",
            "icon": "screenshot",
            # quiet: a failure is said on the video's own overlay, not in a
            # warning box per video
            "func": ("all", "screenshot.take", True),
            "show_if": "is_any_videos_have_video",
        },
        "Copy File Name": {
            "title": later.translate("Actions", "Copy File Name"),
            "icon": "copy",
            "func": "copy_active_file_name",
            "show_if": "is_active_file",
        },
        "Copy File Path": {
            "title": later.translate("Actions", "Copy File Path"),
            "icon": "copy",
            "func": "copy_active_file_path",
            "show_if": "is_active_file",
        },
        "Show in Folder": {
            "title": later.translate("Actions", "Show in Folder"),
            "icon": "show-in-folder",
            "func": "show_active_in_folder",
            "show_if": "is_active_file",
        },
        "Delete File": {
            "title": later.translate("Actions", "Delete File"),
            "icon": "trash",
            "func": "delete_active_file",
            "show_if": "is_active_deletable",
        },
        "Copy URL": {
            "title": later.translate("Actions", "Copy URL"),
            "icon": "copy",
            "func": "copy_active_url",
            "show_if": "is_active_url",
        },
        "Copy URL at Current Time": {
            "title": later.translate("Actions", "Copy URL at Current Time"),
            "icon": "copy-url-time",
            "func": "copy_active_url_at_time",
            "show_if": "is_active_url_at_time",
        },
        "Copy Paths and URLs [ALL]": {
            "title": later.translate("Actions", "Copy Paths and URLs"),
            "icon": "copy",
            "func": "copy_all_locations",
        },
        "Open in Browser": {
            "title": later.translate("Actions", "Open in Browser"),
            "icon": "open-in-browser",
            "func": "open_active_url",
            "show_if": "is_active_web_url",
        },
        "Rename": {
            "title": later.translate("Actions", "Rename"),
            "key": "F4",
            "icon": "rename",
            "func": ("active", "rename"),
            "show_if": "is_active_playable",
        },
        "Duplicate": {
            #: a verb: the video again, in a new cell
            "title": later.translate("Actions", "Duplicate"),
            "key": "Ctrl+D",
            "icon": "duplicate",
            "func": "duplicate_active",
            "show_if": "is_active_duplicable",
        },
        "Reload": {
            "title": later.translate("Actions", "Reload"),
            "icon": "reload",
            "key": "F5",
            "func": ("active", "reload"),
        },
        "Reload [ALL]": {
            "title": later.translate("Actions", "Reload"),
            "icon": "reload",
            "key": "Shift+F5",
            "func": "reload_all",
        },
        "Reopen Closed Video": {
            "title": later.translate("Actions", "Reopen Last Closed"),
            "key": "Ctrl+Shift+T",
            "icon": "reopen-closed",
            "func": "reopen_closed_video",
            "enable_if": "is_any_video_closed",
        },
        "Recently Closed Videos": {
            # the closes go straight into the Recently Closed menu, so this
            # title is never shown
            "title": later.translate("Actions", "Recently Closed"),
            "icon": "empty",
            "menu_generator": "menu_generator_recently_closed",
            "is_menu_inline": True,
        },
        "Close": {
            "title": later.translate("Actions", "Close"),
            "keys": ["Ctrl+W", "Ctrl+F4"],
            "icon": "close",
            "func": ("active", "close"),
        },
    }
)
