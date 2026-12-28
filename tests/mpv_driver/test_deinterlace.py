"""The mpv driver: deinterlacing."""

from unittest.mock import patch

import pytest

from gridplayer.mpv_player import abilities
from gridplayer.mpv_player.deinterlace import deinterlace_options
from gridplayer.mpv_player.player import (
    _REFUSED_MODES,
)
from gridplayer.params.static import (
    VideoDeinterlace,
    VideoDeinterlaceMode,
)
from tests.support.mpv import (
    BY_NAME,
    FakeMpv,
    deinterlace_told,
    make_player,
    tell_file_loaded,
    tell_restart,
)


def _filter_on_cpu():
    """A video playing with a mode by name, with nothing told yet to go by."""

    player = make_player(**BY_NAME)
    tell_file_loaded(player)
    player._on_hwdec("hwdec-current", "nvdec-copy")
    player.mpv.commands.clear()

    return player


def test_automatic_deinterlace_is_left_to_mpv():
    player = make_player()

    player.start((100, 100))

    assert deinterlace_told(player) == [("deinterlace", "auto")]


def test_deinterlace_starts_as_asked_with_nothing_told_that_is_already_so():
    player = make_player(deinterlace=VideoDeinterlace.OFF)

    player.start((100, 100))

    assert deinterlace_told(player) == []


def test_deinterlace_on_has_mpv_choose():
    player = make_player(deinterlace=VideoDeinterlace.ON)

    player.start((100, 100))

    assert deinterlace_told(player) == [("deinterlace", "yes")]


def test_deinterlace_mode_starts_decoding_to_the_cpu():
    player = make_player(**BY_NAME)

    assert player.mpv.options["hwdec"] == "auto-copy"


def test_deinterlace_mode_is_left_as_it_is_on_software():
    player = make_player(hwdec="no", **BY_NAME)

    assert player.mpv.options["hwdec"] == "no"

    tell_file_loaded(player)

    assert deinterlace_told(player)[-1] == (
        "vf",
        "lavfi=[yadif=mode=send_frame]",
    )


def test_deinterlace_filter_waits_for_the_file():
    # a filter mpv can't start before that ends the file
    player = make_player(**BY_NAME)
    player._on_hwdec("hwdec-current", "nvdec-copy")

    player.start((100, 100))

    assert not any(told[0] == "vf" for told in deinterlace_told(player))

    tell_file_loaded(player)

    assert ("vf", "lavfi=[yadif=mode=send_frame]") in deinterlace_told(player)


def test_deinterlace_filter_waits_for_frames_off_the_gpu():
    # frames still on it stop the filter for good
    player = make_player(deinterlace=VideoDeinterlace.OFF)
    tell_file_loaded(player)
    player._on_hwdec("hwdec-current", "nvdec")

    player.set_deinterlace(VideoDeinterlace.ON, VideoDeinterlaceMode.YADIF)

    assert deinterlace_told(player) == [("hwdec", "auto-copy")]

    player._on_hwdec("hwdec-current", "nvdec-copy")

    assert deinterlace_told(player)[-1] == ("vf", "lavfi=[yadif=mode=send_frame]")


def test_deinterlace_filter_goes_before_frames_go_back_on_the_gpu():
    player = _filter_on_cpu()

    player.set_deinterlace(VideoDeinterlace.OFF, VideoDeinterlaceMode.YADIF)

    assert deinterlace_told(player) == [("vf", ""), ("hwdec", "auto")]


def test_deinterlace_filter_needs_no_report_from_a_decoder_with_no_hardware():
    # told to change, it stays as "no", and mpv can say None with nothing after it
    player = make_player(deinterlace=VideoDeinterlace.OFF)
    tell_file_loaded(player)
    player._on_hwdec("hwdec-current", "no")
    player._on_hwdec("hwdec-current", None)
    player.mpv.commands.clear()

    player.set_deinterlace(VideoDeinterlace.ON, VideoDeinterlaceMode.YADIF)

    assert deinterlace_told(player)[-1] == ("vf", "lavfi=[yadif=mode=send_frame]")


def test_only_a_filter_going_in_can_be_refused():
    player = _filter_on_cpu()

    player.set_deinterlace(VideoDeinterlace.OFF, VideoDeinterlaceMode.YADIF)

    assert player.mpv.callbacks["vf", "set", ""] is None


def test_a_filter_failing_as_the_video_closes_is_not_refused():
    player = _filter_on_cpu()
    player._is_closing = True

    player._on_filter_told(VideoDeinterlaceMode.YADIF, "shutting down", None)

    assert not _REFUSED_MODES


def test_deinterlace_mode_mpv_cannot_start_goes_to_its_own():
    player = _filter_on_cpu()

    player._on_filter_told(VideoDeinterlaceMode.YADIF, "no such filter", None)

    assert deinterlace_told(player) == [
        ("deinterlace", "yes"),
        ("vf", ""),
        ("hwdec", "auto"),
    ]


def test_decoder_changing_on_an_open_file_goes_back_to_where_it_was():
    player = make_player(deinterlace=VideoDeinterlace.OFF)
    tell_file_loaded(player)
    player.mpv.commands.clear()

    player.set_deinterlace(VideoDeinterlace.ON, VideoDeinterlaceMode.YADIF)

    assert player.mpv.commands == [
        ("set", "hwdec", "auto-copy"),
        ("seek", 0, "relative+exact"),
    ]


