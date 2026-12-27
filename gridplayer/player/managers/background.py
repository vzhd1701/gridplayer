from gridplayer.player.managers.base import ManagerBase
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.utils.theme.canvas import background_color, set_canvas_color

# what picks the colour behind the videos, and where it goes
BACKGROUND_SETTINGS = (
    "playlist/background",
    "playlist/background_color",
    "playlist/background_title_bar_theme",
)


class BackgroundManager(ManagerBase):
    """The colour behind the videos the playlist has, or the default: put
    on the player as it starts, as a playlist opens or closes, and as the
    settings change (see utils/theme/canvas.py)."""

    name = "background"

    on_settings = ((BACKGROUND_SETTINGS, "apply"),)

    def start(self) -> None:
        self.apply()

    def apply(self) -> None:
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
