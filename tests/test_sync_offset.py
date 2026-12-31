"""Seeks synced by the time with an offset (#284, #321): each video as far
into its file as its offset says, held on its first frame or its last where
the moment is out of it, and playing on once it is back in it."""

from functools import partial
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, call, patch

import pytest
from PyQt6.QtCore import QObject

from gridplayer.params.static import SeekSyncMode, VideoInitialState
from gridplayer.player.managers.video_blocks import VideoBlocksManager
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.utils.time_txt import offset_txt
from gridplayer.widgets.cell_phase import CellPhase
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_navigation import NavigationControl
from gridplayer.widgets.video_block_sync import (
    CATCH_UP_GUESS_MAX_MS,
    CATCH_UP_TRIES,
    CATCH_UP_WITHIN_MS,
    END_HOLD_MS,
    SyncControl,
    SyncHold,
)
from tests.support.blocks import stand_in_dialogs, with_holds
from tests.support.managers import app_of, nothing_synced

LENGTH_MS = 60_000


class CellSeek:
    """Its seeks, there as soon as they are asked for."""

    def __init__(self, cell):
        self._cell = cell
        self.is_on_its_way = False
        self.is_time_from_before = False

    @property
    def arriving_time(self):
        cell = self._cell
        return cell.time if cell.going_to is None else cell.going_to

    def to(self, time_ms, is_viewers=True):
        self._cell.seeks.append(time_ms)
        self._cell.time = time_ms


class Cell(QObject):
    """What SyncControl asks of its block, with the seeks and pauses it was
    made to make; set_pause as the block's own, held or not."""

    is_seekable = VideoBlock.is_seekable

    def __init__(self, offset_ms=0, length_ms=LENGTH_MS, is_paused=False):
        super().__init__()
        self.video_params = SimpleNamespace(
            sync_offset_ms=offset_ms,
            loop_start=None,
            loop_end=None,
            is_paused=is_paused,
            rate=1.0,
        )
        self.video_driver = SimpleNamespace(length=length_ms)
        self.is_video_initialized = True
        self.is_live = False
        self.is_still = False
        self.seek = CellSeek(self)
        self.info_change = MagicMock()
        self.sync_offset_note_change = MagicMock()
        self.ctx = SimpleNamespace()
        PlaylistSettings().set("playlist/seek_sync_mode", SeekSyncMode.TIMECODE)
        self.id = "cell"
        self.seeks = []
        self.time = 0
        # where a seek on its way is going, the time saying where it was
        self.going_to = None
        # a play or pause sent and not yet reported: what it will be
        self.pause_on_its_way = None
        # told of what the viewer asks for
        self.navigation = Mock(spec=NavigationControl)
        self.sync = SyncControl(self)

    # not held by the app, but by SyncControl
    holds = frozenset()

    def let_go(self, *_holds):
        pass

    @property
    def is_paused(self):
        return self.video_params.is_paused

    @property
    def is_paused_soon(self):
        if self.pause_on_its_way is not None:
            return self.pause_on_its_way
        return self.video_params.is_paused

    is_pause_wanted = is_paused_soon

    def set_own_pause(self, paused):
        self.video_params.is_paused = paused

    def set_pause(self, paused):
        VideoBlock.set_pause(self, paused)


def _manager(*cells):
    manager = SimpleNamespace(
        _ctx=SimpleNamespace(video_blocks=list(cells)),
        **nothing_synced(),
    )
    manager.seek_others_timecode = partial(
        VideoBlocksManager.seek_others_timecode, manager
    )
    manager._is_lined_up_on_play = partial(
        VideoBlocksManager._is_lined_up_on_play, manager
    )
    manager.has_offsets = partial(VideoBlocksManager.has_offsets, manager)
    PlaylistSettings().set("playlist/seek_sync_mode", SeekSyncMode.TIMECODE)
    PlaylistSettings().set("playlist/pause_sync", True)
    manager._app = app_of(active_block={"block": None}, single_mode={"is_on": False})
    return manager


def _seek(leader, time_ms, *others):
    manager = _manager(leader, *others)
    VideoBlocksManager.seek_sync_timecode(manager, leader, time_ms)


class TestShared:
    @pytest.mark.parametrize(
        ("leader_offset", "follower_offset", "to"),
        [
            # no offsets: the same time, as before
            (0, 0, 10_000),
            # #321: a camera started 3 s late
            (0, -3_000, 7_000),
            # #284: A at 1:00 is B at 2:00
            (0, 60_000, 70_000),
            # the leader with an offset of its own
            (5_000, 0, 5_000),
            (5_000, -3_000, 2_000),
        ],
    )
    def test_the_others_go_to_the_same_moment(self, leader_offset, follower_offset, to):
        leader = Cell(leader_offset, length_ms=200_000)
        follower = Cell(follower_offset, length_ms=200_000)

        _seek(leader, 10_000, follower)

        assert follower.seeks == [to]
        assert not leader.seeks

    def test_seek_others_by_timecode_too(self):
        leader = Cell(0)
        follower = Cell(-3_000)

        VideoBlocksManager.seek_others_timecode(
            _manager(leader, follower), leader, 10_000
        )

        assert follower.seeks == [7_000]

    def test_a_frame_step_too(self):
        leader = Cell(0)
        leader.time = 10_000
        follower = Cell(-3_000)

        VideoBlocksManager.sync_frame_step(_manager(leader, follower), leader)

        assert follower.seeks == [7_000]

    def test_by_percent_offsets_are_left_out(self):
        leader = Cell(0)
        follower = MagicMock()
        manager = _manager(leader, follower)
        PlaylistSettings().set("playlist/seek_sync_mode", SeekSyncMode.PERCENT)

        VideoBlocksManager.seek_sync_percent(manager, leader, 0.25)

        follower.seek.to_percent.assert_called_once_with(0.25)
        assert not follower.sync.go_to.called


