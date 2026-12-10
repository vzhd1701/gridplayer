"""A video's place in seeks synced by the time (#284, #321).

Its offset says where it is: the same moment that much later in its file
than in one at 0 (-0:03 for a camera started 3 s late). Videos follow one
another by a time shared by them all, each one's own time less its offset.

The shared time can be out of a video's file: before its start, or past its
end. It is held then, paused, on its first frame or its last, until the
shared time comes back into it, and plays on then if it was playing: played
from there, or by its end action, it would be out of step with the rest.
The others playing tell it when that is (follow_clock), and one about to
start is timed to start on the moment.
"""

import math
from enum import Enum, auto

from PyQt6.QtCore import QTimer

from gridplayer.dialogs.sync_offset import SetSyncOffsetDialog
from gridplayer.params.static import MAX_OFFSET_MS, SeekSyncMode
from gridplayer.utils.qt import translate
from gridplayer.utils.time_txt import get_time_txt, offset_txt
from gridplayer.widgets.video_block_guards import (
    VideoBlockPart,
    only_initialized,
    only_seekable,
)

# held on its last frame this far before its end: the end itself would be
# its end action's
END_HOLD_MS = 250

# a start this close is timed, not left to the next report of the time: VLC's
# can be 500 ms apart
START_REACH_MS = 600


def is_clock(block) -> bool:
    """Whether it tells the shared time: playing in it, where it says."""

    return (
        block.is_video_initialized
        and not block.is_live
        and not block.sync.is_held
        and not block.video_params.is_paused
    )


class SyncHold(Enum):
    # before its start, on its first frame
    WAITING = auto()
    # past its end, on its last frame
    ENDED = auto()


