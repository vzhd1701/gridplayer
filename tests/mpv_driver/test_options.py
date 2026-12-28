"""The mpv driver: what mpv starts with, and mpv.conf."""

import logging
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from gridplayer.mpv_player import player as player_module
from gridplayer.mpv_player.conf import parse_conf
from gridplayer.params.static import (
    MpvPictureQuality,
    VideoTransform,
)
from gridplayer.settings import Settings
from tests.support.mpv import FakeMpv, make_driver, make_player, playing_at


def _conf(text):
    return parse_conf(text)[0]


def _set_commands(player, name):
    return [c[2] for c in player.mpv.commands if c[:2] == ("set", name)]


def test_mpv_conf_goes_over_the_apps_own_as_it_starts():
    player = make_player(conf=_conf("deband=yes\nvd-lavc-skipframe=nonref\n"))
    player.start((100, 100))

    sets = [c for c in player.mpv.commands if c[0] in ("set", "loadfile")]
    assert sets.index(("set", "deband", "yes")) < len(sets) - 1
    assert sets[-1][0] == "loadfile"
    assert _set_commands(player, "vd-lavc-skipframe") == ["nonref"]


def test_what_mpv_conf_set_the_app_leaves_alone():
    player = make_player(
        picture_quality=MpvPictureQuality.AUTO, conf=_conf("scale=spline36")
    )
    playing_at(player)

    player.set_shown_size((960, 540), (1920, 1080))
    player.set_skip_frames(True)

    assert _set_commands(player, "scale") == ["spline36"]


def test_the_decoder_of_mpv_conf_gives_way_to_deinterlacing(mocker):
    mocker.patch.object(player_module.MpvPlayer, "_apply_deinterlace")
    player = make_player(conf=_conf("hwdec=nvdec"))
    player._deinterlace_options["vf"] = "bwdif"

    player.start((100, 100))

    assert _set_commands(player, "hwdec") == []


def test_the_decoder_of_mpv_conf_can_be_set_again_by_the_app():
    player = make_player(conf=_conf("hwdec=nvdec"))
    player.start((100, 100))

    player.set_option("hwdec", "auto-copy")

    assert _set_commands(player, "hwdec")[-2:] == ["nvdec", "auto-copy"]


def test_a_value_mpv_wont_take_is_skipped(mocker, caplog):
    def command(self, *args):
        if args == ("set", "deband", "maybe"):
            raise ValueError("invalid value")
        self.commands.append(args)

    mocker.patch.object(FakeMpv, "command", command)
    player = make_player(conf=_conf("deband=maybe\ndither=no"))

    with caplog.at_level(logging.WARNING):
        player.start((100, 100))

    assert _set_commands(player, "dither")[-1] == "no"
    assert "BAD_VALUE: deband=maybe" in caplog.text
    assert "deband" not in player._conf_names


def test_mpv_conf_is_read_only_while_it_is_on(mocker):
    made = mocker.patch("gridplayer.widgets.video_frame_mpv.MpvPlayer")
    mocker.patch("gridplayer.widgets.video_frame_mpv.conf_lines", return_value=["line"])
    media_input = make_player().media_input
    settings = {"player/mpv_conf": True, "player/video_init_timeout": 120}
    mocker.patch.object(Settings(), "get", side_effect=settings.get)
    driver = make_driver()

    driver.load_video(media_input)
    driver.cleanup_start()
    assert made.call_args.kwargs["conf"] == ["line"]

    settings["player/mpv_conf"] = False
    driver.load_video(media_input)
    driver.cleanup_start()
    assert made.call_args.kwargs["conf"] is None


def test_options_leave_no_hardware_saving_out():
    options = make_player().mpv.options

    assert options["hwdec"] == "auto"
    assert options["hwdec_extra_frames"] == 0
    assert options["video_timing_offset"] == 0
    assert options["keepaspect"] is False


@pytest.mark.parametrize(
    ("transform", "degrees"),
    [
        (VideoTransform.ROTATE_90, 90),
        (VideoTransform.ROTATE_180, 180),
        (VideoTransform.ROTATE_270, 270),
        (VideoTransform.TRANSPOSE, 90),
        (VideoTransform.ANTITRANSPOSE, 90),
    ],
)
def test_options_turn_the_picture(transform, degrees):
    assert make_player(transform=transform).mpv.options["video_rotate"] == degrees


@pytest.mark.parametrize(
    "transform", [VideoTransform.NONE, VideoTransform.HFLIP, VideoTransform.VFLIP]
)
def test_options_leave_the_file_to_say_with_no_turn(transform):
    assert "video_rotate" not in make_player(transform=transform).mpv.options


def test_options_on_linux_try_pulse_before_pipewires_own(monkeypatch, tmp_path):
    """mpv's PipeWire output starts slow on a sink gone to sleep."""

    monkeypatch.setattr(player_module.env, "IS_LINUX", True)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.delenv("PIPEWIRE_REMOTE", raising=False)
    monkeypatch.delenv("PIPEWIRE_RUNTIME_DIR", raising=False)
    (tmp_path / "pipewire-0").touch()

    assert make_player().mpv.options["ao"] == "pulse,pipewire,alsa"


def test_options_on_linux_with_no_pipewire_server_leave_its_output_out(
    monkeypatch, tmp_path
):
    """Giving up on a server that isn't there, it could wait for good."""

    monkeypatch.setattr(player_module.env, "IS_LINUX", True)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.delenv("PIPEWIRE_REMOTE", raising=False)
    monkeypatch.delenv("PIPEWIRE_RUNTIME_DIR", raising=False)

    assert make_player().mpv.options["ao"] == "pulse,alsa"


