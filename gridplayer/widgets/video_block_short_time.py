"""A short video's time on the bar, moving smoothly.

The players report the time a few times a second (see video_block_time_ahead.py):
a video of a few seconds crosses its bar in a handful of jumps. Under
SHORT_VIDEO_MS (utils/time_txt.py), between reports the bar is moved on by the
cell's own clock and the rate, about every frame of the screen's, and the time
shows tenths of a second (VideoOverlay.set_position).

Only what is shown, while it is: the block's time stays the players'. A report
puts the bar where it says; a pause, a seek on its way or a report that is late
(the video may have stopped to buffer) leaves it there.
"""

from typing import TYPE_CHECKING

from PyQt6.QtCore import QElapsedTimer, Qt, QTimer

from gridplayer.utils.time_txt import is_short_video
from gridplayer.widgets.video_block_guards import VideoBlockPart
from gridplayer.widgets.video_block_time_ahead import REACH_MS

if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock


# about a screen's frame
_TICK_MS = 33


class ShortTimeControl(VideoBlockPart):
    def __init__(self, block: "VideoBlock") -> None:
        super().__init__(block)

        self._reported_ms = 0
        self._length_ms = 0
        # since the last report
        self._clock = QElapsedTimer()

        self._timer = QTimer(block)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(_TICK_MS)
        self._timer.timeout.connect(self._tick)

    def note(self, time_ms: int, length_ms: int) -> None:
        """The time reported, and shown as it is."""

        self._reported_ms = time_ms
        self._length_ms = length_ms
        self._clock.start()

        if self._is_moving():
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()

    def reached(self, time_ms: int) -> None:
        """A mark reached between reports (see VideoBlock.reach_time): the
        bar moves on from there."""

        if not self._timer.isActive():
            return

        self._reported_ms = time_ms
        self._clock.start()
        self._show(time_ms)

    def player_gone(self) -> None:
        """Nothing on show to move on."""

        self._timer.stop()
        self._length_ms = 0

    def _is_moving(self) -> bool:
        block = self._block

        # a length below 10 s, so neither live (-1) nor a still (0)
        if not is_short_video(self._length_ms):
            return False

        if not block.is_video_initialized or block.video_params.is_paused:
            return False

        # nothing to move with the bar put away: the next report after it
        # shows starts it again
        if not block.overlay.is_shown:
            return False

        return not (block.is_stopped or block.is_seek_on_its_way)

    def _tick(self) -> None:
        if not self._is_moving():
            self._timer.stop()
            # where the players last said
            self._show(self._reported_ms)
            return

        # no farther from a report than the next one may be
        elapsed_ms = min(self._clock.elapsed(), REACH_MS)
        shown_ms = self._reported_ms + elapsed_ms * self._block.video_params.rate

        # not past the end the next report goes round from
        self._show(min(round(shown_ms), self._block.loop_end or self._length_ms))

    def _show(self, time_ms: int) -> None:
        self._block.time_shown_change.emit(time_ms, self._length_ms)
