"""A cell going on to its next video after a set time, each file going on
from where it was left (#351)."""

from unittest.mock import PropertyMock

import pytest

from gridplayer.models.grid_state import GridState
from gridplayer.models.media_list import ListItem, MediaList
from gridplayer.models.playlist import Playlist, Snapshot
from gridplayer.models.video import Video, VideoBlockMime
from gridplayer.params.static import ListEndAction, VideoEndAction, VideoInitialState
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.utils.media_lists.folder_index import FolderIndex, folder_index
from gridplayer.utils.media_lists.next_file import ShuffleBag
from gridplayer.widgets.cell_hold import CellHold
from gridplayer.widgets.video_block_bookmarker import Bookmarker
from tests.support.blocks import block_context, dummy_frame, stand_in_dialogs
from tests.support.files import touch
from tests.support.qt import wait_until

_Frame = dummy_frame(length=60000)


@pytest.fixture
def files(tmp_path):
    return touch(tmp_path, "a.mp4", "b.mp4", "c.mp4")


@pytest.fixture
def cell(make_video_block, files):
    def _make(uri=files[0], context=None, is_playing=False, **params):
        params.setdefault("play_time_sec", 10)
        params.setdefault("end_action", VideoEndAction.NEXT_FILE)
        block = make_video_block(_Frame, context)
        block.set_video(
            Video(uri=uri, playback_state=VideoInitialState.PAUSED, **params)
        )
        wait_until(lambda: block.is_video_initialized)
        block.notices = []
        block.info_change.connect(block.notices.append)
        if is_playing:
            _play(block)
        return block

    return _make


@pytest.fixture
def listed(cell, files):
    """A cell on the last of a list."""

    def _make(list_end_action, items=files, **params):
        context = block_context()
        media_list = MediaList(items=[ListItem(uri=uri) for uri in items])
        context.lists.add(media_list)
        return cell(
            items[-1],
            context,
            list_id=media_list.id,
            list_index=len(items) - 1,
            list_end_action=list_end_action,
            is_playing=True,
            **params,
        )

    return _make


def _time_out(block):
    block.rotation._time_out()
    wait_until(lambda: block.is_video_initialized or block.is_stopped)


def _scans_held(mocker):
    """Folders looked through only once told to be."""

    scans = []
    mocker.patch.object(
        FolderIndex, "_start_scan", lambda _index, key: scans.append(key)
    )

    def _finish():
        index = folder_index()
        for key in scans:
            index._on_scanned("", index._scan(key), None)

    return _finish


def _play(block, is_playing=True):
    block.set_pause(not is_playing)
    wait_until(lambda: block.is_paused is not is_playing)
    wait_until(lambda: not block.is_state_change_in_progress)


def _is_counting(block):
    before = block.rotation.left_ms
    if before is None:
        return False
    try:
        wait_until(lambda: block.rotation.left_ms < before, timeout=0.1)
    except AssertionError:
        return False
    return True


def test_off_by_default(cell, files):
    block = cell(
        play_time_sec=Settings().get("video_defaults/play_time"), is_playing=True
    )
    assert block.rotation.left_ms is None

    block.video_params.current_position = 20000
    block.navigation.next()

    assert block.video_params.uri == files[1]
    assert block.video_params.file_positions == {}


def test_goes_on_by_itself(cell, files):
    block = cell(play_time_sec=1, is_playing=True)
    wait_until(lambda: block.video_params.uri == files[1])


def test_each_file_goes_on_from_where_it_was_left(cell, files, mocker):
    block = cell()

    # as each is opened: the stand-in for a player starts at 0 all the same
    opened = []
    set_video = block.set_video

    def _set_video(video):
        opened.append((video.uri, video.current_position))
        set_video(video)

    mocker.patch.object(block, "set_video", _set_video)

    for position in (10000, 20000, 30000, 15000):
        block.video_params.current_position = position
        _time_out(block)

    a, b, c = files
    # round to the start, and on from there
    assert opened == [(b, 0), (c, 0), (a, 10000), (b, 20000)]


def test_a_file_left_at_its_end_starts_over(cell):
    # 60 s long
    block = cell()
    block.video_params.current_position = 59000
    block.navigation.next()
    assert block.video_params.file_positions == {}


@pytest.mark.parametrize(
    ("end_action", "index"),
    [
        (VideoEndAction.LOOP_FILE, 1),
        (VideoEndAction.STOP, 1),
        (VideoEndAction.PREVIOUS_FILE, 2),
    ],
)
def test_which_way(cell, files, end_action, index):
    block = cell(end_action=end_action)
    _time_out(block)
    assert block.video_params.uri == files[index]


def test_the_only_file_plays_on(cell, tmp_path, mocker):
    (only,) = touch(tmp_path / "one", "a.mp4")
    block = cell(only)
    seek = mocker.patch.object(block.seek, "to_loop_start")

    _time_out(block)
    seek.assert_not_called()
    # nor is it said, again and again
    assert block.notices == []

    # Next, asked for, starts it over as ever
    block.navigation.next()
    seek.assert_called_once()


