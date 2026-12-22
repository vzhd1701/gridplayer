"""Bookmarks."""

from types import MappingProxyType

from gridplayer.utils import later

BOOKMARKS_ACTIONS = MappingProxyType(
    {
        "Add Bookmark": {
            "title": later.translate("Actions", "Add Bookmark"),
            "icon": "bookmark-add",
            "func": ("active", "bookmarker.add"),
            "show_if": "is_active_seekable",
        },
        "Previous Bookmark": {
            "title": later.translate("Actions", "Previous Bookmark"),
            "icon": "bookmark-previous",
            "func": ("active", "manual_seek", "bookmarker.previous"),
            "show_if": "is_active_has_bookmarks",
        },
        "Previous Bookmark [ALL]": {
            "title": later.translate("Actions", "Previous Bookmark"),
            "icon": "bookmark-previous",
            "func": ("all", "bookmarker.previous"),
            "show_if": "is_any_videos_have_bookmarks",
        },
        "Next Bookmark": {
            "title": later.translate("Actions", "Next Bookmark"),
            "icon": "bookmark-next",
            "func": ("active", "manual_seek", "bookmarker.next"),
            "show_if": "is_active_has_bookmarks",
        },
        "Next Bookmark [ALL]": {
            "title": later.translate("Actions", "Next Bookmark"),
            "icon": "bookmark-next",
            "func": ("all", "bookmarker.next"),
            "show_if": "is_any_videos_have_bookmarks",
        },
        "Bookmark List": {
            # the bookmarks go straight into the menu it sits in, so this
            # title is never shown
            "title": later.translate("Actions", "Bookmarks"),
            "icon": "bookmarks",
            "show_if": "is_active_has_bookmarks",
            "menu_generator": "menu_generator_bookmarks",
            "is_menu_inline": True,
        },
        "Manage Bookmarks": {
            "title": later.translate("Actions", "Manage Bookmarks…"),
            "icon": "bookmark-manage",
            "func": ("active", "bookmarker.manage"),
            "show_if": "is_active_seekable",
        },
        "Bookmarks in Playlist": {
            "title": later.translate("Actions", "Bookmarks in Playlist…"),
            "icon": "bookmarks",
            "func": "bookmarks_in_playlist",
        },
        "Share Bookmarks": {
            "title": later.translate(
                "Playlist Settings", "Share bookmarks between cells with the same file"
            ),
            "icon": "empty",
            "func": "toggle_bookmarks_shared",
            "check_if": "is_bookmarks_shared",
        },
    }
)
