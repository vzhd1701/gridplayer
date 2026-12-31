"""The spinner of a cell whose video waits: told from the time standing still
while it plays (BufferingControl), and drawn on the overlay with its controls
or without them."""

from unittest.mock import Mock, patch

import pytest
from PyQt6.QtWidgets import QApplication

from gridplayer.models.overlay_rules import OverlayRules
from gridplayer.widgets import video_block_buffering
from gridplayer.widgets.video_block_buffering import BufferingControl
from gridplayer.widgets.video_block_recovery import STALL_END_MARGIN_MS
from gridplayer.widgets.video_overlay import OverlayBlock, OverlayMode
from tests.support.blocks import with_holds

PLAYING = {
    "video_driver.length": 60_000,
    "video_driver.get_ms_per_frame.return_value": 40.0,
    "is_video_initialized": True,
    "is_error": False,
    "is_stopped": False,
    "is_still": False,
    "is_picture": False,
    "video_params.is_paused": False,
    "video_params.rate": 1.0,
    "sync.is_held": False,
    "time": 10_000,
    "loop.end": 60_000,
}


def make(**state):
    """The part of a block loaded and playing, its time said once: its
    timer a stand-in, made to go off by calling _stood_still."""

    block = with_holds(Mock(**{**PLAYING, **state}))
    with patch.object(video_block_buffering, "QTimer"):
        part = BufferingControl(block)
    part.loaded()
    part.time_reported(block.time)
    return part, block


def _armed_ms(part) -> int:
    return part._timer.start.call_args.args[0]


class TestWaiting:
    def test_playing_it_waits_a_second(self):
        part, _ = make()

        assert _armed_ms(part) == 1000
        assert not part.is_waiting

    def test_not_before_its_time_first_moves(self):
        # VLC says no time of 0: a stream that stays there says none at all
        block = Mock(**PLAYING)
        with patch.object(video_block_buffering, "QTimer"):
            part = BufferingControl(block)

        part.loaded()
        part.watch()

        part._timer.start.assert_not_called()

    def test_loaded_again_it_waits_for_a_move_again(self):
        part, _ = make()
        part._timer.reset_mock()

        part.loaded()
        part.watch()

        part._timer.start.assert_not_called()

    def test_each_move_puts_it_off(self):
        part, block = make()
        part._timer.reset_mock()

        part.time_reported(10_250)

        part._timer.start.assert_called_once_with(1000)
        block.overlay.set_is_waiting.assert_not_called()

    def test_the_same_time_again_is_no_move(self):
        part, _ = make()
        part.time_reported(10_000)
        part._timer.reset_mock()

        part.time_reported(10_000)

        part._timer.start.assert_not_called()

    def test_standing_still_is_waiting(self):
        part, block = make()

        part._stood_still()

        assert part.is_waiting
        block.overlay.set_is_waiting.assert_called_once_with(True)

    def test_moving_again_is_not(self):
        part, block = make()
        part._stood_still()

        part.time_reported(10_250)

        assert not part.is_waiting
        block.overlay.set_is_waiting.assert_called_with(False)

    def test_played_slower_waits_as_much_of_its_own_time(self):
        # VLC says the time once a second at 0.25x
        part, _ = make(**{"video_params.rate": 0.25})

        assert _armed_ms(part) == 4000

    def test_played_faster_waits_a_second_all_the_same(self):
        part, _ = make(**{"video_params.rate": 4.0})

        assert _armed_ms(part) == 1000

    def test_a_video_of_few_frames_waits_for_them(self):
        # a slideshow at 1 fps
        part, _ = make(**{"video_driver.get_ms_per_frame.return_value": 1000.0})

        assert _armed_ms(part) == 2500

    def test_stopped_is_not_waiting(self):
        part, block = make()
        part._stood_still()

        part.stop()

        assert not part.is_waiting
        part._timer.stop.assert_called()
        block.overlay.set_is_waiting.assert_called_with(False)


class TestNotWatched:
    @pytest.mark.parametrize(
        "state",
        [
            {"video_params.is_paused": True},
            {"sync.is_held": True},
            {"is_still": True},
            # its time said only as its frame changes: a frame held long
            {"is_picture": True},
            {"is_error": True},
            {"is_stopped": True},
            {"is_video_initialized": False},
        ],
        ids=[
            "paused",
            "held by sync",
            "still",
            "picture",
            "failed",
            "stopped",
            "loading",
        ],
    )
    def test_one_still_for_another_reason_is_not_watched(self, state):
        part, _ = make(**state)

        part._timer.start.assert_not_called()

        part._stood_still()
        assert not part.is_waiting

    def test_paused_once_waiting(self):
        part, block = make()
        part._stood_still()

        block.video_params.is_paused = True
        part._stood_still()

        assert not part.is_waiting

    def test_at_its_end_it_waits_on(self):
        part, _ = make(time=60_000 - STALL_END_MARGIN_MS)
        part._timer.reset_mock()

        part._stood_still()

        assert not part.is_waiting
        part._timer.start.assert_called_once()

    def test_a_live_stream_is_watched(self):
        # no length, no end to keep away from
        part, _ = make(**{"time": 0, "loop.end": 0, "video_driver.length": 0})

        part._stood_still()

        assert part.is_waiting


