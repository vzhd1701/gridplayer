"""The mpv driver: drawing the videos of a window."""

import ctypes
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from gridplayer.mpv_player import abilities
from gridplayer.mpv_player import player as player_module
from gridplayer.mpv_player.gl_context import GLContextError
from gridplayer.mpv_player.player import (
    _params_sar,
)
from gridplayer.mpv_player.renderer import (
    _DELETE_SYNC_PROTO,
    _FENCE_SYNC_PROTO,
    GL_BGRA,
    GL_RGBA,
    GL_RGBA8,
    FrameFences,
    FrameSlot,
    MpvRenderService,
    RenderCalls,
    RenderedVideo,
    SoftwareRenderCalls,
    VideoRenderer,
    leaks_frame_fences,
)
from gridplayer.params.static import (
    MpvCpuDecoding,
    MpvOutput,
    VideoDriver,
)
from gridplayer.player.managers.video_driver import VideoDriverManager
from gridplayer.settings import Settings
from tests.support.mpv import make_driver, make_player


def _rendered_video(size=(4, 2)):
    video = RenderedVideo(MagicMock())
    video.player.render_size.return_value = size
    video.player.is_drawn.return_value = True
    video.player.has_restarted = True
    video.render_context = MagicMock()
    video.render_context.update.return_value = False
    video.render_calls = MagicMock()
    return video


@pytest.fixture
def renderer():
    made = VideoRenderer(MagicMock())
    made._gl = MagicMock()
    return made


def test_a_renderer_with_no_gl_says_so():
    """Rather than fail on a None somewhere in a frame."""

    renderer = VideoRenderer(MagicMock())

    with pytest.raises(GLContextError):
        renderer.gl.glFinish()
    with pytest.raises(GLContextError):
        renderer.gl_context.native_params()
    with pytest.raises(RuntimeError):
        RenderedVideo(MagicMock()).calls.skip()


def _round(renderer, video, *, is_frame, said_ago=0.0):
    video.needs_update = True
    video.update_said_at = time.monotonic() - said_ago
    video.render_context.update.return_value = is_frame
    renderer._render_round()


def test_nothing_is_rendered_before_the_first_frame(renderer):
    video = _rendered_video()
    renderer._videos.append(video)

    _round(renderer, video, is_frame=False)

    video.render_calls.draw.assert_not_called()
    assert not video.has_fresh_frame

    _round(renderer, video, is_frame=True)

    video.render_calls.draw.assert_called_once()
    assert video.has_fresh_frame


def test_a_frame_before_the_size_is_rendered_once_the_size_comes(renderer):
    video = _rendered_video(size=None)
    renderer._videos.append(video)

    _round(renderer, video, is_frame=True)
    video.render_calls.draw.assert_not_called()

    video.player.render_size.return_value = (4, 2)
    renderer._render_round()

    video.render_calls.draw.assert_called_once()


def test_a_new_size_is_rendered_with_no_new_frame(renderer):
    video = _rendered_video()
    renderer._videos.append(video)
    _round(renderer, video, is_frame=True)

    video.player.render_size.return_value = (8, 4)
    renderer._render_round()

    assert video.render_calls.draw.call_count == 2
    assert video.rendered_size == (8, 4)


def test_a_frame_mpv_let_go_of_before_it_was_rendered_is_rendered(renderer):
    video = _rendered_video()
    renderer._videos.append(video)

    _round(renderer, video, is_frame=False, said_ago=0.25)

    assert video.render_calls.draw.call_count == 1

    # and just the once
    renderer._render_round()

    assert video.render_calls.draw.call_count == 1


def test_an_update_just_now_with_no_frame_has_lost_nothing(renderer):
    video = _rendered_video()
    renderer._videos.append(video)

    _round(renderer, video, is_frame=False)

    assert video.render_calls.draw.call_count == 0


def test_nothing_is_lost_until_the_video_has_started(renderer):
    video = _rendered_video()
    video.player.has_restarted = False
    renderer._videos.append(video)

    # drawn now it would be black, and taken for the first picture
    _round(renderer, video, is_frame=False, said_ago=0.25)

    assert video.render_calls.draw.call_count == 0

    video.player.has_restarted = True
    renderer._render_round()

    assert video.render_calls.draw.call_count == 1


