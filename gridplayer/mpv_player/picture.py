"""A video's picture in what mpv takes.

The effects come first and the adjustments after, as in VLC, whose adjust
is at the end of its chain: brighter is brighter with invert on, and less
saturation fades sepia's tint.

mpv's own brightness, contrast, saturation, hue and gamma are on the same
scale as the model's, -100 to 100, and change live on the GPU, decoding
kept there. Its contrast scales the light from black, where VLC's and eq's
scale it from the middle grey: brightness gives back what it takes there,
or the two drivers' less contrast would be a darker picture on one only.
They are done before any user shader, in the colour conversion: with an
effect on, the effects' shader does them after the effects instead, by
VLC's adjust's sums, and mpv's own are left at 0. A shader costs, so not
for the adjustments alone.

libmpv's software renderer leaves the properties out: there it's lavfi's
eq and hue, the frames being on the CPU anyway. eq's gamma, as VLC's, is on
values from 0 to 255 where a video's black is 16, and moves black too:
with a gamma, lutyuv does eq's sums with the gamma between the video's own
black and white. The Mac package's libmpv hasn't got eq or hue: lutyuv
does the rest there too, and hue is left out (abilities.py). FFmpeg's hue
turns the other way from VLC's and mpv's.

Grayscale is saturation at its lowest, but with sepia (VLC's way). The
other effects are a user shader on the GPU made for the picture (shader),
which keeps decoding there too; on the software renderer, which has no
shaders, lavfi's filters: unsharp, lutyuv for sepia, lutrgb for posterize,
negate, noise for grain. Grain is in the light alone, new each frame, as
strong as VLC's grain looks. Sepia is VLC's: the light as it is, the colour
one tint. Posterize is in red, green and blue, as is usual, where VLC's own
goes by the light and colour and changes the colour more. The Mac package's libmpv has no
unsharp, so no sharpen on the software renderer there.
"""

import math
from collections.abc import Callable, Iterable

from gridplayer.models.video_picture import (
    ADJUST_FIELDS,
    AMOUNT_MAX,
    PICTURE_MAX,
    PICTURE_MIN,
    VideoPicture,
    plain_number,
)

# lutyuv's middle of the chroma range, and the range, whatever the depth
_MID = "(maxval+minval)/2"
_RANGE = "(maxval-minval)"

# BT.709's share of the light in red, green and blue
_LUMA = (0.2126, 0.7152, 0.0722)

# VLC's sepia as measured: the light as it was, the colour this share of its
# range from the middle to blue and to red, at the most
_SEPIA_BLUE = 0.18
_SEPIA_RED = 0.07

# the filters the software renderer needs for what it does with lavfi, past
# adjust's (eq, or lutyuv)
_NEEDED_FILTERS = {
    "hue": ("hue",),
    "sharpen": ("unsharp",),
    "sepia": ("lutyuv",),
    "posterize": ("lutrgb",),
    "invert": ("negate",),
    "grain": ("noise",),
}


# Grain at its strongest, as VLC's at its highest variance looks: the light
# of a flat grey 4 of 255 from where it was, on average. The shader's noise
# is this much of all the light from end to end, lavfi noise's strength this.
# Weaker by the square root of the amount, as VLC's variance makes it.
_GRAIN_SHADER_MAX = 0.055
_GRAIN_NOISE_MAX = 7


def _has_shader_effects(picture: VideoPicture) -> bool:
    return (
        picture.sharpen
        or picture.sepia
        or picture.posterize
        or picture.invert
        or picture.grain
    )


def _grain_share(picture: VideoPicture) -> float:
    return math.sqrt(picture.grain_amount / AMOUNT_MAX)


def properties(picture: VideoPicture) -> dict[str, int]:
    """mpv's own; all 0 with an effect on, the shader adjusting then."""

    # mpv's names for them are the model's
    if _has_shader_effects(picture):
        return dict.fromkeys(ADJUST_FIELDS, 0)

    values = {name: getattr(picture, name) for name in ADJUST_FIELDS}
    values["saturation"] = picture.saturation_shown

    # the middle grey kept where it is: 0.5 * (1 - contrast) of the light
    brightness = round(picture.brightness - picture.contrast / 2)
    values["brightness"] = max(PICTURE_MIN, min(PICTURE_MAX, brightness))

    return values


def _eq(picture: VideoPicture) -> str:
    return (
        f"eq=brightness={plain_number(picture.brightness / 100)}"
        f":contrast={plain_number(1 + picture.contrast / 100)}"
        f":saturation={plain_number(1 + picture.saturation_shown / 100)}"
        f":gamma={plain_number(8 ** (picture.gamma / 100))}"
    )


