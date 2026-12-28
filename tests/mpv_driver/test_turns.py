"""The mpv driver: turns and flips."""

import logging
from unittest.mock import patch

import pytest

from gridplayer.mpv_player import player as player_module
from gridplayer.params.static import (
    VideoDeinterlace,
    VideoDeinterlaceMode,
    VideoTransform,
)
from tests.support.mpv import (
    BY_NAME,
    filters_sent,
    hook_answered,
    make_player,
    preloaded,
    software_player,
    tell_file_loaded,
)


def test_turned_as_it_plays():
    player = make_player()
    player.mpv.commands.clear()

    player.set_transform(VideoTransform.ROTATE_270)
    player.set_transform(VideoTransform.HFLIP)

    assert [c for c in player.mpv.commands if c[0] == "set"] == [
        ("set", "video-rotate", 270),
        # the flip is the frame's
        ("set", "video-rotate", 0),
    ]
    assert player.media_input.video.transform == VideoTransform.HFLIP


def test_software_turned_as_it_plays_by_its_filter():
    player = software_player(90)
    preloaded(player)

    player.set_transform(VideoTransform.ROTATE_90)
    player.set_transform(VideoTransform.ROTATE_270)

    assert filters_sent(player) == [
        "lavfi=[transpose=clock]",
        "lavfi=[hflip,vflip]",
        "",
    ]


def test_software_turned_on_its_side_takes_its_size_turned():
    """video-params is of the picture before the filters: it says nothing."""

    player = software_player()
    preloaded(player)
    player._dims = (1920, 1080)

    player.set_transform(VideoTransform.ROTATE_90)
    assert player._dims == (1080, 1920)

    player.set_transform(VideoTransform.ROTATE_270)
    assert player._dims == (1080, 1920)

    player.set_transform(VideoTransform.NONE)
    assert player._dims == (1920, 1080)


def test_software_leaves_turns_to_filters_and_scales_cheaply():
    options = make_player(
        is_software=True, transform=VideoTransform.ROTATE_90
    ).mpv.options

    assert options["video_rotate"] == "no"
    assert options["sws_allow_zimg"] is False
    assert options["sws_scaler"] == "fast-bilinear"


def test_opengl_has_no_software_scaler():
    assert "sws_scaler" not in make_player().mpv.options


@pytest.mark.parametrize(
    ("file_turn", "transform", "sent"),
    [
        (0, VideoTransform.NONE, []),
        (90, VideoTransform.NONE, ["lavfi=[transpose=clock]"]),
        (0, VideoTransform.ROTATE_270, ["lavfi=[transpose=cclock]"]),
        (90, VideoTransform.ROTATE_90, ["lavfi=[hflip,vflip]"]),
        # all the way round
        (270, VideoTransform.ROTATE_90, []),
        # turned as ROTATE_90, the flip painted
        (180, VideoTransform.TRANSPOSE, ["lavfi=[transpose=cclock]"]),
    ],
)
def test_software_turns_the_picture_before_it_starts(file_turn, transform, sent):
    player = software_player(file_turn, transform=transform)

    preloaded(player)

    assert filters_sent(player) == sent
    assert hook_answered(player)


def test_software_turns_by_the_video_track_it_shows():
    player = make_player(is_software=True, hwdec="no", video_track_id=2)
    player.mpv.track_list = [
        {"type": "video", "id": 1, "selected": True, "demux-rotation": 0},
        {"type": "video", "id": 2, "demux-rotation": 90},
    ]

    preloaded(player)

    assert filters_sent(player) == ["lavfi=[transpose=clock]"]


@pytest.mark.parametrize(
    ("listed", "taken"),
    [
        ([{"type": "video", "id": 1}, {"type": "video", "id": 2}], 1),
        ([{"type": "video", "id": 1}, {"type": "video", "id": 2, "default": True}], 2),
        ([{"type": "video", "id": 1, "albumart": True}, {"type": "video", "id": 2}], 2),
        ([{"type": "audio", "id": 1}], None),
    ],
)
def test_the_video_track_mpv_takes_when_left_alone(listed, taken):
    player = make_player()
    player.mpv.track_list = listed

    assert player._file_video_track_id() == taken


def test_opengl_leaves_the_files_turn_to_mpv():
    player = make_player()
    player.mpv.track_list = [
        {"type": "video", "id": 1, "selected": True, "demux-rotation": 90}
    ]

    preloaded(player)

    assert filters_sent(player) == []


