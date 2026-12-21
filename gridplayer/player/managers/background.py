from gridplayer.player.managers.base import ManagerBase
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.widgets.canvas import background_color, set_canvas_color

# what picks the colour behind the videos, and where it goes
BACKGROUND_SETTINGS = (
    "playlist/background",
    "playlist/background_color",
    "playlist/background_title_bar_theme",
)


class BackgroundManager(ManagerBase):
    """The colour behind the videos the playlist has, or the default: put
    on the player as it starts, as a playlist opens or closes, and as the
    settings change (see widgets/canvas.py)."""

    name = "background"

    connections = (
        ("playlist.background_loaded", "apply"),
        ("settings.background_changed", "apply"),
    )

    def start(self):
        self.apply()

    def apply(self, *_):
        settings = PlaylistSettings()
        color = background_color(
            settings.get("playlist/background"),
            settings.get("playlist/background_color"),
        )

        set_canvas_color(
            self.parent(),
            color,
            is_title_bar_themed=settings.get("playlist/background_title_bar_theme"),
        )
