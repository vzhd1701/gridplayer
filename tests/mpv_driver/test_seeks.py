"""The mpv driver: seeks and frame steps."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from gridplayer.mpv_player import player as player_module
from gridplayer.params.static import (
    SeekAim,
    SeekPrecision,
)
from gridplayer.settings import Settings
from gridplayer.widgets.video_frame_mpv import (
    VideoFrameMpv,
)
from tests.support.mpv import driver_playing, make_player, tell_restart


def test_a_seek_aims_half_a_frame_back_for_the_frame_a_time_is_in():
    driver = driver_playing(fps=25)

    driver.set_time(1020)

    assert driver._player.mpv.commands == [("seek", 1.0, "absolute+exact")]


def test_a_seek_with_no_frame_rate_to_go_by_goes_to_the_time():
    driver = driver_playing()

    driver.set_time(1020)

    assert driver._player.mpv.commands == [("seek", 1.02, "absolute+exact")]


def test_a_seek_to_the_start_stays_at_the_start():
    driver = driver_playing(fps=25)

    driver.set_time(0)

    assert driver._player.mpv.commands == [("seek", 0, "absolute+exact")]


def _seeking(precision, at_ms=22_000):
    """A two-minute video at a time, seeking as the setting says."""

    Settings().set("player/mpv_seek_precision", precision)
    driver = driver_playing()
    driver._media.length = 120_000

    if at_ms is not None:
        driver._on_time(at_ms)

    return driver


def test_the_frame_passes_on_what_a_seek_is_for():
    # VLC's frame, which it's made of, tells its driver the time alone
    frame = SimpleNamespace(video_driver=MagicMock())

    VideoFrameMpv.set_time(frame, 5000, SeekAim.HAND)

    frame.video_driver.set_time.assert_called_once_with(5000, SeekAim.HAND)


def test_the_last_time_reported_goes_on_to_the_block():
    driver = _seeking(SeekPrecision.EXACT, at_ms=None)
    told = []
    driver.time_changed.connect(told.append)

    driver._on_time(5000)

    assert told == [5000]


_FRAME_STEP_AIMS = (SeekAim.NEXT_FRAME, SeekAim.PREVIOUS_FRAME)


@pytest.mark.parametrize("aim", [aim for aim in SeekAim if aim not in _FRAME_STEP_AIMS])
def test_every_seek_is_exact_when_set_so(aim):
    driver = _seeking(SeekPrecision.EXACT)

    driver.set_time(27_000, aim)

    assert driver._player.mpv.commands == [("seek", 27.0, "absolute+exact")]


@pytest.mark.parametrize(
    ("aim", "command"),
    [
        # a little past the frame on show, 5 ms being kept short of an exact seek
        (SeekAim.NEXT_FRAME, ("seek", 0.006, "relative+exact")),
        (SeekAim.PREVIOUS_FRAME, ("frame-back-step",)),
    ],
)
def test_a_frame_step_goes_by_the_videos_own_frames(aim, command):
    driver = _seeking(SeekPrecision.FAST)

    assert driver.steps_own_frames()

    driver.set_time(27_000, aim)

    assert driver._player.mpv.commands == [command]


@pytest.mark.parametrize(
    "options",
    [
        {"deinterlace": "no", "vf": "lavfi=[yadif=mode=send_field]"},
        {"deinterlace": "yes", "vf": ""},
        # mpv's own, before it has said whether it's at work
        {"deinterlace": "auto", "vf": ""},
    ],
)
def test_no_frames_of_its_own_to_step_by_with_a_picture_for_each_field(options):
    """mpv's own step would go a field, half a frame: the block steps by time."""

    driver = _seeking(SeekPrecision.EXACT)
    driver._player._deinterlace_options.update(options)

    assert not driver.steps_own_frames()


def test_a_step_goes_as_the_block_had_it_whatever_has_changed_since():
    """The block waits for frame_stepped once it has taken the player's step."""

    driver = _seeking(SeekPrecision.EXACT)
    driver._player._deinterlace_options["deinterlace"] = "yes"

    driver.set_time(27_000, SeekAim.NEXT_FRAME)

    assert driver._player.mpv.commands == [("seek", 0.006, "relative+exact")]


def test_mpv_s_own_deinterlacer_idle_leaves_its_frames_to_step_by():
    driver = _seeking(SeekPrecision.EXACT)
    player = driver._player
    player._deinterlace_options["deinterlace"] = "auto"

    assert not driver.steps_own_frames()

    player.mpv.observers["deinterlace-active"]("deinterlace-active", False)
    assert driver.steps_own_frames()

    player.mpv.observers["deinterlace-active"]("deinterlace-active", True)
    assert not driver.steps_own_frames()


def test_a_live_stream_has_no_frames_to_step_by():
    driver = _seeking(SeekPrecision.EXACT)
    driver._player.media_input.is_live = True

    assert not driver.steps_own_frames()


