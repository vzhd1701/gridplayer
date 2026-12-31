"""The loop set on a video: from where it is, only where it is somewhere, and
never one that goes nowhere."""

from unittest.mock import Mock

import pytest

from gridplayer.models.media import MediaInput
from gridplayer.models.video import Video
from gridplayer.params.static import VideoEndAction, VideoInitialState
from gridplayer.widgets.cell_phase import CellPhase
from tests.support.blocks import dummy_frame
from tests.support.qt import wait_until

LENGTH = 60000


@pytest.fixture
def make_block(tmp_path, make_video_block):
    def _make(length=LENGTH, **video):
        video_file = tmp_path / "movie.mkv"
        video_file.touch()

        block = make_video_block(dummy_frame(length=length))
        block.set_video(
            Video(
                uri=video_file,
                playback_state=VideoInitialState.PAUSED,
                end_action=VideoEndAction.LOOP_FILE,
                **video,
            )
        )
        return block

    return _make


def _loop(block):
    return block.video_params.loop_start, block.video_params.loop_end


@pytest.mark.parametrize("command", ["set_start", "set_end"])
class TestWithNoVideoUp:
    """There is no time for the loop to start or end at."""

    def test_stopped(self, make_block, command):
        block = make_block()
        block.stop_playback()

        getattr(block.loop, command)()

        assert _loop(block) == (None, None)

    def test_still_loading(self, make_block, command, monkeypatch):
        block = make_block()
        block.enter(CellPhase.LOADING)
        monkeypatch.setattr(
            type(block.video_driver), "is_video_initialized", property(lambda _: False)
        )

        getattr(block.loop, command)()

        assert _loop(block) == (None, None)


class TestOneThatGoesNowhere:
    def test_an_end_at_the_very_start(self, make_block):
        block = make_block()
        block.time = 0

        block.loop.set_end()

        assert _loop(block) == (None, None)

    def test_a_start_at_the_very_end(self, make_block):
        block = make_block()
        block.time = LENGTH

        block.loop.set_start()

        assert _loop(block) == (None, None)

    def test_one_saved_is_opened_without_its_end(self):
        assert Video(uri="http://a/b.mp4", loop_end=0).loop_end is None

        video = Video(uri="http://a/b.mp4", loop_start=500, loop_end=500)
        assert (video.loop_start, video.loop_end) == (500, None)

    def test_one_saved_that_starts_past_the_end_of_the_file(self, make_block):
        # the file has got shorter since
        block = make_block(length=5000, loop_start=8000)

        assert _loop(block) == (None, None)

    @pytest.mark.parametrize("seek_ms", [1000, -1000])
    def test_a_seek_with_the_length_not_known(self, make_block, seek_ms):
        block = make_block(length=0)

        block.seek.by(seek_ms)

        assert block.time == 0


def test_a_snapshot_put_back_over_another_loop(make_block):
    block = make_block(loop_start=1000, loop_end=2000)
    marks = []
    block.loop_start_change.connect(marks.append)
    snapshot = block.video_params.model_copy(
        update={"loop_start": 5000, "loop_end": 6000, "current_position": 5500}
    )
    block.video_driver.set_time = Mock()

    block.apply_snapshot(snapshot)

    assert _loop(block) == (5000, 6000)
    assert marks[-1] == 5000 / LENGTH
    # not to the start of the loop there was
    wait_until(lambda: not block.seek._seek_hold_timer.isActive())
    assert block.video_driver.set_time.call_args.args[0] == 5500


@pytest.mark.parametrize("loop", [{"loop_start": 8000}, {"loop_end": 8000}])
def test_a_random_start_in_a_file_got_shorter(loop):
    video = Video(uri="http://a/b.mp4", is_start_random=True, **loop)
    media = MediaInput(
        uri="http://a/b.mp4",
        is_live=False,
        is_audio_only=False,
        size=(640, 360),
        video=video,
        length=5000,
    )

    assert 0 <= media.initial_time <= 5000


def test_one_saved_is_the_same_loaded(make_block):
    block = make_block(loop_start=1000, loop_end=2000)

    assert _loop(block) == (1000, 2000)
