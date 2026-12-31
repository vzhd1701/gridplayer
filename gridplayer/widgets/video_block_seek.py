"""Where a video block is sent: to a time, by a step or a frame, at random, as
the viewer asks or the player does by itself; and whether it got there, by the
times its player reports.

Where a loop starts and ends is LoopControl's, what is done at the end is
EndingControl's.
"""

import random
from typing import TYPE_CHECKING

from PyQt6.QtCore import QTimer

from gridplayer.drivers.seek_landing import (
    SEEK_ARRIVAL_MS,
    SEEK_LANDING_MS,
    SeekLanding,
    arriving_time,
    is_loop_wrapped,
    seek_landing,
)
from gridplayer.params.static import SeekAim
from gridplayer.utils.video.step_sizes import seek_step_ms
from gridplayer.widgets.video_block_guards import (
    VideoBlockPart,
    only_initialized,
    only_seekable,
    only_with_video_tacks,
)

if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock

# A seek sends the time backwards the same way the end of a pass does, and the
# player takes a few time updates to settle on the new position. Loop detection
# stays off for this long after one, so an update sent before the seek landed
# is not mistaken for the video wrapping around.
SEEK_SETTLE_MS = 500

# On VLC, a seek of the viewer's made while the one before is still landing
# waits for it, the newest taking the place of any waiting, as mpv does of
# itself: VLC makes every seek asked (VideoDriverBase.makes_every_seek). A
# drag shows more of where it goes, 17 pictures against 4 for one of 60
# moves, and on a machine short of CPU 6 seeks of 20 are made. One that never
# says it landed -- VLC says no time while paused -- is given up on after
# this long, playing or paused.
SEEK_HOLD_MAX_MS = 1000
SEEK_HOLD_PAUSED_MS = 300

# A time from before a seek, reported after it, can be a little short of
# where the video was taken to be: VLC says a paused frame's own time, 19740
# for one sent to 19750.
SEEK_FROM_SHORT_MS = 50

# The seek waited for counts as made once the time is about where it went: VLC
# says the old place's until it gets to it. Exact, it lands a frame or so
# short on a file, seconds short on a stream (SEEK_LANDING_MS).
SEEK_MADE_SHORT_MS = 1000

# VLC's adaptive demuxer turns a seek down while it is still restarting its
# streams for the one before -- "not seekable" in its own log, and nothing
# else to say so -- and plays on from where that one took it. Made again once
# the time shows up where the seek could never have landed, it takes.
SEEK_RETRIES = 2