_STEPS = {1: ("seek", 0.006, "relative+exact"), -1: ("frame-back-step",)}


def _stepping_player():
    player = make_player()
    player._is_media_read = True
    player.is_paused = True
    said = []
    player.time_changed.connect(lambda ms: said.append(ms))
    player.frame_stepped.connect(lambda: said.append("stepped"))

    return player, said


def _step_taken(player, direction, error=None):
    """mpv saying it has the step's command, before the step lands."""

    player.mpv.callbacks[_STEPS[direction]](error, None)


def _steps_sent(player):
    return [command for command in player.mpv.commands if command in _STEPS.values()]


def test_a_step_says_where_it_landed_once_it_has():
    player, said = _stepping_player()
    player.mpv.time_says = "4.52"

    player.step_frame(1)
    _step_taken(player, 1)
    assert said == []

    tell_restart(player)
    assert said == [4521, "stepped"]

    # the next restart isn't the step's
    tell_restart(player)
    assert said == [4521, "stepped"]


def test_a_restart_before_mpv_has_the_step_is_another_seek_s():
    """A seek before it, still landing as the step is asked for."""

    player, said = _stepping_player()

    player.step_frame(1)
    tell_restart(player)
    assert "stepped" not in said

    _step_taken(player, 1)
    tell_restart(player)
    assert said[-1] == "stepped"


def test_steps_asked_for_before_one_lands_go_one_after_another():
    """A key held down: mpv would add a seek to one on its way, and turn a step back
    down, a frame for several presses."""

    player, said = _stepping_player()

    for direction in (1, 1, -1):
        player.step_frame(direction)
    assert _steps_sent(player) == [_STEPS[1]]

    _step_taken(player, 1)
    tell_restart(player)
    assert _steps_sent(player) == [_STEPS[1], _STEPS[1]]
    assert "stepped" not in said

    _step_taken(player, 1)
    tell_restart(player)
    assert _steps_sent(player) == [_STEPS[1], _STEPS[1], _STEPS[-1]]

    _step_taken(player, -1)
    tell_restart(player)
    assert said.count("stepped") == 1


def test_a_step_turned_down_lands_where_it_is():
    player, said = _stepping_player()

    player.step_frame(-1)
    player.step_frame(-1)
    _step_taken(player, -1, error=RuntimeError("no"))

    assert said[-1] == "stepped"
    assert _steps_sent(player) == [_STEPS[-1]]


def test_a_step_landed_with_no_time_to_read_says_so_all_the_same():
    player, said = _stepping_player()
    player.mpv.time_says = ""

    player.step_frame(1)
    _step_taken(player, 1)
    tell_restart(player)

    assert said == ["stepped"]


def test_a_step_that_never_lands_holds_the_next_back_only_so_long(monkeypatch):
    player, _said = _stepping_player()
    clock = [100.0]
    monkeypatch.setattr(
        player_module, "time", SimpleNamespace(monotonic=lambda: clock[0])
    )

    player.step_frame(1)
    player.step_frame(1)
    assert _steps_sent(player) == [_STEPS[1]]

    clock[0] += player_module._STEP_GIVE_UP_S + 1
    player.step_frame(-1)

    assert _steps_sent(player) == [_STEPS[1], _STEPS[-1]]


@pytest.mark.parametrize(
    "seek",
    [
        lambda player: player.seek_exact(10.0),
        lambda player: player.seek_key_frame(10.0, 10.0, None),
    ],
)
def test_a_seek_made_after_a_step_lands_as_a_seek(seek):
    player, said = _stepping_player()

    player.step_frame(-1)
    player.step_frame(-1)
    _step_taken(player, -1)
    seek(player)
    tell_restart(player)

    assert "stepped" not in said
    # the press waiting goes with it
    assert _steps_sent(player) == [_STEPS[-1]]


@pytest.mark.parametrize("precision", list(SeekPrecision))
def test_a_frame_step_or_a_synced_seek_is_always_exact(precision):
    driver = _seeking(precision)

    driver.set_time(27_000, SeekAim.EXACT)

    assert driver._player.mpv.commands == [("seek", 27.0, "absolute+exact")]


def test_a_seek_by_hand_lands_on_the_key_frame_before_it():
    # short of it, as VLC lands, and never past the end
    driver = _seeking(SeekPrecision.EXACT_MARKS)

    driver.set_time(27_000, SeekAim.HAND)

    assert driver._player.mpv.commands == [("seek", 27.0, "absolute+keyframes")]


def _taken(player):
    """mpv has the last seek: it says so in turn with its events."""

    command = player.mpv.commands[-1]
    player.mpv.callbacks[command](None, None)


def test_one_forwards_is_looked_at_once_mpv_has_it():
    driver = _seeking(SeekPrecision.EXACT_MARKS)

    driver.set_time(27_000, SeekAim.HAND)

    assert driver._player._forward_seek is None

    _taken(driver._player)

    assert driver._player._forward_seek == (22.0, 27.0)


