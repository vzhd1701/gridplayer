"""What is shown over the videos."""

from types import MappingProxyType

from gridplayer.params.settings_fields import choices
from gridplayer.params.static import OverlayShow
from gridplayer.utils import later

# the Overlay menu's items: their names in the keymap
_OVERLAY_SHOW_ITEMS = (
    ("Overlay When Pointer Stops", OverlayShow.POINTER),
    ("Overlay Always", OverlayShow.ALWAYS),
    ("Overlay Never", OverlayShow.NEVER),
)

OVERLAY_ACTIONS = MappingProxyType(
    {
        **{
            name: {
                "title": later.choice(choices.overlay_shows, show),
                "icon": "empty",
                "func": ("set_overlay_show", show),
                "check_if": ("is_overlay_show_set_to", show),
                "is_choice": True,
            }
            for name, show in _OVERLAY_SHOW_ITEMS
        },
        # Show overlay's Never and Always as they were before it, kept for
        # the keys they may have; not in the menu
        "Disable Overlay": {
            "title": later.translate("Playlist Settings", "Disable Overlay"),
            "icon": "empty",
            "func": "toggle_disable_overlay",
            "check_if": "is_disable_overlay",
        },
        "Hide Overlay After Timeout": {
            "title": later.translate("Playlist Settings", "Hide overlay after timeout"),
            "icon": "empty",
            "func": "toggle_overlay_hide_on_timeout",
            "check_if": "is_overlay_hide_on_timeout",
        },
        "Show Overlay Border": {
            "title": later.translate("Playlist Settings", "Border on active video"),
            "icon": "empty",
            "func": "toggle_show_overlay_border",
            "check_if": "is_show_overlay_border",
        },
    }
)