class TestHeld:
    def test_before_its_start_it_waits_on_its_first_frame(self):
        follower = Cell(-3_000)

        follower.sync.go_to(1_000)

        assert follower.sync.hold == SyncHold.WAITING
        assert follower.seeks == [0]
        assert follower.video_params.is_paused

    def test_past_its_end_it_stays_on_its_last_frame(self):
        follower = Cell(0, length_ms=5_000)

        follower.sync.go_to(9_000)

        assert follower.sync.hold == SyncHold.ENDED
        assert follower.seeks == [5_000 - END_HOLD_MS]
        assert follower.video_params.is_paused

    @pytest.mark.parametrize("was_paused", [False, True])
    def test_back_in_it_it_plays_as_it_did(self, was_paused):
        follower = Cell(0, length_ms=5_000, is_paused=was_paused)

        follower.sync.go_to(9_000)
        follower.sync.go_to(2_000)

        assert not follower.sync.is_held
        assert follower.seeks[-1] == 2_000
        assert follower.video_params.is_paused == was_paused

    def test_held_as_a_play_is_on_its_way_it_plays_once_back(self):
        follower = Cell(0, length_ms=5_000, is_paused=True)
        follower.pause_on_its_way = False

        follower.sync.go_to(9_000)
        follower.pause_on_its_way = None
        follower.sync.go_to(2_000)

        assert not follower.video_params.is_paused

    def test_held_twice_it_remembers_how_it_was_before(self):
        follower = Cell(0, length_ms=5_000)

        follower.sync.go_to(9_000)
        follower.sync.go_to(-1_000)
        follower.sync.go_to(2_000)

        assert not follower.video_params.is_paused

    def test_played_along_with_others_while_held_it_plays_once_back(self):
        follower = Cell(0, length_ms=5_000, is_paused=True)

        follower.sync.go_to(9_000)
        follower.set_pause(False)

        # still held
        assert follower.video_params.is_paused

        follower.sync.go_to(2_000)

        assert not follower.video_params.is_paused

    def test_reloaded_held_and_paused_it_stays_held(self):
        follower = Cell(0, length_ms=5_000)
        follower.sync.go_to(9_000)

        follower.sync.reloaded()

        assert follower.sync.hold == SyncHold.ENDED

    def test_loading_again_it_follows_no_clock(self):
        follower = Cell(0, length_ms=5_000)
        follower.sync.go_to(9_000)
        follower.is_video_initialized = False

        follower.sync.follow_clock(Cell(0), 1_000)

        assert follower.sync.hold == SyncHold.ENDED

    def test_reloaded_playing_it_is_paused_again(self):
        # loaded again as the hold's pause was on its way
        follower = Cell(0, length_ms=5_000)
        follower.sync.go_to(9_000)
        follower.video_params.is_paused = False

        follower.sync.reloaded()

        assert follower.sync.hold == SyncHold.ENDED
        assert follower.video_params.is_paused

    def test_one_looping_a_part_of_its_own_is_left_to_its_loop(self):
        follower = Cell(0, length_ms=5_000)
        follower.video_params.loop_end = 4_000

        follower.sync.go_to(9_000)

        assert not follower.sync.is_held
        assert follower.seeks == [9_000]

    def test_another_file_starts_at_no_offset(self):
        follower = Cell(-3_000, length_ms=5_000)
        follower.sync.go_to(9_000)

        follower.sync.forget_offset()

        assert follower.sync.offset == 0
        assert not follower.sync.is_held


class TestViewer:
    def _block(self):
        block = with_holds(MagicMock())
        block.is_video_initialized = True
        block._is_state_change_in_progress = False
        block.video_params.is_paused = True
        return block

    def test_play_pause_of_the_viewers_lets_go_of_a_held_one(self):
        block = self._block()

        VideoBlock.play_pause(block)

        block.sync.drop.assert_called_once_with()
        block.set_pause.assert_called_once_with(False)

    def test_a_frame_step_on_a_held_one_leaves_it_paused(self):
        block = self._block()
        block.is_live = False
        block.is_still = False

        VideoBlock.manual_seek(block, "seek.next_frame")

        block.sync.drop.assert_called_once_with()
        block.sync.let_go.assert_not_called()

    def test_a_jump_that_went_nowhere_leaves_it_held(self):
        block = self._block()
        block.is_live = False
        block.is_still = False
        block.bookmarker.previous.return_value = False

        VideoBlock.manual_seek(block, "bookmarker.previous")

        block.sync.let_go.assert_not_called()
        block.sync.drop.assert_not_called()

    def test_another_seek_lets_it_go(self):
        block = self._block()
        block.is_live = False
        block.is_still = False

        VideoBlock.manual_seek(block, "seek.to", 5_000)

        block.sync.let_go.assert_called_once_with()

    def test_stopped_by_the_viewer_it_is_out_of_the_time(self):
        block = self._block()

        block.is_closing = False
        VideoBlock.stop_playback(block)

        block.sync.drop.assert_called_once_with()

    def test_a_snapshot_puts_it_where_it_says(self):
        block = self._block()
        block.video_params.uri = "a.mp4"

        VideoBlock.apply_snapshot(block, SimpleNamespace(uri="b.mp4"))

        block.sync.drop.assert_called_once_with()

    def test_a_held_one_plays_others_pauses_once_back(self):
        block = self._block()
        block.sync.is_held = True

        VideoBlock.set_pause(block, False)

        block.sync.note_pause.assert_called_once_with(False)
        assert not block.set_own_pause.called


