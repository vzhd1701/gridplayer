"""The playlist: adding to it, opening, saving, its settings."""

from types import MappingProxyType

from gridplayer.utils import later
from gridplayer.utils.command_helpers import OR

PLAYLIST_ACTIONS = MappingProxyType(
    {
        "playlist.settings": {
            "title": later.translate("Actions", "Edit Playlist Settings…"),
            "icon": "settings",
            "func": "playlist_settings",
        },
        "playlist.disable_mouse_clicks": {
            "title": later.translate("Playlist Settings", "Disable Mouse Click Events"),
            "icon": "empty",
            "func": "toggle_disable_mouse_click_events",
            "check_if": "is_disable_mouse_click_events",
        },
        "playlist.disable_mouse_wheel": {
            "title": later.translate("Playlist Settings", "Disable Mouse Wheel Events"),
            "icon": "empty",
            "func": "toggle_disable_mouse_wheel_events",
            "check_if": "is_disable_mouse_wheel_events",
        },
        "playlist.add.files": {
            "title": later.translate("Actions", "Add Files"),
            "key": "Ctrl+A",
            "icon": "add-files",
            "func": "add_videos",
        },
        "playlist.add.folder": {
            "title": later.translate("Actions", "Add Folder"),
            "icon": "add-folder",
            "func": "add_folder",
        },
        "playlist.add.urls": {
            "title": later.translate("Actions", "Add URL(s)"),
            "key": "Ctrl+U",
            "icon": "add-url",
            "func": "add_urls",
        },
        "playlist.add.clipboard": {
            "title": later.translate("Actions", "From Clipboard"),
            "key": "Ctrl+V",
            "icon": "add-clipboard",
            "func": "add_from_clipboard",
            "enable_if": "is_clipboard_full",
        },
        "playlist.add.recent": {
            "title": later.translate("Actions", "Recent"),
            "icon": "add-recent",
            "menu_generator": "menu_generator_recent_videos",
            "enable_if": "is_any_recent_videos",
            "show_if": "is_recent_list_enabled",
        },
        "playlist.open": {
            "title": later.translate("Actions", "Open Playlist"),
            "key": "Ctrl+O",
            "icon": "open-playlist",
            "func": "open_playlist",
        },
        "playlist.open_recent": {
            "title": later.translate("Actions", "Recent Playlists"),
            "icon": "add-recent",
            "menu_generator": "menu_generator_recent_playlists",
            "enable_if": "is_any_recent_playlists",
            "show_if": "is_recent_list_enabled",
        },
        "playlist.save": {
            "title": later.translate("Actions", "Save Playlist"),
            "key": "Ctrl+S",
            "icon": "save-playlist",
            "func": "save_playlist",
            "enable_if": "is_playlist_changed",
        },
        "playlist.save_as": {
            "title": later.translate("Actions", "Save Playlist As"),
            "key": "Ctrl+Shift+S",
            "icon": "save-playlist",
            "func": "save_playlist_as",
        },
        "playlist.close": {
            "title": later.translate("Actions", "Close Playlist"),
            "key": "Ctrl+Shift+Q",
            "icon": "close-playlist",
            "func": "close_playlist",
            "enable_if": OR("is_videos", "is_playlist_saved", "is_playlist_changed"),
        },
    }
)
