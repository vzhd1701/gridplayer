"""The playlist: adding to it, opening, saving, its settings."""

from types import MappingProxyType

from gridplayer.utils import later
from gridplayer.utils.command_helpers import OR

PLAYLIST_ACTIONS = MappingProxyType(
    {
        "playlist.settings": {
            "title": later.translate("Actions", "Edit Playlist Settings…"),
            "icon": "settings",
            "func": "playlist.settings",
        },
        "playlist.disable_mouse_clicks": {
            "title": later.translate("Playlist Settings", "Disable Mouse Click Events"),
            "icon": "empty",
            "func": "video_blocks.toggle_mouse_click_off",
            "check_if": "video_blocks.is_mouse_click_off",
        },
        "playlist.disable_mouse_wheel": {
            "title": later.translate("Playlist Settings", "Disable Mouse Wheel Events"),
            "icon": "empty",
            "func": "video_blocks.toggle_mouse_wheel_off",
            "check_if": "video_blocks.is_mouse_wheel_off",
        },
        "playlist.add.files": {
            "title": later.translate("Actions", "Add Files"),
            "key": "Ctrl+A",
            "icon": "add-files",
            "func": "add_videos.add_files",
        },
        "playlist.add.folder": {
            "title": later.translate("Actions", "Add Folder"),
            "icon": "add-folder",
            "func": "add_videos.add_folder",
        },
        "playlist.add.urls": {
            "title": later.translate("Actions", "Add URL(s)"),
            "key": "Ctrl+U",
            "icon": "add-url",
            "func": "add_videos.add_urls",
        },
        "playlist.add.clipboard": {
            "title": later.translate("Actions", "From Clipboard"),
            "key": "Ctrl+V",
            "icon": "add-clipboard",
            "func": "add_videos.add_from_clipboard",
            "enable_if": "add_videos.is_clipboard_full",
        },
        "playlist.add.recent": {
            "title": later.translate("Actions", "Recent"),
            "icon": "add-recent",
            "menu_generator": "recent_list.videos_menu",
            "enable_if": "recent_list.has_videos",
            "show_if": "recent_list.is_enabled",
        },
        "playlist.open": {
            "title": later.translate("Actions", "Open Playlist"),
            "key": "Ctrl+O",
            "icon": "open-playlist",
            "func": "playlist.open",
        },
        "playlist.open_recent": {
            "title": later.translate("Actions", "Recent Playlists"),
            "icon": "add-recent",
            "menu_generator": "recent_list.playlists_menu",
            "enable_if": "recent_list.has_playlists",
            "show_if": "recent_list.is_enabled",
        },
        "playlist.save": {
            "title": later.translate("Actions", "Save Playlist"),
            "key": "Ctrl+S",
            "icon": "save-playlist",
            "func": "playlist.save",
            "enable_if": "playlist.is_changed",
        },
        "playlist.save_as": {
            "title": later.translate("Actions", "Save Playlist As"),
            "key": "Ctrl+Shift+S",
            "icon": "save-playlist",
            "func": "playlist.save_as",
        },
        "playlist.close": {
            "title": later.translate("Actions", "Close Playlist"),
            "key": "Ctrl+Shift+Q",
            "icon": "close-playlist",
            "func": "playlist.close",
            "enable_if": OR(
                "video_blocks.has_videos", "playlist.is_saved", "playlist.is_changed"
            ),
        },
    }
)
