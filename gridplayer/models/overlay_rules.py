"""How the cells' overlays behave, playlist-wide: when they show, how long
they stay, how they come and go, and what stays once they are gone. Read
from the playlist's settings, see VideoBlocksManager.apply_overlay_settings.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from gridplayer.params.static import OverlayMark, OverlayPart, OverlayShow

# the settings it is made from, any of which changed makes it again
OVERLAY_SETTINGS = (
    "playlist/overlay_show",
    "playlist/overlay_delayed",
    "playlist/overlay_delay",
    "playlist/overlay_timeout",
    "playlist/overlay_keep_pointed",
    "playlist/overlay_fade",
    "playlist/overlay_on_load",
    "playlist/overlay_line",
    "playlist/overlay_marks",
    "playlist/overlay_marks_shown",
    "playlist/overlay_opacity",
    "playlist/overlay_parts",
    "playlist/show_overlay_border",
)


@dataclass(frozen=True)
class OverlayRules:
    show: OverlayShow = OverlayShow.POINTER
    # how long the pointer stays on a cell before its overlay shows
    delay_ms: int = 300
    # how long it stays up with the pointer still on it
    timeout_s: int = 3
    # not hidden after it while the pointer rests on the controls, until a
    # click
    is_kept_pointed: bool = True
    is_fade: bool = True
    # shown as a video loads, and as a list moves on, as it was before
    is_on_load: bool = False
    # what stays with the controls gone: a line for where it is, marks for
    # what is unusual about it
    is_line: bool = False
    is_marks: bool = False
    # which of them
    mark_kinds: frozenset[OverlayMark] = frozenset(OverlayMark)
    # how much of the picture the boxes' fill hides, in percent
    opacity: int = 70
    # the parts shown over a video
    parts: frozenset[OverlayPart] = frozenset(OverlayPart)
    # the active cell's border
    is_border: bool = True

    @classmethod
    def from_settings(cls, get: Callable[[str], Any]) -> "OverlayRules":
        return cls(
            show=get("playlist/overlay_show"),
            delay_ms=(
                round(get("playlist/overlay_delay") * 1000)
                if get("playlist/overlay_delayed")
                else 0
            ),
            timeout_s=get("playlist/overlay_timeout"),
            is_kept_pointed=get("playlist/overlay_keep_pointed"),
            is_fade=get("playlist/overlay_fade"),
            is_on_load=get("playlist/overlay_on_load"),
            is_line=get("playlist/overlay_line"),
            is_marks=get("playlist/overlay_marks"),
            mark_kinds=get("playlist/overlay_marks_shown").root,
            opacity=get("playlist/overlay_opacity"),
            parts=get("playlist/overlay_parts").root,
            is_border=get("playlist/show_overlay_border"),
        )

    @property
    def is_never(self) -> bool:
        return self.show is OverlayShow.NEVER

    @property
    def is_always(self) -> bool:
        return self.show is OverlayShow.ALWAYS

    @property
    def is_on_pointer(self) -> bool:
        return self.show is OverlayShow.POINTER


def overlay_from_legacy(
    is_disabled: bool | None, is_hidden_on_timeout: bool | None
) -> dict[str, object]:
    """The playlist settings that Disable overlay and Hide overlay after
    timeout come to, by name, now that Show overlay has taken their place;
    none for the defaults, or neither set."""

    if is_disabled:
        # the active cell's border was part of the overlay
        return {"overlay_show": OverlayShow.NEVER, "show_overlay_border": False}

    if is_hidden_on_timeout is not None and not is_hidden_on_timeout:
        return {"overlay_show": OverlayShow.ALWAYS}

    return {}
