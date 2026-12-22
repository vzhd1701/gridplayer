"""The parts of a VideoBlock: the one place that lists them."""

import inspect
from collections.abc import Callable
from typing import TYPE_CHECKING, cast, get_type_hints

from gridplayer.widgets.video_block_audio import AudioControl
from gridplayer.widgets.video_block_bookmarker import Bookmarker
from gridplayer.widgets.video_block_buffering import BufferingControl
from gridplayer.widgets.video_block_cell_size import CellSizeControl
from gridplayer.widgets.video_block_chapters import ChapterControl
from gridplayer.widgets.video_block_ending import EndingControl
from gridplayer.widgets.video_block_guards import VideoBlockPart
from gridplayer.widgets.video_block_hover import OverlayHover
from gridplayer.widgets.video_block_loop import LoopControl
from gridplayer.widgets.video_block_marks import CellMarks
from gridplayer.widgets.video_block_navigation import NavigationControl
from gridplayer.widgets.video_block_opening import OpeningControl
from gridplayer.widgets.video_block_overlay import OverlayControl
from gridplayer.widgets.video_block_picture import PictureControl
from gridplayer.widgets.video_block_recovery import RecoveryControl
from gridplayer.widgets.video_block_rotation import RotationControl
from gridplayer.widgets.video_block_screenshot import ScreenshotControl
from gridplayer.widgets.video_block_seek import SeekControl
from gridplayer.widgets.video_block_short_time import ShortTimeControl
from gridplayer.widgets.video_block_status import StatusControl
from gridplayer.widgets.video_block_still import StillControl
from gridplayer.widgets.video_block_stream import StreamControl
from gridplayer.widgets.video_block_subtitles import SubtitleControl
from gridplayer.widgets.video_block_sync import SyncControl
from gridplayer.widgets.video_block_time_ahead import TimeAhead
from gridplayer.widgets.video_block_view import ViewControl

if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock


class VideoBlockParts:
    """What a VideoBlock keeps its parts as. A new part goes here.

    In the order they are made, which is the order their seek bar marks are
    given in.
    """

    overlay_control: OverlayControl
    status: StatusControl
    bookmarker: Bookmarker
    view: ViewControl
    chapters: ChapterControl
    subtitles: SubtitleControl
    audio: AudioControl
    loop: LoopControl
    seek: SeekControl
    ending: EndingControl
    screenshot: ScreenshotControl
    recovery: RecoveryControl
    stream: StreamControl
    navigation: NavigationControl
    cell_size: CellSizeControl
    time_ahead: TimeAhead
    picture: PictureControl
    marks: CellMarks
    sync: SyncControl
    still: StillControl
    rotation: RotationControl
    short_time: ShortTimeControl
    hover: OverlayHover
    buffering: BufferingControl
    # after those its link resolver is wired to as it is made
    opening: OpeningControl

    def _make_parts(self) -> tuple[VideoBlockPart, ...]:
        """Each made and kept under its name, before the next is."""

        # what has these is a video block
        block = cast("VideoBlock", self)
        parts = []

        for name, part_class in part_classes().items():
            part = part_class(block)
            setattr(self, name, part)
            parts.append(part)

        return tuple(parts)


# those registered: plugins'
_registered: dict[str, type[VideoBlockPart]] = {}


def register(name: str, part_class: type[VideoBlockPart]) -> Callable[[], None]:
    """One more part of every block, a plugin's, made after the block's own.
    Before the first block is made."""

    # imports this module
    from gridplayer.widgets.video_block import VideoBlock

    is_taken = name in part_classes() or hasattr(VideoBlock, name)
    if is_taken or name in _names_in_code_of(VideoBlock):
        raise ValueError(f"A video block has a {name!r} already")

    _registered[name] = part_class

    def undo() -> None:
        del _registered[name]

    return undo


def _names_in_code_of(cls: type) -> set[str]:
    """Every name its methods use, with what they keep on `self`, which the
    class itself doesn't have."""

    methods = (inspect.unwrap(m) for m in vars(cls).values() if callable(m))
    return {
        name
        for method in methods
        if inspect.isfunction(method)
        for name in method.__code__.co_names
    }


def part_classes() -> dict[str, type[VideoBlockPart]]:
    """The class of each part, by the name the block keeps it under."""

    return {**get_type_hints(VideoBlockParts), **_registered}