def test_a_frame_that_came_after_all_is_rendered_once(renderer):
    video = _rendered_video()
    video.player.has_restarted = False
    renderer._videos.append(video)

    _round(renderer, video, is_frame=False, said_ago=0.25)
    video.player.has_restarted = True
    _round(renderer, video, is_frame=True)

    assert video.render_calls.draw.call_count == 1

    renderer._render_round()

    assert video.render_calls.draw.call_count == 1


def _drawn(video) -> int:
    return video.render_calls.draw.call_count


def _taken_not_drawn(video) -> int:
    return video.render_calls.skip.call_count


def _hidden_after_its_first_frame(renderer):
    video = _rendered_video()
    renderer._videos.append(video)
    _round(renderer, video, is_frame=True)

    video.player.is_drawn.return_value = False
    renderer._gl.reset_mock()

    return video


def test_hidden_its_frames_are_taken_and_not_drawn(renderer):
    """Not taken, mpv waits 200 ms on each, and the video crawls."""

    video = _hidden_after_its_first_frame(renderer)
    video.latest()

    for _ in range(3):
        _round(renderer, video, is_frame=True)

    assert _taken_not_drawn(video) == 3
    assert _drawn(video) == 1
    renderer._gl.glReadPixels.assert_not_called()
    assert not video.has_fresh_frame


def test_hidden_with_no_new_frame_nothing_is_asked_of_mpv(renderer):
    video = _hidden_after_its_first_frame(renderer)

    renderer._render_round()
    _round(renderer, video, is_frame=False, said_ago=0.25)
    video.player.render_size.return_value = (8, 4)
    renderer._render_round()

    assert _drawn(video) == 1
    assert _taken_not_drawn(video) == 0


def test_hidden_before_its_first_frame_it_is_drawn(renderer):
    """A cell has loaded once it has a picture: one added out of sight too."""

    video = _rendered_video()
    video.player.is_drawn.return_value = False
    renderer._videos.append(video)

    _round(renderer, video, is_frame=True)

    assert _drawn(video) == 1
    assert video.has_fresh_frame


def test_on_show_again_the_last_frame_taken_is_drawn_at_once(renderer):
    video = _hidden_after_its_first_frame(renderer)
    _round(renderer, video, is_frame=True)

    video.player.is_drawn.return_value = True
    renderer._render_round()

    assert _drawn(video) == 2
    assert video.has_fresh_frame

    # and just the once
    renderer._render_round()

    assert _drawn(video) == 2


def test_on_show_again_with_nothing_taken_meanwhile_nothing_is_drawn(renderer):
    video = _hidden_after_its_first_frame(renderer)

    video.player.is_drawn.return_value = True
    renderer._render_round()

    assert _drawn(video) == 1


def test_frames_are_drawn_only_on_show_or_for_a_screenshot():
    player = make_player()
    assert player.is_drawn()

    player.set_on_show(False)
    assert not player.is_drawn()

    player.hold_render_size((1920, 1080))
    assert player.is_drawn()

    player.hold_render_size(None)
    assert not player.is_drawn()


def test_going_out_of_sight_and_back_wakes_the_renderer_only_when_new():
    player = make_player()
    player._wake_renderer.reset_mock()

    player.set_on_show(True)
    player._wake_renderer.assert_not_called()

    player.set_on_show(False)
    player.set_on_show(False)
    player.set_on_show(True)

    assert player._wake_renderer.call_count == 2


def test_a_video_loaded_out_of_sight_starts_out_of_sight(mocker):
    made = mocker.patch("gridplayer.widgets.video_frame_mpv.MpvPlayer")
    driver = make_driver(is_on_show=lambda: False)

    driver.load_video(make_player().media_input)

    made.return_value.set_on_show.assert_called_once_with(False)


def test_going_out_of_sight_is_passed_on_to_the_player():
    driver = make_driver()
    driver._player = make_player()

    driver.set_on_show(False)

    assert not driver._player.is_on_show


def test_going_out_of_sight_with_no_player_does_nothing():
    make_driver().set_on_show(False)


def test_a_restart_wakes_the_renderer_for_a_frame_held_back():
    player = make_player()
    player._wake_renderer.reset_mock()

    assert not player.has_restarted

    ids = player._mpv_module.MpvEventID
    player._on_event(MagicMock(**{"event_id.value": ids.PLAYBACK_RESTART}))

    assert player.has_restarted
    assert player._wake_renderer.called


