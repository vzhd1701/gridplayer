"""What a subtitle style (models/subtitle_style.py) is to the players.

On VLC each video's media player is told all of it, as variables its text
renderer inherits (vlc_player/subtitle_style.py); MPV takes it as options
(mpv_player/subtitles.py).

The defaults are VLC's own, taken by rendering a subtitled frame and
comparing it against one rendered with the option passed by hand: an
outline of 4 and a shadow opacity of 128 reproduce an untouched VLC
exactly, and a background opacity of 0 leaves it alone.

Text subtitles only. ASS and SSA carry their own styling and are drawn
by libass, which reads none of this; only the margin reaches them.
"""

import string
from typing import TYPE_CHECKING

from gridplayer.params.static import SubtitleOutline

if TYPE_CHECKING:
    from gridplayer.models.subtitle_style import SubtitleStyle

# what VLC takes for the rim around a glyph, none of it a pixel count
OUTLINE_THICKNESS = {
    SubtitleOutline.NONE: 0,
    SubtitleOutline.THIN: 2,
    SubtitleOutline.NORMAL: 4,
    SubtitleOutline.THICK: 6,
}

# VLC's own, so that turning a thing back on restores what it looked like
SHADOW_OPACITY = 128
BACKGROUND_OPACITY = 255
TRANSPARENT = 0


def vlc_values(style: "SubtitleStyle") -> dict[str, bool | int | str]:
    """What VLC is told for a style, by its variable: all of it."""

    return {
        "freetype-font": style.font,
        "sub-text-scale": style.size,
        "freetype-color": _vlc_color(style.color),
        "freetype-bold": style.bold,
        "freetype-outline-thickness": OUTLINE_THICKNESS[style.outline],
        "freetype-outline-color": _vlc_color(style.outline_color),
        "freetype-shadow-opacity": SHADOW_OPACITY if style.shadow else TRANSPARENT,
        "freetype-shadow-color": _vlc_color(style.shadow_color),
        "freetype-background-opacity": (
            BACKGROUND_OPACITY if style.background else TRANSPARENT
        ),
        "freetype-background-color": _vlc_color(style.background_color),
        "sub-margin": style.margin,
    }


def _vlc_color(color: str) -> int:
    return int(color.lstrip("#"), 16)


def hex_digits(color: str) -> str | None:
    """The six digits of a colour, None if it isn't one."""

    digits = color.lstrip("#")

    is_hex = len(digits) == 6 and all(digit in string.hexdigits for digit in digits)

    return digits if is_hex else None
