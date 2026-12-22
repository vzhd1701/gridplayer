"""Subtitles: track and delay."""

from types import MappingProxyType

from gridplayer.utils import later

SUBTITLES_ACTIONS = MappingProxyType(
    {
        "Subtitle Track": {
            "title": later.translate("Actions", "Subtitle Track"),
            "icon": "track",
            "show_if": "is_active_initialized",
            "menu_generator": "menu_generator_subtitle_track",
        },
        "Subtitle Delay: %v": {
            #: menu item, followed by its value, as "Delay: 120 ms"
            "title": later.fill("{}: %v", later.translate("Actions", "Delay")),
            "keymap_title": later.translate("Actions", "Set Delay"),
            "icon": "empty",
            "func": ("active", "subtitles.delay_dialog"),
            "value_getter": ("active", "subtitles.get_delay"),
            "show_if": "is_active_has_subtitles",
        },
        "Subtitle Delay Set [ALL]": {
            "title": later.translate("Actions", "Set Delay"),
            "icon": "empty",
            "func": "all_set_subtitle_delay",
            "show_if": "is_any_videos_have_subtitles",
        },
        "Subtitle Delay Later": {
            "title": later.translate("Actions", "Later"),
            # G and H are what VLC moves subtitles with, and they sit next
            # to the J and K the sound is moved with, in the same order
            "key": "H",
            "icon": "empty",
            "func": ("active", "subtitles.delay_increase"),
            "show_if": "is_active_has_subtitles",
        },
        "Subtitle Delay Later [ALL]": {
            "title": later.translate("Actions", "Later"),
            "key": "Shift+H",
            "icon": "empty",
            "func": ("all", "subtitles.delay_increase"),
            "show_if": "is_any_videos_have_subtitles",
        },
        "Subtitle Delay Earlier": {
            "title": later.translate("Actions", "Earlier"),
            "key": "G",
            "icon": "empty",
            "func": ("active", "subtitles.delay_decrease"),
            "show_if": "is_active_has_subtitles",
        },
        "Subtitle Delay Earlier [ALL]": {
            "title": later.translate("Actions", "Earlier"),
            "key": "Shift+G",
            "icon": "empty",
            "func": ("all", "subtitles.delay_decrease"),
            "show_if": "is_any_videos_have_subtitles",
        },
        "Subtitle Delay Reset": {
            "title": later.translate("Actions", "Reset"),
            "icon": "empty",
            "func": ("active", "subtitles.delay_reset"),
            "show_if": "is_active_has_subtitles",
        },
        "Subtitle Delay Reset [ALL]": {
            "title": later.translate("Actions", "Reset"),
            "icon": "empty",
            "func": ("all", "subtitles.delay_reset"),
            "show_if": "is_any_videos_have_subtitles",
        },
    }
)