def _gl_output(renderer, *videos):
    renderer.is_gl_output = True
    for number, video in enumerate(videos):
        for at, slot in enumerate(video.slots()):
            slot.texture = 10 * (number + 1) + at
        renderer._videos.append(video)


def test_with_gl_output_frames_go_out_as_textures_finished_once_a_round(renderer):
    """Drawn by Qt's contexts, a texture has to be finished before it's shown."""

    first, second = _rendered_video(), _rendered_video()
    _gl_output(renderer, first, second)
    finished_before = []
    renderer._gl.glFinish.side_effect = lambda: finished_before.append(
        (first.has_fresh_frame, second.has_fresh_frame)
    )

    for video in (first, second):
        video.needs_update = True
        video.render_context.update.return_value = True
    renderer._render_round()

    renderer._gl.glFinish.assert_called_once()
    assert finished_before == [(False, False)]
    assert first.has_fresh_frame
    assert second.has_fresh_frame
    renderer._gl.glReadPixels.assert_not_called()

    # drawn into the back one, which goes round to the front
    shown = first.latest()
    assert shown.texture == 10
    assert (shown.width, shown.height) == (4, 2)


def test_with_gl_output_a_texture_is_sized_again_only_for_a_new_size(renderer):
    video = _rendered_video()
    _gl_output(renderer, video)

    # the GUI taking each, so all three go round
    for _ in range(4):
        _round(renderer, video, is_frame=True)
        video.latest()

    # three slots, each sized once
    assert renderer._gl.glTexImage2D.call_count == 3

    video.player.render_size.return_value = (8, 4)
    _round(renderer, video, is_frame=True)

    assert renderer._gl.glTexImage2D.call_count == 4


def test_read_back_nothing_is_finished(renderer):
    video = _rendered_video()
    renderer._videos.append(video)

    _round(renderer, video, is_frame=True)

    renderer._gl.glFinish.assert_not_called()
    renderer._gl.glReadPixels.assert_called_once()


@pytest.mark.parametrize(
    ("is_gles", "extensions", "read", "texture", "is_rgba"),
    [
        (False, b"", GL_BGRA, GL_RGBA8, False),
        (True, b"GL_OES_x GL_EXT_read_format_bgra", GL_BGRA, GL_RGBA, False),
        (True, b"GL_OES_x", GL_RGBA, GL_RGBA, True),
    ],
)
def test_read_back_takes_what_opengl_es_gives(
    renderer, is_gles, extensions, read, texture, is_rgba
):
    renderer._context = SimpleNamespace(is_gles=is_gles)
    renderer._gl.glGetString.return_value = extensions
    renderer._pick_formats()
    video = _rendered_video()
    renderer._videos.append(video)

    _round(renderer, video, is_frame=True)

    assert renderer._gl.glReadPixels.call_args.args[4] == read
    assert renderer._gl.glTexImage2D.call_args.args[2] == texture
    assert video.latest().is_rgba is is_rgba


def test_the_texture_on_show_can_be_taken_as_its_video_goes(renderer):
    video = _rendered_video()
    _gl_output(renderer, video)
    _round(renderer, video, is_frame=True)
    shown = video.latest().texture

    assert not video.take_shown_texture(shown + 1)
    assert not video.take_shown_texture(0)
    assert video.take_shown_texture(shown)

    renderer._free_video(video)

    deleted = {
        call.args[1]._obj.value for call in renderer._gl.glDeleteTextures.call_args_list
    }
    assert deleted == {10, 11, 12} - {shown}


def test_one_video_failing_to_render_leaves_the_others(renderer):
    bad, good = _rendered_video(), _rendered_video()
    context = bad.render_context
    context.update.side_effect = ValueError("bad render state")
    renderer._videos.extend((bad, good))
    failed = MagicMock()
    renderer.failed.connect(failed)
    bad.needs_update = True
    good.needs_update = True
    good.render_context.update.return_value = True

    renderer._render_round()

    failed.assert_called_once_with(bad, "bad render state")
    assert renderer._videos == [good]
    context.free.assert_called_once()
    good.render_calls.draw.assert_called_once()


# python-mpv's types as libmpv sees them, as it can't be loaded here
class _Param(ctypes.Structure):
    _fields_ = [("type_id", ctypes.c_int), ("data", ctypes.c_void_p)]

    TYPES = {"opengl_fbo": (3, None), "flip_y": (4, bool)}
    TYPES.update(block_for_target_time=(12, bool), skip_rendering=(13, bool))