class TestAskedWhileOnItsWay:
    """A play or pause asked for while another is on its way: the last one,
    sent once that one has landed."""

    def _block(self):
        block = with_holds(MagicMock())
        block.is_video_initialized = True
        block._phase = CellPhase.READY
        block._is_state_change_in_progress = False
        block._wanted_pause = None
        block.video_params.is_paused = False
        block.set_own_pause = partial(VideoBlock.set_own_pause, block)
        block._pause_player = partial(VideoBlock._pause_player, block)
        block._send_pause = partial(VideoBlock._send_pause, block)
        block._ask_player = partial(VideoBlock._ask_player, block)
        block.take_pause = partial(VideoBlock.take_pause, block)
        block._set_playback_state.side_effect = lambda state: setattr(
            block.video_params, "is_paused", state == VideoInitialState.PAUSED
        )
        return block

    def test_held_and_let_go_before_its_pause_landed_it_plays(self):
        block = self._block()

        block.set_own_pause(True)
        block.set_own_pause(False)
        assert block.video_driver.set_pause.call_args_list == [call(True)]

        VideoBlock.playback_status_changed(block, True)

        assert block.video_driver.set_pause.call_args_list == [call(True), call(False)]

    def test_held_as_a_play_was_on_its_way_it_pauses_once_it_plays(self):
        block = self._block()
        block.video_params.is_paused = True

        block.set_own_pause(False)
        block.set_own_pause(True)
        VideoBlock.playback_status_changed(block, False)

        assert block.video_driver.set_pause.call_args_list == [call(False), call(True)]

    def test_nothing_more_where_it_landed_as_last_asked(self):
        block = self._block()

        block.set_own_pause(True)
        block.set_own_pause(False)
        block.set_own_pause(True)
        VideoBlock.playback_status_changed(block, True)

        assert block.video_driver.set_pause.call_args_list == [call(True)]

    def test_said_otherwise_after_it_was_sent_it_is_sent_again_once(self):
        # a pause sent as a load's play was still landing: the play said
        # after it, and again by a player that keeps to it
        block = self._block()

        block.set_own_pause(True)
        VideoBlock.playback_status_changed(block, False)
        VideoBlock.playback_status_changed(block, False)

        assert block.video_driver.set_pause.call_args_list == [call(True), call(True)]
        assert not block.video_params.is_paused

    def test_said_otherwise_after_another_was_sent_it_is_sent_again(self):
        block = self._block()

        block.set_own_pause(True)
        VideoBlock.playback_status_changed(block, False)
        VideoBlock.playback_status_changed(block, True)
        block.set_own_pause(False)
        VideoBlock.playback_status_changed(block, True)

        assert block.video_driver.set_pause.call_args_list == [
            call(True),
            call(True),
            call(False),
            call(False),
        ]

    def test_paused_soon_is_the_last_asked(self):
        block = self._block()

        block.set_own_pause(True)
        block.set_own_pause(False)

        assert not VideoBlock.is_paused_soon.fget(block)


class TestWaiting:
    """Held before its start, it starts as the others playing get there."""

    def _waiting(self, is_paused=False):
        # its 0:00 is the clock's 0:03
        follower = Cell(-3_000, is_paused=is_paused)
        follower.sync.go_to(0)
        clock = Cell(0)
        return follower, clock

    def test_it_says_how_long_until_it_starts(self):
        follower, clock = self._waiting()

        follower.sync.follow_clock(clock, 1_000)

        assert follower.sync.hold == SyncHold.WAITING
        follower.info_change.emit.assert_called_with("Starts in 0:02")

    def test_it_starts_once_the_time_has_come(self):
        follower, clock = self._waiting()

        follower.sync.follow_clock(clock, 3_300)

        assert not follower.sync.is_held
        assert follower.seeks[-1] == 300
        assert not follower.video_params.is_paused

    @pytest.mark.parametrize(("rate", "after_ms"), [(1.0, 200), (2.0, 100)])
    def test_a_start_close_by_is_timed(self, rate, after_ms):
        follower, clock = self._waiting()
        clock.video_params.rate = rate

        follower.sync.follow_clock(clock, 2_800)

        timer = follower.sync._start_timer
        assert follower.sync.is_held
        assert timer.isActive()
        assert timer.interval() == after_ms

        timer.stop()
        follower.sync._start_on_time()

        assert follower.seeks[-1] == 0
        assert not follower.video_params.is_paused

    def test_a_clock_paused_meanwhile_leaves_it_waiting(self):
        follower, clock = self._waiting()

        follower.sync.follow_clock(clock, 2_800)
        follower.sync._start_timer.stop()
        clock.video_params.is_paused = True
        follower.sync._start_on_time()

        assert follower.sync.hold == SyncHold.WAITING

    def test_one_paused_waits_on_paused(self):
        follower, clock = self._waiting(is_paused=True)

        follower.sync.follow_clock(clock, 2_800)

        assert not follower.sync._start_timer.isActive()

        follower.sync.follow_clock(clock, 3_300)

        assert not follower.sync.is_held
        assert follower.video_params.is_paused


