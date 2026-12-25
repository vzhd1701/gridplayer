"""A video's subtitle style: the text's size, raise, colour, font and
weight, and the outline, shadow and box around it.

Each video has its own, as its fields subtitle_<name> (models/video.py),
New Videos' copied into it as it is made (video_defaults/subtitle_<name>).
Text subtitles only: ASS and SSA carry their own, only the raise reaching
them.

The defaults are VLC's own look (params/subtitle_style.py).
"""

from typing import Annotated, cast

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from gridplayer.params.static import SubtitleOutline
from gridplayer.params.subtitle_style import hex_digits

# what the size and the raise take
SIZE_MIN = 10
SIZE_MAX = 500
MARGIN_MIN = 0
MARGIN_MAX = 500

# the Look card's and the Effects card's, by their names in SubtitleStyle
LOOK_NAMES = ("size", "margin", "color", "font", "bold")
EFFECT_NAMES = (
    "outline",
    "outline_color",
    "shadow",
    "shadow_color",
    "background",
    "background_color",
)


class SubtitleStyle(BaseModel):
    """A value, not a record: two videos' styles set alike are the same.
    One edited by hand past what it takes is held to it: a number to its
    range, a colour that is none to the default."""

    model_config = ConfigDict(frozen=True)

    # percent of the usual size
    size: Annotated[int, Field(ge=SIZE_MIN, le=SIZE_MAX)] = 100
    # raised from the bottom, in the picture's pixels
    margin: Annotated[int, Field(ge=MARGIN_MIN, le=MARGIN_MAX)] = 0
    # "#rrggbb"
    color: str = "#ffffff"
    # a font family, "" for the player's own pick
    font: str = ""
    bold: bool = False
    outline: SubtitleOutline = SubtitleOutline.NORMAL
    outline_color: str = "#000000"
    shadow: bool = True
    shadow_color: str = "#000000"
    background: bool = False
    background_color: str = "#000000"

    @field_validator("size", "margin", mode="before")
    @classmethod
    def _held_to_range(cls, value: object, info: ValidationInfo) -> object:
        if not isinstance(value, int) or isinstance(value, bool):
            return value

        least, most = {
            "size": (SIZE_MIN, SIZE_MAX),
            "margin": (MARGIN_MIN, MARGIN_MAX),
        }[cast("str", info.field_name)]  # None only outside of a field

        return min(max(value, least), most)

    @field_validator(
        "color", "outline_color", "shadow_color", "background_color", mode="before"
    )
    @classmethod
    def _known_color(cls, value: object, info: ValidationInfo) -> str:
        digits = hex_digits(value) if isinstance(value, str) else None

        if digits is None:
            # (its name is None only outside of a field)
            return cls.model_fields[cast("str", info.field_name)].default

        return f"#{digits.lower()}"


# each one's field of a video
STYLE_FIELDS = {name: f"subtitle_{name}" for name in SubtitleStyle.model_fields}


def style_of(video: object) -> SubtitleStyle:
    """A video's style, from its fields."""

    return SubtitleStyle(
        **{name: getattr(video, field) for name, field in STYLE_FIELDS.items()}
    )


def style_fields(style: SubtitleStyle) -> dict:
    """A style as a video's fields."""

    return {field: getattr(style, name) for name, field in STYLE_FIELDS.items()}


def put_style(video: object, style: SubtitleStyle) -> None:
    """A style into a video's fields."""

    for field, value in style_fields(style).items():
        setattr(video, field, value)