class _FBO(ctypes.Structure):
    _fields_ = [(name, ctypes.c_int) for name in ("fbo", "w", "h", "internal_format")]

    def __init__(self, w, h, fbo=0, internal_format=0):
        super().__init__(fbo, w, h, internal_format)


def _what_libmpv_is_told(params) -> dict:
    told = {}

    for param in params:
        if param.type_id == 0:
            return told

        if param.type_id == 3:
            fbo = _FBO.from_address(param.data)
            told[3] = {"fbo": fbo.fbo, "w": fbo.w, "h": fbo.h}
        else:
            told[param.type_id] = ctypes.c_int.from_address(param.data).value

    raise AssertionError("no end to the parameters")


@pytest.fixture
def render_calls():
    told = []
    module = SimpleNamespace(
        MpvRenderParam=_Param,
        MpvOpenGLFBO=_FBO,
        _mpv_render_context_render=lambda handle, params: told.append(
            (handle, _what_libmpv_is_told(params))
        ),
    )

    return RenderCalls(module, MagicMock(handle="handle"), fbo=7), told


def test_a_frame_is_drawn_as_python_mpv_would_ask(render_calls):
    calls, told = render_calls

    calls.draw(640, 360)
    calls.draw(320, 180)

    assert told == [
        ("handle", {3: {"fbo": 7, "w": 640, "h": 360}, 4: 0, 12: 0}),
        ("handle", {3: {"fbo": 7, "w": 320, "h": 180}, 4: 0, 12: 0}),
    ]


def test_a_frame_is_taken_not_drawn_as_python_mpv_would_ask(render_calls):
    calls, told = render_calls

    calls.skip()

    assert told == [("handle", {13: 1, 12: 0})]


def _what_software_is_told(params) -> dict:
    told = {}

    for param in params:
        if param.type_id == 0:
            return told

        if param.type_id == 17:
            told["size"] = tuple((ctypes.c_int * 2).from_address(param.data))
        elif param.type_id == 18:
            told["format"] = ctypes.string_at(param.data)
        elif param.type_id == 19:
            told["stride"] = ctypes.c_size_t.from_address(param.data).value
        elif param.type_id == 20:
            told["pixels"] = param.data
        else:
            told[param.type_id] = ctypes.c_int.from_address(param.data).value

    raise AssertionError("no end to the parameters")


def _software_calls():
    told = []
    module = SimpleNamespace(
        MpvRenderParam=_Param,
        _mpv_render_context_render=lambda handle, params: told.append(
            _what_software_is_told(params)
        ),
    )

    return SoftwareRenderCalls(module, MagicMock(handle="handle")), told


def test_software_draws_into_the_pixels_it_is_given():
    calls, told = _software_calls()
    pixels = FrameSlot().writable(640, 360)

    calls.draw(640, 360, ctypes.addressof(pixels))
    calls.draw(320, 180, 1234)

    # opaque, as Qt paints the fourth byte as it finds it
    assert told == [
        {
            "size": (640, 360),
            "format": b"bgra",
            "stride": 2560,
            "pixels": ctypes.addressof(pixels),
            12: 0,
        },
        {"size": (320, 180), "format": b"bgra", "stride": 1280, "pixels": 1234, 12: 0},
    ]


def test_software_with_no_zimg_draws_bgr0(monkeypatch):
    # MPVKit's libmpv, on macOS, can't draw subtitles onto bgra without it
    monkeypatch.setattr(
        abilities,
        "_known",
        abilities.Abilities(frozenset(), frozenset(), has_zimg=False),
    )
    calls, told = _software_calls()

    calls.draw(640, 360, 1234)

    assert told[0]["format"] == b"bgr0"


def test_software_takes_a_frame_without_drawing_it():
    calls, told = _software_calls()

    calls.skip()

    assert told == [{13: 1, 12: 0}]


def test_software_renders_straight_into_the_back_frame():
    renderer = VideoRenderer(MagicMock(), is_software=True)
    video = _rendered_video((8, 4))
    video.has_new_frame = True
    renderer._videos.append(video)

    renderer._render_round()

    width, height, pixels = video.render_calls.draw.call_args.args
    assert (width, height) == (8, 4)
    # handed over to the GUI's side as it's done
    assert video.latest().width == 8
    assert pixels == ctypes.addressof(video.latest()._pixels_ctypes)


