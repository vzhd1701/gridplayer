"""A video's own subtitle look: its size, how far it is raised and its colour,
each over Settings' look for every video (params/subtitle_style.py).

None for one that is as Settings has it, then following Settings as it
changes. Text subtitles only, as Settings' look: ASS and SSA carry their own,
only the raise reaching them.
"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

from gridplayer.params.subtitle_style import SUBTITLE_STYLE_DEFAULTS, hex_digits

# as Settings' size and raise take them too
SIZE_MIN = 10
SIZE_MAX = 500
MARGIN_MIN = 0
MARGIN_MAX = 500

# the setting each is over, by its name here
LOOK_SETTINGS = {
    "size": "subtitles/size_scale",
    "margin": "subtitles/margin",
    "color": "subtitles/color",
}


class SubtitleLook(BaseModel):
    """A value, not a record: two videos' looks set alike are the same."""

    model_config = ConfigDict(frozen=True)

    # percent of the usual size
    size: Annotated[int, Field(ge=SIZE_MIN, le=SIZE_MAX)] | None = None
    # raised from the bottom, in the picture's pixels
    margin: Annotated[int, Field(ge=MARGIN_MIN, le=MARGIN_MAX)] | None = None
    # "#rrggbb"
    color: str | None = None

    @field_validator("color")
    @classmethod
    def _known_color(cls, value: str | None) -> str | None:
        """One that is no colour, from a hand-edited playlist, is Settings'."""

        if value is None or hex_digits(value) is None:
            return None

        return f"#{hex_digits(value).lower()}"

    @property
    def is_set(self) -> bool:
        return any(getattr(self, name) is not None for name in LOOK_SETTINGS)

    def over(self, base: "SubtitleLook") -> "SubtitleLook":
        """Its own where it has them, base's for the rest."""

        return base.model_copy(update=self.model_dump(exclude_none=True))


def look_from(style: dict) -> SubtitleLook:
    """A style's look: Settings', all of it set. One edited by hand past
    what a look takes is held to it: a number to its range, a colour that
    is none to the default, as the players take it."""

    look = SubtitleLook(
        size=min(max(style[LOOK_SETTINGS["size"]], SIZE_MIN), SIZE_MAX),
        margin=min(max(style[LOOK_SETTINGS["margin"]], MARGIN_MIN), MARGIN_MAX),
        color=style[LOOK_SETTINGS["color"]],
    )
    if look.color is None:
        default = SUBTITLE_STYLE_DEFAULTS[LOOK_SETTINGS["color"]]
        return look.model_copy(update={"color": default})

    return look


def with_look(style: dict, look: SubtitleLook) -> dict:
    """Settings' style, with what the look sets over it."""

    own = look.model_dump(exclude_none=True)

    return {**style, **{LOOK_SETTINGS[name]: value for name, value in own.items()}}