class SeekControl(VideoBlockPart):
    def __init__(self, block: "VideoBlock") -> None:
        super().__init__(block)

        # last time update seen, to tell a finished pass from a running one
        self._last_time: int | None = None

        self._seek_settle_timer = QTimer(block)
        self._seek_settle_timer.setSingleShot(True)
        self._seek_settle_timer.setInterval(SEEK_SETTLE_MS)

        # running while the last seek made has yet to land; a seek of the
        # viewer's made meanwhile waits, see SEEK_HOLD_MAX_MS
        self._seek_hold_timer = QTimer(block)
        self._seek_hold_timer.setSingleShot(True)
        self._seek_hold_timer.timeout.connect(self._make_held_seek)
        self._held_seek: tuple[int, bool, SeekAim] | None = None
        # where the last seek made went, and where the player said it was as
        # it was made, for telling when it is made
        self._seek_made_ms: int | None = None
        self._seek_from_ms: int | None = None
        self._reported_ms: int | None = None
        self._is_stepping = False

        # where the last seek was aimed, until the video is seen to get there;
        # the first time reported short of it; whether a time of its own has
        # been reported; and how many more times it may be made again. See
        # _follow_seek
        self._seek_target: int | None = None
        self._seek_landed_at: int | None = None
        self._is_seek_heard = False
        self._seek_retries = 0

        # the seek before the last, when the last was made before it landed
        self._seek_behind: int | None = None

        # a step by the player's own frames on its way, for the others to
        # follow once it lands
        self._is_step_sync_due = False

        # where the seek before the last was aimed, when the last was made
        # before it landed; and whether the last time reported is from before
        # the last seek
        self._seek_before_ms: int | None = None
        self._is_time_from_before = False

    def loaded(self) -> None:
        # a fresh player has no pass behind it to compare times against
        self._last_time = None

    def player_gone(self) -> None:
        # a seek made on it has nothing left to land on
        self._seek_target = None
        self._seek_behind = None
        self._seek_before_ms = None
        self._is_time_from_before = False
        self._held_seek = None
        self._seek_hold_timer.stop()
        self._reported_ms = None
        self._is_step_sync_due = False

    @only_initialized
    @only_seekable
    def to_percent(self, percent: float, aim: SeekAim = SeekAim.EXACT) -> None:
        seek_ms = int(percent * self._block.video_driver.length)

        self.to(seek_ms, aim=aim)

    @only_initialized
    @only_seekable
    def by_percent(self, shift_percent: float, aim: SeekAim = SeekAim.EXACT) -> None:
        seek_ms = int(shift_percent / 100 * self._block.video_driver.length)

        self.by(seek_ms, aim)

    @only_initialized
    @only_seekable
    def by(self, seek_ms: int, aim: SeekAim = SeekAim.EXACT) -> None:
        # its length not known yet, there is nothing to go round
        seek_stretch = max(self._block.loop.end - self._block.loop.start, 1)

        if seek_ms > 0 and self._block.time + seek_ms > self._block.loop.end:
            # Seeking past the end is the end arriving early, and a video that
            # is meant to move on when it gets there should move on here too.
            # Only where the end just starts the video over does the seek
            # carry on into the next pass, which is what keeps wheeling
            # through a looping video continuous.
            if not self._block.ending.is_a_loop:
                self._block.ending.reach()
                return

            rest = self._block.loop.end - self._block.time
            seek_set = seek_ms - rest
            seek_set = seek_set - (seek_set // seek_stretch) * seek_stretch

            new_time = self._block.loop.start + seek_set

        elif seek_ms < 0 and self._block.time + seek_ms < self._block.loop.start:
            seek_ms *= -1

            rest = self._block.time - self._block.loop.start
            seek_set = seek_ms - rest
            seek_set = seek_set - (seek_set // seek_stretch) * seek_stretch

            new_time = self._block.loop.end - seek_set

        else:
            new_time = self._block.time + seek_ms

        self.to(new_time, aim=aim)

    @only_initialized
    @only_seekable
    def by_step(self, slot: str, direction: int, aim: SeekAim = SeekAim.EXACT) -> None:
        """Seek by one of the playlist's steps, "short", "medium" or "long",
        forwards (direction 1) or back (-1)."""

        self.by(direction * seek_step_ms(slot), aim)

    @only_initialized
    @only_seekable
    def to_random(self, is_viewers: bool = True, aim: SeekAim = SeekAim.EXACT) -> None:
        random_ms = random.randint(self._block.loop.start, self._block.loop.end)

        self.to(random_ms, is_viewers=is_viewers, aim=aim)

    def to_loop_start(self) -> None:
        """Back to where a pass starts.

        Where a loop starts is the viewer's choice, a sponsor or not. Where
        the video starts is nobody's, and an intro there is skipped on every
        pass as it was on the first.
        """

        # going round on time, not waiting for the seek before it
        self.to(
            self._block.loop.start,
            is_viewers=self._block.video_params.loop_start is not None,
            can_wait=False,
        )

    @only_initialized
    @only_seekable
    def to_timecode(self) -> None:
        time_ms = self._block.ask(
            lambda: self._block.ctx.dialogs.ask_timecode(self._block.parent())
        )

        if time_ms is None:
            return

        self._block.manual_seek("seek.to", time_ms)

    @only_initialized
    @only_seekable
    def to(
        self,
        seek_ms: int,
        is_viewers: bool = True,
        aim: SeekAim = SeekAim.EXACT,
        can_wait: bool = True,
    ) -> None:
        """Go to a time, for the viewer or for the player itself, as exactly as
        what it's for needs: see SeekAim.

        A stretch to be skipped that a seek of the viewer's lands in is left
        to play, the viewer having gone there. One the player lands in, going
        round to the start or past another, is skipped as it would be if it
        were played into.

        One of the viewer's may wait for the one before (SEEK_HOLD_MAX_MS),
        unless it can't: a loop going round to a start the viewer set.
        """

        if seek_ms < self._block.loop.start or seek_ms > self._block.loop.end:
            seek_ms = self._block.loop.start

        # a step this takes the place of lands nowhere, for the others to follow
        if aim not in {SeekAim.NEXT_FRAME, SeekAim.PREVIOUS_FRAME}:
            self._is_step_sync_due = False

        # Made while the one before is landing, the viewer's waits for it.
        # Where it goes is the time already, for the bar and for the others
        # following this one. Not a frame step: every frame is to be seen.
        if (
            is_viewers
            and can_wait
            and not self._is_stepping
            and self._seek_hold_timer.isActive()
            and self._block.video_driver.makes_every_seek()
        ):
            self._held_seek = (seek_ms, is_viewers, aim)
            self._block.time = seek_ms
            return

        self._held_seek = None
        self._make_seek(seek_ms, is_viewers, aim)

    def _make_seek(self, seek_ms: int, is_viewers: bool, aim: SeekAim) -> None:
        # the viewer going back into the video stays in it, whatever file
        # its end was looking for
        if is_viewers:
            self._block.navigation.cancel_steps()

        # Marked before the seek is made, not after: the single process
        # drivers call libVLC on this very thread, and it reports the new time
        # from inside that call. Marked afterwards, a seek that moves the time
        # backwards -- wheeling past the end lands back at the start -- reads
        # as a finished pass, and the end action then stops the player from
        # inside libVLC, which deadlocks against the seek it is still making.
        self._last_time = seek_ms
        self._seek_settle_timer.start()

        # made before the one before it has landed, while the stream is still
        # restarting for that one, it is likely to be turned down
        is_behind = self._seek_target is not None and self._seek_landed_at is None
        behind = self._seek_target

        self._seek_target = seek_ms
        self._seek_landed_at = None
        self._is_seek_heard = False
        self._seek_before_ms = behind if is_behind else None
        self._is_time_from_before = False

        # one that close to the end can run into it before it is seen to
        # arrive, which is no sign of it having been turned down
        is_near_end = self._block.video_driver.length - seek_ms <= SEEK_ARRIVAL_MS
        self._seek_retries = (
            SEEK_RETRIES if self._block.stream.is_adaptive and not is_near_end else 0
        )
        self._seek_behind = behind if is_behind and self._seek_retries else None

        self._block.tell_seeking(seek_ms, is_viewers)
        self._block.time_ahead.cancel()

        self._block.time = seek_ms

        self._seek_made_ms = seek_ms
        self._seek_from_ms = self._reported_ms
        self._seek_hold_timer.start(
            SEEK_HOLD_PAUSED_MS if self._block.is_paused else SEEK_HOLD_MAX_MS
        )

        self._block.video_driver.set_time(seek_ms, aim)

    def _make_held_seek(self) -> None:
        """The seek of the viewer's that waited, if one did, checked again:
        the video, or its loop, may have changed meanwhile."""

        held, self._held_seek = self._held_seek, None

        if held is not None:
            self.to(*held)

    def _is_seek_made(self, new_time: int) -> bool:
        """Whether the player has got round to the last seek made, by a time
        it reported."""

        # VLC says it back as the seek is asked of it
        if new_time == self._seek_made_ms:
            return False

        if self._seek_made_ms is None:
            return True

        # still where it was: a drag's seek can go no further than that
        if self._is_played_on_from_before(new_time):
            return False

        # played on from where it went, for as long as a seek is waited on
        # at most
        played_ms = SEEK_HOLD_MAX_MS * max(self._block.video_params.rate, 1)

        short_ms = (
            SEEK_LANDING_MS if self._block.stream.is_adaptive else SEEK_MADE_SHORT_MS
        )

        return -short_ms <= new_time - self._seek_made_ms <= played_ms

    @property
    def going_to_ms(self) -> int | None:
        """Where the video is going, while the time reported is still from
        before: a seek of the viewer's waits for the one before, or the
        player hasn't got round to the last. None otherwise."""

        if self._held_seek is not None:
            return self._held_seek[0]

        return self._seek_target if self._is_time_from_before else None

    @property
    def is_time_from_before(self) -> bool:
        """Whether the player last said a time from before the last seek: the
        block's is where that goes, though it may never get there."""

        return self._is_time_from_before

    @property
    def arriving_time(self) -> int:
        """Where the video is, a seek still on its way counting as there already.

        Read off the time alone, a seek on a stream sits short of where it
        was aimed for a second or so: a jump to a chapter reads as still in
        the one before, so a press of next jumps to the same one again.
        """

        if self._held_seek is not None:
            return self._held_seek[0]

        return arriving_time(self._block.time, self._seek_target)

    @property
    def is_on_its_way(self) -> bool:
        """Whether the last seek has yet to be seen to land, or to be made."""

        return self._seek_target is not None or self._held_seek is not None

    def is_wrapped(self, new_time: int) -> bool:
        """Has the video begun another pass since the last time update?"""

        if self._seek_settle_timer.isActive():
            return False

        last_time, self._last_time = self._last_time, new_time

        return is_loop_wrapped(last_time, new_time, self._block.video_driver.length)

    def follow(self, new_time: int) -> bool:
        """The player says where it is: how the last seek does by it. True
        while the time is that seek's doing."""

        is_on_its_way = self._follow_seek(new_time)

        # VLC says a seek back as it is asked of it, before it is made
        if new_time != self._seek_made_ms:
            self._reported_ms = new_time

        # the seek waiting for it goes now, not from inside the driver's report
        if self._seek_hold_timer.isActive() and self._is_seek_made(new_time):
            self._seek_hold_timer.stop()
            QTimer.singleShot(0, self._make_held_seek)

        return is_on_its_way

    def _follow_seek(self, new_time: int) -> bool:
        """Keep up with the last seek, True while the time is its doing.

        That is while it lands, and while it is made again after the stream
        turned it down, the time then being where the one before it went.
        """

        target = self._seek_target
        self._is_time_from_before = False

        if target is None:
            return False

        rate = self._block.video_params.rate

        if self._seek_behind is not None and new_time != target:
            behind, self._seek_behind = self._seek_behind, None

            # the one before it repeated back, which says nothing yet
            if new_time == behind:
                self._seek_behind = behind
                return True

            # The first word since, and it is the one before landing. How far
            # that is from this one's aim cannot tell them apart on a short
            # video: every time there is near enough to be this one landing.
            is_behinds = seek_landing(new_time, behind, None, rate) is not (
                SeekLanding.ASTRAY
            )
            is_this_ones = seek_landing(new_time, target, None, rate) is (
                SeekLanding.ARRIVED
            )

            if is_behinds and not is_this_ones:
                return self._seek_again(new_time)

        landing = seek_landing(new_time, target, self._seek_landed_at, rate)

        if landing is not SeekLanding.ASTRAY:
            self._is_seek_heard = True

        if landing is SeekLanding.LANDING:
            if new_time != target and self._seek_landed_at is None:
                self._seek_landed_at = new_time
            return True

        if landing is SeekLanding.ASTRAY and self._seek_retries > 0:
            return self._seek_again(new_time)

        # A file's time from before the seek, reported after it: the
        # player's reports queue up behind it on a slow machine. Taken as
        # where it went, it would send those following it there by the time;
        # nor is it a pass going round, from where the seek goes. Not once
        # one of the seek's own has come: those after it are later still.
        # From before is also where the seek before it went, landing only now.
        if (
            landing is SeekLanding.ASTRAY
            and not self._is_seek_heard
            and (
                self._is_played_on_from_before(new_time, SEEK_FROM_SHORT_MS)
                or self._is_played_on(
                    new_time, self._seek_before_ms, SEEK_FROM_SHORT_MS
                )
            )
        ):
            self._is_time_from_before = True
            self._last_time = target
            return True

        self._seek_target = None
        return False

    def _is_played_on_from_before(self, new_time: int, short_ms: int = 0) -> bool:
        """Whether a time reported after the last seek is on from where the
        video was as it was made (or up to short_ms short of it), for as long
        as a seek is waited on at most: where it was played on to, the seek
        not made yet."""

        return self._is_played_on(new_time, self._seek_from_ms, short_ms)

    def _is_played_on(self, new_time: int, from_ms: int | None, short_ms: int) -> bool:
        """Whether a time is on from from_ms (or up to short_ms short of it),
        for as long as a seek is waited on at most."""

        if from_ms is None:
            return False

        played_ms = SEEK_HOLD_MAX_MS * max(self._block.video_params.rate, 1)

        return -short_ms <= new_time - from_ms <= played_ms

    def _seek_again(self, new_time: int) -> bool:
        """Make the last seek again, the stream having turned it down."""

        self._seek_retries -= 1
        self._seek_landed_at = None

        self._block.log.debug(
            f"Seek to {self._seek_target} did not take, at {new_time} instead"
        )

        # not from in here: the driver would report the time from inside the
        # call, back into this one before it is done
        QTimer.singleShot(0, self._retry_seek)

        return True

    def _retry_seek(self) -> None:
        if self._seek_target is None or not self._block.is_video_initialized:
            return

        self._last_time = self._seek_target
        self._seek_settle_timer.start()

        self._block.video_driver.set_time(self._seek_target)

    @only_with_video_tacks
    @only_seekable
    @only_initialized
    def next_frame(self) -> bool | None:
        return self.step_frame(1)

    @only_with_video_tacks
    @only_seekable
    @only_initialized
    def previous_frame(self) -> bool | None:
        return self.step_frame(-1)

    @only_with_video_tacks
    @only_seekable
    @only_initialized
    def step_frame(self, frames: int) -> bool | None:
        """Pause, or go a frame on (1) or back (-1) when paused. True where the
        player goes by the video's own frames, which can come at any rate: it
        says once it has landed (frame_stepped)."""

        if not self._block.is_paused:
            self._block.set_pause(True)
            return None

        ms_per_frame = self._block.video_driver.get_ms_per_frame()

        # Counted from the frame the video is on rather than added to the
        # time it reports, so that steps rounded to whole milliseconds cannot
        # pile up their leftovers until a press lands back on the frame it
        # started from. The seek aims at the middle of the frame it wants,
        # since a whole millisecond lands on either side of a frame's edge.
        frame_no = int(self._block.time // ms_per_frame)
        new_time = round((frame_no + frames + 0.5) * ms_per_frame)

        # A step that leaves the loop goes round it or ends it, by the time.
        # Otherwise the time is the player's to go by where it has nothing
        # better, the frame rate being only an average.
        is_own = (
            abs(frames) == 1
            and self._block.loop.start <= new_time <= self._block.loop.end
            and self._block.video_driver.steps_own_frames()
        )

        if is_own:
            aim = SeekAim.NEXT_FRAME if frames > 0 else SeekAim.PREVIOUS_FRAME
        else:
            aim = SeekAim.EXACT

        self._is_stepping = True
        try:
            self.by(new_time - self._block.time, aim)
        finally:
            self._is_stepping = False

        # not False, which manual_seek takes for a seek that went nowhere
        return True if is_own else None

    def drop_step(self) -> None:
        """The others not to follow a step still on its way."""

        self._is_step_sync_due = False

    def sync_step(self) -> None:
        """The others to follow the step on its way, once it lands."""

        self._is_step_sync_due = True

    def frame_stepped(self) -> None:
        """A step by the player's own frames landed, at the time it said last."""

        # where it landed is where the step went, nowhere near the time guessed
        self._seek_target = None
        self._seek_landed_at = None

        if self._seek_hold_timer.isActive():
            self._seek_hold_timer.stop()
            QTimer.singleShot(0, self._make_held_seek)

        if self._is_step_sync_due:
            self._is_step_sync_due = False
            self._block.sync_stepped.emit()
