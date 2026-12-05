"""A video's own subtitle look on VLC: variables of its media player, which
its text renderer inherits over the instance's options, Settings' look.

What the renderer inherits it reads as it draws a line: the colour and the
size show from the next line, the one on screen keeping its look (VLC draws
a line once). The raise an output takes as it opens, into a variable of its
own, so it is set on the output open too, where it moves the line at once.
Each media player its own: a reload, which makes a new one, is told again.
"""

from gridplayer.models.subtitle_look import SubtitleLook
from gridplayer.vlc_player import core_vars

# VLC's variable for each of the look's
_VARIABLES = {
    "size": "sub-text-scale",
    "margin": "sub-margin",
    "color": "freetype-color",
}
# an output's own copy
_OUTPUTS_OWN = frozenset({"sub-margin"})


class VlcSubtitleLook:
    """What one player was told; what VLC's options gave it, to go back to."""

    def __init__(self):
        self._player = None
        # by variable: as VLC's options have it, and as told
        self._settings: dict[str, int] = {}
        self._told: dict[str, int] = {}

    def apply(self, media_player, look: SubtitleLook) -> None:
        if media_player is None:
            return

        if media_player is not self._player:
            self._player = media_player
            self._settings = {}
            self._told = {}

        for name, variable in _VARIABLES.items():
            self._apply_one(variable, _vlc_value(name, getattr(look, name)))

    def _apply_one(self, variable: str, wanted: int | None):
        player = self._player

        if variable not in self._settings:
            # as VLC's options have it: nothing to tell
            if wanted is None:
                return

            settings_value = core_vars.create_integer(player, variable)
            if settings_value is None:
                return
            self._settings[variable] = settings_value
            self._told[variable] = settings_value

        value = self._settings[variable] if wanted is None else wanted
        if value == self._told[variable]:
            return

        if not core_vars.set_integer(player, variable, value):
            return
        self._told[variable] = value

        if variable in _OUTPUTS_OWN:
            core_vars.set_integer_on_outputs(player, variable, value)


def _vlc_value(name: str, value) -> int | None:
    if value is None:
        return None

    # "#rrggbb", as SubtitleLook keeps it
    if name == "color":
        return int(value[1:], 16)

    return int(value)
