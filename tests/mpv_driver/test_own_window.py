"""The mpv driver: a video in a window of mpv's own."""

from unittest.mock import MagicMock

import pytest
from PyQt6.QtCore import Qt

from gridplayer.models.media import (
    DISABLED_TRACK,
)
from gridplayer.mpv_player.renderer import (
    OWN_WINDOW_START_TURN_MS,
    MpvRenderService,
)
from tests.support.mpv import (
    hook_answered,
    make_player,
    preloaded,
    vid_told,
    video_tracks,
)


def test_own_window_is_held_before_making_its_output():
    player = make_player(wid=5)
    video_tracks(player)
    due = MagicMock()
    player.output_due.connect(due)
    continued = player._mpv_module.backend.mpv_hook_continue

    preloaded(player)

    continued.assert_not_called()
    due.assert_called_once_with(player)

    player.let_output_start()
    player.let_output_start()

    assert hook_answered(player)


@pytest.mark.parametrize("kind", ["render API", "no picture", "audio only", "closing"])
def test_held_only_into_its_own_window_with_a_picture(kind):
    player = make_player(wid=None if kind == "render API" else 5)
    if kind != "no picture":
        video_tracks(player)
    if kind == "audio only":
        player.media_input.is_audio_only = True
    if kind == "closing":
        player.close()
    due = MagicMock()
    player.output_due.connect(due)

    preloaded(player)

    assert hook_answered(player)
    due.assert_not_called()


def test_own_window_held_is_stopped_before_it_goes_on_as_it_closes():
    # let go of as it is, it would make its output on its way out
    player = make_player(wid=5)
    video_tracks(player)
    preloaded(player)
    player.close()

    assert not player.let_output_start()
    player._mpv_module.backend.mpv_hook_continue.assert_not_called()
    last_told = _last_told_on_answer(player)

    player._terminate()

    assert last_told == [("stop",)]
    assert hook_answered(player)
    assert player.mpv.is_terminated


def _last_told_on_answer(player):
    """What mpv was last told as each hook was answered."""

    last_told = []
    player._mpv_module.backend.mpv_hook_continue.side_effect = lambda *_: (
        last_told.append(player.mpv.commands[-1])
    )

    return last_told


def test_closing_as_its_file_opens_it_s_stopped_before_it_goes_on():
    # let go on as it is, it would make its output alongside the one whose turn it is
    player = make_player(wid=5)
    video_tracks(player)
    last_told = _last_told_on_answer(player)
    player.close()

    preloaded(player)

    assert last_told == [("stop",)]
    assert hook_answered(player)


def test_terminating_as_its_file_opens_nothing_more_is_sent():
    player = make_player(wid=5)
    video_tracks(player)
    player.close()
    player._terminate()

    preloaded(player)

    assert ("stop",) not in player.mpv.commands
    assert hook_answered(player)


def test_live_stream_paused_while_held_is_let_go_of_stopped():
    player = make_player(wid=5, is_live=True)
    video_tracks(player)
    preloaded(player)
    last_told = _last_told_on_answer(player)

    player.set_pause(True)

    assert last_told == [("stop",)]
    assert hook_answered(player)
    # its turn passes at once
    assert not player.let_output_start()


def test_own_window_says_when_its_output_is_up():
    player = make_player(wid=5)
    up = MagicMock()
    player.output_done.connect(up)

    player.mpv.observers["vo-configured"]("vo-configured", False)
    up.assert_not_called()
    player.mpv.observers["vo-configured"]("vo-configured", True)
    up.assert_called_once_with()

    assert "vo-configured" not in make_player().mpv.observers


def _playing_in_own_window():
    """Into its own window, its output made, with two video tracks."""

    player = make_player(wid=5)
    player.mpv.track_list = [
        {"type": "video", "id": track_id, "demux-w": 640, "demux-h": 360}
        for track_id in (1, 2)
    ]
    preloaded(player)
    player.let_output_start()
    _vo_configured(player, True)
    player._media = player._media_from_tracks()

    due = MagicMock()
    player.output_due.connect(due)
    done = MagicMock()
    player.output_done.connect(done)

    return player, due, done


