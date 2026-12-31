"""A pause asked for of a cell with no video up yet, by Pause All or Single Mode:
kept, however far its load has got, and undone by a play asked for after it."""

import pytest

from gridplayer.models.media_list import ListItem, MediaList
from gridplayer.models.stream import Stream, Streams
from gridplayer.models.video import Video
from gridplayer.params.static import (
    ListFailAction,
    NetworkRetryMode,
    VideoEndAction,
    VideoInitialState,
)
from gridplayer.utils.media_lists.folder_index import FolderIndex, folder_index
from gridplayer.utils.url_resolve.static import ResolvedList, ResolvedVideo
from gridplayer.utils.url_resolve.url_resolve import VideoURLResolver
from gridplayer.widgets.cell_phase import CellPhase
from gridplayer.widgets.video_block_sync import SyncHold
from gridplayer.widgets.video_frame_dummy import VideoFrameDummy
from tests.support.files import touch
from tests.support.qt import wait_until

LINK = "https://site.example/watch"


class _SlowFrame(VideoFrameDummy):
    """A player that takes its time: `up()` once it has the video open, as it was
    given it, playing or paused."""

    def load_video(self, media_input):
        self._is_given_paused = media_input.is_paused

    def up(self):
        self.load_video_finish(self._fake_media_track)
        self.playback_status_changed.emit(self._is_given_paused)


@pytest.fixture
def make_cell(mocker, make_video_block):
    mocker.patch.object(VideoURLResolver, "resolve")

    def _make(uri=LINK, frame=None, **params):
        block = make_video_block(frame)
        params.setdefault("playback_state", VideoInitialState.PLAYING)
        params.setdefault("network_retry_mode", NetworkRetryMode.TIMES)
        block.set_video(Video(uri=uri, **params))
        return block

    return _make


def _resolve(block):
    streams = Streams({"360p": Stream(url="http://host/360p", protocol="http")})
    block.opening.take_resolved(
        ResolvedVideo(title="t", is_live=False, streams=streams)
    )


def _list_of(block, files, **params):
    media_list = block.ctx.lists.add(
        MediaList(items=[ListItem(uri=file) for file in files])
    )
    return Video(
        uri=files[0],
        list_id=media_list.id,
        list_index=0,
        end_action=VideoEndAction.NEXT_FILE,
        playback_state=VideoInitialState.PLAYING,
        **params,
    )


def test_its_link_looked_up_it_is_opened_paused(make_cell):
    cell = make_cell()

    cell.set_pause(True)
    assert not cell.is_meant_to_play
    _resolve(cell)

    assert cell.is_video_initialized
    assert cell.video_params.is_paused


def test_asked_to_play_again_it_plays(make_cell):
    cell = make_cell()

    cell.set_pause(True)
    cell.set_pause(False)
    _resolve(cell)

    assert not cell.video_params.is_paused


def test_given_to_its_player_already_it_is_paused_as_it_comes_up(make_cell, tmp_path):
    (file,) = touch(tmp_path, "a.mp4")
    cell = make_cell(file, _SlowFrame)

    cell.set_pause(True)
    assert not cell.is_meant_to_play
    cell.video_driver.up()

    assert cell.video_params.is_paused
    assert not cell.is_state_change_in_progress


def test_played_from_a_stop_and_paused_should_it_fail_it_is_tried_again_paused(
    make_cell,
):
    """What was to be sent to the player went with it."""

    cell = make_cell(playback_state=VideoInitialState.STOPPED)
    cell.set_pause(False)
    cell.set_pause(True)

    cell.network_error()
    cell.reload()
    _resolve(cell)

    assert cell.is_video_initialized
    assert cell.video_params.is_paused


def test_counting_down_to_a_reload_it_counts_on_and_is_opened_paused(make_cell):
    cell = make_cell()
    cell.network_error()

    cell.set_pause(True)

    assert cell.recovery._retry_timer.isActive()
    assert not cell.has_driver
    cell.recovery._countdown = 1
    cell.recovery._retry_tick()
    _resolve(cell)
    assert cell.video_params.is_paused


