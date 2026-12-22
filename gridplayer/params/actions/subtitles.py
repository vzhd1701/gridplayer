"""Subtitles: track and delay."""

from types import MappingProxyType

from gridplayer.utils import later

SUBTITLES_ACTIONS = MappingProxyType(
    {
        "subtitles.track": {
            "title": later.translate("Actions", "Subtitle Track"),
            "icon": "track",
            "show_if": "active_block.is_initialized",
            "menu_generator": "active_block.subtitle_track_menu",
        },
        "subtitles.delay.set": {
            #: menu item, followed by its value, as "Delay: 120 ms"
            "title": later.fill("{}: %v", later.translate("Actions", "Delay")),
            "keymap_title": later.translate("Actions", "Set Delay"),
            "icon": "empty",
            "func": ("active_block.do", "subtitles.delay_dialog"),
            "value_getter": ("active_block.ask", "subtitles.get_delay"),
            "show_if": "active_block.has_subtitles",
        },
        "subtitles.delay.set.all": {
            "title": later.translate("Actions", "Set Delay"),
            "icon": "empty",
            "func": "video_blocks.ask_subtitle_delay",
            "show_if": "video_blocks.any_has_subtitles",
        },
        "subtitles.delay.later": {
            "title": later.translate("Actions", "Later"),
            # G and H are what VLC moves subtitles with, and they sit next
            # to the J and K the sound is moved with, in the same order
            "key": "H",
            "icon": "empty",
            "func": ("active_block.do", "subtitles.delay_increase"),
            "show_if": "active_block.has_subtitles",
        },
        "subtitles.delay.later.all": {
            "title": later.translate("Actions", "Later"),
            "key": "Shift+H",
            "icon": "empty",
            "func": ("video_blocks.do", "subtitles.delay_increase"),
            "show_if": "video_blocks.any_has_subtitles",
        },
        "subtitles.delay.earlier": {
            "title": later.translate("Actions", "Earlier"),
            "key": "G",
            "icon": "empty",
            "func": ("active_block.do", "subtitles.delay_decrease"),
            "show_if": "active_block.has_subtitles",
        },
        "subtitles.delay.earlier.all": {
            "title": later.translate("Actions", "Earlier"),
            "key": "Shift+G",
            "icon": "empty",
            "func": ("video_blocks.do", "subtitles.delay_decrease"),
            "show_if": "video_blocks.any_has_subtitles",
        },
        "subtitles.delay.reset": {
            "title": later.translate("Actions", "Reset"),
            "icon": "empty",
            "func": ("active_block.do", "subtitles.delay_reset"),
            "show_if": "active_block.has_subtitles",
        },
        "subtitles.delay.reset.all": {
            "title": later.translate("Actions", "Reset"),
            "icon": "empty",
            "func": ("video_blocks.do", "subtitles.delay_reset"),
            "show_if": "video_blocks.any_has_subtitles",
        },
    }
)
