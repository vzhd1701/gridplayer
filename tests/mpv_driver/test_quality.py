"""The mpv driver: the picture quality."""

from unittest.mock import MagicMock

from PyQt6.QtWidgets import QApplication

from gridplayer.mpv_player import player as player_module
from gridplayer.mpv_player.quality import FAST, high_options
from gridplayer.params.static import (
    MpvPictureQuality,
)
from gridplayer.widgets.video_frame_mpv import (
    VideoDriverMpv,
)
from tests.support.mpv import FakeMpv, make_player, playing_at

_HIGH = {
    "scale": "lanczos",
    "dscale": "hermite",
    "dither": "fruit",
    "correct-downscaling": "yes",
    "linear-downscaling": "yes",
    "sigmoid-upscaling": "yes",
    "hdr-compute-peak": "auto",
    "allow-delayed-peak-detect": "no",
}


def _quality_sent(player) -> dict:
    return {c[1]: c[2] for c in player.mpv.commands if c[0] == "set" and c[1] in FAST}


def test_it_starts_scaling_fast():
    options = make_player(picture_quality=MpvPictureQuality.AUTO).mpv.options

    for name, value in FAST.items():
        assert options[name.replace("-", "_")] == value


def test_an_option_of_its_own_goes_before_fast(mocker):
    options = player_module.MpvPlayer._options
    mocker.patch.object(
        player_module.MpvPlayer,
        "_options",
        lambda self: {**options(self), "scale": "spline36"},
    )

    assert make_player().mpv.options["scale"] == "spline36"


def test_high_is_what_mpv_has_by_default():
    player = make_player(picture_quality=MpvPictureQuality.HIGH)
    player.start((100, 100))

    assert _quality_sent(player) == _HIGH
    assert player.is_scaling_high


def test_fast_holds_whatever_the_size():
    player = make_player(picture_quality=MpvPictureQuality.FAST)
    playing_at(player)

    assert _quality_sent(player) == {}
    assert not player.is_scaling_high


def test_auto_goes_by_the_size_shown():
    player = make_player(picture_quality=MpvPictureQuality.AUTO)
    playing_at(player)

    assert _quality_sent(player) == _HIGH

    player.mpv.commands.clear()
    player.set_shown_size((960, 540), (1920, 1080))

    assert _quality_sent(player) == FAST


def test_auto_is_fast_until_the_sizes_are_known():
    player = make_player(picture_quality=MpvPictureQuality.AUTO)
    player.start((1920, 1080))
    player._on_video_params("video-params", {"dw": 1920, "dh": 1080})

    assert _quality_sent(player) == {}


def test_auto_keeps_fast_for_a_picture_shrunk_a_lot():
    player = make_player(picture_quality=MpvPictureQuality.AUTO)
    playing_at(player, dims=(3840, 2160))

    assert _quality_sent(player) == {}

    player.set_shown_size((3840, 2160), (3840, 2160))

    assert _quality_sent(player) == _HIGH


def test_auto_goes_by_the_part_of_the_picture_on_show():
    # 4K zoomed in 4 times, over a 1080p window: made bigger, not smaller
    player = make_player(picture_quality=MpvPictureQuality.AUTO)
    playing_at(player, dims=(3840, 2160))

    player.set_shown_size((1920, 1080), (960, 540))

    assert _quality_sent(player) == _HIGH


def test_auto_holds_high_a_little_past_the_line():
    player = make_player(picture_quality=MpvPictureQuality.AUTO)
    playing_at(player)

    player.set_shown_size((1000, 900), (1920, 1080))
    assert player.is_scaling_high

    player.set_shown_size((900, 800), (1920, 1080))
    assert not player.is_scaling_high

    player.set_shown_size((1000, 900), (1920, 1080))
    assert not player.is_scaling_high


def test_auto_sends_nothing_while_the_level_stays():
    player = make_player(picture_quality=MpvPictureQuality.AUTO)
    playing_at(player)
    player.mpv.commands.clear()

    player.set_shown_size((1900, 1060), (1920, 1080))

    assert _quality_sent(player) == {}


def test_the_level_changes_while_it_plays():
    player = make_player(picture_quality=MpvPictureQuality.FAST)
    playing_at(player)

    player.set_picture_quality(MpvPictureQuality.HIGH)

    assert _quality_sent(player) == _HIGH


def test_taking_up_high_or_leaving_it_is_said():
    player = make_player(picture_quality=MpvPictureQuality.AUTO)
    said = []
    player.scaling_changed.connect(lambda: said.append(player.is_scaling_high))
    playing_at(player, shown=(960, 540))

    player.set_shown_size((1920, 1080), (1920, 1080))
    player.set_shown_size((1910, 1070), (1920, 1080))
    player.set_shown_size((960, 540), (1920, 1080))

    assert said == [True, False]


def test_a_scaling_change_as_a_video_loads_is_heard(mocker):
    # the size kept from the last video takes High up as the player is made
    player = make_player(picture_quality=MpvPictureQuality.HIGH)
    player._is_scaling_high = False
    mocker.patch("gridplayer.widgets.video_frame_mpv.MpvPlayer", return_value=player)
    heard = MagicMock()
    driver = VideoDriverMpv(
        render_service=MagicMock(),
        hwdec="auto",
        is_software=False,
        cpu_when_low=False,
        surface=MagicMock(),
        pane_box=lambda: (100, 100),
        full_size=lambda: (0, 0),
        is_on_show=lambda: True,
        on_scaling_changed=heard,
    )
    driver.set_shown_size((1920, 1080), (1920, 1080))

    driver.load_video(player.media_input)
    QApplication.processEvents()

    heard.assert_called_once()
    driver.cleanup_start()


def test_software_mpv_keeps_its_own_scaling():
    player = make_player(is_software=True, picture_quality=MpvPictureQuality.HIGH)
    playing_at(player)
    player.set_picture_quality(MpvPictureQuality.AUTO)

    assert _quality_sent(player) == {}


def test_high_keeps_fast_for_what_this_mpv_does_not_say():
    info = {"scale": {"default-value": "lanczos"}, "dither": {}}

    assert high_options(info.get) == {**FAST, "scale": "lanczos"}


def test_high_is_not_taken_up_where_this_mpv_says_nothing(mocker):
    mocker.patch.object(FakeMpv, "option_info", return_value=None)
    player = make_player(picture_quality=MpvPictureQuality.HIGH)
    playing_at(player)

    assert _quality_sent(player) == {}
    assert not player.is_scaling_high
