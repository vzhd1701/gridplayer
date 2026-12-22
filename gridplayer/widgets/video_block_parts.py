"""The parts of a VideoBlock: the one place that lists them."""

from typing import get_type_hints

from gridplayer.widgets.video_block_audio import AudioControl
from gridplayer.widgets.video_block_bookmarker import Bookmarker
from gridplayer.widgets.video_block_buffering import BufferingControl
from gridplayer.widgets.video_block_cell_size import CellSizeControl
from gridplayer.widgets.video_block_chapters import ChapterControl
from gridplayer.widgets.video_block_guards import VideoBlockPart
from gridplayer.widgets.video_block_hover import OverlayHover
from gridplayer.widgets.video_block_loop import LoopControl
from gridplayer.widgets.video_block_marks import CellMarks
from gridplayer.widgets.video_block_navigation import NavigationControl
from gridplayer.widgets.video_block_picture import PictureControl
from gridplayer.widgets.video_block_recovery import RecoveryControl
from gridplayer.widgets.video_block_screenshot import ScreenshotControl
from gridplayer.widgets.video_block_short_time import ShortTimeControl
from gridplayer.widgets.video_block_sponsorblock import SponsorBlockControl
from gridplayer.widgets.video_block_status import StatusControl
from gridplayer.widgets.video_block_still import StillControl
from gridplayer.widgets.video_block_stream import StreamControl
from gridplayer.widgets.video_block_subtitles import SubtitleControl
from gridplayer.widgets.video_block_sync import SyncControl
from gridplayer.widgets.video_block_time_ahead import TimeAhead
from gridplayer.widgets.video_block_view import ViewControl


class VideoBlockParts:
    """What a VideoBlock keeps its parts as. A new part goes here.

    In the order they are made, which is the order their seek bar marks are
    given in.
    """

    status: StatusControl
    bookmarker: Bookmarker
    view: ViewControl
    chapters: ChapterControl
    sponsorblock: SponsorBlockControl
    subtitles: SubtitleControl
    audio: AudioControl
    loop: LoopControl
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
    short_time: ShortTimeControl
    hover: OverlayHover
    buffering: BufferingControl

    def _make_parts(self) -> tuple[VideoBlockPart, ...]:
        """Each made and kept under its name, before the next is."""

        parts = []

        for name, part_class in part_classes().items():
            part = part_class(self)
            setattr(self, name, part)
            parts.append(part)

        return tuple(parts)


def part_classes() -> dict[str, type[VideoBlockPart]]:
    """The class of each part, by the name the block keeps it under."""

    return get_type_hints(VideoBlockParts)
