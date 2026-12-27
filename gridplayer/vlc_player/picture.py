"""A video's picture in what VLC 3 takes: its adjust filter's values, and the
filters in front of it.

VLC's adjust: brightness and contrast 0 to 2, saturation 0 to 3, all 1 for
as it is; hue in degrees; gamma 0.01 to 10, above 1 lighter. The scale is
mpv's, as near as the two go: brightness adds to the light, contrast and
saturation multiply, gamma is 8 to the power of a hundredth of the value.

Adjust's gamma is on its values from 0 to 255, where a video's black is 16
and its white 235: alone, it would move black (+50 makes it a dark grey) and
read much as brightness does. Its contrast and brightness move the light
first, to where the gamma takes black and white back to themselves (the
gamma with the ends kept, as mpv's own): exact at the ends, near in between
for a lighter picture, less dark in between than it should be for a darker.

Hardware VLC adjusts on the GPU when its pictures are there: Direct3D 11's
leaves gamma out and gives a green snapshot, VAAPI's leaves gamma out and is
off on the rest. A filter on the CPU in front brings the pictures there, and
VLC's own adjust then does it right: croppadd, a crop of nothing. The
transform is such a filter already, and so is every effect.

The transform comes first, then the effects, VLC's own filters, then adjust
(libvlc puts adjust at the end of the chain). All are the player's, changed
as it plays: none is an instance option, which would take a process of its
own on the multi-process drivers. Grayscale is adjust's saturation at 0; not with sepia,
whose picture is grey already, tinted, and would lose the tint.
"""

from gridplayer.models.video_picture import AMOUNT_MAX, VideoPicture, plain_number
from gridplayer.params.static import VideoTransform
from gridplayer.utils.players.libvlc_options_parser import transform_filter
from gridplayer.vlc_player.libvlc import vlc

# a filter on the CPU that leaves the picture as it is
CPU_PASS = "croppadd"

# a video's black and white, of adjust's 0 to 255
_BLACK = 16
_WHITE = 235
# adjust's contrast turns about this
_ADJUST_MIDDLE = 128
# adjust's brightness and contrast run 0 to 2
_ADJUST_MAX = 2

ADJUST = "adjust"

# grain's strength, 0 to 10: read from what the filter inherits alone, so set
# on the player (core_vars), not in the chain
GRAIN_VARIANCE = "grain-variance"

# VLC's sepia intensity, 0 to 255
_SEPIA_MAX = 255
# VLC's sharpen adds this many times its sigma of the difference from the 8
# pixels around
_SHARPEN_NEIGHBOURS = 8


# grain's variance at the strongest grain, its highest
_GRAIN_VARIANCE_MAX = 10.0


def uses_adjust(picture: VideoPicture) -> bool:
    return picture.is_adjust_shown


def grain_variance(picture: VideoPicture) -> float:
    """Grain's variance: how strong its noise is."""

    return _GRAIN_VARIANCE_MAX * picture.grain_amount / AMOUNT_MAX


def adjust_values(
    picture: VideoPicture,
) -> tuple[tuple[vlc.VideoAdjustOption, float], ...]:
    """(VideoAdjustOption, value), as video_set_adjust_float takes them."""

    option = vlc.VideoAdjustOption
    saturation = 1 + picture.saturation_shown / 100
    gamma = 8 ** (picture.gamma / 100)
    brightness, contrast = _ends_kept(
        1 + picture.brightness / 100, 1 + picture.contrast / 100, gamma
    )

    return (
        (option.Brightness, brightness),
        (option.Contrast, contrast),
        (option.Saturation, saturation),
        (option.Hue, picture.hue * 1.8),
        (option.Gamma, gamma),
    )


def _ends_kept(brightness: float, contrast: float, gamma: float) -> tuple:
    """Adjust's brightness and contrast that, before its gamma, put black and
    white where the gamma takes them back to themselves.

    Adjust's light before the gamma is contrast * (v - 128) + 128 +
    (brightness - 1) * 255, and after it 255 * (v / 255) ** (1 / gamma).
    """

    if gamma == 1:
        return brightness, contrast

    black = 255 * (_BLACK / 255) ** gamma
    white = 255 * (_WHITE / 255) ** gamma
    scale = (white - black) / (_WHITE - _BLACK)
    shift = black - _BLACK * scale

    middle = _ADJUST_MIDDLE + (brightness - 1) * 255
    brightness = 1 + (scale * middle + shift - _ADJUST_MIDDLE) / 255

    return (
        min(max(brightness, 0), _ADJUST_MAX),
        min(max(contrast * scale, 0), _ADJUST_MAX),
    )


def effect_filters(picture: VideoPicture) -> tuple[str, ...]:
    filters = []

    if picture.sharpen:
        sigma = picture.sharpen_strength / _SHARPEN_NEIGHBOURS
        filters.append(f"sharpen{{sigma={plain_number(sigma)}}}")

    if picture.sepia:
        intensity = round(_SEPIA_MAX * picture.sepia_amount / AMOUNT_MAX)
        filters.append(f"sepia{{intensity={intensity}}}")

    if picture.posterize:
        filters.append(f"posterize{{level={picture.posterize_levels}}}")

    if picture.invert:
        filters.append("invert")

    if picture.grain:
        # the variance is left alone here, but a new one is a new chain: the
        # filter opened again, to read it
        filters.append(f"grain{{variance={plain_number(grain_variance(picture))}}}")

    return tuple(filters)


def listed_filters(listed: str) -> tuple[str, ...]:
    """A chain as VLC lists it, "a:b{x=1}", split: at the colons between
    filters, none inside one's options."""

    filters = []
    depth = 0
    start = 0
    for at, char in enumerate(listed):
        if char == "{":
            depth += 1
        elif char == "}":
            depth = max(0, depth - 1)
        elif char == ":" and depth == 0:
            filters.append(listed[start:at])
            start = at + 1
    filters.append(listed[start:])

    return tuple(f for f in filters if f)


def users_own_filters(started: tuple[str, ...]) -> tuple[str, ...]:
    """Of the filters a player started with, those not ours: from the user's
    own VLC options."""

    return tuple(
        f
        for f in started
        if f != ADJUST and not f.startswith("transform") and f != CPU_PASS
    )


def filter_chain(
    transform: VideoTransform, picture: VideoPicture, is_picture_on_gpu: bool
) -> tuple[str, ...]:
    """The filters in front of adjust, which libvlc puts on or takes off by
    itself."""

    chain = tuple(
        f for f in (transform_filter(transform), *effect_filters(picture)) if f
    )

    if not chain and is_picture_on_gpu and uses_adjust(picture):
        return (CPU_PASS,)

    return chain