def _lutyuv(picture: VideoPicture) -> str:
    """eq's sums: the light from the middle of all of its values by contrast,
    brightness added; then the gamma, from the video's black (minval) to its
    white (maxval). The colour from the middle by saturation."""

    contrast = plain_number(1 + picture.contrast / 100)
    brightness = plain_number(picture.brightness / 100)
    gamma = plain_number(1 / 8 ** (picture.gamma / 100))
    saturation = plain_number(1 + picture.saturation_shown / 100)

    # all of the values, 255 for 8 bits: a video's light runs 219 of them
    whole = "if(minval,(maxval-minval)*255/219,maxval)"
    moved = f"({whole}*((val/{whole}-0.5)*{contrast}+0.5+{brightness}))"
    light = (
        f"minval+(maxval-minval)*pow(clip(({moved}-minval)/(maxval-minval),0,1),"
        f"{gamma})"
    )
    colour = f"clip({_MID}+(val-{_MID})*{saturation},minval,maxval)"

    return f"lutyuv=y='{light}':u='{colour}':v='{colour}'"


def _sepia_share(picture: VideoPicture) -> float:
    return picture.sepia_amount / AMOUNT_MAX


def _sepia_lutyuv(picture: VideoPicture) -> str:
    t = _sepia_share(picture)
    blue = f"{_MID}-{plain_number(t * _SEPIA_BLUE)}*{_RANGE}"
    red = f"{_MID}+{plain_number(t * _SEPIA_RED)}*{_RANGE}"

    return f"lutyuv=u='{blue}':v='{red}'"


def _posterize_lutrgb(picture: VideoPicture) -> str:
    """Each of red, green and blue in so many steps from none to all."""

    levels = picture.posterize_levels
    steps = (
        f"min(floor((val-minval)/{_RANGE}*{levels}),{levels - 1})"
        f"*{_RANGE}/{levels - 1}+minval"
    )

    return f"lutrgb=r='{steps}':g='{steps}':b='{steps}'"


def lavfi_filter(
    picture: VideoPicture, has_filters: Callable[[Iterable[str]], bool]
) -> str:
    """For the software renderer: "" for nothing to do, or nothing it can."""

    parts = []

    effects = {
        "sharpen": lambda: (
            f"unsharp=lx=3:ly=3:la={plain_number(picture.sharpen_strength)}"
        ),
        "sepia": lambda: _sepia_lutyuv(picture),
        "posterize": lambda: _posterize_lutrgb(picture),
        "invert": lambda: "negate",
        "grain": lambda: (
            f"noise=c0s={max(1, round(_GRAIN_NOISE_MAX * _grain_share(picture)))}:c0f=t"
        ),
    }

    for name, made in effects.items():
        if getattr(picture, name) and has_filters(_NEEDED_FILTERS[name]):
            parts.append(made())

    if (
        picture.brightness
        or picture.contrast
        or picture.saturation_shown
        or picture.gamma
    ):
        # eq's gamma moves black: lutyuv's keeps it
        is_lutyuv = has_filters(["lutyuv"]) and (
            bool(picture.gamma) or not has_filters(["eq"])
        )
        if is_lutyuv:
            parts.append(_lutyuv(picture))
        elif has_filters(["eq"]):
            parts.append(_eq(picture))

    # turned VLC's and mpv's way
    if picture.hue and has_filters(_NEEDED_FILTERS["hue"]):
        parts.append(f"hue=h={plain_number(-picture.hue * 1.8)}")

    if not parts:
        return ""

    return f"lavfi=[{','.join(parts)}]"


def unavailable_fields(has_filters: Callable[[Iterable[str]], bool]) -> frozenset:
    """What the software renderer can't do with this libmpv's filters."""

    unavailable = {
        name for name, needed in _NEEDED_FILTERS.items() if not has_filters(needed)
    }

    # adjust's, grayscale being saturation at 0: eq, or lutyuv on the Mac's
    if not has_filters(["eq"]) and not has_filters(["lutyuv"]):
        unavailable |= {"brightness", "contrast", "saturation", "gamma", "grayscale"}

    return frozenset(unavailable)


# What the GPU does after mpv's own properties, the picture in RGB from 0 to
# 1, before it's scaled: hooked on MAIN, which leaves subtitles alone. The
# amounts are written into it: shader parameters (//!PARAM) are newer than
# libmpv 0.37, and 0.40's OpenGL renderer refuses them.
_SHADER_HEAD = """//!HOOK MAIN
//!BIND HOOKED
//!DESC GridPlayer picture effects
vec4 hook() {
    vec4 c = HOOKED_tex(HOOKED_pos);
    const vec3 luma = vec3(%s, %s, %s);
"""

