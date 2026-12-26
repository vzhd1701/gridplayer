"""A video's subtitle style on VLC: variables of its media player, which its
text renderer inherits.

What the renderer reads as it draws a line, the colour, the size and the
background, shows from the next line: the one on screen keeps its look (VLC
draws a line once). The font, bold, the outline and the shadow it reads as
it is made, with its output: a change shows once the output opens again
(AT_OPEN). The raise an output takes as it opens, into a variable of its
own, so it is set on the output open too, where it moves the line at once.

Each media player its own: a reload, which makes a new one, is told again.
What an option typed by hand in Settings names is left to it, as it was
when the style was an option too.
"""

from typing import TYPE_CHECKING

from gridplayer.models.subtitle_style import SubtitleStyle
from gridplayer.params.subtitle_style import vlc_values
from gridplayer.vlc_player import core_vars

if TYPE_CHECKING:
    from gridplayer.vlc_player.libvlc import vlc


# read by the text renderer as it is made, with the output
AT_OPEN = frozenset(
    {
        "freetype-font",
        "freetype-bold",
        "freetype-outline-thickness",
        "freetype-outline-color",
        "freetype-shadow-opacity",
        "freetype-shadow-color",
    }
)
# an output's own copy
_OUTPUTS_OWN = frozenset({"sub-margin"})


class VlcSubtitleStyle:
    """What one player was told."""

    def __init__(self, typed: frozenset[str] = frozenset()) -> None:
        # the variables options typed by hand name
        self._typed = typed
        self._player: vlc.MediaPlayer | None = None
        self._told: dict[str, bool | int | str] = {}

    def apply(
        self, media_player: "vlc.MediaPlayer | None", style: SubtitleStyle
    ) -> bool:
        """Whether a change told needs an output open to open again for
        it to show."""

        if media_player is None:
            return False

        if media_player is not self._player:
            self._player = media_player
            self._told = {}

        changed = {
            name: value
            for name, value in vlc_values(style).items()
            if name not in self._typed and self._told.get(name) != value
        }
        took = {
            name
            for name, value in changed.items()
            if self._tell(media_player, name, value)
        }

        return bool(took & AT_OPEN)

    def _tell(
        self, media_player: "vlc.MediaPlayer", name: str, value: bool | int | str
    ) -> bool:
        if not core_vars.set_own(media_player, name, value):
            return False

        self._told[name] = value

        if name in _OUTPUTS_OWN:
            core_vars.set_on_outputs(media_player, name, value)

        return True