class TestItsListGoingOnPastAFailedItem:
    @pytest.fixture
    def cell(self, make_cell, tmp_path):
        files = touch(tmp_path, "a.mp4", "b.mp4")
        block = make_cell()
        block.set_video(
            _list_of(block, files, list_fail_action=ListFailAction.PLAY_NEXT)
        )
        block.video_driver_error("Player error")
        assert block.recovery.is_skip_counting
        block.next_file = files[1]
        return block

    def test_paused_the_next_is_opened_paused(self, cell):
        cell.set_pause(True)
        assert not cell.is_meant_to_play
        assert cell.recovery.is_skip_counting

        cell.recovery._skip()

        assert cell.video_params.uri == cell.next_file
        assert cell.is_video_initialized
        assert cell.video_params.is_paused

    def test_played_again_the_next_plays(self, cell):
        """As Single Mode is left."""

        cell.set_pause(True)
        cell.set_pause(False)
        assert cell.is_meant_to_play

        cell.recovery._skip()

        assert cell.video_params.uri == cell.next_file
        assert not cell.video_params.is_paused

    def test_paused_next_asked_for_plays(self, cell):
        cell.set_pause(True)

        cell.navigation.next()

        assert cell.video_params.uri == cell.next_file
        assert not cell.video_params.is_paused


class TestFailed:
    @pytest.fixture
    def cell(self, make_cell):
        block = make_cell(network_retry_mode=NetworkRetryMode.OFF)
        block.network_error()
        assert block.is_error
        return block

    def test_paused_with_all_it_plays_once_tried_again(self, cell):
        cell.set_pause(True)

        cell.reload()
        _resolve(cell)

        assert not cell.video_params.is_paused

    def test_played_it_is_left_as_it_is(self, cell):
        cell.set_pause(False)

        assert cell.is_error
        assert not cell.is_meant_to_play

    def test_paused_as_it_loaded_and_played_since_it_plays_once_tried_again(
        self, make_cell
    ):
        """As Single Mode pauses it out of sight, and is left."""

        cell = make_cell(network_retry_mode=NetworkRetryMode.OFF)
        cell.set_pause(True)
        cell.network_error()

        cell.set_pause(False)
        cell.reload()
        _resolve(cell)

        assert not cell.video_params.is_paused


class TestWaitingForItsList:
    @pytest.fixture
    def cell(self, make_cell, make_video_block):
        block = make_video_block()
        video = Video(uri=LINK, playback_state=VideoInitialState.PLAYING)
        block.ctx.lists.wait_for_list(video.id)
        block.set_video(video)
        assert block.is_loading
        assert not block.has_driver
        return block

    def _read(self, cell):
        cell.ctx.lists.stop_waiting(cell.video_params.id)

    def test_paused_its_list_is_opened_paused(self, cell, tmp_path):
        cell.set_pause(True)

        self._read(cell)
        files = touch(tmp_path, "a.mp4", "b.mp4")
        media_list = cell.ctx.lists.add(
            MediaList(items=[ListItem(uri=file) for file in files])
        )
        cell.navigation.play_read_list(media_list.id, 0)

        assert cell.video_params.uri == files[0]
        assert cell.is_video_initialized
        assert cell.video_params.is_paused

    @pytest.mark.parametrize("is_paused", [True, False])
    def test_the_first_of_its_list_what_it_waits_under_is_opened(
        self, make_video_block, tmp_path, is_paused
    ):
        """As several files added in one cell are: it waits under the first."""

        files = touch(tmp_path, "a.mp4", "b.mp4")
        cell = make_video_block()
        video = Video(uri=files[0], playback_state=VideoInitialState.PLAYING)
        cell.ctx.lists.wait_for_list(video.id)
        cell.set_video(video)
        assert cell.phase is CellPhase.WAITING
        cell.set_pause(is_paused)

        self._read(cell)
        media_list = cell.ctx.lists.add(
            MediaList(items=[ListItem(uri=file) for file in files])
        )
        cell.navigation.play_read_list(media_list.id, 0)

        assert cell.is_video_initialized
        assert cell.video_params.is_paused == is_paused
        assert cell.navigation.held_item.uri == files[0]

    def test_paused_its_link_a_video_after_all_is_opened_paused(self, cell):
        cell.set_pause(True)

        self._read(cell)
        cell.navigation.play_read(LINK)
        _resolve(cell)

        assert cell.is_video_initialized
        assert cell.video_params.is_paused

    def test_asked_to_play_its_link_a_video_after_all_plays(self, cell):
        """It was left at reading its list for good."""

        cell.set_pause(False)

        self._read(cell)
        cell.navigation.play_read(LINK)
        _resolve(cell)

        assert cell.is_video_initialized
        assert not cell.video_params.is_paused