def _vo_configured(player, is_configured):
    player.mpv.observers["vo-configured"]("vo-configured", is_configured)


def test_own_window_video_turned_off_lets_go_of_its_output_in_its_turn():
    player, due, done = _playing_in_own_window()

    player.select_track("vid", DISABLED_TRACK)

    due.assert_called_once_with(player)
    assert vid_told(player) == []

    assert player.let_output_start()
    assert vid_told(player) == [("set", "vid", "no")]

    _vo_configured(player, True)
    done.assert_not_called()
    _vo_configured(player, False)
    done.assert_called_once_with()


def test_own_window_video_turned_on_again_makes_its_output_in_its_turn():
    player, due, done = _playing_in_own_window()
    player.select_track("vid", DISABLED_TRACK)
    player.let_output_start()
    _vo_configured(player, False)
    due.reset_mock()
    done.reset_mock()

    player.select_track("vid", 2)

    due.assert_called_once_with(player)
    assert vid_told(player) == [("set", "vid", "no")]

    assert player.let_output_start()
    assert vid_told(player)[-1] == ("set", "vid", "2")

    _vo_configured(player, True)
    done.assert_called_once_with()


def test_own_window_another_video_track_keeps_its_output():
    player, due, _done = _playing_in_own_window()

    player.select_track("vid", 2)

    due.assert_not_called()
    assert vid_told(player) == [("set", "vid", "2")]


def test_own_window_video_turned_off_and_on_before_its_turn_passes_it():
    player, _due, _done = _playing_in_own_window()

    player.select_track("vid", DISABLED_TRACK)
    player.select_track("vid", 1)

    assert not player.let_output_start()
    assert ("set", "vid", "no") not in vid_told(player)


def test_own_window_video_turned_off_as_it_s_held_makes_no_output():
    player = make_player(wid=5)
    video_tracks(player)
    preloaded(player)
    player._media = player._media_from_tracks()
    due = MagicMock()
    player.output_due.connect(due)

    player.select_track("vid", DISABLED_TRACK)

    due.assert_not_called()
    assert vid_told(player) == [("set", "vid", "no")]
    # let go on, its turn passing at once
    assert not player.let_output_start()
    assert hook_answered(player)


def test_own_window_video_turned_off_with_its_output_gone_passes_its_turn():
    # a live stream stopped as it was paused
    player, _due, _done = _playing_in_own_window()
    _vo_configured(player, False)

    player.select_track("vid", DISABLED_TRACK)

    assert not player.let_output_start()
    assert vid_told(player) == [("set", "vid", "no")]


def test_own_window_live_stream_stopped_sets_the_track_due_at_once():
    player, _due, _done = _playing_in_own_window()
    player.media_input.is_live = True
    player.select_track("vid", DISABLED_TRACK)

    player.set_pause(True)

    assert ("set", "vid", "no") in vid_told(player)
    assert not player.let_output_start()


def test_own_window_held_wants_its_output_up_before_it_goes_on():
    player, _due, done = _playing_in_own_window()
    player.select_track("vid", DISABLED_TRACK)
    player.let_output_start()
    _vo_configured(player, False)
    done.reset_mock()
    player.select_track("vid", 1)
    player._mpv_module.backend.mpv_hook_continue.reset_mock()
    preloaded(player)
    # mpv's thread says its output is up as soon as it's let go on
    player._mpv_module.backend.mpv_hook_continue.side_effect = lambda *_: (
        _vo_configured(player, True)
    )

    assert player.is_output_held
    assert player.let_output_start()
    assert not player.is_output_held
    done.assert_called_once_with()