def test_one_backwards_is_not():
    driver = _seeking(SeekPrecision.EXACT_MARKS)

    driver.set_time(17_000, SeekAim.HAND)

    assert driver._player.mpv.callbacks[driver._player.mpv.commands[-1]] is None


def test_seeks_one_after_another_go_from_the_last_one():
    driver = _seeking(SeekPrecision.EXACT_MARKS)

    driver.set_time(27_000, SeekAim.HAND)
    driver.set_time(32_000, SeekAim.HAND)
    _taken(driver._player)

    assert driver._player._forward_seek == (27.0, 32.0)


def _landed(player, at_s):
    player.mpv.time_pos = at_s
    tell_restart(player)


def _forwards(player, at_s, exact_s, from_s):
    player.seek_key_frame(at_s, exact_s, from_s=from_s)
    _taken(player)


def test_forwards_landing_where_it_was_or_behind_goes_there_exactly():
    # 3 s on from 19 s, with a key frame every 6 s, was 18 s, and pressed again,
    # 18 s again: a seek key would go nowhere
    player = make_player()
    _forwards(player, 22.0, 21.98, from_s=19.0)

    _landed(player, 18.0)

    assert player.mpv.commands[-1] == ("seek", 21.98, "absolute+exact")


def test_forwards_landing_further_on_stays():
    player = make_player()
    _forwards(player, 27.0, 26.98, from_s=19.0)

    _landed(player, 24.0)

    assert player.mpv.commands == [("seek", 27.0, "absolute+keyframes")]


def test_it_is_looked_at_the_once():
    player = make_player()
    _forwards(player, 22.0, 21.98, from_s=19.0)
    _landed(player, 18.0)

    _landed(player, 18.0)

    assert len(player.mpv.commands) == 2


def test_the_one_before_landing_after_the_next_is_made_says_nothing():
    # the first lands, behind where the second goes from, before mpv has the second
    player = make_player()
    player.seek_key_frame(22.0, 21.98, from_s=19.0)
    player.seek_key_frame(25.0, 24.98, from_s=22.0)
    first_taken = player.mpv.callbacks[("seek", 22.0, "absolute+keyframes")]
    first_taken(None, None)

    _landed(player, 18.0)

    assert player.mpv.commands[-1] == ("seek", 25.0, "absolute+keyframes")


def test_an_exact_seek_after_it_leaves_nothing_to_look_at():
    player = make_player()
    player.seek_key_frame(22.0, 21.98, from_s=19.0)

    player.seek_exact(40.0)
    taken_late = player.mpv.callbacks[("seek", 22.0, "absolute+keyframes")]
    taken_late(None, None)
    _landed(player, 40.0)

    assert player.mpv.commands[-1] == ("seek", 40.0, "absolute+exact")
    assert player._forward_seek is None


def test_a_seek_by_hand_from_nowhere_known_lands_before_it():
    driver = _seeking(SeekPrecision.FAST, at_ms=None)

    driver.set_time(27_000, SeekAim.HAND)

    assert driver._player.mpv.commands == [("seek", 27.0, "absolute+keyframes")]


def test_a_bookmark_or_chapter_is_exact_unless_all_are_fast():
    driver = _seeking(SeekPrecision.EXACT_MARKS)

    driver.set_time(30_000, SeekAim.MARK)

    assert driver._player.mpv.commands == [("seek", 30.0, "absolute+exact")]


def test_a_fast_bookmark_lands_short_of_it_never_past():
    driver = _seeking(SeekPrecision.FAST, at_ms=10_000)

    driver.set_time(30_000, SeekAim.MARK)

    assert driver._player.mpv.commands == [("seek", 30.0, "absolute+keyframes")]


def test_a_quick_pause_and_play_both_reach_mpv():
    driver = driver_playing()

    # mpv hasn't said it paused by the time it's asked to play
    driver.set_pause(True)
    driver.set_pause(False)

    assert driver._player.mpv.commands == [
        ("set", "pause", "yes"),
        ("set", "pause", "no"),
    ]


def test_asking_for_what_mpv_has_said_only_answers():
    driver = driver_playing()
    driver.set_pause(True)
    driver._player._on_pause("pause", True)
    answers = []
    driver.playback_status_changed.connect(answers.append)

    driver.set_pause(True)

    assert driver._player.mpv.commands == [("set", "pause", "yes")]
    assert answers == [True]


def test_asking_for_what_is_on_its_way_leaves_the_answer_to_mpv():
    """Answered here, a play would follow at once: mpv, played and paused in
    one go, says nothing of either."""

    driver = driver_playing()
    answers = []
    driver.playback_status_changed.connect(answers.append)

    driver.set_pause(True)
    driver.set_pause(True)

    assert driver._player.mpv.commands == [("set", "pause", "yes")]
    assert answers == []
