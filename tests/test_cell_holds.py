"""A cell held paused for a while by the app, minimized or by Single Mode: what the
viewer wants of it is kept, and is what it does once let go."""

from unittest.mock import Mock

import pytest

from gridplayer.models.media import DISABLED_TRACK
from gridplayer.models.video import Video
from gridplayer.params.static import VideoEndAction, VideoInitialState
from gridplayer.utils.media_lists.folder_index import FolderIndex, folder_index
from gridplayer.utils.media_lists.folder_navigator import StepBy
from gridplayer.utils.url_resolve.url_resolve import VideoURLResolver
from gridplayer.widgets import video_block
from gridplayer.widgets.cell_hold import CellHold
from gridplayer.widgets.cell_phase import CellPhase
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_audio import AudioControl
from gridplayer.widgets.video_block_sync import SyncHold
from gridplayer.widgets.video_frame_dummy import VideoFrameDummy
from tests.support.files import touch

AWAY = CellHold.AWAY
SINGLE = CellHold.SINGLE_MODE

PLAYING = VideoInitialState.PLAYING
PAUSED = VideoInitialState.PAUSED
STOPPED = VideoInitialState.STOPPED


class _Frame(VideoFrameDummy):
    """A player that takes its time: `up()` once it has the video open, `land()`
    once it has done what it was last told."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.is_still = None
        self.told = []

    def load_video(self, media_input):
        self.is_still = media_input.is_paused

    def up(self):
        self.ready()
        self.say()

    def ready(self):
        self.load_video_finish(self._fake_media_track)

    def say(self):
        self.playback_status_changed.emit(self.is_still)

    def set_pause(self, is_paused):
        self.told.append(is_paused)

    def land_one(self):
        self.is_still = self.told.pop(0)
        self.playback_status_changed.emit(self.is_still)

    def land(self):
        while self.told:
            self.land_one()


@pytest.fixture
def make_cell(mocker, make_video_block, tmp_path):
    mocker.patch.object(VideoURLResolver, "resolve")

    def _make(state=PLAYING, is_up=True, **params):
        (file,) = touch(tmp_path, "a.mp4")
        cell = make_video_block(_Frame)
        cell.set_video(Video(uri=file, playback_state=state, **params))
        if is_up and state is not STOPPED:
            cell.video_driver.up()
        return cell

    return _make


def _is_still(cell):
    """Whether its player stands still, once it has done all it was told."""

    cell.video_driver.land()
    assert not cell.is_state_change_in_progress
    return cell.video_driver.is_still


@pytest.mark.parametrize("state", [PLAYING, PAUSED])
def test_held_it_stands_still_and_let_go_it_does_as_the_viewer_wants(make_cell, state):
    cell = make_cell(state)

    cell.hold(AWAY)

    assert _is_still(cell)
    assert cell.is_paused
    assert not cell.is_meant_to_play
    assert cell.video_params.playback_state is state

    cell.let_go(AWAY)

    assert _is_still(cell) == (state is PAUSED)
    assert cell.is_paused == (state is PAUSED)
    assert cell.video_params.playback_state is state


def test_held_twice_it_plays_once_let_go_of_by_both(make_cell):
    cell = make_cell()
    cell.hold(SINGLE)
    cell.hold(AWAY)

    cell.let_go(SINGLE)
    assert _is_still(cell)

    cell.let_go(AWAY)
    assert not _is_still(cell)


def test_paused_with_all_while_held_it_stays_paused(make_cell):
    cell = make_cell()
    cell.hold(SINGLE)

    cell.set_pause(True)
    cell.let_go(SINGLE)

    assert _is_still(cell)
    assert cell.video_params.playback_state is PAUSED


def test_played_with_all_out_of_sight_it_plays_once_let_go(make_cell):
    cell = make_cell(PAUSED)
    cell.hold(SINGLE)

    cell.set_pause(False)

    assert _is_still(cell)
    assert cell.is_paused

    cell.let_go(SINGLE)

    assert not _is_still(cell)


def test_played_with_all_while_minimized_it_plays(make_cell):
    cell = make_cell()
    cell.hold(AWAY)

    cell.set_pause(False)

    assert not _is_still(cell)
    assert not cell.is_paused


@pytest.mark.parametrize("hold", CellHold)
def test_played_by_itself_it_is_held_no_more(make_cell, hold):
    cell = make_cell()
    cell.hold(hold)
    assert _is_still(cell)

    cell.play_pause()

    assert not _is_still(cell)
    assert not cell.holds

    cell.play_pause()

    assert _is_still(cell)
    assert cell.video_params.playback_state is PAUSED


@pytest.mark.parametrize("is_let_go", [False, True])
@pytest.mark.parametrize("is_landed", [False, True])
def test_held_as_a_pause_or_play_is_on_its_way(make_cell, is_landed, is_let_go):
    """The last asked for by the viewer is what it goes by."""

    for wanted in (True, False):
        cell = make_cell(PLAYING if wanted else PAUSED)
        cell.set_pause(wanted)
        if is_landed:
            cell.video_driver.land()

        cell.hold(AWAY)
        if is_let_go:
            cell.let_go(AWAY)

        assert _is_still(cell) == (wanted or not is_let_go)
        assert cell.video_params.is_paused == wanted


def test_held_and_let_go_at_once_it_plays(make_cell):
    cell = make_cell()

    cell.hold(AWAY)
    cell.let_go(AWAY)
    cell.hold(AWAY)
    cell.let_go(AWAY)

    assert not _is_still(cell)
    assert cell.video_params.playback_state is PLAYING


@pytest.mark.parametrize("is_let_go", [False, True])
def test_held_as_it_loads(make_cell, is_let_go):
    cell = make_cell(is_up=False)

    cell.hold(SINGLE)
    if is_let_go:
        cell.let_go(SINGLE)
    cell.video_driver.up()

    assert _is_still(cell) != is_let_go
    assert cell.video_params.playback_state is PLAYING


@pytest.mark.parametrize("is_let_go", [False, True])
def test_opened_held_it_comes_up_paused(make_cell, is_let_go):
    """Loaded again while held, and maybe let go before it is up."""

    cell = make_cell()
    cell.hold(SINGLE)
    cell.reload()
    assert cell.video_driver.is_still

    if is_let_go:
        cell.let_go(SINGLE)
    cell.video_driver.up()

    assert _is_still(cell) != is_let_go
    assert cell.video_params.playback_state is PLAYING


@pytest.mark.parametrize("is_opened_held", [False, True])
@pytest.mark.parametrize("is_let_go", [False, True])
def test_it_is_up_and_yet_to_say_whether_it_plays(make_cell, is_opened_held, is_let_go):
    """Its player says the one, and then the other: minimized and back, or the
    other way round, in between."""

    cell = make_cell()
    if is_opened_held:
        cell.hold(AWAY)
    cell.reload()
    turns = [cell.let_go, cell.hold] if is_opened_held else [cell.hold, cell.let_go]
    if is_opened_held == is_let_go:
        turns.append(turns[0])

    # the last of them once it is up
    for turn in turns[:-1]:
        turn(AWAY)
    cell.video_driver.ready()
    turns[-1](AWAY)
    cell.video_driver.say()

    assert _is_still(cell) != is_let_go
    assert cell.video_params.playback_state is PLAYING


@pytest.mark.parametrize("state", [PLAYING, PAUSED])
@pytest.mark.parametrize("is_held", [False, True])
def test_asked_twice_before_it_says_whether_it_plays(make_cell, state, is_held):
    """What it says first is how it was opened, no answer to either."""

    cell = make_cell(state, is_up=False)
    cell.video_driver.ready()

    cell.set_pause(state is PLAYING)
    cell.set_pause(state is PAUSED)
    if is_held:
        cell.hold(AWAY)
    cell.video_driver.say()

    assert _is_still(cell) == (is_held or state is PAUSED)
    assert cell.video_params.playback_state is state


def test_a_stopped_one_played_while_held_is_loaded_and_waits(make_cell):
    cell = make_cell(STOPPED)
    cell.hold(SINGLE)
    assert cell.is_stopped

    cell.set_pause(False)
    cell.video_driver.up()
    assert _is_still(cell)

    cell.let_go(SINGLE)
    assert not _is_still(cell)


@pytest.mark.parametrize("state", [PLAYING, STOPPED])
def test_stopped_while_held_it_stays_stopped(make_cell, state):
    cell = make_cell(state)
    cell.hold(AWAY)

    cell.stop_playback()
    cell.let_go(AWAY)

    assert cell.is_stopped
    assert cell.video_params.playback_state is STOPPED


def test_a_pause_lost_on_the_way_is_sent_again(make_cell):
    """The play of its load said only after the pause was sent."""

    cell = make_cell()
    cell.hold(AWAY)

    cell.playback_status_changed(is_paused=False)

    assert cell.video_params.playback_state is PLAYING
    assert _is_still(cell)


class TestOutOfTheTimeItFollows:
    """Held by Sync too."""

    @pytest.fixture
    def cell(self, make_cell):
        cell = make_cell()
        cell.video_driver.set_time = lambda *_: None
        return cell

    @pytest.mark.parametrize("is_minimized_first", [False, True])
    def test_it_plays_let_go_of_by_both(self, cell, is_minimized_first):
        if is_minimized_first:
            cell.hold(AWAY)
        cell.sync._hold_at(SyncHold.ENDED, 0)
        if not is_minimized_first:
            cell.hold(AWAY)
        assert _is_still(cell)
        assert not cell.is_meant_to_play

        cell.sync.let_go()
        assert _is_still(cell)

        cell.let_go(AWAY)
        assert not _is_still(cell)

    @pytest.mark.parametrize("is_paused_with_others", [False, True])
    def test_saved_meanwhile_it_is_as_the_viewer_wants(
        self, cell, is_paused_with_others
    ):
        """Opened again, it is not held for anything to let it go."""

        cell.sync._hold_at(SyncHold.WAITING, 0)
        assert _is_still(cell)
        if is_paused_with_others:
            cell.sync.note_pause(True)

        kept = cell.video_to_keep

        assert kept.playback_state is (PAUSED if is_paused_with_others else PLAYING)
        # it waits still
        assert _is_still(cell)
        assert cell.sync.is_held

    def test_saved_as_it_is_held_at_its_end_it_stays_there(self, cell):
        """Played from there, it would go on to the next file, or close."""

        cell.sync._hold_at(SyncHold.ENDED, 0)
        assert _is_still(cell)

        assert cell.video_to_keep.playback_state is PAUSED

    @pytest.mark.parametrize("hold", SyncHold)
    def test_its_connection_lost_it_is_held_once_back(self, cell, hold):
        """Not to play too early, or go on past its end."""

        cell.sync._hold_at(hold, 0)
        assert _is_still(cell)

        assert cell.recovery.schedule_retry()
        cell.reload()
        cell.video_driver.set_time = lambda *_: None
        cell.video_driver.up()

        assert _is_still(cell)
        assert cell.sync.hold is hold

        cell.sync.let_go()
        assert not _is_still(cell)

    def test_not_to_be_had_again_it_is_held_no_more(self, cell):
        """Played once the viewer has it tried again: nothing lets it go."""

        cell.sync._hold_at(SyncHold.WAITING, 0)
        assert _is_still(cell)
        assert cell.recovery.schedule_retry()

        cell.reload()
        cell.error()

        assert not cell.sync.is_held
        assert cell.video_params.playback_state is PLAYING

    def test_its_connection_lost_another_put_in_it_plays(self, cell, tmp_path):
        touch(tmp_path, "b.mp4")
        cell.sync._hold_at(SyncHold.WAITING, 0)
        assert _is_still(cell)
        assert cell.recovery.schedule_retry()

        cell.navigation.next()
        cell.video_driver.up()

        assert cell.video_params.uri == tmp_path / "b.mp4"
        assert not cell.sync.is_held
        assert not _is_still(cell)

    def test_back_from_minimized_it_waits_for_the_others_still(self, cell):
        cell.sync._hold_at(SyncHold.ENDED, 0)
        cell.hold(AWAY)

        cell.let_go(AWAY)

        assert _is_still(cell)
        assert cell.is_meant_to_play

        cell.sync.let_go()
        assert not _is_still(cell)


@pytest.mark.parametrize("was", [PLAYING, PAUSED])
def test_the_next_one_on_its_way_plays_once_let_go(make_cell, tmp_path, mocker, was):
    """Next, then minimized before the folders were looked through."""

    held = []
    mocker.patch.object(FolderIndex, "_start_scan", lambda _self, key: held.append(key))
    touch(tmp_path, "b.mp4")
    cell = make_cell(was, is_dir_recursive=True, end_action=VideoEndAction.NEXT_FILE)

    cell.navigation.next()
    cell.hold(AWAY)
    index = folder_index()
    index._on_scanned("", index._scan(held[0]), None)

    assert cell.video_params.uri == tmp_path / "b.mp4"
    assert cell.phase is CellPhase.LOADING
    cell.video_driver.up()
    assert _is_still(cell)

    cell.let_go(AWAY)
    assert not _is_still(cell)


@pytest.mark.parametrize("again", [VideoBlock.reload, VideoBlock.release_player])
@pytest.mark.parametrize("is_paused", [True, False])
def test_loaded_again_before_its_player_did_as_told(make_cell, again, is_paused):
    """What was asked for last is what it comes up as."""

    cell = make_cell(PLAYING if is_paused else PAUSED)

    cell.set_pause(is_paused)
    again(cell)

    assert cell.video_params.is_paused == is_paused


def test_let_go_before_its_pause_landed_the_wish_is_not_the_apps(make_cell):
    """The play sent after it may never land, its stream gone meanwhile."""

    cell = make_cell()

    cell.hold(AWAY)
    cell.let_go(AWAY)
    cell.video_driver.land_one()

    assert cell.video_params.playback_state is PLAYING


def test_let_go_as_it_loads_held_the_wish_is_not_the_apps(make_cell):
    cell = make_cell()
    cell.hold(AWAY)
    cell.reload()

    cell.let_go(AWAY)
    cell.video_driver.up()

    assert cell.video_params.playback_state is PLAYING


@pytest.mark.parametrize("state", [PLAYING, PAUSED])
def test_a_snapshot_it_is_loaded_again_for_has_the_last_word(make_cell, mocker, state):
    """Played or paused a moment before."""

    mocker.patch.object(video_block, "_needs_deinterlace_reload", return_value=True)
    cell = make_cell(state)
    snapshot = cell.video_params.model_copy()

    cell.set_pause(state is PLAYING)
    cell.apply_snapshot(snapshot)
    cell.video_driver.up()

    assert _is_still(cell) == (state is PAUSED)
    assert cell.video_params.playback_state is state


@pytest.mark.parametrize("state", [PLAYING, PAUSED])
def test_played_from_the_tray_its_picture_is_off(make_cell, mocker, state):
    """Held or paused as the player went there, with nothing to switch off."""

    cell = make_cell(state)
    mocker.patch.object(AudioControl, "tracks", {0: None})
    cell.video_driver.set_video_track = Mock()
    cell.hold(AWAY)
    assert _is_still(cell)
    cell.ctx.is_video_decoding_stopped = True
    cell.set_video_decoding_stopped(True)
    cell.video_driver.set_video_track.assert_not_called()

    cell.set_pause(False)

    assert not _is_still(cell)
    cell.video_driver.set_video_track.assert_called_once_with(DISABLED_TRACK)


@pytest.mark.parametrize("state", [PLAYING, PAUSED])
@pytest.mark.parametrize("step", ["next", "previous", "shuffle"])
@pytest.mark.parametrize("is_recursive", [False, True])
def test_another_asked_for_while_minimized_plays_unseen(
    make_cell, tmp_path, mocker, state, step, is_recursive
):
    """By a media key set to it."""

    held = []
    mocker.patch.object(FolderIndex, "_start_scan", lambda _self, key: held.append(key))
    touch(tmp_path, "b.mp4")
    cell = make_cell(state, is_dir_recursive=is_recursive)
    cell.hold(AWAY)

    getattr(cell.navigation, step)()
    if is_recursive:
        assert _is_still(cell)
        index = folder_index()
        index._on_scanned("", index._scan(held[0]), None)

    assert cell.video_params.uri == tmp_path / "b.mp4"
    cell.video_driver.up()
    assert not _is_still(cell)
    assert not cell.holds


def test_going_on_by_itself_while_minimized_the_next_one_waits(make_cell, tmp_path):
    touch(tmp_path, "b.mp4")
    cell = make_cell()
    cell.hold(AWAY)

    cell.navigation.next(by=StepBy.END)
    cell.video_driver.up()

    assert cell.video_params.uri == tmp_path / "b.mp4"
    assert _is_still(cell)