class TestEnded:
    def test_it_stays_while_the_time_is_past_its_end(self):
        follower = Cell(0, length_ms=5_000)
        follower.sync.go_to(9_000)

        follower.sync.follow_clock(Cell(0), 9_500)

        assert follower.sync.hold == SyncHold.ENDED
        follower.info_change.emit.assert_called_with("Ended")

    def test_the_time_back_in_its_file_takes_it_back(self):
        # the one it follows looped round, say
        follower = Cell(0, length_ms=5_000)
        follower.sync.go_to(9_000)

        follower.sync.follow_clock(Cell(0), 1_000)

        assert not follower.sync.is_held
        assert follower.seeks[-1] == 1_000
        assert not follower.video_params.is_paused


class TestPlayedToItsEnd:
    """Looping, at its end while another plays on: held there in place of
    starting over out of step."""

    def _cells(self):
        ended = Cell(-3_000, length_ms=5_000)
        clock = Cell(0)
        cells = [ended, clock]
        for cell in cells:
            cell.ctx.video_blocks = cells
        return ended, clock

    def test_held_on_its_last_frame(self):
        ended, _clock = self._cells()

        assert ended.sync.hold_at_end()

        assert ended.sync.hold == SyncHold.ENDED
        assert ended.seeks == [5_000 - END_HOLD_MS]
        assert ended.video_params.is_paused
        assert not ended.sync.is_paused_after

    def test_back_in_as_the_other_loops(self):
        ended, clock = self._cells()
        ended.sync.hold_at_end()

        ended.sync.follow_clock(clock, 3_500)

        assert not ended.sync.is_held
        assert ended.seeks[-1] == 500
        assert not ended.video_params.is_paused

    @pytest.mark.parametrize("why", ["none playing", "own loop", "not by the time"])
    def test_with_nothing_to_wait_for_it_loops(self, why):
        ended, clock = self._cells()
        if why == "none playing":
            clock.video_params.is_paused = True
        elif why == "own loop":
            ended.video_params.loop_end = 4_000
        else:
            PlaylistSettings().set("playlist/seek_sync_mode", SeekSyncMode.PERCENT)

        assert not ended.sync.hold_at_end()
        assert not ended.sync.is_held


class TestClock:
    @pytest.mark.parametrize(
        "why", ["paused", "held", "seeking", "live", "a still", "not by the time"]
    )
    def test_only_one_playing_where_it_says_tells_the_time(self, why):
        clock = Cell(0)
        follower = Cell(-3_000)
        follower.sync.go_to(0)
        manager = _manager(clock, follower)
        if why == "paused":
            clock.video_params.is_paused = True
        elif why == "held":
            clock.sync.hold = SyncHold.ENDED
        elif why == "seeking":
            clock.seek.is_on_its_way = True
        elif why == "live":
            clock.is_live = True
        elif why == "a still":
            # VLC's clock runs on on a picture
            clock.is_still = True
        else:
            PlaylistSettings().set("playlist/seek_sync_mode", SeekSyncMode.PERCENT)

        VideoBlocksManager.follow_clock(manager, clock, 5_000, 0)

        assert follower.sync.hold == SyncHold.WAITING

    def test_one_playing_does(self):
        clock = Cell(0)
        follower = Cell(-3_000)
        follower.sync.go_to(0)

        VideoBlocksManager.follow_clock(_manager(clock, follower), clock, 5_000, 0)

        assert follower.seeks[-1] == 2_000


