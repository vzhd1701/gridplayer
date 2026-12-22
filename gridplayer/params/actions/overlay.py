"""What is shown over the videos."""

from types import MappingProxyType

from gridplayer.params.settings_fields import choices
from gridplayer.params.static import OverlayShow
from gridplayer.utils import later

# the Overlay menu's items, by their ids
_OVERLAY_SHOW_ITEMS = (
    ("overlay.show.when_pointer_stops", OverlayShow.POINTER),
    ("overlay.show.always", OverlayShow.ALWAYS),
    ("overlay.show.never", OverlayShow.NEVER),
)

OVERLAY_ACTIONS = MappingProxyType(
    {
        **{
            name: {
                "title": later.choice(choices.overlay_shows, show),
                "icon": "empty",
                "func": ("video_blocks.set_overlay_show", show),
                "check_if": ("video_blocks.is_overlay_show", show),
                "is_choice": True,
            }
            for name, show in _OVERLAY_SHOW_ITEMS
        },
        # Show overlay's Never and Always as they were before it, kept for
        # the keys they may have; not in the menu
        "overlay.disable": {
            "title": later.translate("Playlist Settings", "Disable Overlay"),
            "icon": "empty",
            "func": "video_blocks.toggle_overlay_off",
            "check_if": "video_blocks.is_overlay_off",
        },
        "overlay.hide_after_timeout": {
            "title": later.translate("Playlist Settings", "Hide overlay after timeout"),
            "icon": "empty",
            "func": "video_blocks.toggle_overlay_hide_on_timeout",
            "check_if": "video_blocks.is_overlay_hide_on_timeout",
        },
        "overlay.border": {
            "title": later.translate("Playlist Settings", "Border on active video"),
            "icon": "empty",
            "func": "video_blocks.toggle_overlay_border",
            "check_if": "video_blocks.is_overlay_border",
        },
    }
)