# the difference from the 8 pixels around, in the light only, as VLC's
_SHADER_SHARPEN = """    vec3 around = vec3(0.0);
    for (int x = -1; x <= 1; x++)
        for (int y = -1; y <= 1; y++)
            if (x != 0 || y != 0)
                around += HOOKED_texOff(vec2(x, y)).rgb;
    c.rgb = clamp(c.rgb + %s * dot(c.rgb - around / 8.0, luma), 0.0, 1.0);
"""

# the light as it is, the colour of _sepia_lutyuv, made RGB by BT.709
_SHADER_SEPIA = """    float light = dot(c.rgb, luma);
    float blue = %s;
    float red = %s;
    c.rgb = clamp(
        light + vec3(1.5748 * red, -0.1873 * blue - 0.4681 * red, 1.8556 * blue),
        0.0,
        1.0
    );
"""

_SHADER_POSTERIZE = """    c.rgb = min(floor(c.rgb * %s), %s) / %s;
"""

_SHADER_INVERT = """    c.rgb = 1.0 - c.rgb;
"""

# noise in the light, new each frame: a hash of the pixel and mpv's random
# number of the frame (no sin(), which loses its digits on some GPUs)
_SHADER_GRAIN = """    {
        vec2 p = HOOKED_pos * HOOKED_size + vec2(1013.0, 727.0) * random;
        vec3 p3 = fract(vec3(p.xyx) * 0.1031);
        p3 += dot(p3, p3.yzx + 33.33);
        float noise = fract((p3.x + p3.y) * p3.z) - 0.5;
        c.rgb = clamp(c.rgb + %s * noise, 0.0, 1.0);
    }
"""

# VLC's adjust's sums, on the light and colour of BT.709 as the sepia's: the
# light from the middle by contrast, brightness added, then gamma; the
# colour turned by hue and scaled by saturation
_SHADER_ADJUST = """    {
        float y = dot(c.rgb, luma);
        float u = (c.b - y) / 1.8556;
        float v = (c.r - y) / 1.5748;
        y = pow(clamp((y - 0.5) * %s + 0.5 + %s, 0.0, 1.0), %s);
        float u2 = u * %s + v * %s;
        float v2 = v * %s - u * %s;
        c.rgb = clamp(
            y + vec3(1.5748 * v2, -0.1873 * u2 - 0.4681 * v2, 1.8556 * u2),
            0.0,
            1.0
        );
    }
"""

_SHADER_TAIL = """    return c;
}
"""


def _float(value: float) -> str:
    text = plain_number(value)
    return text if "." in text else f"{text}.0"


def _shader_adjust(picture: VideoPicture) -> str:
    turn = math.radians(picture.hue * 1.8)
    saturation = 1 + picture.saturation_shown / 100
    cos = _float(math.cos(turn) * saturation)
    sin = _float(math.sin(turn) * saturation)

    return _SHADER_ADJUST % (
        _float(1 + picture.contrast / 100),
        _float(picture.brightness / 100),
        _float(1 / 8 ** (picture.gamma / 100)),
        cos,
        sin,
        cos,
        sin,
    )


def shader(picture: VideoPicture) -> str | None:
    """The effects on as a user shader, then the adjustments, grayscale's
    among them; None with no effect on, mpv's own properties adjusting."""

    parts = []

    if picture.sharpen:
        parts.append(_SHADER_SHARPEN % _float(picture.sharpen_strength))

    if picture.sepia:
        t = _sepia_share(picture)
        parts.append(_SHADER_SEPIA % (_float(-t * _SEPIA_BLUE), _float(t * _SEPIA_RED)))

    if picture.posterize:
        levels = _float(picture.posterize_levels)
        steps = _float(picture.posterize_levels - 1)
        parts.append(_SHADER_POSTERIZE % (levels, steps, steps))

    if picture.invert:
        parts.append(_SHADER_INVERT)

    if picture.grain:
        parts.append(_SHADER_GRAIN % _float(_GRAIN_SHADER_MAX * _grain_share(picture)))

    if not parts:
        return None

    if picture.is_adjust_shown:
        parts.append(_shader_adjust(picture))

    head = _SHADER_HEAD % tuple(_float(v) for v in _LUMA)

    return "".join((head, *parts, _SHADER_TAIL))