class TestCatchUp:
    """Put into the shared time while another plays, one that starts late
    is measured by the times of the one playing, and caught up."""

    @pytest.fixture
    def now(self):
        now = [100.0]
        with patch("gridplayer.widgets.video_block_sync.monotonic", lambda: now[0]):
            yield now

    def _cells(self):
        lead = Cell(0)
        lead.time = 10_000
        follow = Cell(-3_000)
        manager = _manager(lead, follow)
        # the lead at 0:10, the follower sent to its 0:07
        VideoBlocksManager.seek_others_timecode(manager, lead, 10_000)
        return manager, lead, follow

    def _played(self, now, manager, lead, follow, late_ms, reports=3, follow_from=None):
        """Both playing, the follower that far behind, each reporting its
        time every 250 ms, the lead first; from where they are (the follower
        from where it was last sent)."""

        lead_from = lead.time
        if follow_from is None:
            follow_from = follow.seeks[-1]
        for i in range(1, reports + 1):
            now[0] += 0.25
            played = i * 250
            lead.time = lead_from + played
            VideoBlocksManager.follow_clock(manager, lead, lead.time, 0)
            VideoBlocksManager.follow_clock(
                manager, follow, follow_from + played - late_ms, 0
            )
            self._seek_made(follow)

    @staticmethod
    def _seek_made(cell):
        """Its catch-up's seek, made once the report is done with."""

        timer = cell.sync._catch_up_timer
        if timer.isActive():
            timer.stop()
            cell.sync._seek_to_catch_up()

    def test_one_late_is_sent_ahead_by_as_much(self, now):
        manager, lead, follow = self._cells()

        self._played(now, manager, lead, follow, late_ms=800)

        # where the time is (0:10.75, its 0:07.75), and as far again as it
        # was late, as long as a seek is guessed to take at most
        assert follow.seeks == [7_000, 7_750 + CATCH_UP_GUESS_MAX_MS]

    def test_one_less_late_is_sent_ahead_by_less(self, now):
        manager, lead, follow = self._cells()

        self._played(now, manager, lead, follow, late_ms=300)

        assert follow.seeks == [7_000, 7_750 + 300]

    def test_its_seek_is_made_once_the_report_is_done_with(self, now):
        manager, lead, follow = self._cells()

        for i in range(1, 4):
            now[0] += 0.25
            VideoBlocksManager.follow_clock(manager, lead, 10_000 + i * 250, 0)
            VideoBlocksManager.follow_clock(manager, follow, 7_000 + i * 250 - 800, 0)

        # the driver reports the time from inside the seek
        assert follow.seeks == [7_000]
        assert follow.sync._catch_up_timer.isActive()

    @pytest.mark.parametrize(
        "meanwhile", ["left alone", "closed", "sent elsewhere", "paused"]
    )
    def test_not_sent_ahead_if_it_was_let_go_meanwhile(self, now, meanwhile):
        manager, lead, follow = self._cells()
        for i in range(1, 4):
            now[0] += 0.25
            VideoBlocksManager.follow_clock(manager, lead, 10_000 + i * 250, 0)
            VideoBlocksManager.follow_clock(manager, follow, 7_000 + i * 250 - 800, 0)

        if meanwhile == "left alone":
            now[0] += CATCH_UP_WITHIN_MS / 1000 + 1
        elif meanwhile == "closed":
            follow.is_video_initialized = False
        elif meanwhile == "sent elsewhere":
            follow.seek.is_on_its_way = True
        else:
            follow.pause_on_its_way = True
        self._seek_made(follow)

        assert follow.seeks == [7_000]
        # nor taken for how long its seek took
        assert follow.sync._catch_up_ahead_ms is None

    def test_not_to_a_time_said_before_it_was_sent(self, now):
        lead = Cell(0)
        follow = Cell(-3_000)
        manager = _manager(lead, follow)
        VideoBlocksManager.follow_clock(manager, lead, 10_000, 0)

        # the lead sent to 1:00, saying nothing until it lands
        lead.seek.is_on_its_way = True
        VideoBlocksManager.seek_others_timecode(manager, lead, 50_000)
        for i in range(1, 4):
            now[0] += 0.1
            VideoBlocksManager.follow_clock(manager, lead, 10_000 + i * 100, 0)
            VideoBlocksManager.follow_clock(manager, follow, 47_000 + i * 100, 0)
            self._seek_made(follow)

        assert follow.seeks == [47_000]

    def test_not_to_one_looping_a_part_of_its_own(self, now):
        manager, lead, follow = self._cells()
        lead.video_params.loop_start = 0

        self._played(now, manager, lead, follow, late_ms=800)

        assert follow.seeks == [7_000]

    def test_at_another_rate_by_the_clock_on_the_wall(self, now):
        manager, lead, follow = self._cells()
        lead.video_params.rate = follow.video_params.rate = 2.0

        for i in range(1, 4):
            now[0] += 0.25
            played = i * 500
            VideoBlocksManager.follow_clock(manager, lead, 10_000 + played, 0)
            VideoBlocksManager.follow_clock(manager, follow, 7_000 + played - 800, 0)
            self._seek_made(follow)

        # 800 ms of the video late is 400 of the wall: as far ahead, at 2x
        assert follow.seeks == [7_000, 8_500 + 400 * 2]

    def test_not_until_its_time_moves(self, now):
        manager, lead, follow = self._cells()

        # still where it waited, about to start, the lead on its way
        for i in range(1, 5):
            now[0] += 0.25
            VideoBlocksManager.follow_clock(manager, lead, 10_000 + i * 250, 0)
            VideoBlocksManager.follow_clock(manager, follow, 7_000, 0)

        assert follow.seeks == [7_000]

    def test_one_in_step_is_left_as_it_is(self, now):
        manager, lead, follow = self._cells()

        self._played(now, manager, lead, follow, late_ms=100)

        assert follow.seeks == [7_000]

    def test_one_in_step_then_stalled_is_caught_up(self, now):
        manager, lead, follow = self._cells()
        self._played(now, manager, lead, follow, late_ms=0)

        # stalled half a second after its first pictures
        self._played(now, manager, lead, follow, late_ms=500, follow_from=7_750)

        assert follow.seeks[-1] == 8_500 + 500

    def test_watched_so_long(self, now):
        manager, lead, follow = self._cells()
        self._played(now, manager, lead, follow, late_ms=0)

        now[0] += CATCH_UP_WITHIN_MS / 1000
        self._played(now, manager, lead, follow, late_ms=800)

        assert follow.seeks == [7_000]

    def test_one_still_late_is_sent_further_ahead(self, now):
        manager, lead, follow = self._cells()
        self._played(now, manager, lead, follow, late_ms=800)

        # sent 500 ms ahead, to its 0:08.25, it landed 300 ms short still:
        # its seek takes 800
        self._played(now, manager, lead, follow, late_ms=800)

        # where the time is (0:11.50, its 0:08.50), and 800 ahead
        assert follow.seeks == [7_000, 8_250, 8_500 + 800]

    def test_the_next_time_as_far_as_its_seek_took(self, now):
        manager, lead, follow = self._cells()
        self._played(now, manager, lead, follow, late_ms=800)
        self._played(now, manager, lead, follow, late_ms=800)

        # sent again, late again
        lead.time = 20_000
        VideoBlocksManager.seek_others_timecode(manager, lead, 20_000)
        self._played(now, manager, lead, follow, late_ms=2_000)

        assert follow.seeks[-1] == 17_750 + 800

    def test_only_so_many_times(self, now):
        manager, lead, follow = self._cells()

        # each try lands as far short as the first
        for i in range(CATCH_UP_TRIES + 1):
            self._played(now, manager, lead, follow, late_ms=800 * (i + 1))

        assert len(follow.seeks) == 1 + CATCH_UP_TRIES

    def test_left_out_of_step_it_is_no_clock(self, now):
        manager, lead, follow = self._cells()

        for i in range(CATCH_UP_TRIES + 1):
            self._played(now, manager, lead, follow, late_ms=800 * (i + 1))
        now[0] += CATCH_UP_WITHIN_MS / 1000

        assert not follow.sync.is_clock_to_catch_up_to
        assert lead.sync.is_clock_to_catch_up_to

    def test_what_a_seek_takes_is_learned_over_two(self, now):
        manager, lead, follow = self._cells()
        self._played(now, manager, lead, follow, late_ms=800)
        # 500 ahead, 300 short: 800; then 800 ahead, 200 short: 1000
        self._played(now, manager, lead, follow, late_ms=800)
        self._played(now, manager, lead, follow, late_ms=1_000)

        assert follow.sync._seek_takes_ms == (800 + 1_000) / 2

    def test_one_paused_is_not_sent_ahead(self, now):
        manager, lead, follow = self._cells()
        follow.video_params.is_paused = True

        self._played(now, manager, lead, follow, late_ms=800)

        assert follow.seeks == [7_000]

    def test_one_late_long_after_its_seek_is_not_sent_ahead(self, now):
        manager, lead, follow = self._cells()
        now[0] += CATCH_UP_WITHIN_MS / 1000

        self._played(now, manager, lead, follow, late_ms=800)

        assert follow.seeks == [7_000]

    def test_not_at_another_rate(self, now):
        manager, lead, follow = self._cells()
        follow.video_params.rate = 2.0

        self._played(now, manager, lead, follow, late_ms=800)

        assert follow.seeks == [7_000]

    def test_not_to_one_catching_up_itself(self, now):
        lead = Cell(0)
        first = Cell(-3_000)
        second = Cell(-1_000)
        manager = _manager(lead, first, second)
        VideoBlocksManager.seek_others_timecode(manager, lead, 10_000)

        for i in range(1, 6):
            now[0] += 0.25
            VideoBlocksManager.follow_clock(manager, second, 9_000 + i * 250, 0)
            VideoBlocksManager.follow_clock(manager, first, 6_000 + i * 250, 0)

        assert first.seeks == [7_000]

    def test_out_of_its_file_it_is_held_there(self, now):
        manager, lead, follow = self._cells()

        # sent to 0:10 by the lead, which went to 0:01
        lead.time = 1_000
        self._played(now, manager, lead, follow, late_ms=0)

        # its 0:00 is the lead's 0:03
        assert follow.sync.hold == SyncHold.WAITING
        assert follow.seeks[-1] == 0

    def test_one_leading_a_seek_is_not_caught_up(self, now):
        manager, lead, follow = self._cells()

        VideoBlocksManager.seek_others_timecode(manager, follow, 7_000)

        assert not follow.sync.is_catching_up
        assert lead.sync.is_catching_up

    def test_held_it_is_not(self, now):
        _, _, follow = self._cells()

        follow.sync.go_to(-5_000)

        assert not follow.sync.is_catching_up