def test_its_link_a_list_after_all_is_opened_paused(make_cell, tmp_path):
    cell = make_cell()
    cell.set_pause(True)
    files = touch(tmp_path, "a.mp4", "b.mp4")

    cell.navigation.link_was_a_list(
        ResolvedList(title="L", items=tuple(ListItem(uri=file) for file in files))
    )

    wait_until(lambda: cell.is_video_initialized)
    assert cell.video_params.uri == files[0]
    assert cell.video_params.is_paused


def test_its_file_gone_the_next_there_is_is_opened_paused(make_cell, tmp_path):
    cell = make_cell()
    gone, there = touch(tmp_path, "gone.mp4", "b.mp4")
    video = _list_of(cell, [gone, there])
    video.playback_state = VideoInitialState.PAUSED
    gone.unlink()

    cell.set_video(video)

    assert cell.video_params.uri == there
    assert cell.is_video_initialized
    assert cell.video_params.is_paused


def test_the_only_one_of_its_list_gone_it_says_so(make_cell, tmp_path):
    cell = make_cell()
    (gone,) = touch(tmp_path, "gone.mp4")
    video = _list_of(cell, [gone])
    gone.unlink()

    cell.set_video(video)

    assert cell.is_error


def test_its_file_gone_and_off_the_list_it_waits_for_it_is_opened(make_cell, tmp_path):
    """For its player to say the file is gone: the list read again says nothing
    to it any more."""

    cell = make_cell()
    (gone,) = touch(tmp_path, "gone.mp4")
    video = _list_of(cell, [gone])
    gone.unlink()
    cell.ctx.lists.expect_reading([video.list_id])
    cell.set_video(video)
    assert cell.phase is CellPhase.WAITING

    cell.navigation.leave_list()

    assert cell.is_video_initialized


@pytest.mark.parametrize("is_paused", [True, False])
@pytest.mark.parametrize("is_given_to_its_player", [True, False])
def test_a_snapshot_taken_as_it_loads_is_opened_as_it_says(
    make_cell, is_given_to_its_player, is_paused
):
    """Not as was asked of the cell before."""

    cell = make_cell(frame=_SlowFrame)
    if is_given_to_its_player:
        _resolve(cell)
    cell.set_pause(not is_paused)
    if is_paused:
        cell.set_pause(True)
        cell.set_pause(False)

    snapshot = cell.video_params.model_copy()
    snapshot.playback_state = (
        VideoInitialState.PAUSED if is_paused else VideoInitialState.PLAYING
    )
    cell.apply_snapshot(snapshot)
    _resolve(cell)
    cell.video_driver.up()

    assert cell.phase is CellPhase.READY
    assert cell.video_params.is_paused == is_paused


def test_a_snapshot_taken_as_a_stopped_one_is_played_is_opened_paused(make_cell):
    cell = make_cell(frame=_SlowFrame, playback_state=VideoInitialState.STOPPED)
    cell.set_pause(False)

    snapshot = cell.video_params.model_copy()
    snapshot.playback_state = VideoInitialState.PAUSED
    cell.apply_snapshot(snapshot)
    _resolve(cell)
    cell.video_driver.up()

    assert cell.video_params.is_paused


class TestFailedAsItWasHeldForTheOthers:
    """Held, it is paused, to play once let go; failed, nothing holds it, nor
    is to let it go. Tried again by itself, it is held till then as before."""

    @pytest.fixture
    def held(self, make_cell, tmp_path):
        files = touch(tmp_path, "a.mp4", "b.mp4")
        cell = make_cell()
        cell.set_video(_list_of(cell, files, list_fail_action=ListFailAction.PLAY_NEXT))
        cell.sync._hold_at(SyncHold.WAITING, 0)
        assert cell.video_params.is_paused
        return cell

    def test_the_next_of_its_list_plays(self, held):
        held.video_driver_error("Player error")
        assert held.is_meant_to_play

        held.recovery._skip()

        assert held.is_video_initialized
        assert not held.video_params.is_paused

    def test_paused_meanwhile_the_next_is_paused(self, held):
        held.set_pause(True)

        held.video_driver_error("Player error")
        held.recovery._skip()

        assert held.is_video_initialized
        assert held.video_params.is_paused

    def test_tried_again_by_itself_it_plays_once_the_others_are_there(self, make_cell):
        cell = make_cell()
        _resolve(cell)
        cell.sync._hold_at(SyncHold.WAITING, 0)
        cell.network_error()
        assert cell.is_meant_to_play

        cell.reload()
        _resolve(cell)

        assert cell.is_video_initialized
        assert cell.sync.is_held
        assert cell.is_meant_to_play

        other = make_cell()
        _resolve(other)
        cell.sync.follow_clock(other, 0)

        assert not cell.sync.is_held
        assert not cell.video_params.is_paused


