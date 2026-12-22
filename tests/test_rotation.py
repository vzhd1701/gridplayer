"""A cell going on to its next video after a set time, each file going on
from where it was left (#351)."""

import time
from unittest.mock import PropertyMock

import pytest
from PyQt6.QtWidgets import QApplication

from gridplayer.models.grid_state import GridState
from gridplayer.models.playlist import Playlist
from gridplayer.models.video import Video
from gridplayer.params.static import VideoEndAction, VideoInitialState
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.utils.bookmarks import file_key
from gridplayer.widgets.video_block_bookmarker import Bookmarker
from tests.test_folder_navigation import (  # noqa: F401
    _isolated_settings,
    _touch,
    make_block,
)


@pytest.fixture
def files(tmp_path):
    return _touch(tmp_path, "a.mp4", "b.mp4", "c.mp4")


@pytest.fixture
def cell(make_block, files):  # noqa: F811
    def _make(uri=files[0], **params):
        params.setdefault("play_time_sec", 10)
        block = make_block(uri, **params)
        _wait_until(lambda: block.is_video_initialized)
        return block

    return _make


def _wait_until(is_done, timeout_s=5):
    end = time.monotonic() + timeout_s
    while not is_done():
        assert time.monotonic() < end, "timed out"
        QApplication.processEvents()
        time.sleep(0.005)


def _time_out(block):
    block.rotation._time_out()
    _wait_until(lambda: block.is_video_initialized)


def _play(block, is_playing=True):
    block.video_params.playback_state = (
        VideoInitialState.PLAYING if is_playing else VideoInitialState.PAUSED
    )
    block.rotation.follow_pause()


def test_off_by_default(cell, files):
    block = cell(play_time_sec=Settings().get("video_defaults/play_time"))
    _play(block)
    assert not block.rotation._timer.isActive()

    block.video_params.current_position = 20000
    block.navigation.next()

    assert block.video_params.uri == files[1]
    assert block.video_params.file_positions == {}


def test_goes_on_by_itself(cell, files):
    block = cell(play_time_sec=1)
    _play(block)
    _wait_until(lambda: block.video_params.uri == files[1])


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
    (only,) = _touch(tmp_path / "one", "a.mp4")
    block = cell(only)
    seek = mocker.patch.object(block, "seek")

    _time_out(block)
    seek.assert_not_called()

    # Next, asked for, starts it over as ever
    block.navigation.next()
    seek.assert_called_once()


def test_a_pause_holds_the_time(cell):
    block = cell()
    assert not block.rotation._timer.isActive()

    _play(block)
    assert block.rotation._timer.isActive()

    _play(block, is_playing=False)
    assert not block.rotation._timer.isActive()
    assert 0 < block.rotation._left_ms <= 10000


def test_bookmarks_being_edited_hold_it(cell, files, mocker):
    block = cell()
    mocker.patch.object(
        Bookmarker, "is_editing", new_callable=PropertyMock, return_value=True
    )
    _time_out(block)
    assert block.video_params.uri == files[0]


def test_set_for_a_video_already_there(cell):
    block = cell(play_time_sec=0)
    _play(block)
    block.adopt_defaults({"play_time_sec": 20})
    assert block.rotation._timer.isActive()

    block.adopt_defaults({"play_time_sec": 0})
    assert not block.rotation._timer.isActive()


@pytest.mark.parametrize("is_saved", [True, False])
def test_places_are_saved_as_the_position_is(files, is_saved):
    PlaylistSettings().replace({"playlist/save_position": is_saved})
    left = {file_key(files[1]): 5000}
    playlist = Playlist(
        grid_state=GridState(),
        videos=[Video(uri=files[0], file_positions=left)],
        save_position=is_saved,
    )

    read = Playlist.parse(playlist.dumps())

    assert read.videos[0].file_positions == (left if is_saved else {})