def test_software_deinterlaces_before_it_turns():
    player = software_player(90, **BY_NAME)
    preloaded(player)

    tell_file_loaded(player)

    assert filters_sent(player)[-1] == (
        "lavfi=[yadif=mode=send_frame],lavfi=[transpose=clock]"
    )

    player.set_deinterlace(VideoDeinterlace.OFF, VideoDeinterlaceMode.YADIF)

    assert filters_sent(player)[-1] == "lavfi=[transpose=clock]"
    # it's deinterlacing's that can be refused, and it's gone
    assert player.mpv.callbacks["vf", "set", "lavfi=[transpose=clock]"] is None


@pytest.mark.parametrize(("file_turn", "dims"), [(0, (640, 360)), (90, (360, 640))])
def test_software_picture_has_the_shape_the_filter_turns_it_to(file_turn, dims):
    # video-params is of the picture before the filters, and says no rotation
    player = software_player(file_turn)
    preloaded(player)

    player._on_video_params("video-params", {"dw": 640, "dh": 360, "rotate": 0})

    assert player._dims == dims


def test_software_turns_again_for_another_video_track():
    player = make_player(is_software=True, hwdec="no")
    player.mpv.track_list = [
        {"type": "video", "id": 1, "selected": True, "demux-rotation": 0},
        {"type": "video", "id": 2, "demux-rotation": 90},
    ]
    preloaded(player)
    tell_file_loaded(player)

    player.select_track("vid", 2)

    assert filters_sent(player) == ["lavfi=[transpose=clock]"]


def test_software_plays_on_when_its_turn_is_refused(caplog):
    player = software_player(90)

    def refuse(*args):
        if args[0] == "vf":
            # what python-mpv raises for a command mpv refuses
            raise SystemError("filter refused")
        player.mpv.commands.append(args)

    player.mpv.command = refuse

    with caplog.at_level(logging.ERROR):
        preloaded(player)

    assert hook_answered(player)
    # the next try goes, mpv having kept what it had
    assert player._filters_sent == ""
    assert "refused" in caplog.text


def test_a_refused_chain_is_sent_again_once_asked_for():
    player = software_player(90, **BY_NAME)
    preloaded(player)
    tell_file_loaded(player)
    chain = filters_sent(player)[-1]

    player._on_filter_told(VideoDeinterlaceMode.YADIF, "no such filter", None)

    # without the mode: the turn alone, though it was sent before the mode was
    assert filters_sent(player)[-1] == "lavfi=[transpose=clock]"
    assert chain != "lavfi=[transpose=clock]"


def test_software_flips_by_a_filter_not_a_shader():
    player = software_player(90)
    preloaded(player)
    player.mpv.commands.clear()

    assert player.set_flip_in_mpv((True, False))

    assert filters_sent(player) == ["lavfi=[transpose=clock],lavfi=[hflip]"]
    assert not any(command[0] == "change-list" for command in player.mpv.commands)

    assert not player.set_flip_in_mpv(None)

    assert filters_sent(player)[-1] == "lavfi=[transpose=clock]"


def test_flip_in_mpv_is_a_shader_for_as_long_as_it_is_asked(tmp_path):
    player = make_player()

    with patch.object(player_module, "get_app_cache_dir", return_value=tmp_path):
        assert player.set_flip_in_mpv((True, False))
        assert player.set_flip_in_mpv((True, False))

    shader = tmp_path / "mpv_flip_across.hook"

    assert player.mpv.commands == [
        ("change-list", "glsl-shaders", "append", str(shader)),
    ]
    assert "1.0 - HOOKED_pos.x" in shader.read_text()

    player.mpv.commands.clear()
    assert not player.set_flip_in_mpv(None)
    assert not player.set_flip_in_mpv(None)

    assert player.mpv.commands == [
        ("change-list", "glsl-shaders", "remove", str(shader))
    ]


def test_flip_in_mpv_that_cant_be_written_stays_painted(tmp_path):
    player = make_player()
    # a file where the folder would have to be
    not_a_folder = tmp_path / "file"
    not_a_folder.write_text("")

    with patch.object(player_module, "get_app_cache_dir", return_value=not_a_folder):
        assert not player.set_flip_in_mpv((True, False))

    assert not player.mpv.commands


def test_flip_in_mpv_gets_its_shader_back_after_the_cache_is_cleared(tmp_path):
    player = make_player()
    shader = tmp_path / "mpv_flip_across.hook"

    with patch.object(player_module, "get_app_cache_dir", return_value=tmp_path):
        assert player.set_flip_in_mpv((True, False))
        shader.unlink()
        assert not player.set_flip_in_mpv(None)
        assert player.set_flip_in_mpv((True, False))

    assert shader.is_file()