def test_own_window_kept_until_its_mpv_is_terminated(mocker):
    mocker.patch("gridplayer.mpv_player.renderer.load_mpv")
    service = MpvRenderService()
    player = MagicMock()
    window = MagicMock()
    service.add_own_window(player)

    service.remove_own_window(player, window)

    window.deleteLater.assert_not_called()
    service.set_skip_frames(True)
    player.set_skip_frames.assert_not_called()

    service._forget_player(player)

    window.deleteLater.assert_called_once_with()
    assert player not in service._players_alive


def _own_window_starts(mocker, count, *, in_turn=True):
    mocker.patch("gridplayer.mpv_player.renderer.load_mpv")
    mocker.patch("gridplayer.mpv_player.renderer.OWN_WINDOWS_START_IN_TURN", in_turn)
    service = MpvRenderService()
    players = [MagicMock() for _ in range(count)]

    for player in players:
        _held(service, player)

    # the first, once what made them is done
    service._start_turn.timeout.emit()

    return service, players, [player.let_output_start for player in players]


def _held(service, player=None):
    """A player added, and held as it's preloaded: what lets it go on."""

    player = player or MagicMock()
    service.add_own_window(player)
    service._queue_output(player)

    return player.let_output_start


def test_own_window_opens_its_file_at_once(mocker):
    mocker.patch("gridplayer.mpv_player.renderer.load_mpv")
    service = MpvRenderService()
    player = MagicMock()

    service.add_own_window(player)

    player.output_due.connect.assert_called_once_with(
        service._queue_output, Qt.ConnectionType.QueuedConnection
    )
    assert not service._start_turn.isActive()


def test_own_window_closed_as_it_s_held_is_never_let_go_on(mocker):
    # it's stopped as it closes, see MpvPlayer._terminate
    mocker.patch("gridplayer.mpv_player.renderer.load_mpv")
    service = MpvRenderService()
    player = MagicMock()
    service.add_own_window(player)
    service.remove_own_window(player, MagicMock())

    service._queue_output(player)
    service._start_turn.timeout.emit()

    player.let_output_start.assert_not_called()


def test_own_window_first_starts_once_what_made_it_is_done(mocker):
    # a reload shows its cells after making their players: under X11, mpv
    # never shows its window if its parent is shown as it starts
    mocker.patch("gridplayer.mpv_player.renderer.load_mpv")
    service = MpvRenderService()

    start = _held(service)

    start.assert_not_called()
    assert service._start_turn.isActive()
    assert service._start_turn.interval() == 0

    service._start_turn.timeout.emit()

    start.assert_called_once_with()


def test_own_windows_start_one_at_a_time(mocker):
    service, players, starts = _own_window_starts(mocker, 3)

    starts[0].assert_called_once_with()
    starts[1].assert_not_called()

    # what an mpv says once its output is up, or it plays, or fails, or a
    # seek of one already playing
    service._on_started(players[1])
    starts[1].assert_not_called()

    service._on_started(players[0], "Player error", ())
    starts[1].assert_called_once_with()
    starts[2].assert_not_called()

    service._on_started(players[1])
    starts[2].assert_called_once_with()


def test_own_windows_start_together_where_they_needn_t_take_turns(mocker):
    # under X11, which never crashed: still once what made them is done
    service, players, starts = _own_window_starts(mocker, 3, in_turn=False)

    for start in starts:
        start.assert_called_once_with()
    players[0].output_done.connect.assert_not_called()
    assert not service._start_turn.isActive()

    start = _held(service)

    start.assert_not_called()
    service._start_turn.timeout.emit()
    start.assert_called_once_with()


def _closed_one_going(service):
    going = MagicMock()
    _held(service, going)
    service._start_turn.timeout.emit()
    service.remove_own_window(going, MagicMock())

    return going


