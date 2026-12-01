"""A video's picture in what VLC 3 takes: its adjust filter's values, and the
filters in front of it.

VLC's adjust: brightness and contrast 0 to 2, saturation 0 to 3, all 1 for
as it is; hue in degrees; gamma 0.01 to 10, above 1 lighter. The scale is
mpv's, as near as the two go: brightness adds to the light, contrast and
saturation multiply, gamma is 8 to the power of a hundredth of the value.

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
from gridplayer.utils.libvlc_options_parser import transform_filter
from gridplayer.vlc_player.libvlc import vlc

# a filter on the CPU that leaves the picture as it is
CPU_PASS = "croppadd"

ADJUST = "adjust"

# VLC's sepia intensity, 0 to 255
_SEPIA_MAX = 255
# VLC's sharpen adds this many times its sigma of the difference from the 8
# pixels around
_SHARPEN_NEIGHBOURS = 8


def _is_grey_by_adjust(picture: VideoPicture) -> bool:
    return picture.grayscale and not picture.sepia


def uses_adjust(picture: VideoPicture) -> bool:
    return picture.is_adjusted or _is_grey_by_adjust(picture)


def adjust_values(
    picture: VideoPicture,
) -> tuple[tuple[vlc.VideoAdjustOption, float], ...]:
    """(VideoAdjustOption, value), as video_set_adjust_float takes them."""

    option = vlc.VideoAdjustOption
    saturation = 1 + picture.saturation / 100

    return (
        (option.Brightness, 1 + picture.brightness / 100),
        (option.Contrast, 1 + picture.contrast / 100),
        (option.Saturation, 0 if _is_grey_by_adjust(picture) else saturation),
        (option.Hue, picture.hue * 1.8),
        (option.Gamma, 8 ** (picture.gamma / 100)),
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
