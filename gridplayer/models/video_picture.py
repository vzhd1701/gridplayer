"""How a video's picture is changed: brightness and the rest, and effects.

One neutral scale for every driver, each adjust value from -100 to 100 with 0
for the picture as it is; each driver turns it into what it takes (see
vlc_player/picture.py and mpv_player/picture.py). The same value won't look
exactly alike on two drivers, which nobody compares.

An effect is on or off. The amount of one that has an amount is kept while
it's off, so that turning it off and on again compares the two.

A video's own, never a default for new ones: a picture is changed to make up
for a source, and a default would change every video opened after, unseen.
"""

import math
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

PICTURE_MIN = -100
PICTURE_MAX = 100

_Value = Annotated[int, Field(ge=PICTURE_MIN, le=PICTURE_MAX)]

ADJUST_FIELDS = ("brightness", "contrast", "saturation", "hue", "gamma")

# in the order the drivers put them on, after adjust's
EFFECT_FIELDS = ("invert", "grayscale", "sepia", "posterize", "sharpen", "grain")

AMOUNT_MIN = 1
AMOUNT_MAX = 100
LEVELS_MIN = 2
LEVELS_MAX = 16

_Amount = Annotated[int, Field(ge=AMOUNT_MIN, le=AMOUNT_MAX)]

# an effect's amount, by the effect, and its range
EFFECT_AMOUNTS = {
    "sepia": ("sepia_amount", AMOUNT_MIN, AMOUNT_MAX),
    "posterize": ("posterize_levels", LEVELS_MIN, LEVELS_MAX),
    "sharpen": ("sharpen_amount", AMOUNT_MIN, AMOUNT_MAX),
    "grain": ("grain_amount", AMOUNT_MIN, AMOUNT_MAX),
}

# Sharpening adds the difference from the pixels around, times this at the
# most: VLC's sharpen at 2 (its sigma 0.25), mpv's unsharp at 2.
SHARPEN_MAX = 2.0

# BT.709's share of the light in red, green and blue
LUMA = (0.2126, 0.7152, 0.0722)

# VLC's sepia as measured: the light as it was, the colour this share of its
# range from the middle to blue and to red, at the most
SEPIA_BLUE = 0.18
SEPIA_RED = 0.07

# Grain at its strongest, as VLC's at its highest variance looks: the light
# of a flat grey 4 of 255 from where it was, on average, which is noise of
# this much of all the light from end to end. Weaker by the square root of the
# amount, as VLC's variance makes it.
GRAIN_MAX = 0.055


def plain_number(value: float) -> str:
    """A value as a filter takes it: no more than 4 places, none trailing."""

    return f"{value:.4f}".rstrip("0").rstrip(".")


class VideoPicture(BaseModel):
    """A value, not a record: two pictures changed alike are the same."""

    model_config = ConfigDict(frozen=True)

    brightness: _Value = 0
    contrast: _Value = 0
    saturation: _Value = 0
    hue: _Value = 0
    gamma: _Value = 0

    invert: bool = False
    grayscale: bool = False
    sepia: bool = False
    posterize: bool = False
    sharpen: bool = False
    grain: bool = False

    # how strong the tint is: VLC's sepia intensity, 0 to 255, as a share
    sepia_amount: _Amount = 50
    # how many each colour is brought down to
    posterize_levels: Annotated[int, Field(ge=LEVELS_MIN, le=LEVELS_MAX)] = 6
    sharpen_amount: _Amount = 50
    grain_amount: _Amount = 50

    @property
    def is_adjusted(self) -> bool:
        return any(getattr(self, name) for name in ADJUST_FIELDS)

    @property
    def has_effects(self) -> bool:
        return any(getattr(self, name) for name in EFFECT_FIELDS)

    @property
    def is_changed(self) -> bool:
        """Anything other than the picture as it is."""

        return self.is_adjusted or self.has_effects

    @property
    def saturation_shown(self) -> int:
        """Grayscale is no colour at all, whatever the saturation; but with
        sepia, whose picture is grey already, tinted, and would lose the
        tint (the adjustments come after the effects)."""

        return PICTURE_MIN if self.grayscale and not self.sepia else self.saturation

    @property
    def is_adjust_shown(self) -> bool:
        """Whether the adjustments change the picture: grayscale's no colour
        is theirs too."""

        return self.is_adjusted or bool(self.saturation_shown)

    # the adjustments' sums, as the drivers' filters and shaders take them

    @property
    def contrast_factor(self) -> float:
        """How far the light goes from the middle grey: times 0 to 2."""

        return 1 + self.contrast / 100

    @property
    def brightness_shift(self) -> float:
        """The light added, of all of it: -1 to 1."""

        return self.brightness / 100

    @property
    def gamma_power(self) -> float:
        """What the light, from 0 to 1, is raised to: below 1 lighter."""

        return 1 / 8 ** (self.gamma / 100)

    @property
    def hue_turn(self) -> float:
        """How far the colour is turned, in radians: half a turn either way."""

        return math.radians(self.hue * 1.8)

    @property
    def saturation_factor(self) -> float:
        """The colour times 0 to 2, grayscale's none among them."""

        return 1 + self.saturation_shown / 100

    @property
    def sharpen_strength(self) -> float:
        """Times the difference from the pixels around, added."""

        return SHARPEN_MAX * self.sharpen_amount / AMOUNT_MAX


def grain_share(picture: VideoPicture) -> float:
    return math.sqrt(picture.grain_amount / AMOUNT_MAX)


def sepia_share(picture: VideoPicture) -> float:
    return picture.sepia_amount / AMOUNT_MAX
