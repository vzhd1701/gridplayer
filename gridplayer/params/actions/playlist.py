"""The playlist: adding to it, opening, saving, its settings."""

from types import MappingProxyType

from gridplayer.utils.command_helpers import OR
from gridplayer.utils.qt import translate

PLAYLIST_ACTIONS = MappingProxyType(
    {
        "Edit Playlist Settings": {
            "title": translate("Actions", "Edit Playlist Settings…"),
            "icon": "settings",
            "func": "playlist_settings",
        },
        "Disable Mouse Click Events": {
            "title": translate("Playlist Settings", "Disable Mouse Click Events"),
            "icon": "empty",
            "func": "toggle_disable_mouse_click_events",
            "check_if": "is_disable_mouse_click_events",
        },
        "Disable Mouse Wheel Events": {
            "title": translate("Playlist Settings", "Disable Mouse Wheel Events"),
            "icon": "empty",
            "func": "toggle_disable_mouse_wheel_events",
            "check_if": "is_disable_mouse_wheel_events",
        },
        "Add - Files": {
            "title": translate("Actions", "Add Files"),
            "key": "Ctrl+A",
            "icon": "add-files",
            "func": "add_videos",
        },
        "Add - Folder": {
            "title": translate("Actions", "Add Folder"),
            "icon": "add-folder",
            "func": "add_folder",
        },
        "Add - URL(s)": {
            "title": translate("Actions", "Add URL(s)"),
            "key": "Ctrl+U",
            "icon": "add-url",
            "func": "add_urls",
        },
        "Add - Clipboard": {
            "title": translate("Actions", "From Clipboard"),
            "key": "Ctrl+V",
            "icon": "add-clipboard",
            "func": "add_from_clipboard",
            "enable_if": "is_clipboard_full",
        },
        "Add - Recent Videos": {
            "title": translate("Actions", "Recent"),
            "icon": "add-recent",
            "menu_generator": "menu_generator_recent_videos",
            "enable_if": "is_any_recent_videos",
            "show_if": "is_recent_list_enabled",
        },
        "Open Playlist": {
            "title": translate("Actions", "Open Playlist"),
            "key": "Ctrl+O",
            "icon": "open-playlist",
            "func": "open_playlist",
        },
        "Open Playlist (Recent)": {
            "title": translate("Actions", "Recent Playlists"),
            "icon": "add-recent",
            "menu_generator": "menu_generator_recent_playlists",
            "enable_if": "is_any_recent_playlists",
            "show_if": "is_recent_list_enabled",
        },
        "Save Playlist": {
            "title": translate("Actions", "Save Playlist"),
            "key": "Ctrl+S",
            "icon": "save-playlist",
            "func": "save_playlist",
            "enable_if": "is_playlist_changed",
        },
        "Save Playlist As": {
            "title": translate("Actions", "Save Playlist As"),
            "key": "Ctrl+Shift+S",
            "icon": "save-playlist",
            "func": "save_playlist_as",
        },
        "Close Playlist": {
            "title": translate("Actions", "Close Playlist"),
            "key": "Ctrl+Shift+Q",
            "icon": "close-playlist",
            "func": "close_playlist",
            "enable_if": OR("is_videos", "is_playlist_saved", "is_playlist_changed"),
        },
    }
)
