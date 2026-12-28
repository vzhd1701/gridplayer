"""The mpv driver: the one service that draws for every video."""

from types import SimpleNamespace
from unittest.mock import MagicMock

from gridplayer.mpv_player.renderer import (
    MpvRenderService,
    RenderedVideo,
)
from gridplayer.params.static import (
    VideoDriver,
)
from gridplayer.player.managers.video_driver import VideoDriverManager
from gridplayer.settings import Settings


def test_manager_has_nobody_to_tell_of_skipping_frames_on_vlc(mocker):
    manager = VideoDriverManager(context=SimpleNamespace())

    mocker.patch.object(Settings(), "get", return_value=True)
    manager.apply_mpv_skip_frames()

    assert manager._mpv_render_service is None


def test_skipping_frames_goes_to_every_video_there_is(mocker):
    mocker.patch("gridplayer.mpv_player.renderer.load_mpv")
    service = MpvRenderService()
    videos = [RenderedVideo(MagicMock()), RenderedVideo(MagicMock())]
    service._listeners = dict.fromkeys(videos)

    manager = VideoDriverManager(context=SimpleNamespace())
    manager._mpv_render_service = service
    mocker.patch.object(Settings(), "get", return_value=True)
    manager.apply_mpv_skip_frames()

    for video in videos:
        video.player.set_skip_frames.assert_called_once_with(True)


def test_skipping_frames_goes_to_a_video_in_its_own_window_too(mocker):
    mocker.patch("gridplayer.mpv_player.renderer.load_mpv")
    service = MpvRenderService()
    player = MagicMock()
    service.add_own_window(player)

    service.set_skip_frames(True)

    player.set_skip_frames.assert_called_once_with(True)


def test_manager_makes_no_render_service_for_vlc(mocker):
    mocker.patch.object(Settings(), "get", return_value=VideoDriver.VLC_SW_SP)

    manager = VideoDriverManager(context=SimpleNamespace())
    manager.video_driver()

    assert manager._mpv_render_service is None
