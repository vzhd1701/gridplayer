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

Put into the shared time while another plays, it can start late: its seek
and its start take longer than those of the one it follows, by up to two
seconds on a slow machine. Nothing would take it back in step then: it is
measured against the time of one playing, and caught up (note_own_time).
"""

import logging
import math
from enum import Enum, auto
from statistics import median
from time import monotonic
from typing import TYPE_CHECKING

from PyQt6.QtCore import QTimer

from gridplayer.params.static import MAX_OFFSET_MS, SeekSyncMode
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.utils.qt import translate
from gridplayer.utils.time_txt import get_time_txt, offset_txt
from gridplayer.widgets.cell_phase import CellPhase
from gridplayer.widgets.video_block_guards import (
    VideoBlockPart,
    only_initialized,
    only_seekable,
)

if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock


# held on its last frame this far before its end: the end itself would be
# its end action's
END_HOLD_MS = 250

# a start this close is timed, not left to the next report of the time: VLC's
# can be 500 ms apart
START_REACH_MS = 600

# Out of step by this much within so long of being put into the shared
# time, or of the last try, it is caught up: by a seek ahead of where the
# time is by as long as a seek takes it, playing, to land. That is learned
# from where its tries landed, the last two taken together (one can stall a
# moment after landing); before, guessed from how late it was, up to half a
# second (late from a start, it can be two seconds late, where a seek takes
# half of one). Gone by the middle of a few reports of its own, a few times
# at most (VLC reports some files only every 500 ms, and a slow start takes
# two seconds), and no further ahead than that.
CATCH_UP_MS = 150
CATCH_UP_REPORTS = 2
CATCH_UP_TRIES = 2
CATCH_UP_WITHIN_MS = 5000
CATCH_UP_GUESS_MAX_MS = 500
CATCH_UP_AHEAD_MAX_MS = 1500

# the time of one playing taken on from its last report no further than
# this: VLC's can be 500 ms apart
CLOCK_REACH_MS = 600

# Held, it is seen to stay paused where it was held, this often for so many
# times: the seek there can be lost (mpv's own loop going round as it is
# made), and the pause too (a play still landing). Off by more than this, it
# is sent there again, twice at most.
HOLD_CHECK_MS = 400
HOLD_CHECKS = 8
HOLD_OFF_MS = 500
HOLD_SEEKS = 2


def is_clock(block: "VideoBlock") -> bool:
    """Whether it tells the shared time: playing in it, where it says."""

    return (
        block.is_video_initialized
        and block.is_seekable
        and not block.sync.is_held
        and not block.is_paused
    )


class SyncHold(Enum):
    # before its start, on its first frame
    WAITING = auto()
    # past its end, on its last frame
    ENDED = auto()


class SyncControl(VideoBlockPart):
    def __init__(self, block: "VideoBlock") -> None:
        super().__init__(block)

        self._log = logging.getLogger(self.__class__.__name__)

        self.hold: SyncHold | None = None
        # whether it plays once let go: as it was when held, as the play and
        # pause of the others it follows has it since
        self._is_paused_after = True

        # its start, timed by one playing
        self._start_timer = QTimer(block)
        self._start_timer.setSingleShot(True)
        self._start_timer.timeout.connect(self._start_on_time)
        self._clock: VideoBlock | None = None

        # to be caught up, and how: tries left, until when, how far ahead
        # the last try was aimed, until it is seen where it landed; how long
        # a seek takes it, playing, as learned from that; how far out of step
        # it was at each report of its own; its last time reported playing,
        # and the shared time one playing last said, when, at what rate
        self._catch_up_tries = 0
        self._catch_up_until = 0.0
        self._catch_up_ahead_ms: int | None = None
        self._seek_takes_ms: int | None = None
        self._gaps: list[float] = []
        self._own_ms: int | None = None
        self._clock_said: tuple[int, float, float] | None = None
        # whether it was left out of step: tries used up, or nowhere to go
        # in its file; no clock for others then
        self._is_left_out_of_step = False

        # the catch-up's seek, made once the report that called for it is
        # done with: the driver reports the time from inside the call
        self._catch_up_to_ms: int | None = None
        self._catch_up_timer = QTimer(block)
        self._catch_up_timer.setSingleShot(True)
        self._catch_up_timer.setInterval(0)
        self._catch_up_timer.timeout.connect(self._seek_to_catch_up)

        # where it was held, seen to stay there: see HOLD_CHECK_MS
        self._hold_ms = 0
        self._hold_checks = 0
        self._hold_seeks = 0
        self._hold_timer = QTimer(block)
        self._hold_timer.setSingleShot(True)
        self._hold_timer.setInterval(HOLD_CHECK_MS)
        self._hold_timer.timeout.connect(self._check_hold)

    @property
    def offset(self) -> int:
        return self._block.video_params.sync_offset_ms

    @property
    def is_held(self) -> bool:
        return self.hold is not None

    @property
    def is_paused_after(self) -> bool:
        return self._is_paused_after

    @property
    def is_waiting_to_play(self) -> bool:
        """Held before its start, to play from there."""

        return self.hold == SyncHold.WAITING and not self._is_paused_after

    @property
    def is_catching_up(self) -> bool:
        return monotonic() < self._catch_up_until

    @property
    def is_clock_to_catch_up_to(self) -> bool:
        """Whether its time is one to catch others up to: not catching up
        itself, nor left out of step, nor looping a part of its own."""

        return (
            not self.is_catching_up
            and not self._is_left_out_of_step
            and not self._is_own_loop()
        )

    def shared_time(self, time_ms: int) -> int:
        """The time shared by the videos synced, at a time of this one's."""

        return time_ms - self.offset

    # the offset -----------------------------------------------------------

    def set_offset(self, offset_ms: int) -> None:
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
            and block.is_seekable
            and not self.is_held
        )
        shared_ms = self.shared_time(block.seek.arriving_time) if is_moved else None

        self.take_offset(offset_ms, is_silent=False)

        if shared_ms is not None:
            self.go_to(shared_ms)

    def take_offset(self, offset_ms: int, is_silent: bool = True) -> None:
        """A new offset, where it is now: lined up where it is."""

        self._block.video_params.sync_offset_ms = offset_ms
        self.show_offset()

        if not is_silent:
            #: OFFSET is as "+0:03" or "-0:00.100"
            text = translate("Video Status", "Sync offset: {OFFSET}")
            self._block.info_change.emit(text.format(OFFSET=offset_txt(offset_ms)))

    def shift_offset(self, step_ms: int) -> None:
        self.set_offset(self.offset + step_ms)

    @only_initialized
    def shift_offset_frames(self, frames: int) -> None:
        ms_per_frame = self._block.video_driver.get_ms_per_frame()
        self.set_offset(self.offset + round(frames * ms_per_frame))

    def reset_offset(self) -> None:
        self.set_offset(0)

    def offset_dialog(self) -> None:
        offset_ms = self._block.ask(
            lambda: self._block.ctx.dialogs.ask_sync_offset(
                self._block.parent(), self.offset
            )
        )

        if offset_ms is not None:
            self.set_offset(offset_ms)

    def get_offset(self) -> str:
        return offset_txt(self.offset)

    def seek_mode(self) -> SeekSyncMode:
        """How the others follow this one's seeks."""

        return PlaylistSettings().get("playlist/seek_sync_mode")

    def _is_by_time(self) -> bool:
        return self.seek_mode() == SeekSyncMode.TIMECODE

    def show_offset(self) -> None:
        """The offset beside the time on the cell's bar, where seeks are
        synced by the time and it has one."""

        is_shown = self.offset and self._is_by_time()

        note = offset_txt(self.offset) if is_shown else ""
        self._block.sync_offset_note_change.emit(note)

    # the shared time --------------------------------------------------------

    @only_initialized
    @only_seekable
    def go_to(self, shared_ms: int) -> None:
        """Where the shared time is, in this video: held at its start or its
        end where that is out of it.

        Not one looping a part of its own: its loop has it, as for a seek of
        its own out of it.
        """

        block = self._block
        target_ms = shared_ms + self.offset
        length = block.video_driver.length

        is_own_loop = self._is_own_loop()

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
        block.seek.to(target_ms)

        if not is_own_loop:
            self._catch_up_from_here()

    def _is_own_loop(self) -> bool:
        params = self._block.video_params
        return params.loop_start is not None or params.loop_end is not None

    def hold_at_end(self) -> bool:
        """Played to its end, looping, while another it follows by the time
        plays on: held on its last frame in place of starting over, out of
        step, and back in once the others are (as they loop, say). Whether
        it was."""

        block = self._block

        if not self._is_by_time() or self.is_held or block.is_live:
            return False

        if self._is_own_loop():
            return False

        length = block.video_driver.length
        if length <= 0 or not any(map(is_clock, self._others())):
            return False

        self._hold_at(SyncHold.ENDED, max(0, length - END_HOLD_MS))
        self._tell(0)
        return True

    def _others(self) -> "list[VideoBlock]":
        return [vb for vb in self._block.ctx.video_blocks if vb is not self._block]

    def follow_clock(self, clock: "VideoBlock", clock_ms: int) -> None:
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

    def _start_on_time(self) -> None:
        clock, self._clock = self._clock, None

        if clock is None or self.hold != SyncHold.WAITING:
            return

        # paused meanwhile, or gone: its next report says when
        if not clock.is_video_initialized or clock.is_paused:
            return

        self.go_to(-self.offset)

    # catching up ------------------------------------------------------------

    def _catch_up_from_here(self) -> None:
        """Just put into the shared time: measured once playing, to be
        caught up if it started late."""

        self._catch_up_tries = CATCH_UP_TRIES
        self._catch_up_ahead_ms = None
        self._is_left_out_of_step = False
        # a time said before it was sent here: the one it follows may have
        # been sent elsewhere too, and says nothing until it lands
        self._clock_said = None
        self._try_again_soon()

    def _try_again_soon(self) -> None:
        self._catch_up_until = monotonic() + CATCH_UP_WITHIN_MS / 1000
        self._gaps = []
        self._own_ms = None

    def stop_catching_up(self) -> None:
        """Where it is now, kept: it leads the others, it is held."""

        self._catch_up_until = 0.0
        self._catch_up_ahead_ms = None
        self._gaps = []
        self._is_left_out_of_step = False
        self._catch_up_to_ms = None
        self._catch_up_timer.stop()

    def _give_up_catching_up(self) -> None:
        """Left as it is, out of step: watched no more, no clock for others."""

        self.stop_catching_up()
        self._is_left_out_of_step = True

    def note_clock(self, clock: "VideoBlock", clock_ms: int) -> None:
        """Another, playing, at a time of its own (a clock, not catching up
        itself): the shared time, for this one to be measured against."""

        rate = clock.video_params.rate or 1
        self._clock_said = (clock.sync.shared_time(clock_ms), monotonic(), rate)

    def note_own_time(self, time_ms: int) -> None:
        """A time of its own reported: just put into the shared time, it is
        measured against the last one playing said, and sent to where the
        time is by the time it gets there, if it is out of step.

        Only playing, where its seek went: its first time once played is
        where it waited, as it starts. Not where their times run apart: at
        another rate, or one live."""

        block = self._block

        if (
            block.seek.is_on_its_way
            or block.is_paused
            or block.is_paused_soon
            or self._catch_up_to_ms is not None
        ):
            self._own_ms = None
            self._gaps = []
            return

        last_ms, self._own_ms = self._own_ms, time_ms
        if (
            not self.is_catching_up
            or last_ms is None
            or time_ms <= last_ms
            or self._clock_said is None
            or block.is_live
            or self._is_own_loop()
        ):
            return

        clock_shared_ms, said_at, rate = self._clock_said
        since_ms = (monotonic() - said_at) * 1000
        if since_ms > CLOCK_REACH_MS or block.video_params.rate != rate:
            return

        shared_now_ms = clock_shared_ms + since_ms * rate
        self._gaps.append(self.shared_time(time_ms) - shared_now_ms)
        if len(self._gaps) < CATCH_UP_REPORTS:
            return

        gap_ms = median(self._gaps)
        self._gaps = []
        self._log.debug(
            f"{block.id}: {round(gap_ms)} ms out at {time_ms},"
            f" {self._catch_up_tries} tries left"
        )

        # the gap by the clock on the wall, as a seek takes: ahead_ms is
        gap_wall_ms = gap_ms / rate

        # where the last try landed: how long its seek took, with the last
        # learned
        if self._catch_up_ahead_ms is not None:
            takes_ms = self._catch_up_ahead_ms - gap_wall_ms
            if self._seek_takes_ms is not None:
                takes_ms = (takes_ms + self._seek_takes_ms) / 2
            self._seek_takes_ms = round(max(0, min(CATCH_UP_AHEAD_MAX_MS, takes_ms)))
            self._catch_up_ahead_ms = None

        # in step for now: watched still, as one just started can stall a
        # moment after its first pictures
        if abs(gap_ms) < CATCH_UP_MS:
            return

        if not self._catch_up_tries:
            self._log.debug(f"{block.id}: left out of step")
            self._give_up_catching_up()
            return

        self._catch_up_tries -= 1

        ahead_ms = self._seek_takes_ms
        if ahead_ms is None:
            guess_ms = min(-gap_wall_ms, CATCH_UP_GUESS_MAX_MS)
            ahead_ms = round(max(CATCH_UP_MS, guess_ms))

        target_ms = round(shared_now_ms + self.offset + ahead_ms * rate)
        self._catch_up_ahead_ms = ahead_ms
        self._catch_up_to_ms = target_ms
        self._catch_up_timer.start()

    def _seek_to_catch_up(self) -> None:
        target_ms, self._catch_up_to_ms = self._catch_up_to_ms, None
        block = self._block

        # let go, held, paused or sent elsewhere meanwhile
        if (
            target_ms is None
            or not self.is_catching_up
            or not block.is_video_initialized
            or block.seek.is_on_its_way
            or block.is_paused_soon
        ):
            self._catch_up_ahead_ms = None
            return

        # out of its file: held at its start or its end, as for any seek
        length = block.video_driver.length
        if target_ms < 0 or (length > 0 and target_ms > length - END_HOLD_MS):
            self._log.debug(f"{block.id}: caught up out of its file, {target_ms}")
            self.go_to(target_ms - self.offset)
            return

        self._log.debug(
            f"{block.id}: caught up to {target_ms}, {self._catch_up_ahead_ms} ms ahead"
        )
        self._try_again_soon()
        block.seek.to(target_ms, is_viewers=False)

    def _tell(self, left_ms: int) -> None:
        """How long until it starts, on the cell; or that it has ended."""

        if self.hold == SyncHold.WAITING:
            #: TIME is as "0:02"
            text = translate("Video Status", "Starts in {TIME}").format(
                TIME=get_time_txt(math.ceil(left_ms / 1000))
            )
        else:
            text = translate("Video Status", "Ended")

        self._block.info_change.emit(text)

    def _hold_at(self, hold: SyncHold, time_ms: int) -> None:
        block = self._block

        # as it is about to be: played along with others a moment ago, it is
        # to play again once let go (and is paused once that play lands)
        if not self.is_held:
            self._is_paused_after = block.is_pause_wanted
            block.set_own_pause(True)

        self.stop_catching_up()
        self.hold = hold
        self._start_timer.stop()

        block.seek.to(time_ms)
        self._watch_hold(time_ms)

    def _watch_hold(self, time_ms: int) -> None:
        self._hold_ms = time_ms
        self._hold_checks = HOLD_CHECKS
        self._hold_seeks = HOLD_SEEKS
        self._hold_timer.start()

    def _check_hold(self) -> None:
        """Still where it was held, paused: else paused and sent there again.
        Not while it loads: seen again later. Its seek there may be on its
        way still, never to land: lost by mpv as it goes round on its own,
        its time is where it went round to, and paused, nothing more is said.
        Made again, where it went slowly, it only lands as it would have."""

        block = self._block

        if not self.is_held or self._hold_checks <= 0:
            return

        self._hold_checks -= 1

        if not block.is_video_initialized:
            self._hold_timer.start()
            return

        if not block.is_paused_soon:
            self._log.debug(f"{block.id}: held, playing: paused again")
            block.set_own_pause(True)

        is_off = (
            block.seek.is_time_from_before
            or abs(block.time - self._hold_ms) > HOLD_OFF_MS
        )
        if is_off and self._hold_seeks > 0:
            self._log.debug(
                f"{block.id}: held at {self._hold_ms}, at {block.time}: sent again"
            )
            self._hold_seeks -= 1
            block.seek.to(self._hold_ms, is_viewers=False)

        self._hold_timer.start()

    def let_go(self) -> None:
        """Back in the shared time: playing again if it was, or if the
        others it follows were made to play meanwhile."""

        if not self.is_held:
            return

        self.drop()

        if not self._is_paused_after:
            self._block.set_own_pause(False)

    def drop(self) -> None:
        """Not held any more, left as it is: played or paused by the viewer,
        loaded again."""

        self.hold = None
        self._stop_watching()

    def _stop_watching(self) -> None:
        self._start_timer.stop()
        self._hold_timer.stop()
        self._clock = None
        self.stop_catching_up()

    def note_pause(self, is_paused: bool) -> None:
        """Played or paused along with others while held: done once let go."""

        self._is_paused_after = is_paused

        if is_paused:
            self._start_timer.stop()

    def cleaning_up(self) -> None:
        """One that failed stays: not held any more, its start timer
        stopped. Paused by its hold alone, it plays once tried again, and so
        does the next item of its list: nothing is left to let it go.

        One about to be tried again by itself is held still, see reloaded."""

        if self._block.phase is CellPhase.RECONNECTING:
            self._stop_watching()
            return

        if self.is_held and not self._is_paused_after and not self._block.is_closing:
            self._block.take_pause(False)

        self.drop()

    def reloaded(self) -> None:
        """Loaded again where it was held: still held, for the others' time
        to let it go; paused again, loaded playing as the hold's pause was
        still on its way. Played or stopped by the viewer, it was let go."""

        if not self.is_held:
            return

        self._start_timer.stop()
        self._clock = None
        self._block.set_own_pause(True)
        self._watch_hold(self._hold_ms)

    def forget_offset(self) -> None:
        """Another file in its cell: its moments are its own."""

        self.drop()
        self.take_offset(0)