class SyncControl(VideoBlockPart):
    def __init__(self, block):
        super().__init__(block)

        self.hold: SyncHold | None = None
        # whether it plays once let go: as it was when held, as the play and
        # pause of the others it follows has it since
        self._is_paused_after = True

        # its start, timed by one playing
        self._start_timer = QTimer(block)
        self._start_timer.setSingleShot(True)
        self._start_timer.timeout.connect(self._start_on_time)
        self._clock = None

    @property
    def offset(self) -> int:
        return self._block.video_params.sync_offset_ms

    @property
    def is_held(self) -> bool:
        return self.hold is not None

    @property
    def is_paused_after(self) -> bool:
        return self._is_paused_after

    def shared_time(self, time_ms: int) -> int:
        """The time shared by the videos synced, at a time of this one's."""

        return time_ms - self.offset

    # the offset -----------------------------------------------------------

    def set_offset(self, offset_ms: int):
        """A new offset, this one moved by the difference while the others
        stay where they are: the step is seen as it is made.

        Held, or not playing, it is only taken: its place comes with the
        next seek or time of the others. Taken too where seeks don't go by
        the time, of no use until they do.
        """

        offset_ms = max(-MAX_OFFSET_MS, min(MAX_OFFSET_MS, offset_ms))
        block = self._block

        is_moved = (
            self._is_by_time()
            and block.is_video_initialized
            and not block.is_live
            and not self.is_held
        )
        shared_ms = self.shared_time(block.arriving_time) if is_moved else None

        self.take_offset(offset_ms, is_silent=False)

        if is_moved:
            self.go_to(shared_ms)

    def take_offset(self, offset_ms: int, is_silent: bool = True):
        """A new offset, where it is now: lined up where it is."""

        self._block.video_params.sync_offset_ms = offset_ms
        self.show_offset()

        if not is_silent:
            #: OFFSET is as "+0:03" or "-0:00.100"
            text = translate("Video Status", "Sync offset: {OFFSET}")
            self._block.info_change.emit(text.format(OFFSET=offset_txt(offset_ms)))

    def shift_offset(self, step_ms: int):
        self.set_offset(self.offset + step_ms)

    @only_initialized
    def shift_offset_frames(self, frames: int):
        ms_per_frame = self._block.video_driver.get_ms_per_frame()
        self.set_offset(self.offset + round(frames * ms_per_frame))

    def reset_offset(self):
        self.set_offset(0)

    def offset_dialog(self):
        offset_ms = SetSyncOffsetDialog.get_offset_ms(
            self.offset, parent=self._block.parent()
        )

        if offset_ms is not None:
            self.set_offset(offset_ms)

    def get_offset(self) -> str:
        return offset_txt(self.offset)

    def _is_by_time(self) -> bool:
        mode = getattr(self._block._ctx, "seek_sync_mode", None)
        return mode == SeekSyncMode.TIMECODE

    def show_offset(self):
        """The offset beside the time on the cell's bar, where seeks are
        synced by the time and it has one."""

        is_shown = self.offset and self._is_by_time()

        note = offset_txt(self.offset) if is_shown else ""
        self._block.sync_offset_note_change.emit(note)

    # the shared time --------------------------------------------------------

    @only_initialized
    @only_seekable
    def go_to(self, shared_ms: int):
        """Where the shared time is, in this video: held at its start or its
        end where that is out of it.

        Not one looping a part of its own: its loop has it, as for a seek of
        its own out of it.
        """

        block = self._block
        target_ms = shared_ms + self.offset
        length = block.video_driver.length

        is_own_loop = (
            block.video_params.loop_start is not None
            or block.video_params.loop_end is not None
        )

        if not is_own_loop and length > 0:
            if target_ms < 0:
                self._hold_at(SyncHold.WAITING, 0)
                self._tell(-target_ms)
                return

            if target_ms > length - END_HOLD_MS:
                self._hold_at(SyncHold.ENDED, max(0, length - END_HOLD_MS))
                self._tell(0)
                return

        self.let_go()
        block.seek(target_ms)

    def hold_at_end(self) -> bool:
        """Played to its end, looping, while another it follows by the time
        plays on: held on its last frame in place of starting over, out of
        step, and back in once the others are (as they loop, say). Whether
        it was."""

        block = self._block

        if not self._is_by_time() or self.is_held or block.is_live:
            return False

        params = block.video_params
        if params.loop_start is not None or params.loop_end is not None:
            return False

        length = block.video_driver.length
        if length <= 0 or not any(map(is_clock, self._others())):
            return False

        self._hold_at(SyncHold.ENDED, max(0, length - END_HOLD_MS))
        self._tell(0)
        return True

    def _others(self) -> list:
        blocks = getattr(self._block._ctx, "video_blocks", None) or ()
        return [vb for vb in blocks if vb is not self._block]

    def follow_clock(self, clock, clock_ms: int):
        """Another, playing, at a time of its own: held, this one goes back
        into the shared time once it is in its file, on the moment where it
        is waiting to start. Not while it loads again: held still, it has no
        time of its own until it is up."""

        if not self.is_held or not self._block.is_video_initialized:
            return

        shared_ms = clock.sync.shared_time(clock_ms)
        target_ms = shared_ms + self.offset

        if self.hold == SyncHold.ENDED:
            if target_ms <= self._block.video_driver.length - END_HOLD_MS:
                self.go_to(shared_ms)
            else:
                self._tell(0)
            return

        if target_ms >= 0:
            self.go_to(shared_ms)
            return

        left_ms = -target_ms
        self._tell(left_ms)

        if left_ms <= START_REACH_MS and not self._is_paused_after:
            self._clock = clock
            rate = clock.video_params.rate or 1
            self._start_timer.start(math.ceil(left_ms / rate))

    def _start_on_time(self):
        clock, self._clock = self._clock, None

        if self.hold != SyncHold.WAITING:
            return

        # paused meanwhile, or gone: its next report says when
        if not clock.is_video_initialized or clock.video_params.is_paused:
            return

        self.go_to(-self.offset)

    def _tell(self, left_ms: int):
        """How long until it starts, on the cell; or that it has ended."""

        if self.hold == SyncHold.WAITING:
            #: TIME is as "0:02"
            text = translate("Video Status", "Starts in {TIME}").format(
                TIME=get_time_txt(math.ceil(left_ms / 1000))
            )
        else:
            text = translate("Video Status", "Ended")

        self._block.info_change.emit(text)

    def _hold_at(self, hold: SyncHold, time_ms: int):
        block = self._block

        # as it is about to be: played along with others a moment ago, it is
        # to play again once let go (and is paused once that play lands)
        if not self.is_held:
            self._is_paused_after = block.is_paused_soon
            block.set_own_pause(True)

        self.hold = hold
        self._start_timer.stop()

        block.seek(time_ms)

    def let_go(self):
        """Back in the shared time: playing again if it was, or if the
        others it follows were made to play meanwhile."""

        if not self.is_held:
            return

        self.drop()

        if not self._is_paused_after:
            self._block.set_own_pause(False)

    def drop(self):
        """Not held any more, left as it is: played or paused by the viewer,
        loaded again."""

        self.hold = None
        self._start_timer.stop()
        self._clock = None

    def note_pause(self, is_paused: bool):
        """Played or paused along with others while held: done once let go."""

        self._is_paused_after = is_paused

        if is_paused:
            self._start_timer.stop()

    def reloaded(self):
        """Loaded again where it was held: still held, for the others' time
        to let it go; paused again, loaded playing as the hold's pause was
        still on its way. Played or stopped by the viewer, it was let go."""

        if not self.is_held:
            return

        self._start_timer.stop()
        self._clock = None
        self._block.set_own_pause(True)

    def forget_offset(self):
        """Another file in its cell: its moments are its own."""

        self.drop()
        self.take_offset(0)