def test_software_has_no_gl_context(mocker):
    made = mocker.patch("gridplayer.mpv_player.renderer.create_gl_context")
    renderer = VideoRenderer(MagicMock(), is_software=True)
    renderer._is_stopping = True

    renderer.run()

    made.assert_not_called()


def _service_making_renderers(mocker):
    mocker.patch("gridplayer.mpv_player.renderer.load_mpv")
    started = mocker.patch.object(
        MpvRenderService,
        "_start_renderer",
        side_effect=lambda sw: MagicMock(is_software=sw),
    )

    return MpvRenderService(), started


def test_the_renderer_is_of_the_kind_of_the_first_video(mocker):
    service, started = _service_making_renderers(mocker)

    service.add(RenderedVideo(MagicMock(), is_software=True), MagicMock())
    service.add(RenderedVideo(MagicMock(), is_software=True), MagicMock())

    assert [call.args for call in started.call_args_list] == [(True,)]
    assert service._renderer.add.call_count == 2

    # a driver change reloads, which cleans up before the others come
    service.cleanup()
    service.add(RenderedVideo(MagicMock()), MagicMock())

    assert started.call_args_list[-1].args == (False,)


def test_a_video_of_another_kind_with_no_cleanup_gets_a_renderer_of_its_kind(mocker):
    service, _ = _service_making_renderers(mocker)
    service.add(RenderedVideo(MagicMock(), is_software=True), MagicMock())
    software_renderer = service._renderer

    service.add(RenderedVideo(MagicMock()), MagicMock())

    software_renderer.stop.assert_called_once()
    assert service._renderer.is_software is False


@pytest.mark.parametrize(
    ("driver", "cpu_decoding", "hwdec", "is_software", "cpu_when_low"),
    [
        (VideoDriver.MPV_HW, MpvCpuDecoding.OFF, "auto", False, False),
        (VideoDriver.MPV_HW, MpvCpuDecoding.AUTO, "auto", False, True),
        (VideoDriver.MPV_HW, MpvCpuDecoding.ON, "no", False, False),
        (VideoDriver.MPV_SW, MpvCpuDecoding.OFF, "no", True, False),
    ],
)
def test_manager_picks_how_mpv_decodes_and_draws(
    mocker, driver, cpu_decoding, hwdec, is_software, cpu_when_low
):
    mocker.patch("gridplayer.mpv_player.renderer.load_mpv")
    mocker.patch.object(MpvRenderService, "_join_qt_share_group", return_value=None)
    settings = {"player/mpv_cpu_decoding": cpu_decoding}
    mocker.patch.object(Settings(), "get", side_effect=settings.get)

    frame = VideoDriverManager(context=SimpleNamespace())._mpv_video_frame(driver)

    assert frame.keywords["hwdec"] == hwdec
    assert frame.keywords["is_software"] is is_software
    assert frame.keywords["cpu_when_low"] is cpu_when_low


@pytest.mark.parametrize(
    ("driver", "platform", "frame_class"),
    [
        (VideoDriver.MPV_HW, "windows", "VideoFrameMpvWindow"),
        # libmpv's software renderer has no window of its own to draw into
        (VideoDriver.MPV_SW, "windows", "VideoFrameMpv"),
        # no window to give mpv
        (VideoDriver.MPV_HW, "offscreen", "VideoFrameMpv"),
    ],
)
def test_manager_has_mpv_draw_into_its_own_windows_where_it_can(
    mocker, monkeypatch, driver, platform, frame_class
):
    mocker.patch("gridplayer.mpv_player.renderer.load_mpv")
    mocker.patch.object(MpvRenderService, "_join_qt_share_group", return_value=None)
    monkeypatch.setattr("gridplayer.utils.players.video_driver.env.IS_WINDOWS", True)
    monkeypatch.setattr(
        "gridplayer.utils.players.video_driver.qt_platform_name", lambda: platform
    )
    settings = {
        "player/mpv_cpu_decoding": MpvCpuDecoding.OFF,
        "player/mpv_output": MpvOutput.WINDOW,
    }
    mocker.patch.object(Settings(), "get", side_effect=settings.get)

    frame = VideoDriverManager(context=SimpleNamespace())._mpv_video_frame(driver)

    assert frame.func.__name__ == frame_class


def test_a_video_s_render_calls_go_with_its_render_context(renderer):
    video = _rendered_video()
    renderer._videos.append(video)
    renderer._fbo = 1

    renderer._free_video(video)

    assert video.render_calls is None