class TestHoldWatched:
    """Held, it is seen to stay paused where it was held."""

    def _held(self):
        follow = Cell(0)
        follow.sync.go_to(LENGTH_MS)
        assert follow.sync.hold == SyncHold.ENDED
        return follow

    def _checked(self, cell):
        timer = cell.sync._hold_timer
        assert timer.isActive()
        timer.stop()
        cell.sync._check_hold()

    def test_a_seek_there_lost_is_made_again(self):
        follow = self._held()
        held_at = follow.seeks[-1]

        # gone round by mpv's own loop as it was made
        follow.time = 1
        self._checked(follow)

        assert follow.seeks == [held_at, held_at]

    def test_twice_at_most(self):
        follow = self._held()

        for _ in range(4):
            follow.time = 1
            self._checked(follow)

        assert len(follow.seeks) == 1 + 2

    def test_a_pause_lost_is_sent_again(self):
        follow = self._held()

        follow.video_params.is_paused = False
        self._checked(follow)

        assert follow.video_params.is_paused

    def test_where_it_was_held_it_is_left(self):
        follow = self._held()

        self._checked(follow)

        assert len(follow.seeks) == 1

    def test_once_let_go_it_is_not_watched(self):
        follow = self._held()

        follow.sync.let_go()

        assert not follow.sync._hold_timer.isActive()

    def test_a_seek_there_never_landing_is_made_again(self):
        follow = self._held()
        held_at = follow.seeks[-1]

        # gone round, its seek there lost: paused, nothing more said
        follow.time = 1
        follow.seek.is_on_its_way = True
        self._checked(follow)

        assert follow.seeks == [held_at, held_at]

    def test_not_while_it_loads(self):
        follow = self._held()

        follow.time = 1
        follow.is_video_initialized = False
        self._checked(follow)

        assert len(follow.seeks) == 1
        assert follow.sync._hold_timer.isActive()


