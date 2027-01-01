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
from typing import TYPE_CHECKING

from gridplayer.params.static import (
    LIST_STEP_END_ACTIONS,
    PICTURE_TIMES_SEC,
    VideoEndAction,
)
from gridplayer.utils.media_lists.folder_navigator import StepBy
from gridplayer.utils.qt import translate
from gridplayer.widgets.countdown import Countdown
from gridplayer.widgets.video_block_guards import VideoBlockPart

if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock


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


class StillControl(VideoBlockPart):
    def __init__(self, block: "VideoBlock") -> None:
        super().__init__(block)

        # the time left on show: none for what is no still, or one that stays
        self._countdown = Countdown(block, self._time_out, each_second=self._show)

    @property
    def left_ms(self) -> int | None:
        """The time left on show, None for none."""

        return self._countdown.left_ms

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

        self._countdown.put(None)
        self._block.still_txt_change.emit(None, False)

    def player_gone(self) -> None:
        self.stop()

    def set_time(self, seconds: int) -> None:
        """Shown this long: the time counts again from the start."""

        self._block.video_params.picture_time_sec = seconds

        if self._block.is_still:
            self._start_over()

    def time_dialog(self) -> None:
        seconds = self._block.ask(
            lambda: self._block.ctx.dialogs.ask_picture_time(
                self._block.parent(), self._block.video_params.picture_time_sec
            ),
            is_of_cell=True,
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

        if not self.is_timed or self.left_ms is None:
            self._start_over()
            return

        self._show()

    def follow_pause(self) -> None:
        """Played or paused: the time left counts, or waits."""

        if not self._block.is_still:
            return

        if self._block.is_paused:
            self._countdown.wait()
            self._show()
            return

        # gone through, as Pause at Start leaves it: it counts again
        if self.left_ms is None:
            self._start_over()
            return

        self._countdown.run()

    def _start_over(self) -> None:
        picture_time_sec = self._block.video_params.picture_time_sec
        self._countdown.put(picture_time_sec * 1000 if self.is_timed else None)

        self._show()

        if not self._block.is_paused:
            self._countdown.run()

    def _time_out(self) -> None:
        self._show()
        self._end()

    def _end(self) -> None:
        block = self._block

        end_action = block.video_params.end_action

        # nothing to go back to the start of: only the pause
        if end_action == VideoEndAction.PAUSE:
            block.set_pause(True, is_viewers=False)
            return

        # a still looped would only stay: on to the next file
        if end_action == VideoEndAction.LOOP_FILE:
            if not block.ending.hold_for_questions():
                block.navigation.next(by=StepBy.END)
            return

        block.ending.reach()

    def _show(self) -> None:
        left_ms = self.left_ms

        if left_ms is None:
            self._block.still_txt_change.emit("", self._block.is_pausable)
            return

        txt = still_txt(self._block.video_params.end_action, left_ms)
        self._block.still_txt_change.emit(txt, self._block.is_pausable)