@pytest.mark.parametrize(
    ("version", "leaks"),
    [
        ("v0.40.0", True),
        ("0.40.0", True),
        ("v0.40.0-3-gabc1234", True),
        ("v0.41.0", True),
        ("v0.41.0-112-gabc1234", True),
        # f74adc4 itself, and the test libmpv on Windows
        ("v0.41.0-113-gf74adc4", False),
        ("v0.41.0-1044-g14f2d48cb", False),
        ("v0.42.0", False),
        ("v0.39.0", False),
        ("v0.37.0", False),
        ("", False),
        (None, False),
    ],
)
def test_libmpv_versions_that_leave_a_fence_a_frame(version, leaks):
    assert leaks_frame_fences(version) is leaks


class _GLSync:
    """glFenceSync and glDeleteSync standing in, as C functions."""

    def __init__(self):
        self.made = []
        self.deleted = []
        self._fence_sync = _FENCE_SYNC_PROTO(self._make)
        self._delete_sync = _DELETE_SYNC_PROTO(self.deleted.append)

    def _make(self, _condition, _flags):
        self.made.append(0x1000 + len(self.made))
        return self.made[-1]

    def addresses(self) -> tuple[int, int]:
        return tuple(
            ctypes.cast(fn, ctypes.c_void_p).value
            for fn in (self._fence_sync, self._delete_sync)
        )


def test_only_the_last_fence_of_a_frame_is_deleted():
    gl = _GLSync()
    fences = FrameFences(*gl.addresses())
    given = _FENCE_SYNC_PROTO(fences.address)

    given(0x9117, 0)
    fences.forget()
    # an upload's, then the frame's own
    assert given(0x9117, 0) == 0x1001
    given(0x9117, 0)
    fences.delete_last()

    assert gl.deleted == [0x1002]


def test_a_frame_with_no_fence_deletes_none():
    gl = _GLSync()
    fences = FrameFences(*gl.addresses())
    given = _FENCE_SYNC_PROTO(fences.address)

    given(0x9117, 0)
    fences.forget()
    fences.delete_last()
    fences.delete_last()

    assert gl.deleted == []


def _gl_context_with_sync(gl: _GLSync):
    fence_sync, delete_sync = gl.addresses()
    addresses = {b"glFenceSync": fence_sync, b"glDeleteSync": delete_sync}

    return MagicMock(get_proc_address=lambda name: addresses.get(name, 7))


@pytest.mark.parametrize(
    ("version", "is_wrapped"), [("v0.40.0", True), ("v0.42.0", False)]
)
def test_mpv_is_given_the_fence_keeper_only_where_it_leaks(
    monkeypatch, renderer, version, is_wrapped
):
    monkeypatch.setattr(player_module.env, "MPV_VERSION", version)
    gl = _GLSync()
    renderer._context = _gl_context_with_sync(gl)

    given = renderer._get_proc_address(None, b"glFenceSync")

    assert (given != gl.addresses()[0]) is is_wrapped
    assert renderer._get_proc_address(None, b"glFenceSync") == given
    assert renderer._get_proc_address(None, b"glFinish") == 7


def test_a_frame_s_fence_is_deleted_once_it_is_drawn(renderer):
    video = _rendered_video()
    renderer._videos.append(video)
    calls = MagicMock()
    renderer._frame_fences = calls.fences
    video.render_calls = calls.render_calls

    _round(renderer, video, is_frame=True)

    assert [name for name, *_ in calls.mock_calls] == [
        "fences.forget",
        "render_calls.draw",
        "fences.delete_last",
    ]


def test_a_frame_taken_out_of_sight_deletes_no_fence(renderer):
    video = _hidden_after_its_first_frame(renderer)
    renderer._frame_fences = MagicMock()

    _round(renderer, video, is_frame=True)

    assert _taken_not_drawn(video) == 1
    renderer._frame_fences.delete_last.assert_not_called()


@pytest.mark.parametrize(
    ("params", "sar"),
    [
        ({"w": 1920, "h": 1080, "dw": 1920, "dh": 1080}, (1, 1)),
        ({"w": 320, "h": 360, "dw": 640, "dh": 360}, (2, 1)),
        ({"w": 720, "h": 576, "dw": 1024, "dh": 576}, (64, 45)),
        ({"dw": 640, "dh": 360}, None),
    ],
)
def test_pixel_shape_from_the_sizes(params, sar):
    assert _params_sar(params) == sar
