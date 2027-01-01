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

from gridplayer.params.static import PLAY_TIMES_SEC
from gridplayer.utils.media_lists.folder_navigator import StepBy
from gridplayer.widgets.countdown import Countdown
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
        # the time left of it: none with nothing to count
        self._countdown = Countdown(block, self._time_out)

        block.is_paused_change.connect(self._follow)
        block.loop_start_change.connect(self._follow)
        block.loop_end_change.connect(self._follow)

    @property
    def is_on(self) -> bool:
        return self._block.video_params.play_time_sec > 0

    @property
    def left_ms(self) -> int | None:
        """The time left of the turn, None for none."""

        return self._countdown.left_ms

    def load_started(self) -> None:
        self._note_turn()

    def loaded(self) -> None:
        """Its turn from the start, or the rest of it for a video loaded
        again."""

        self._note_turn()

        if not self.is_on or self._block.is_still:
            self._countdown.put(None)
            return

        if self.left_ms is None:
            self._countdown.put(self._full_ms)

        self._follow()

    def player_gone(self) -> None:
        self._countdown.wait()

        # played again, it has a turn of its own
        if self._block.has_video and self._block.is_stopped:
            self._countdown.put(None)

    def set_time(self, seconds: int) -> None:
        """Played this long: the turn begins again."""

        self._block.video_params.play_time_sec = seconds

        self._block.navigation.cancel_time_step()
        self._countdown.put(None)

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

    def hold_step(self) -> bool:
        """Whether the video is to stay for now, something open about it or a
        loop set as its folders were looked through: tried again in a moment."""

        if not (self._block.ending.is_to_stay or self._is_looped):
            return False

        self._countdown.put(_TRY_AGAIN_MS)
        self._follow()

        return True

    def swap_position(self, new_uri: Path | str) -> int:
        """Keep where the file playing is, and say where the one to take its
        place was left: 0 for one not played yet, or with no play time."""

        if not self.is_on:
            return 0

        params = self._block.video_params
        positions = {**params.file_positions, params.uri: self._position_to_keep()}

        # made anew: snapshots of the video share the one it has
        params.file_positions = {
            uri: position for uri, position in positions.items() if position > 0
        }

        return params.file_positions.get(new_uri, 0)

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
            self._countdown.put(None)

    def _follow(self) -> None:
        """Count, or wait, as the video plays or is paused, and as a loop is
        set or taken off."""

        if self._is_to_count():
            self._countdown.run()
        else:
            self._countdown.wait()

    def _is_to_count(self) -> bool:
        block = self._block

        if not block.is_video_initialized or block.is_paused:
            return False

        return not self._is_looped

    @property
    def _is_looped(self) -> bool:
        """A loop set is for the video to stay in."""

        params = self._block.video_params

        return params.loop_start is not None or params.loop_end is not None

    def _time_out(self) -> None:
        # another turn, for a step that comes to nothing; another video
        # begins its own
        self._countdown.put(self._full_ms)
        self._follow()

        navigation = self._block.navigation

        # the only one there is: what its list does at its end is not for it;
        # or the viewer's own step is still being taken
        if not navigation.has_others or navigation.is_next_on_its_way:
            return

        if self.hold_step():
            return

        self._block.ending.go_on(StepBy.TIME)
