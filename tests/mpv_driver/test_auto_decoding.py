"""The mpv driver: Decode on the CPU set to Auto."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from gridplayer.mpv_player import player as player_module
from tests.support.mpv import (
    BY_NAME,
    deinterlace_told,
    hook_answered,
    make_player,
    preloaded,
    tell_file_loaded,
)


def _auto_player(is_room, hwdec="auto", size=(1920, 1080), **player):
    room = MagicMock()
    room.take.return_value = "claim" if is_room else None

    player = make_player(hwdec=hwdec, cpu_when_low=True, **player)
    player.mpv.track_list = [
        {"type": "video", "id": 1, "demux-w": size[0], "demux-h": size[1]}
    ]
    player.room = room

    return player


def _preloaded_with(player):
    with patch.object(player_module, "video_memory_room", return_value=player.room):
        preloaded(player)


def _decoder_set(player):
    return [
        command[2] for command in player.mpv.commands if command[:2] == ("set", "hwdec")
    ]


def test_auto_with_room_left_decodes_on_the_gpu():
    player = _auto_player(is_room=True)

    _preloaded_with(player)

    player.room.take.assert_called_once_with((1920, 1080))
    assert _decoder_set(player) == []
    assert hook_answered(player)


def test_auto_with_no_room_left_decodes_on_the_cpu():
    player = _auto_player(is_room=False, size=(3840, 2160))

    _preloaded_with(player)

    player.room.take.assert_called_once_with((3840, 2160))
    assert _decoder_set(player) == ["no"]
    assert hook_answered(player)


def test_auto_on_the_cpu_stays_there_with_deinterlacing():
    player = _auto_player(is_room=False, **BY_NAME)
    _preloaded_with(player)

    player._on_hwdec("hwdec-current", "no")
    tell_file_loaded(player)

    # not to auto-copy, as a deinterlacer on the GPU's frames would have it
    assert ("hwdec", "auto-copy") not in deinterlace_told(player)
    assert player._deinterlace_options["hwdec"] == "no"


def test_auto_picks_once_as_the_video_first_starts():
    player = _auto_player(is_room=True)
    _preloaded_with(player)

    player.mpv.commands.clear()
    player.room.take.return_value = None
    _preloaded_with(player)

    player.room.take.assert_called_once()
    assert _decoder_set(player) == []


def _restarted(player):
    player._on_event(SimpleNamespace(event_id=SimpleNamespace(value=21), data=None))


def test_auto_s_claim_on_the_gpu_ends_with_the_first_frame():
    player = _auto_player(is_room=True)
    _preloaded_with(player)

    with patch.object(player_module, "video_memory_room", return_value=player.room):
        _restarted(player)
        _restarted(player)

    player.room.started.assert_called_once_with("claim")


def test_auto_s_claim_on_the_gpu_ends_once_mpv_says_what_it_decodes_with():
    player = _auto_player(is_room=True)
    _preloaded_with(player)

    with patch.object(player_module, "video_memory_room", return_value=player.room):
        player._on_hwdec("hwdec-current", "nvdec")

    player.room.started.assert_called_once_with("claim")


def test_auto_s_claim_on_the_gpu_ends_closing_before_it_starts():
    player = _auto_player(is_room=True)
    _preloaded_with(player)

    with patch.object(player_module, "video_memory_room", return_value=player.room):
        player.close()

    player.room.started.assert_called_once_with("claim")


def test_auto_leaves_cpu_decoding_alone():
    player = _auto_player(is_room=False, hwdec="no")

    _preloaded_with(player)

    player.room.take.assert_not_called()


def test_auto_takes_no_room_for_sound_alone():
    player = _auto_player(is_room=False, is_audio_only=True)

    _preloaded_with(player)

    player.room.take.assert_not_called()


def test_not_on_auto_no_room_is_asked_for():
    player = make_player()
    player.mpv.track_list = [{"type": "video", "id": 1, "demux-w": 1920}]

    with patch.object(player_module, "video_memory_room") as room:
        preloaded(player)

    room.assert_not_called()
