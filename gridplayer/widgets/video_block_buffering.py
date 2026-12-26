"""The spinner in the middle of a cell whose video has stopped moving while it
plays: waiting for more of a stream, or for a seek to land.

The players don't say so alike: mpv has paused-for-cache, VLC its buffering
events, and neither covers a seek waiting on the network, across every output
and process. Both report the time as it moves (see TimeAhead), so the wait is
told by the time standing still, playing, for a moment: long enough that a
hiccup shows nothing, and a video with few frames (a slideshow at 1 fps) isn't
taken for one waiting between them. The moment is of the video's own time:
played slower, VLC says it less often, once a second at 0.25x.

A timer goes off that long after the last move, put off by each: playing on,
it never does. Watched from the first move of a load on: a stream whose time
never moves (VLC says none of 0, as RTP's can stay) is left alone, as is a
picture, read whole before it plays, its time said only as its frame changes.
"""

from typing import TYPE_CHECKING

from PyQt6.QtCore import QTimer

from gridplayer.widgets.video_block_guards import VideoBlockPart
from gridplayer.widgets.video_block_recovery import STALL_END_MARGIN_MS

if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock


# standing still this long of its own time, playing, is waiting
WAIT_SHOWN_AFTER_MS = 1000

# or this many of its frames, for a video with few
WAIT_FRAMES = 2.5


class BufferingControl(VideoBlockPart):
    def __init__(self, block: "VideoBlock") -> None:
        super().__init__(block)

        self.is_waiting = False

        self._last_time_ms: int | None = None

        self._timer = QTimer(block)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._stood_still)

    def time_reported(self, time_ms: int) -> None:
        """Where the video is now, as its player said."""

        if time_ms != self._last_time_ms:
            self._last_time_ms = time_ms
            self.watch()

    def loaded(self) -> None:
        """Watched once its time first moves."""

        self._last_time_ms = None
        self.stop()

    def watch(self) -> None:
        """Playing from now, if it is: played again, its rate changed, or
        moved on."""

        self._set_waiting(False)

        if self._last_time_ms is not None and self._is_watched():
            self._timer.start(round(self._wait_ms()))
        else:
            self._timer.stop()

    def stop(self) -> None:
        """Its player let go of, or paused."""

        self._timer.stop()
        self._set_waiting(False)

    def player_gone(self) -> None:
        self.stop()

    def _stood_still(self) -> None:
        if not self._is_watched():
            self.stop()
            return

        block = self._block

        # held at the end, or about to go round: from when it goes on
        if block.video_driver.length > 0 and block.time >= (
            block.loop_end - STALL_END_MARGIN_MS
        ):
            self._timer.start(round(self._wait_ms()))
            return

        self._set_waiting(True)

    def _wait_ms(self) -> float:
        """How long it may stand still, by the clock: played faster, no
        less than the same."""

        frames_ms = WAIT_FRAMES * self._block.video_driver.get_ms_per_frame()
        rate = min(self._block.video_params.rate or 1, 1)

        return max(WAIT_SHOWN_AFTER_MS, frames_ms) / rate

    def _is_watched(self) -> bool:
        """Playing a video with a time to it: not paused, nor held by Sync for
        the others, nor a picture."""

        block = self._block

        return (
            block.video_driver is not None
            and block.is_video_initialized
            and not block.is_error
            and not block.is_stopped
            and not block.video_params.is_paused
            and not block.sync.is_held
            and not block.is_still
            and not block.is_picture
        )

    def _set_waiting(self, is_waiting: bool) -> None:
        if is_waiting == self.is_waiting:
            return

        self.is_waiting = is_waiting
        self._block.overlay.set_is_waiting(is_waiting)