@pytest.fixture
def overlay():
    overlay = OverlayBlock()
    overlay.resize(640, 360)
    overlay.show()
    overlay.set_position(1000, 100_000)
    overlay.set_is_chrome_visible(True)
    yield overlay
    overlay.close()


class TestSpinner:
    def test_hidden_while_playing(self, overlay):
        assert overlay.spinner.isHidden()

    def test_shown_with_the_controls(self, overlay):
        overlay.set_is_waiting(True)

        assert overlay.spinner.isVisible()
        assert overlay.spinner._timer.isActive()

    def test_shown_with_them_out_of_sight(self, overlay):
        overlay.set_is_chrome_visible(False)
        overlay.set_is_trace(True)
        overlay.set_is_waiting(True)

        assert overlay.spinner.isVisible()

    def test_keeps_the_overlay_up(self, overlay):
        # nothing else to keep it up for
        overlay.set_is_waiting(False)
        overlay.apply_rules(OverlayRules(is_line=False, is_marks=False))
        assert not overlay.has_trace()

        overlay.set_is_waiting(True)

        assert overlay.has_trace()

    def test_gone_once_moving(self, overlay):
        overlay.set_is_waiting(True)
        overlay.set_is_waiting(False)

        assert overlay.spinner.isHidden()
        assert not overlay.spinner._timer.isActive()

    def test_not_over_a_cell_loading(self, overlay):
        overlay.set_is_waiting(True)
        overlay.set_mode(OverlayMode.LOADING)

        assert overlay.spinner.isHidden()

    def test_not_during_a_drag(self, overlay):
        overlay.set_is_waiting(True)
        # what OverlayControl.sync_chrome does while busy
        overlay.set_is_chrome_visible(False)
        overlay.set_is_trace(False)

        assert overlay.spinner.isHidden()

    @pytest.mark.parametrize(
        ("size", "side"),
        [((640, 360), 48), ((360, 200), 44), ((180, 100), 26), ((100, 60), 26)],
    )
    def test_grows_with_the_cell(self, overlay, size, side):
        overlay.resize(*size)
        overlay.set_is_waiting(True)
        QApplication.processEvents()

        rect = overlay.spinner.spinner_rect()

        assert rect.width() == side
        assert rect.center() == overlay.spinner.rect().center()


class TestSpinnerOverWhatIsHeld:
    """Gone on to the next video, the one before held up while it loads:
    the spinner once it is slow to come (VideoStatus.hold_is_slow)."""

    def test_no_spinner_at_once_over_what_is_held(self, overlay):
        overlay.set_mode(OverlayMode.HELD)

        assert overlay.spinner.isHidden()

    def test_once_slow(self, overlay):
        overlay.set_mode(OverlayMode.HELD)
        overlay.set_held_is_slow()

        assert overlay.spinner.isVisible()

    def test_with_the_controls_out_of_sight(self, overlay):
        overlay.set_is_chrome_visible(False)
        overlay.set_is_trace(True)
        overlay.apply_rules(OverlayRules(is_line=False, is_marks=False))
        overlay.set_mode(OverlayMode.HELD)
        assert not overlay.has_trace()

        overlay.set_held_is_slow()

        assert overlay.spinner.isVisible()
        assert overlay.has_trace()

    @pytest.mark.parametrize("mode", [OverlayMode.VIDEO, OverlayMode.LOADING])
    def test_gone_once_it_is_not_held(self, overlay, mode):
        overlay.set_mode(OverlayMode.HELD)
        overlay.set_held_is_slow()

        overlay.set_mode(mode)

        assert overlay.spinner.isHidden()

    def test_the_spinner_is_not_left_for_the_next_hold(self, overlay):
        overlay.set_mode(OverlayMode.HELD)
        overlay.set_held_is_slow()
        overlay.set_mode(OverlayMode.VIDEO)

        overlay.set_mode(OverlayMode.HELD)

        assert overlay.spinner.isHidden()

    def test_late_word_of_a_hold_gone(self, overlay):
        overlay.set_held_is_slow()

        assert overlay.spinner.isHidden()