class TestPlayLinesUp:
    def _cells(self, offset_ms):
        leader = Cell(0, is_paused=True)
        leader.time = 10_000
        follower = Cell(offset_ms, is_paused=True)
        follower.time = 1_000
        follower.isHidden = lambda: False
        return leader, follower

    def test_played_the_others_go_to_its_moment(self):
        leader, follower = self._cells(-3_000)

        VideoBlocksManager.sync_pause(_manager(leader, follower), leader, False)

        assert follower.seeks == [7_000]
        assert not follower.video_params.is_paused

    def test_to_where_it_is_going(self):
        leader, follower = self._cells(-3_000)
        # sent to 0:20 while paused: no time said yet
        leader.going_to = 20_000

        VideoBlocksManager.sync_pause(_manager(leader, follower), leader, False)

        assert follower.seeks == [17_000]

    def test_without_offsets_playing_seeks_none(self):
        leader, follower = self._cells(0)

        VideoBlocksManager.sync_pause(_manager(leader, follower), leader, False)

        assert not follower.seeks

    def test_pausing_seeks_none(self):
        leader, follower = self._cells(-3_000)

        VideoBlocksManager.sync_pause(_manager(leader, follower), leader, True)

        assert not follower.seeks

    def test_not_to_one_not_loaded_yet(self):
        # played from stopped: its time is where it was left, 0 for a stream
        leader, follower = self._cells(-3_000)
        leader.is_video_initialized = False

        VideoBlocksManager.sync_pause(_manager(leader, follower), leader, False)

        assert not follower.seeks

    def test_not_to_a_live_one_s_time(self):
        leader, follower = self._cells(-3_000)
        leader.is_live = True

        VideoBlocksManager.sync_pause(_manager(leader, follower), leader, False)

        assert not follower.seeks

    def test_synced_by_percent_playing_seeks_none(self):
        leader, follower = self._cells(-3_000)
        manager = _manager(leader, follower)
        PlaylistSettings().set("playlist/seek_sync_mode", SeekSyncMode.PERCENT)

        VideoBlocksManager.sync_pause(manager, leader, False)

        assert not follower.seeks


class TestSettingIt:
    def test_a_new_offset_moves_it_alone(self):
        cell = Cell(0)
        cell.time = 10_000

        cell.sync.set_offset(500)

        assert cell.sync.offset == 500
        assert cell.seeks == [10_500]
        cell.info_change.emit.assert_called_with("Sync offset: +0:00.500")
        cell.sync_offset_note_change.emit.assert_called_with("+0:00.500")

    @pytest.mark.parametrize("mode", [SeekSyncMode.PERCENT, SeekSyncMode.DISABLED])
    def test_where_seeks_don_t_go_by_the_time_it_is_only_taken(self, mode):
        cell = Cell(0)
        PlaylistSettings().set("playlist/seek_sync_mode", mode)
        cell.time = 500

        cell.sync.set_offset(-1_000)

        assert cell.sync.offset == -1_000
        assert not cell.seeks
        assert not cell.sync.is_held

    def test_held_it_is_only_taken(self):
        cell = Cell(-3_000)
        cell.sync.go_to(0)
        cell.seeks.clear()

        cell.sync.set_offset(-2_000)

        assert cell.sync.offset == -2_000
        assert not cell.seeks

    def test_a_frame_by_the_video_s_own(self):
        cell = Cell(0)
        cell.time = 10_000
        cell.video_driver.get_ms_per_frame = lambda: 40.0

        cell.sync.shift_offset_frames(-1)

        assert cell.sync.offset == -40
        assert cell.seeks == [9_960]

    @pytest.mark.parametrize(
        ("offset", "mode", "note"),
        [
            (3_000, SeekSyncMode.TIMECODE, "+0:03"),
            (0, SeekSyncMode.TIMECODE, ""),
            (3_000, SeekSyncMode.PERCENT, ""),
            (3_000, SeekSyncMode.DISABLED, ""),
        ],
    )
    def test_shown_on_the_bar_only_where_it_counts(self, offset, mode, note):
        cell = Cell(offset)
        PlaylistSettings().set("playlist/seek_sync_mode", mode)

        cell.sync.show_offset()

        cell.sync_offset_note_change.emit.assert_called_with(note)


class TestLineUp:
    def _manager(self, *cells, active=None):
        manager = _manager(*cells)
        manager._app.active_block.block = active
        manager._lined_up = partial(VideoBlocksManager._lined_up, manager)
        manager.choose_seek_sync_mode = MagicMock()
        return manager

    def test_what_each_shows_is_the_same_moment(self):
        a, b, c = Cell(0), Cell(0), Cell(0)
        a.time, b.time, c.time = 60_000, 120_000, 57_000

        VideoBlocksManager.line_up_offsets(self._manager(a, b, c, active=a))

        assert [x.sync.offset for x in (a, b, c)] == [0, 60_000, -3_000]
        assert not any(x.seeks for x in (a, b, c))

    def test_the_active_one_keeps_its_own(self):
        a, b = Cell(5_000), Cell(0)
        a.time, b.time = 60_000, 50_000

        VideoBlocksManager.line_up_offsets(self._manager(a, b, active=a))

        assert a.sync.offset == 5_000
        assert b.sync.offset == -5_000

    def test_seeks_go_by_the_time_from_then_on(self):
        a, b = Cell(0), Cell(0)
        manager = self._manager(a, b)
        PlaylistSettings().set("playlist/seek_sync_mode", SeekSyncMode.PERCENT)

        VideoBlocksManager.line_up_offsets(manager)

        manager.choose_seek_sync_mode.assert_called_once_with(SeekSyncMode.TIMECODE)

    def test_a_live_one_gets_no_offset(self):
        a, b, live = Cell(0), Cell(0), Cell(0)
        live.is_live = True
        a.time, b.time, live.time = 1_000, 2_000, 9_000

        VideoBlocksManager.line_up_offsets(self._manager(a, b, live, active=a))

        assert live.sync.offset == 0

    def test_cleared_each_stays_where_it_is(self):
        a, b = Cell(0), Cell(-3_000)
        manager = self._manager(a, b)

        assert VideoBlocksManager.has_offsets(manager)

        VideoBlocksManager.clear_offsets(manager)

        assert b.sync.offset == 0
        assert not b.seeks
        assert not VideoBlocksManager.has_offsets(manager)