@pytest.mark.parametrize("in_turn", [False, True])
def test_own_window_starts_once_one_closed_is_gone(mocker, in_turn):
    # the heap broke as one let go of its output and another set its own up:
    # glibc's under X11, Direct3D 11's on AMD under Windows
    service, _, _ = _own_window_starts(mocker, 0, in_turn=in_turn)
    going = _closed_one_going(service)

    start = _held(service)
    service._start_turn.timeout.emit()

    start.assert_not_called()
    assert service._start_turn.isActive()

    service._forget_player(going)
    service._start_turn.timeout.emit()

    start.assert_called_once_with()


def test_own_window_waits_for_one_closed_only_so_long(mocker):
    service, _, _ = _own_window_starts(mocker, 0, in_turn=False)
    _closed_one_going(service)
    mocker.patch("gridplayer.mpv_player.renderer.OWN_WINDOW_GONE_WAIT_MS", 0)

    start = _held(service)
    service._start_turn.timeout.emit()

    start.assert_called_once_with()


def test_own_window_video_track_turn_waits_only_for_its_output(mocker):
    # playing, it says it has restarted on a seek, whatever its output is doing
    service, _, _ = _own_window_starts(mocker, 0)
    player = MagicMock(is_output_held=False)

    _held(service, player)
    service._start_turn.timeout.emit()

    player.output_done.connect.assert_called_once()
    for signal in (player.playback_restarted, player.failed, player.end_reached):
        signal.connect.assert_not_called()


def test_own_window_lets_go_of_its_signals_once_its_turn_is_over(mocker):
    # mpv says playback restarted on every seek too, all its life
    service, players, _ = _own_window_starts(mocker, 2)
    signals = (
        players[0].output_done,
        players[0].playback_restarted,
        players[0].failed,
        players[0].end_reached,
    )

    for signal in signals:
        signal.connect.assert_called_once()
    players[1].output_done.connect.assert_not_called()

    service._on_started(players[0])

    for signal in signals:
        signal.disconnect.assert_called_once_with(signal.connect.return_value)
    players[1].output_done.connect.assert_called_once()

    service.cleanup()

    players[1].output_done.disconnect.assert_called_once()


def test_own_window_no_longer_held_passes_its_turn_at_once(mocker):
    # a live stream paused while it waited: it makes no output to wait for
    service, _, _ = _own_window_starts(mocker, 0)
    gone_on = [_held(service) for _ in range(3)]
    gone_on[0].return_value = False

    service._start_turn.timeout.emit()

    gone_on[0].assert_called_once_with()
    gone_on[1].assert_called_once_with()
    gone_on[2].assert_not_called()
    assert service._start_turn.interval() == OWN_WINDOW_START_TURN_MS


def test_own_window_starts_next_once_it_s_had_its_turn(mocker):
    service, _, starts = _own_window_starts(mocker, 2)

    assert service._start_turn.isActive()
    assert service._start_turn.interval() == OWN_WINDOW_START_TURN_MS

    service._start_turn.timeout.emit()

    starts[1].assert_called_once_with()


def test_own_window_closed_gives_up_its_turn_or_never_starts(mocker):
    service, players, starts = _own_window_starts(mocker, 3)

    service.remove_own_window(players[1], MagicMock())
    service.remove_own_window(players[0], MagicMock())

    # once what closed it is done: a reload's cells are shown after
    starts[2].assert_not_called()
    assert service._start_turn.isActive()
    assert service._start_turn.interval() == 0

    service._start_turn.timeout.emit()

    # and once those closed are gone
    starts[2].assert_not_called()
    service._forget_player(players[0])
    service._forget_player(players[1])
    service._start_turn.timeout.emit()

    starts[1].assert_not_called()
    starts[2].assert_called_once_with()


def test_own_window_starts_forgotten_on_cleanup(mocker):
    service, _, starts = _own_window_starts(mocker, 2)

    service.cleanup()
    assert not service._start_turn.isActive()
    start = _held(service)
    service._start_turn.timeout.emit()

    start.assert_called_once_with()
    starts[1].assert_not_called()
