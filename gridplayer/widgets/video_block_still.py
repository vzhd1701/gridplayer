"""A still picture's time on show.

A still has no time of its own to reach an end by: it is not a video of N
seconds (see docs/plans/IMAGES.md). The cell shows it for its picture time,
then does what its end action says, as a video would at its end. Loop goes
on to the next file: a still looped would only stay, which a picture time of
0 ("Keep showing") is for. With nothing to go on to, it stays.

The time left counts down only while the cell plays: Play/Pause pauses it,
and is not offered where nothing counts. It shows where a video's time is,
"Next in 4 s", and nothing where there is nothing to count.
"""

import math

from PyQt6.QtCore import QElapsedTimer, QTimer

from gridplayer.dialogs.input_dialog import QCustomSpinboxInput
from gridplayer.params.static import (
    LIST_STEP_END_ACTIONS,
    MAX_PICTURE_TIME_SEC,
    PICTURE_TIMES_SEC,
    VideoEndAction,
)
from gridplayer.utils.qt import translate
from gridplayer.widgets.video_block_guards import VideoBlockPart

# the end actions that take a still out of its cell, the rest leaving it
_STEPS = LIST_STEP_END_ACTIONS | {VideoEndAction.LOOP_FILE}


def still_txt(end_action: VideoEndAction, left_ms: int) -> str:
    """What the cell shows of the time left, counting down by the second."""

    seconds = max(math.ceil(left_ms / 1000), 1)

    if end_action == VideoEndAction.PAUSE:
        #: on a picture's bar, the time left: SECONDS is a number, as 4
        txt = translate("Show Pictures For", "Pause in {seconds} s")
    elif end_action == VideoEndAction.STOP:
        #: on a picture's bar, the time left: SECONDS is a number, as 4
        txt = translate("Show Pictures For", "Stop in {seconds} s")
    elif end_action == VideoEndAction.CLOSE:
        #: on a picture's bar, the time left: SECONDS is a number, as 4
        txt = translate("Show Pictures For", "Close in {seconds} s")
    else:
        #: on a picture's bar, the time left: SECONDS is a number, as 4
        txt = translate("Show Pictures For", "Next in {seconds} s")

    return txt.format(seconds=seconds)


def picture_time_dialog(parent, seconds: int) -> int | None:
    """A time to show pictures for, asked; None for none given."""

    return QCustomSpinboxInput.get_int(
        parent=parent,
        title=translate("Show Pictures For", "Show pictures for (sec)"),
        #: value of "Show pictures for" at 0: a picture stays until you move on
        special_text=translate("Show Pictures For", "Keep showing"),
        initial_value=seconds,
        _min=0,
        _max=MAX_PICTURE_TIME_SEC,
        cancel_value=None,
    )


class StillControl(VideoBlockPart):
    def __init__(self, block):
        super().__init__(block)

        # the time left, None while there is none counting: not a still, or
        # one that stays
        self._left_ms: int | None = None
        # since the time left was last worked out, while it counts
        self._clock = QElapsedTimer()

        # fires at each whole second of the time left, and at its end
        self._timer = QTimer(block)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._tick)

    @property
    def left_ms(self) -> int | None:
        """The time left on show, None for none."""

        if self._left_ms is None:
            return None

        if self._timer.isActive():
            return max(self._left_ms - self._clock.elapsed(), 0)

        return self._left_ms

    @property
    def is_timed(self) -> bool:
        """Whether the still on show is to leave after its time: what
        Play/Pause would pause."""

        block = self._block

        if not block.is_still:
            return False

        params = block.video_params

        if params.picture_time_sec <= 0:
            return False

        return params.end_action not in _STEPS or block.is_navigable

    def loaded(self) -> None:
        """Its time from the start: a still just loaded, or none for a video."""

        if self._block.is_still:
            self._start_over()
        else:
            self.stop()

    def stop(self) -> None:
        """Nothing on show to count for: the video let go of."""

        self._timer.stop()
        self._left_ms = None
        self._block.still_txt_change.emit(None, False)

    def player_gone(self) -> None:
        self.stop()

    def set_time(self, seconds: int) -> None:
        """Shown this long: the time counts again from the start."""

        self._block.video_params.picture_time_sec = seconds

        if self._block.is_still:
            self._start_over()

    def time_dialog(self) -> None:
        seconds = picture_time_dialog(
            self._block.parent(), self._block.video_params.picture_time_sec
        )

        if seconds is not None:
            self.set_time(seconds)

    def is_time_other(self) -> bool:
        """Shown for a time the menu has no item for."""

        return self._block.video_params.picture_time_sec not in PICTURE_TIMES_SEC

    def refresh(self) -> None:
        """The end action changed: counting on where it was, from the start
        where it wasn't, or not at all."""

        if not self._block.is_still:
            return

        if not self.is_timed or self._left_ms is None:
            self._start_over()
            return

        self._show()

    def follow_pause(self) -> None:
        """Played or paused: the time left counts, or waits."""

        if not self._block.is_still:
            return

        if self._block.video_params.is_paused:
            self._left_ms = self.left_ms
            self._timer.stop()
            self._show()
            return

        # gone through, as Pause at Start leaves it: it counts again
        if self._left_ms is None:
            self._start_over()
            return

        # already counting: told again it plays
        if not self._timer.isActive():
            self._count()

    def _start_over(self) -> None:
        self._timer.stop()

        if self.is_timed:
            self._left_ms = self._block.video_params.picture_time_sec * 1000
        else:
            self._left_ms = None

        self._show()

        if not self._block.video_params.is_paused:
            self._count()

    def _count(self) -> None:
        if self._left_ms is None:
            return

        self._clock.start()

        # to the next whole second, where what is shown changes
        to_next = self._left_ms % 1000 or 1000
        self._timer.start(min(to_next, self._left_ms))

    def _tick(self) -> None:
        if self._left_ms is None:
            return

        self._left_ms = max(self._left_ms - self._clock.elapsed(), 0)

        if self._left_ms > 0:
            self._show()
            self._count()
            return

        self._left_ms = None
        self._show()
        self._end()

    def _end(self) -> None:
        block = self._block

        end_action = block.video_params.end_action

        # nothing to go back to the start of: only the pause
        if end_action == VideoEndAction.PAUSE:
            block.set_pause(True)
            return

        # a still looped would only stay: on to the next file
        if end_action == VideoEndAction.LOOP_FILE:
            block.navigation.next(is_end=True)
            return

        block.loop_end_action()

    def _show(self) -> None:
        left_ms = self.left_ms

        if left_ms is None:
            self._block.still_txt_change.emit("", self._block.is_pausable)
            return

        txt = still_txt(self._block.video_params.end_action, left_ms)
        self._block.still_txt_change.emit(txt, self._block.is_pausable)
