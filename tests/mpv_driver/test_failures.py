"""The mpv driver: what went wrong, and the log."""

import logging
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from gridplayer.params.static import (
    LOG_DISABLED,
)
from tests.support.mpv import driver_playing, live_driver, stream_player


@pytest.fixture
def _failures_at_once(mocker):
    """No wait for the reason, with these having theirs from the start."""

    timer = mocker.patch("gridplayer.mpv_player.player.threading.Timer")
    timer.side_effect = lambda _wait, report, args: SimpleNamespace(
        start=lambda: report(*args), daemon=False
    )


def _failures_of(driver):
    said = []
    driver._player.failed.connect(lambda message, lines: said.append((message, lines)))

    return said


@pytest.mark.usefixtures("_failures_at_once")
def test_a_live_stream_running_out_says_so():
    driver = live_driver()
    said = _failures_of(driver)

    driver._on_end_reached()

    assert [message for message, _ in said] == ["Live stream ended"]


@pytest.mark.usefixtures("_failures_at_once")
def test_the_end_of_something_that_never_played_says_so():
    driver = driver_playing()
    driver._is_load_reported = False
    said = _failures_of(driver)

    driver._on_end_reached()

    assert [message for message, _ in said] == ["Video stopped before initialization"]


@pytest.mark.usefixtures("_failures_at_once")
def test_the_end_of_a_video_that_plays_is_nothing_wrong():
    driver = driver_playing()
    driver._is_load_reported = True
    said = _failures_of(driver)

    driver._on_end_reached()

    assert not said


@pytest.mark.usefixtures("_failures_at_once")
def test_a_video_fails_once():
    player = stream_player()
    said = []
    player.failed.connect(lambda message, _lines: said.append(message))

    player.fail("One")
    player.fail("Two")

    assert said == ["One"]


def _report_failure(timer):
    """What the failure's timer runs once it's up."""

    timer.call_args.args[1](*timer.call_args.kwargs["args"])


def test_a_failure_waits_for_its_reason(mocker):
    # mpv's events come before its log
    timer = mocker.patch("gridplayer.mpv_player.player.threading.Timer")
    player = stream_player()
    said = []
    player.failed.connect(lambda _message, lines: said.append(lines))

    player.fail("Player error")
    player._on_log("error", "cplayer", "Failed to recognize file format.\n")

    _report_failure(timer)

    assert said == [("cplayer: Failed to recognize file format.",)]


def test_a_failure_as_the_video_closes_says_nothing(mocker):
    timer = mocker.patch("gridplayer.mpv_player.player.threading.Timer")
    player = stream_player()
    said = []
    player.failed.connect(lambda message, _lines: said.append(message))

    player.fail("Player error")
    player.close()
    _report_failure(timer)

    assert not said


def test_errors_are_kept_for_a_failure_whatever_is_logged(caplog):
    player = stream_player()

    with caplog.at_level(logging.DEBUG):
        player._on_log("error", "lavf", "no good\n")

    assert list(player._log_lines) == ["lavf: no good"]
    assert "no good" not in caplog.text


def test_what_mpv_says_is_logged_at_its_level_once_asked_for(caplog):
    player = stream_player()
    player.mpv.set_loglevel = MagicMock()

    player.set_log_level(logging.WARNING)

    assert player.mpv.set_loglevel.call_args.args == ("warn",)

    with caplog.at_level(logging.DEBUG):
        player._on_log("warn", "lavf", "careful\n")
        player._on_log("v", "lavf", "chatter\n")

    assert "careful" in caplog.text
    assert "chatter" not in caplog.text


def test_turned_off_mpv_is_only_asked_for_errors():
    player = stream_player()
    player.mpv.set_loglevel = MagicMock()

    player.set_log_level(LOG_DISABLED)

    assert player.mpv.set_loglevel.call_args.args == ("error",)


def test_the_log_level_is_not_sent_once_closing():
    player = stream_player()
    player.mpv.set_loglevel = MagicMock()
    player.close()

    player.set_log_level(logging.DEBUG)

    player.mpv.set_loglevel.assert_not_called()


def test_taking_too_long_to_load_says_so():
    driver = driver_playing()
    said = []
    driver.error.connect(lambda message, lines: said.append(message))

    driver._on_load_timeout()

    assert said == ["Timed out loading video"]


def test_no_way_to_draw_is_said_with_why():
    driver = driver_playing()
    said = []
    driver.error.connect(lambda message, lines: said.append((message, lines)))

    driver.render_failed("no GL context")

    assert said == [("Player error", ("no GL context",))]