def test_decoder_changing_on_a_live_video_stays_where_it_is():
    player = make_player(is_live=True, deinterlace=VideoDeinterlace.OFF)
    tell_file_loaded(player)
    player.mpv.commands.clear()

    player.set_deinterlace(VideoDeinterlace.ON, VideoDeinterlaceMode.YADIF)

    assert player.mpv.commands == [("set", "hwdec", "auto-copy")]


def test_a_filter_mpv_could_start_changes_nothing():
    player = _filter_on_cpu()

    player._on_filter_told(VideoDeinterlaceMode.YADIF, None, None)

    assert player.mpv.commands == []


def test_a_mode_refused_once_is_left_alone_by_later_videos():
    _filter_on_cpu()._on_filter_told(VideoDeinterlaceMode.YADIF, "no such filter", None)

    player = make_player(**BY_NAME)
    tell_file_loaded(player)
    player._on_hwdec("hwdec-current", "nvdec")

    assert player.mpv.options["hwdec"] == "auto"
    assert deinterlace_told(player) == [("deinterlace", "yes")]


def test_a_mode_this_libmpv_has_not_the_filters_for_is_not_tried(monkeypatch):
    # MPVKit's FFmpeg has yadif, not separatefields
    monkeypatch.setattr(
        abilities,
        "_known",
        abilities.Abilities(frozenset({"yadif", "bwdif", "scale"}), frozenset()),
    )
    player = _filter_on_cpu()

    player.set_deinterlace(VideoDeinterlace.ON, VideoDeinterlaceMode.BOB)

    assert not any(told[0] == "vf" and told[1] for told in deinterlace_told(player))
    assert ("deinterlace", "yes") in deinterlace_told(player)


def test_a_mode_refused_leaves_the_others_as_they_are():
    player = _filter_on_cpu()
    player._on_filter_told(VideoDeinterlaceMode.IVTC, "no such filter", None)
    player.mpv.commands.clear()

    player.set_deinterlace(VideoDeinterlace.ON, VideoDeinterlaceMode.BOB)

    assert deinterlace_told(player)[-1][0] == "vf"
    assert "separatefields" in deinterlace_told(player)[-1][1]


@pytest.mark.parametrize(
    ("mode", "has_auto"),
    [
        (VideoDeinterlaceMode.AUTO, False),
        (VideoDeinterlaceMode.YADIF, False),
        (VideoDeinterlaceMode.YADIF, True),
    ],
)
def test_automatic_goes_by_the_frames_where_mpv_will_not(mode, has_auto):
    player = make_player(deinterlace_mode=mode)
    player._has_auto_deinterlace = has_auto
    player._is_media_read = True
    tell_file_loaded(player)
    player._on_hwdec("hwdec-current", "no")
    player.mpv.commands.clear()

    player._on_time("time-pos", 1.0)

    assert deinterlace_told(player) == []

    player.mpv.frame_says = "yes"
    player._on_time("time-pos", 2.0)

    assert deinterlace_told(player)


def test_going_to_automatic_paused_asks_the_frame_on_show():
    # no time report is coming to go by
    player = make_player(
        deinterlace=VideoDeinterlace.OFF, deinterlace_mode=VideoDeinterlaceMode.YADIF
    )
    tell_file_loaded(player)
    player.mpv.frame_says = "yes"

    player.set_deinterlace(VideoDeinterlace.AUTO, VideoDeinterlaceMode.YADIF)

    assert ("hwdec", "auto-copy") in deinterlace_told(player)


def test_going_to_automatic_asks_again_once_the_deinterlacer_is_off():
    # the frame on show has been through it and doesn't say
    player = _filter_on_cpu()

    player.set_deinterlace(VideoDeinterlace.AUTO, VideoDeinterlaceMode.YADIF)

    assert deinterlace_told(player) == [("vf", ""), ("hwdec", "auto")]

    player._on_hwdec("hwdec-current", "nvdec")
    player.mpv.frame_says = "yes"
    tell_restart(player)

    assert deinterlace_told(player)[-1] == ("hwdec", "auto-copy")


def test_frames_are_not_asked_about_once_closing():
    player = make_player(deinterlace_mode=VideoDeinterlaceMode.YADIF)
    player._is_media_read = True

    player.close()

    player._on_time("time-pos", 1.0)

    assert player.mpv.frames_read == 0


def test_automatic_left_to_mpv_reads_no_frames():
    player = make_player()
    player._is_media_read = True

    player._on_time("time-pos", 1.0)

    assert player.mpv.frames_read == 0


def test_old_libmpv_is_not_told_automatic():
    with patch.object(FakeMpv, "option_info", lambda _self, _name: {"type": "Flag"}):
        player = make_player()

    player.start((100, 100))

    assert deinterlace_told(player) == []


@pytest.mark.parametrize("mode", list(VideoDeinterlaceMode))
def test_every_deinterlace_mode_asks_for_something(mode):
    options = deinterlace_options(VideoDeinterlace.ON, mode, True, False)

    if mode == VideoDeinterlaceMode.AUTO:
        assert options == {"deinterlace": "yes", "vf": ""}
    else:
        assert options["deinterlace"] == "no"
        assert options["vf"].startswith("lavfi=[")
