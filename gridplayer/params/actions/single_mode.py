"""Single Mode: a video shown big, and the strip of the others."""

from types import MappingProxyType

from gridplayer.params.settings_fields import choices
from gridplayer.params.static import SINGLE_MODE_CROPS, StripMode, StripSide
from gridplayer.utils import later
from gridplayer.utils.command_helpers import AND, NOT

# Single Mode's strip, picked while in it, as Next and Previous Video are
_IN_SINGLE_MODE = AND("single_mode.is_on", "single_mode.has_several_videos")

# the Crop Limit menu's items, by their ids
_SINGLE_MODE_CROP_ITEMS = tuple(
    (f"single_mode.crop.{crop}", crop) for crop in SINGLE_MODE_CROPS
)

# the Strip Mode menu's items: their ids and icons
_STRIP_MODE_ITEMS = (
    ("single_mode.strip.off", StripMode.OFF, "empty"),
    ("single_mode.strip.swap", StripMode.SWAP, "single-mode-strip"),
    ("single_mode.strip.fixed", StripMode.FIXED, "single-mode-fixed-strip"),
)

SINGLE_MODE_ACTIONS = MappingProxyType(
    {
        "single_mode.toggle": {
            "title": (
                later.translate("Actions", "Enter Single Mode"),
                later.translate("Actions", "Leave Single Mode"),
            ),
            "keys": ["Double Click"],
            "icon": ("single-mode-on", "single-mode-off"),
            "toggle": "single_mode.is_on",
            "show_if": "single_mode.can_toggle",
            "func": "single_mode.toggle",
        },
        "single_mode.show_big": {
            "title": later.translate("Actions", "Show Big"),
            "keys": ["Double Click"],
            # on a video in the strip, its keys go to it rather than to any
            # other with them, Single Mode ON / OFF's double click here
            "shares_keys": True,
            "icon": "single-mode-on",
            "func": "single_mode.show_big",
            "show_if": "single_mode.active_is_in_strip",
        },
        **{
            name: {
                "title": later.choice(choices.strip_modes, mode),
                "icon": icon,
                "func": ("single_mode.set_strip", mode),
                "check_if": ("single_mode.is_strip", mode),
                "is_choice": True,
                "show_if": _IN_SINGLE_MODE,
            }
            for name, mode, icon in _STRIP_MODE_ITEMS
        },
        **{
            f"single_mode.strip_side.{side.value}": {
                "title": later.choice(choices.strip_sides, side),
                "icon": "empty",
                "func": ("single_mode.set_strip_side", side),
                "check_if": ("single_mode.is_strip_side", side),
                "is_choice": True,
                "show_if": _IN_SINGLE_MODE,
                "enable_if": NOT(("single_mode.is_strip", StripMode.OFF)),
            }
            for side in StripSide
        },
        **{
            name: {
                "title": later.choice(choices.single_mode_crops, crop),
                "icon": "empty",
                "func": ("single_mode.set_crop", crop),
                "check_if": ("single_mode.is_crop", crop),
                "is_choice": True,
                "show_if": "single_mode.is_on",
            }
            for name, crop in _SINGLE_MODE_CROP_ITEMS
        },
        "single_mode.previous_video": {
            "title": later.translate("Actions", "Previous Video"),
            "keys": ["B", "Media Previous"],
            "icon": "previous-video",
            "func": "single_mode.previous",
            "show_if": _IN_SINGLE_MODE,
        },
        "single_mode.next_video": {
            "title": later.translate("Actions", "Next Video"),
            "keys": ["N", "Media Next"],
            "icon": "next-video",
            "func": "single_mode.next",
            "show_if": _IN_SINGLE_MODE,
        },
    }
)
