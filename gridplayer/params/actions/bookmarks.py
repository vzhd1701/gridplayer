"""Bookmarks."""

from types import MappingProxyType

from gridplayer.utils import later

BOOKMARKS_ACTIONS = MappingProxyType(
    {
        "bookmarks.add": {
            "title": later.translate("Actions", "Add Bookmark"),
            "icon": "bookmark-add",
            "func": ("active_block.do", "bookmarker.add"),
            "show_if": "active_block.is_seekable",
        },
        "bookmarks.previous": {
            "title": later.translate("Actions", "Previous Bookmark"),
            "icon": "bookmark-previous",
            "func": ("active_block.do", "manual_seek", "bookmarker.previous"),
            "show_if": "active_block.has_bookmarks",
        },
        "bookmarks.previous.all": {
            "title": later.translate("Actions", "Previous Bookmark"),
            "icon": "bookmark-previous",
            "func": ("video_blocks.do", "bookmarker.previous"),
            "show_if": "video_blocks.any_has_bookmarks",
        },
        "bookmarks.next": {
            "title": later.translate("Actions", "Next Bookmark"),
            "icon": "bookmark-next",
            "func": ("active_block.do", "manual_seek", "bookmarker.next"),
            "show_if": "active_block.has_bookmarks",
        },
        "bookmarks.next.all": {
            "title": later.translate("Actions", "Next Bookmark"),
            "icon": "bookmark-next",
            "func": ("video_blocks.do", "bookmarker.next"),
            "show_if": "video_blocks.any_has_bookmarks",
        },
        "bookmarks.list": {
            # the bookmarks go straight into the menu it sits in, so this
            # title is never shown
            "title": later.translate("Actions", "Bookmarks"),
            "icon": "bookmarks",
            "show_if": "active_block.has_bookmarks",
            "menu_generator": "active_block.bookmarks_menu",
            "is_menu_inline": True,
        },
        "bookmarks.manage": {
            "title": later.translate("Actions", "Manage Bookmarks…"),
            "icon": "bookmark-manage",
            "func": ("active_block.do", "bookmarker.manage"),
            "show_if": "active_block.is_seekable",
        },
        "bookmarks.in_playlist": {
            "title": later.translate("Actions", "Bookmarks in Playlist…"),
            "icon": "bookmarks",
            "func": "bookmarks.in_playlist",
        },
        "bookmarks.share": {
            "title": later.translate(
                "Playlist Settings", "Share bookmarks between cells with the same file"
            ),
            "icon": "empty",
            "func": "bookmarks.toggle_shared",
            "check_if": "bookmarks.is_shared",
        },
    }
)