def test_the_only_one_of_its_kind_plays_on_in_silence(cell, tmp_path):
    only, _ = touch(tmp_path / "one", "a.mp4", "b.jpg")
    block = cell(only)

    _time_out(block)

    assert block.video_params.uri == only
    assert block.notices == []


def test_next_pressed_as_the_folders_are_looked_through_is_the_viewers(
    cell, tmp_path, mocker
):
    finish = _scans_held(mocker)
    (only,) = touch(tmp_path / "one", "a.mp4")
    block = cell(only, is_dir_recursive=True)
    seek = mocker.patch.object(block.seek, "to_loop_start")

    _time_out(block)
    block.navigation.next()
    finish()

    # started over, as ever: the time's own step would leave it playing on
    seek.assert_called_once()


class TestAsTheFoldersAreLookedThrough:
    @pytest.fixture
    def finish(self, mocker):
        return _scans_held(mocker)

    @pytest.fixture
    def middle(self, cell, files, finish):
        """A cell on the second of three files, its folders not read yet."""

        return cell(files[1], is_dir_recursive=True, is_playing=True)

    @pytest.mark.parametrize("step", ["previous", "shuffle"])
    def test_the_viewers_step_is_not_replaced(
        self, middle, files, finish, mocker, step
    ):
        mocker.patch.object(ShuffleBag, "next", return_value=files[0])

        getattr(middle.navigation, step)()
        middle.rotation._time_out()
        finish()

        assert middle.video_params.uri == files[0]

    def test_a_loop_set_keeps_the_video(self, middle, files, finish):
        middle.rotation._time_out()
        middle.loop.put(2000, 4000)
        finish()

        assert middle.video_params.uri == files[1]
        assert middle.loop.start == 2000
        assert not _is_counting(middle)

        # the rest of its turn is for after the loop
        middle.loop.reset()
        wait_until(lambda: middle.video_params.uri == files[2])

    @pytest.mark.parametrize("seconds", [0, 60])
    def test_another_time_set_takes_the_step_back(self, middle, files, finish, seconds):
        middle.rotation._time_out()
        middle.rotation.set_time(seconds)
        finish()

        assert middle.video_params.uri == files[1]

    def test_another_time_set_leaves_the_viewers_step(self, middle, files, finish):
        middle.navigation.next()
        middle.rotation.set_time(60)
        finish()

        assert middle.video_params.uri == files[2]


class TestTheTimeCounts:
    def test_only_while_it_plays(self, cell):
        block = cell()
        assert block.rotation.left_ms == 10000
        assert not _is_counting(block)

        _play(block)
        assert _is_counting(block)

        _play(block, is_playing=False)
        assert not _is_counting(block)
        assert 0 < block.rotation.left_ms < 10000

    def test_not_while_the_app_holds_it(self, cell):
        block = cell(is_playing=True)

        block.hold(CellHold.AWAY)
        wait_until(lambda: not _is_counting(block))
        # what the viewer wants of it is as it was
        assert not block.video_params.is_paused

        block.let_go(CellHold.AWAY)
        wait_until(lambda: _is_counting(block))

    def test_on_through_a_reload(self, cell):
        block = cell(is_playing=True)
        block.rotation._countdown.put(4000)

        block.reload()
        wait_until(lambda: block.is_video_initialized)

        assert 0 < block.rotation.left_ms <= 4000

    def test_from_the_start_for_the_next(self, cell):
        block = cell(is_playing=True)
        block.rotation._countdown.put(4000)

        block.navigation.next()
        wait_until(lambda: block.is_video_initialized)

        assert block.rotation.left_ms > 4000

    def test_from_the_start_once_stopped(self, cell):
        block = cell(is_playing=True)
        block.rotation._countdown.put(4000)

        block.stop_playback()
        assert block.rotation.left_ms is None

        block.set_pause(False)
        wait_until(lambda: block.is_video_initialized)
        assert block.rotation.left_ms > 4000

    def test_from_the_start_with_another_time_set(self, cell):
        block = cell(play_time_sec=0, is_playing=True)

        block.adopt_defaults({"play_time_sec": 20})
        assert block.rotation.left_ms > 10000
        assert _is_counting(block)

        block.adopt_defaults({"play_time_sec": 0})
        assert block.rotation.left_ms is None

    def test_from_the_start_with_one_typed_in(self, cell):
        context = block_context(dialogs=stand_in_dialogs(ask_play_time=45))
        block = cell(context=context, is_playing=True)
        assert not block.rotation.is_time_other()

        block.rotation.time_dialog()

        assert block.video_params.play_time_sec == 45
        assert block.rotation.left_ms > 10000
        assert block.rotation.is_time_other()

    def test_by_what_a_snapshot_says(self, cell):
        block = cell(play_time_sec=0, is_playing=True)
        snapshot = block.video_params.model_copy(update={"play_time_sec": 20})

        block.apply_snapshot(snapshot)

        assert block.video_params.play_time_sec == 20
        assert block.rotation.left_ms > 10000


