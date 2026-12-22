"""A cell going on to its next video after a set time (#351).

Each video plays for the cell's play time, then the next one takes its
place, whatever is left of it: the one before or a random one where that is
what it does once finished. The list or the folder goes round to its start.
Where each file was left is kept (Video.file_positions), and it goes on from
there when its turn comes again.

The time counts only while the video plays. A still picture has a time of
its own: see StillControl.
"""

from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QTimer

from gridplayer.models.media_list import file_key
from gridplayer.params.static import VideoEndAction
from gridplayer.widgets.video_block_guards import VideoBlockPart

if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock

# left this close to its end, a file starts over next time
NEAR_END_MS = 2000


class RotationControl(VideoBlockPart):
    def __init__(self, block: "VideoBlock") -> None:
        super().__init__(block)

        # the time left while it doesn't count, None with nothing to count
        self._left_ms: int | None = None
        # a step asked for by the time, not taken yet: a folder tree may
        # take a while to look through
        self._is_step_due = False

        self._timer = QTimer(block)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._time_out)

    @property
    def is_on(self) -> bool:
        return self._block.video_params.play_time_sec > 0

    def loaded(self) -> None:
        """A video just loaded: its time from the start."""

        self.stop()

        if not self.is_on or self._block.is_still:
            return

        self._left_ms = self._block.video_params.play_time_sec * 1000
        self.follow_pause()

    def player_gone(self) -> None:
        self.stop()

    def stop(self) -> None:
        self._timer.stop()
        self._left_ms = None
        self._is_step_due = False

    def set_time(self, seconds: int) -> None:
        self._block.video_params.play_time_sec = seconds

        if self._block.is_video_initialized:
            self.loaded()

    def follow_pause(self) -> None:
        """Played or paused: the time left counts, or waits."""

        if self._left_ms is None:
            return

        if self._block.is_paused:
            if self._timer.isActive():
                self._left_ms = self._timer.remainingTime()
                self._timer.stop()
        elif not self._timer.isActive():
            self._timer.start(self._left_ms)

    def forget_step(self) -> None:
        self._is_step_due = False

    def take_stay(self) -> bool:
        """Whether the time's step led to the file playing already, the only
        one there is: it plays on, rather than from its start."""

        is_due, self._is_step_due = self._is_step_due, False

        return is_due

    def swap_position(self, new_uri: Path | str) -> int:
        """Keep where the file playing is, and say where the one to take its
        place was left: 0 for one not played yet, or with no play time."""

        if not self.is_on:
            return 0

        params = self._block.video_params
        old_key = file_key(params.uri)

        # made anew: snapshots of the video share the one it has
        positions = {
            key: position
            for key, position in params.file_positions.items()
            if key != old_key
        }

        position = self._position_to_keep()
        if position > 0:
            positions[old_key] = position

        params.file_positions = positions

        return positions.get(file_key(new_uri), 0)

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

    def _time_out(self) -> None:
        # counts again at once, for a step that comes to nothing; another
        # video loaded starts it over
        self.loaded()

        block = self._block

        # they would go away with the video: see _hold_end_for_bookmarks
        if not block.is_navigable or block.bookmarker.is_editing:
            return

        self._is_step_due = True

        # not as the end of the video: a list goes round whatever it does
        # once played through
        if block.video_params.end_action == VideoEndAction.PREVIOUS_FILE:
            block.navigation.previous()
        else:
            block.navigation.next()