@pytest.mark.parametrize("is_linux", [True, False])
def test_options_play_on_silently_with_no_sound_device(monkeypatch, is_linux):
    """A file that is only sound would end with an error otherwise."""

    monkeypatch.setattr(player_module.env, "IS_LINUX", is_linux)

    assert make_player().mpv.options["audio_fallback_to_null"] is True


def test_a_pipewire_server_is_found_where_its_library_looks(monkeypatch, tmp_path):
    for name in ("PIPEWIRE_REMOTE", "PIPEWIRE_RUNTIME_DIR", "XDG_RUNTIME_DIR"):
        monkeypatch.delenv(name, raising=False)

    assert not player_module._has_pipewire_server()

    socket = tmp_path / "studio"
    socket.touch()
    monkeypatch.setenv("PIPEWIRE_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("PIPEWIRE_REMOTE", "studio")
    assert player_module._has_pipewire_server()

    monkeypatch.setenv("PIPEWIRE_REMOTE", str(socket))
    monkeypatch.delenv("PIPEWIRE_RUNTIME_DIR")
    assert player_module._has_pipewire_server()


def test_options_into_its_own_window_on_windows(monkeypatch):
    monkeypatch.setattr(player_module.env, "IS_WINDOWS", True)

    options = make_player(wid=1234).mpv.options

    assert options["vo"] == "gpu"
    assert options["gpu_api"] == "d3d11"
    assert options["wid"] == 1234
    # the overlay over it takes the mouse
    assert options["input_cursor"] is False
    assert options["cursor_autohide"] == "no"
    # the render API's
    assert "video_timing_offset" not in options


def test_options_into_its_own_window_lay_the_line_out_by_all_of_the_picture():
    # mpv 0.37 shrank it as much again as the picture went past the window
    options = make_player(wid=1234).mpv.options

    assert options["sub_use_margins"] is False
    assert options["sub_scale_with_window"] is False


def test_options_into_its_own_window_leave_the_decoder_s_spare_frames_to_mpv():
    # with none, d3d11va runs out on AV1 and mpv goes from decoder to decoder
    assert "hwdec_extra_frames" not in make_player(wid=1234).mpv.options


def test_options_into_its_own_window_elsewhere_leave_the_api_to_mpv(monkeypatch):
    monkeypatch.setattr(player_module.env, "IS_WINDOWS", False)

    assert "gpu_api" not in make_player(wid=1234).mpv.options


def test_options_through_the_render_api_by_default():
    options = make_player().mpv.options

    assert options["vo"] == "libmpv"
    assert "wid" not in options


def test_options_start_where_it_was_left():
    assert make_player(current_position=5000).mpv.options["start"] == "5.0"
    assert "start" not in make_player().mpv.options


def test_options_start_paused():
    assert make_player(is_paused=True).mpv.options["pause"] is True


def test_options_skip_frames_only_when_asked():
    assert make_player().mpv.options["vd_lavc_skipframe"] == "default"
    assert make_player(skip_frames=True).mpv.options["vd_lavc_skipframe"] == "nonref"


def test_direct_rendering_is_left_to_mpv_unless_turned_off():
    assert "vd_lavc_dr" not in make_player().mpv.options
    assert make_player(direct_rendering=False).mpv.options["vd_lavc_dr"] == "no"


def _knowing(*names):
    started = []

    def make(**options):
        reader = MagicMock(options=list(names))
        started.append((options, reader))
        return reader

    return SimpleNamespace(MPV=make), started


def test_built_in_scripts_are_left_out_of_those_mpv_has():
    module, started = _knowing(
        "vo", "ytdl", "load-stats-overlay", "load-osd-console", "load-auto-profiles"
    )

    off = player_module._BuiltInScripts().off(module)

    assert off == {
        "ytdl": False,
        "load_stats_overlay": False,
        "load_osd_console": False,
        "load_auto_profiles": False,
    }
    ((options, reader),) = started
    assert options["load_scripts"] is False
    # what a libmpv without Lua lacks isn't asked of the one reading
    assert "ytdl" not in options
    reader.terminate.assert_called_once()


def test_built_in_scripts_none_in_a_libmpv_without_lua():
    module, _ = _knowing("vo", "load-scripts", "hwdec")

    assert player_module._BuiltInScripts().off(module) == {}


def test_built_in_scripts_take_the_consoles_new_name_where_there_is_one():
    module, _ = _knowing(
        "load-console", "load-osd-console", "load-select", "load-context-menu"
    )

    off = player_module._BuiltInScripts().off(module)

    assert off == {
        "load_console": False,
        "load_select": False,
        "load_context_menu": False,
    }


def test_built_in_scripts_are_read_once():
    module, started = _knowing("load-select")
    scripts = player_module._BuiltInScripts()

    scripts.off(module)
    scripts.off(module)

    assert len(started) == 1


def test_built_in_scripts_left_on_when_mpv_wont_start():
    module = SimpleNamespace(MPV=MagicMock(side_effect=RuntimeError("no")))

    assert player_module._BuiltInScripts().off(module) == {}


def test_built_in_scripts_left_on_when_mpv_wont_say_its_options():
    reader = MagicMock()
    type(reader).options = property(MagicMock(side_effect=RuntimeError("no")))
    module = SimpleNamespace(MPV=lambda **_options: reader)

    assert player_module._BuiltInScripts().off(module) == {}
    reader.terminate.assert_called_once()


def test_options_leave_the_built_in_scripts_out(monkeypatch):
    scripts = player_module._BuiltInScripts()
    scripts._options = {"load_select": False}
    monkeypatch.setattr(player_module, "_BUILT_IN_SCRIPTS_OFF", scripts)

    assert make_player().mpv.options["load_select"] is False
