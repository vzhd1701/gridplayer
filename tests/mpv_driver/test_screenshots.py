"""The mpv driver: screenshots."""

from unittest.mock import MagicMock

from gridplayer.models.media import (
    Media,
    VideoTrack,
)
from tests.support.mpv import driver_for_screenshots, make_driver, make_player


def test_a_size_change_while_playing_reaches_the_tracks():
    driver = make_driver()
    track = VideoTrack(
        video_dimensions=(640, 360),
        codec="h264",
        bitrate=0,
        language=None,
        description=None,
        fps=30,
        sar=(1, 1),
    )
    driver._media = Media(
        length=1000, video_tracks={1: track}, audio_tracks={}, cur_video_track_id=1
    )
    driver._is_load_reported = True
    told = MagicMock()
    driver.video_dimensions_changed.connect(told)

    driver._on_video_size(640, 480, (4, 3))

    assert track.video_dimensions == (640, 480)
    assert track.sar == (4, 3)
    told.assert_called_once_with(640, 480, (4, 3))


def _frame_shown(driver, width, height):
    driver._surface.frame_size.return_value = (width, height)
    driver.show_frame(MagicMock(pixels=b"", width=width, height=height))


def test_a_screenshot_waits_for_the_frame_at_the_pictures_size():
    driver = driver_for_screenshots()

    driver.screenshot()

    driver._player.hold_render_size.assert_called_once_with((1920, 1080))
    assert driver.taken == []

    # one made before it was asked
    _frame_shown(driver, 320, 180)
    assert driver.taken == []

    _frame_shown(driver, 1920, 1080)
    assert driver.taken == [""]
    driver._player.hold_render_size.assert_called_with(None)

    # that's all that was asked
    _frame_shown(driver, 1920, 1080)
    assert driver.taken == [""]

    driver.cleanup_start()


def test_a_screenshot_of_a_frame_at_its_size_already_takes_no_rendering():
    driver = driver_for_screenshots(shown=(1920, 1080))

    driver.screenshot()

    assert driver.taken == [""]
    assert not driver._screenshot_timeout.isActive()


def test_screenshots_asked_while_waiting_each_get_the_frame():
    driver = driver_for_screenshots()

    driver.screenshot()
    driver.screenshot()
    _frame_shown(driver, 1920, 1080)

    assert driver.taken == ["", ""]

    driver.cleanup_start()


def test_a_screenshot_makes_do_with_the_frame_on_show_if_none_comes():
    driver = driver_for_screenshots()

    driver.screenshot()
    driver._screenshot_timeout.timeout.emit()

    assert driver.taken == [""]
    driver._player.hold_render_size.assert_called_with(None)
    assert not driver._screenshot_timeout.isActive()


def test_a_screenshot_with_no_picture_says_so_at_once():
    driver = driver_for_screenshots(full=(0, 0))

    driver.screenshot()

    assert driver.taken == [""]
    assert not driver._screenshot_timeout.isActive()


def test_closing_drops_the_screenshots_waiting():
    driver = driver_for_screenshots()

    driver.screenshot()
    driver.cleanup_start()

    assert not driver._screenshot_timeout.isActive()
    assert driver._screenshots_due == 0


def test_a_libmpv_that_wont_start_is_an_error_on_the_cell(mocker):
    mocker.patch(
        "gridplayer.widgets.video_frame_mpv.MpvPlayer",
        side_effect=ValueError("Invalid value for mpv option"),
    )
    driver = make_driver()
    failed = MagicMock()
    driver.error.connect(failed)

    driver.load_video(make_player().media_input)

    failed.assert_called_once()
    assert "Invalid value" in failed.call_args.args[1][0]
    assert not driver._load_timeout.isActive()