class TestALoop:
    def test_keeps_the_video(self, cell):
        block = cell(is_playing=True)

        block.loop.put(2000, 4000)
        assert not _is_counting(block)

        block.loop.reset()
        assert _is_counting(block)

    def test_saved_with_it_keeps_it_too(self, cell):
        block = cell(loop_start=2000, is_playing=True)
        assert not _is_counting(block)


class TestAQuestion:
    @pytest.fixture(params=["question", "bookmarks"])
    def asked(self, request, mocker):
        """Something open about the video, till told it is done."""

        mocker.patch("gridplayer.widgets.video_block_rotation._TRY_AGAIN_MS", 50)

        def _ask(block):
            if request.param == "question":
                block._questions += 1
                return lambda: setattr(block, "_questions", 0)

            editing = mocker.patch.object(
                Bookmarker, "is_editing", new_callable=PropertyMock, return_value=True
            )
            return lambda: setattr(editing, "return_value", False)

        return _ask

    def test_holds_it_till_answered(self, cell, files, asked):
        block = cell(is_playing=True)
        answer = asked(block)

        _time_out(block)
        assert block.video_params.uri == files[0]

        answer()
        wait_until(lambda: block.video_params.uri == files[1])

    def test_holds_it_as_its_folders_are_looked_through(
        self, cell, files, asked, mocker
    ):
        finish = _scans_held(mocker)
        block = cell(is_dir_recursive=True, is_playing=True)

        _time_out(block)
        answer = asked(block)

        finish()
        assert block.video_params.uri == files[0]
        assert not block.is_paused

        answer()
        wait_until(lambda: block.video_params.uri == files[1])


class TestTheEndOfAList:
    def test_starts_over(self, listed, files):
        block = listed(ListEndAction.START_OVER)
        _time_out(block)
        assert block.video_params.uri == files[0]

    def test_pauses(self, listed, files):
        block = listed(ListEndAction.PAUSE)
        _time_out(block)
        wait_until(lambda: block.is_paused)
        assert block.video_params.uri == files[-1]

    def test_stops(self, listed):
        block = listed(ListEndAction.STOP)
        _time_out(block)
        assert block.is_stopped

    def test_is_not_for_a_list_of_one(self, listed, files):
        block = listed(ListEndAction.STOP, files[:1])
        _time_out(block)
        assert not block.is_stopped
        assert not block.is_paused


def test_the_others_of_a_list_all_gone_it_plays_on(listed, files, tmp_path):
    gone = [tmp_path / f"gone{n}.mp4" for n in range(12)]
    block = listed(ListEndAction.START_OVER, [*gone, files[0]])

    block.rotation._time_out()

    assert block.video_params.uri == files[0]
    assert not block.is_error
    assert not block.is_paused


class TestSaved:
    def _saved(self, files, **settings):
        PlaylistSettings().replace({})
        video = Video(
            uri=files[0],
            file_positions={files[1]: 5000, "https://example.com/v": 7000},
        )
        return Playlist(grid_state=GridState(), videos=[video], **settings)

    @pytest.mark.parametrize("is_saved", [True, False])
    def test_as_the_position_is(self, files, is_saved):
        playlist = self._saved(files, save_position=is_saved)

        (read,) = Playlist.parse(playlist.dumps()).videos

        assert read.file_positions == (
            playlist.videos[0].file_positions if is_saved else {}
        )

    def test_found_again_where_the_folder_has_moved(self, files, tmp_path):
        text = self._saved(files, save_position=True, save_paths_relative=True).dumps(
            tmp_path
        )
        assert str(tmp_path.name) not in text

        moved = tmp_path / "moved"
        a, b = touch(moved, "a.mp4", "b.mp4")
        (read,) = Playlist.parse(text, moved).videos

        assert read.uri == a
        assert read.file_positions == {b: 5000, "https://example.com/v": 7000}

    def test_in_a_snapshot_too(self, files, tmp_path):
        playlist = self._saved(files, save_paths_relative=True)
        playlist.snapshots = {
            1: Snapshot(grid_state=GridState(), videos=playlist.videos)
        }

        moved = tmp_path / "moved"
        _, b = touch(moved, "a.mp4", "b.mp4")
        read = Playlist.parse(playlist.dumps(tmp_path), moved)

        assert read.snapshots[1].videos[0].file_positions == {
            b: 5000,
            "https://example.com/v": 7000,
        }

    def test_none_where_there_are_none(self, files):
        playlist = Playlist(grid_state=GridState(), videos=[Video(uri=files[0])])
        assert "file_positions" not in playlist.dumps()

    def test_kept_by_a_cell_dragged_to_another_player(self, files):
        video = Video(uri=files[0], file_positions={files[1]: 5000})
        dragged = VideoBlockMime(id="1", video=video)

        read = VideoBlockMime.model_validate_json(dragged.model_dump_json())

        assert read.video.file_positions == {files[1]: 5000}