def test_held_for_the_others_and_loading_again_it_is_paused_once_let_go(
    make_cell, tmp_path
):
    (file,) = touch(tmp_path, "a.mp4")
    cell = make_cell(file, _SlowFrame)
    cell.video_driver.up()
    cell.sync._hold_at(SyncHold.WAITING, 0)
    cell.reload()
    assert cell.is_loading
    assert cell.is_meant_to_play

    cell.set_pause(True)
    assert not cell.is_meant_to_play
    cell.video_driver.up()
    cell.sync.let_go()

    assert cell.video_params.is_paused


@pytest.mark.parametrize("asked", [(True,), (True, False)], ids=["paused", "played"])
def test_a_stopped_one_played_takes_what_is_asked_as_its_list_is_read(make_cell, asked):
    block = make_cell(
        frame=_SlowFrame, playback_state=VideoInitialState.STOPPED, read_as_list=True
    )
    block.set_pause(False)
    assert block.phase is CellPhase.WAITING

    for is_paused in asked:
        block.set_pause(is_paused)

    # one video after all
    block.video_params.read_as_list = None
    block.navigation.play_read(LINK)
    _resolve(block)
    block.video_driver.up()

    assert block.phase is CellPhase.READY
    assert block.video_params.is_paused == asked[-1]


@pytest.mark.parametrize("asked", [[True], [True, False]])
@pytest.mark.parametrize("is_failed", [False, True])
def test_led_back_to_its_own_file_it_does_what_was_asked_meanwhile(
    make_cell, tmp_path, mocker, asked, is_failed
):
    """Previous, with none played before, starts the one there over."""

    held = []
    mocker.patch.object(FolderIndex, "_start_scan", lambda _self, key: held.append(key))
    (file,) = touch(tmp_path, "a.mp4")
    cell = make_cell(
        file,
        frame=_SlowFrame,
        is_dir_recursive=True,
        end_action=VideoEndAction.SHUFFLE_FILE,
    )
    if is_failed:
        cell.error()
    cell.navigation.previous()
    (key,) = held

    for paused in asked:
        cell.set_pause(paused)
    index = folder_index()
    index._on_scanned("", index._scan(key), None)

    assert cell.phase is CellPhase.LOADING
    assert cell.video_params.is_paused == asked[-1]


def _look_up_slowly(mocker):
    mocker.patch.object(VideoURLResolver, "is_busy", True)


def test_a_snapshot_with_it_stopped_stops_one_whose_link_is_looked_up(
    make_cell, mocker
):
    _look_up_slowly(mocker)
    cell = make_cell(frame=_SlowFrame)
    asked = cell.opening.url_resolver
    snapshot = cell.video_params.model_copy()
    snapshot.playback_state = VideoInitialState.STOPPED

    cell.apply_snapshot(snapshot)

    assert asked.is_closed
    assert cell.is_stopped


def test_a_snapshot_with_it_stopped_stops_the_reading_of_its_list(make_video_block):
    cell = make_video_block()
    video = Video(uri=LINK, playback_state=VideoInitialState.PLAYING)
    reading = cell.ctx.lists.wait_for_list(video.id)
    cell.set_video(video)
    snapshot = cell.video_params.model_copy()
    snapshot.playback_state = VideoInitialState.STOPPED

    cell.apply_snapshot(snapshot)

    assert reading.is_set()
    assert cell.is_stopped


def test_a_snapshot_has_a_link_looked_up_once_at_a_time(make_cell, mocker):
    """Else both answers would be opened."""

    _look_up_slowly(mocker)
    cell = make_cell(frame=_SlowFrame)
    asked = cell.opening.url_resolver

    cell.apply_snapshot(cell.video_params.model_copy())

    assert asked.is_closed
    assert not cell.opening.url_resolver.is_closed