@pytest.mark.parametrize(
    ("offset", "text"),
    [
        (0, "0:00"),
        (3_000, "+0:03"),
        (-3_000, "-0:03"),
        (100, "+0:00.100"),
        (-60_000, "-1:00"),
        (3_725_250, "+1:02:05.250"),
    ],
)
def test_an_offset_reads_signed(offset, text):
    assert offset_txt(offset) == text


@pytest.mark.parametrize(
    ("is_paused", "on_its_way", "wanted", "soon"),
    [
        (True, None, None, True),
        # a play on its way, a load to play among them
        (True, False, None, False),
        (False, True, None, True),
        # asked for after that one: what it will be in the end
        (False, True, False, False),
    ],
)
def test_paused_soon(is_paused, on_its_way, wanted, soon):
    block = SimpleNamespace(
        has_video=True,
        video_params=SimpleNamespace(is_paused=is_paused),
        _pause_on_its_way=on_its_way,
        _wanted_pause=wanted,
        _holds=set(),
    )

    assert VideoBlock.is_paused_soon.fget(block) == soon


@pytest.mark.parametrize(
    ("is_held", "is_paused_after", "is_paused", "meant"),
    [
        (False, True, False, True),
        (False, False, True, False),
        # held, paused: as it plays once let go
        (True, False, True, True),
        (True, True, True, False),
    ],
)
def test_meant_to_play(is_held, is_paused_after, is_paused, meant):
    block = SimpleNamespace(
        has_video=True,
        is_error=False,
        is_paused=is_paused,
        sync=SimpleNamespace(is_held=is_held, is_paused_after=is_paused_after),
        _holds=set(),
    )

    assert VideoBlock.is_meant_to_play.fget(block) == meant


class TestOutOfTimeSync:
    def test_seeks_no_longer_by_the_time_let_go_of_the_held(self):
        leader = Cell(0)
        follower = Cell(-3_000)
        follower.sync.go_to(0)
        manager = _manager(leader, follower)

        PlaylistSettings().set("playlist/seek_sync_mode", SeekSyncMode.DISABLED)
        VideoBlocksManager.apply_seek_sync_mode(manager)

        assert not follower.sync.is_held
        assert not follower.video_params.is_paused

    def test_seek_others_once_goes_to_the_same_time(self):
        leader = Cell(0)
        follower = Cell(-3_000)
        manager = _manager(leader, follower)
        PlaylistSettings().set("playlist/seek_sync_mode", SeekSyncMode.DISABLED)

        VideoBlocksManager.seek_others_timecode(manager, leader, 1_000)

        assert follower.seeks == [1_000]
        assert not follower.sync.is_held


class TestAllSeeks:
    """A seek of them all, synced by the time: made by the active one, the
    others following it to the same moment."""

    def _manager(self, *cells, active=None):
        manager = _manager(*cells)
        manager._app.active_block.block = active
        manager.parent = lambda: None
        manager._to_each = MagicMock()
        manager._seek_by_leader = partial(VideoBlocksManager._seek_by_leader, manager)
        for cell in cells:
            cell.manual_seek = MagicMock()
        return manager

    def _enter(self, manager, time_ms):
        manager._ctx.dialogs = stand_in_dialogs(ask_timecode=time_ms)

        VideoBlocksManager.cmd_seek_timecode(manager)

    def test_a_time_entered_is_the_active_one_s(self):
        a, b = Cell(0), Cell(-3_000)
        manager = self._manager(a, b, active=b)

        self._enter(manager, 10_000)

        b.manual_seek.assert_called_once_with("seek.to", 10_000)
        a.manual_seek.assert_not_called()
        manager._to_each.assert_not_called()

    def test_a_step(self):
        a, b = Cell(0), Cell(0)
        manager = self._manager(a, b, active=a)

        VideoBlocksManager.cmd_seek_step(manager, "short", 1)

        assert a.manual_seek.call_args.args[0] == "seek.by"
        manager._to_each.assert_not_called()

    def test_a_percent(self):
        a, b = Cell(0), Cell(0)
        manager = self._manager(a, b, active=a)

        VideoBlocksManager.cmd_all(manager, "seek.to_percent", 0.5)

        a.manual_seek.assert_called_once_with("seek.to_percent", 0.5)
        manager._to_each.assert_not_called()

    def test_not_led_by_a_live_one(self):
        live, b = Cell(0), Cell(0)
        live.is_live = True
        manager = self._manager(live, b, active=live)

        self._enter(manager, 10_000)

        b.manual_seek.assert_called_once_with("seek.to", 10_000)

    def test_elsewhere_each_its_own_way(self):
        a, b = Cell(0), Cell(0)
        manager = self._manager(a, b, active=a)
        PlaylistSettings().set("playlist/seek_sync_mode", SeekSyncMode.PERCENT)

        self._enter(manager, 10_000)
        VideoBlocksManager.cmd_all(manager, "seek.to_percent", 0.5)

        assert manager._to_each.call_args_list == [
            call("seek.to", 10_000),
            call("seek.to_percent", 0.5),
        ]
        a.manual_seek.assert_not_called()


def test_lined_up_a_held_one_plays_with_the_others():
    a = Cell(0)
    a.time = 10_000
    held = Cell(-30_000)
    held.sync.go_to(10_000)
    manager = _manager(a, held)
    manager._app.active_block.block = a
    manager._lined_up = partial(VideoBlocksManager._lined_up, manager)

    VideoBlocksManager.line_up_offsets(manager)

    assert held.sync.offset == -10_000
    assert not held.sync.is_held
    assert not held.video_params.is_paused
