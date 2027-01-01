"""A cell going on to its next video after a set time (#351).

Each video has a turn: it plays for the cell's play time, then the next one
takes its place, whatever is left of it; the one before or a random one where
that is what it does once finished. At the end of its list the cell does what it
is set to do there; a folder goes round to its start. Where each file was left is
kept (Video.file_positions), and it goes on from there when its turn comes again.

The time counts only while the video plays, and through a reload of it. A loop
keeps the video in its cell, and the rest of its turn for after the loop; a
question about it, or its bookmarks being edited, till that is done. A still
picture has a time of its own: see StillControl.
"""

from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QElapsedTimer, QTimer

from gridplayer.params.static import PLAY_TIMES_SEC, VideoEndAction
from gridplayer.widgets.video_block_guards import VideoBlockPart

if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock

# left this close to its end, a file starts over next time
NEAR_END_MS = 2000

# how soon a step put off for a question is tried again
_TRY_AGAIN_MS = 1000


class RotationControl(VideoBlockPart):
    def __init__(self, block: "VideoBlock") -> None:
        super().__init__(block)

        # the video whose turn it is and the time it has: with another of
        # either, a turn begins
        self._turn: tuple[Path | str, int] | None = None

        # what was left of the turn as it last began to count, or stopped;
        # None with nothing to count
        self._left_ms: int | None = None
        # since it began to count
        self._clock = QElapsedTimer()

        # a step asked for by the time, not taken yet: a folder tree may
        # take a while to look through
        self._is_step_due = False

        self._timer = QTimer(block)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._tick)

        block.loop_start_change.connect(self._follow)
        block.loop_end_change.connect(self._follow)

    @property
    def is_on(self) -> bool:
        return self._block.video_params.play_time_sec > 0

    @property
    def left_ms(self) -> int | None:
        """The time left of the turn, None for none."""

        if self._left_ms is None or not self._timer.isActive():
            return self._left_ms

        return max(self._left_ms - self._clock.elapsed(), 0)

    @property
    def is_step_due(self) -> bool:
        """A step asked for by the time is on its way."""

        return self._is_step_due

    def load_started(self) -> None:
        self._note_turn()

    def loaded(self) -> None:
        """Its turn from the start, or the rest of it for a video loaded
        again."""

        self._note_turn()

        if not self.is_on or self._block.is_still:
            self._stop_counting()
            self._left_ms = None
            return

        if self._left_ms is None:
            self._left_ms = self._full_ms

        self._follow()

    def player_gone(self) -> None:
        self._stop_counting()
        self._is_step_due = False

        # played again, it has a turn of its own
        if self._block.has_video and self._block.is_stopped:
            self._turn = None
            self._left_ms = None

    def set_time(self, seconds: int) -> None:
        """Played this long: the turn begins again."""

        self._block.video_params.play_time_sec = seconds

        self._stop_counting()
        self._left_ms = None

        if self._block.is_video_initialized:
            self.loaded()

    def time_dialog(self) -> None:
        seconds = self._block.ask(
            lambda: self._block.ctx.dialogs.ask_play_time(
                self._block.parent(), self._block.video_params.play_time_sec
            ),
            is_of_cell=True,
        )

        if seconds is not None:
            self.set_time(seconds)

    def is_time_other(self) -> bool:
        """Played for a time the menu has no item for."""

        return self._block.video_params.play_time_sec not in PLAY_TIMES_SEC

    def follow_pause(self) -> None:
        """Played or paused, by the viewer or by the app: the time left
        counts, or waits."""

        self._follow()

    def forget_step(self) -> None:
        self._is_step_due = False

    def take_stay(self) -> bool:
        """Whether the time's step led to the file playing already, the only
        one there is: it plays on, rather than from its start."""

        is_due, self._is_step_due = self._is_step_due, False

        return is_due

    def hold_step(self) -> bool:
        """Whether the video is to stay for now, a question about it open or
        its bookmarks being edited, which would go with it: tried again in a
        moment."""

        if not (self._block.bookmarker.is_editing or self._block.is_asking):
            return False

        self._is_step_due = False
        self._stop_counting()
        self._left_ms = _TRY_AGAIN_MS
        self._follow()

        return True

    def swap_position(self, new_uri: Path | str) -> int:
        """Keep where the file playing is, and say where the one to take its
        place was left: 0 for one not played yet, or with no play time."""

        if not self.is_on:
            return 0

        params = self._block.video_params

        # made anew: snapshots of the video share the one it has
        positions = {
            uri: position
            for uri, position in params.file_positions.items()
            if uri != params.uri
        }

        position = self._position_to_keep()
        if position > 0:
            positions[params.uri] = position

        params.file_positions = positions

        return positions.get(new_uri, 0)

    def _position_to_keep(self) -> int:
        block = self._block
        position = block.video_params.current_position

        if not block.is_video_initialized:
            return position

        if not block.is_seekable:
            return 0

        length = block.video_driver.length

        if length and length - position < NEAR_END_MS:
            return 0

        return position

    @property
    def _full_ms(self) -> int:
        return self._block.video_params.play_time_sec * 1000

    def _note_turn(self) -> None:
        params = self._block.video_params
        turn = (params.uri, params.play_time_sec)

        if turn != self._turn:
            self._turn = turn
            self._stop_counting()
            self._left_ms = None

    def _follow(self) -> None:
        """Count, or wait, as the video does."""

        if self._left_ms is None:
            return

        if not self._is_to_count():
            self._stop_counting()
        elif not self._timer.isActive():
            self._count()

    def _is_to_count(self) -> bool:
        block = self._block

        if not block.is_video_initialized or block.is_paused:
            return False

        # a loop set is for the video to stay in
        params = block.video_params
        return params.loop_start is None and params.loop_end is None

    def _stop_counting(self) -> None:
        self._left_ms = self.left_ms
        self._timer.stop()

    def _count(self) -> None:
        if self._left_ms is None:
            return

        self._clock.start()
        self._timer.start(self._left_ms)

    def _tick(self) -> None:
        if self._left_ms is None:
            return

        self._left_ms = max(self._left_ms - self._clock.elapsed(), 0)

        # a timer may be a little early
        if self._left_ms > 0:
            self._count()
            return

        self._time_out()

    def _time_out(self) -> None:
        # another turn, for a step that comes to nothing; another video
        # begins its own
        self._left_ms = self._full_ms
        self._follow()

        block = self._block
        media_list = block.media_list

        # the only one there is: what the list does at its end is not for it
        is_alone = media_list is not None and len(media_list.items) < 2

        if is_alone or not block.is_navigable or self.hold_step():
            return

        self._is_step_due = True

        if block.video_params.end_action == VideoEndAction.PREVIOUS_FILE:
            block.navigation.previous(is_end=True)
        else:
            block.navigation.next(is_end=True)

        # taken, or the list is over
        if not block.navigation.is_looking_for_next:
            self._is_step_due = False
