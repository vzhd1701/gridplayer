from threading import Lock as ThreadLock
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PyQt6.QtWidgets import QApplication

from gridplayer.params.static import VideoDriver
from gridplayer.player.managers.video_driver import VideoDriverManager
from gridplayer.settings import Settings
from gridplayer.widgets.video_frame_vlc_hw_sp import VideoFrameVLCHWSP
from gridplayer.widgets.video_frame_vlc_sw_sp import (
    VideoDriverVLCSWSP,
    VideoFrameVLCSWSP,
)
from gridplayer.widgets.video_surface_sw import SoftwareVideoSurface


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    return QApplication.instance() or QApplication([])


def test_vlc_sw_sp_enum_value():
    assert VideoDriver.VLC_SW_SP.value == "vlc_sw_sp"


def test_sw_sp_frame_paints_the_video_itself():
    assert VideoFrameVLCSWSP.is_native_surface is False


def test_manager_returns_sw_sp_without_process_manager(mocker):
    mocker.patch.object(Settings(), "get", return_value=VideoDriver.VLC_SW_SP)
    ctx = SimpleNamespace()
    manager = VideoDriverManager(context=ctx)

    driver = manager.video_driver()

    assert driver is VideoFrameVLCSWSP
    assert manager._process_managers == {}


def test_manager_returns_hw_sp_without_process_manager(mocker):
    mocker.patch.object(Settings(), "get", return_value=VideoDriver.VLC_HW_SP)
    ctx = SimpleNamespace()
    manager = VideoDriverManager(context=ctx)

    driver = manager.video_driver()

    assert driver is VideoFrameVLCHWSP
    assert manager._process_managers == {}


def test_set_log_level_vlc_forwards_to_sw_sp_frames(mocker):
    mocker.patch.object(Settings(), "get", return_value=10)
    frame = SimpleNamespace(set_log_level_vlc=MagicMock())
    ctx = SimpleNamespace(
        video_blocks=[SimpleNamespace(has_driver=True, video_driver=frame)]
    )
    manager = VideoDriverManager(context=ctx)

    manager.apply_log_level_vlc()

    frame.set_log_level_vlc.assert_called_once_with(10)


def test_set_log_level_vlc_forwards_to_hw_sp_frames(mocker):
    mocker.patch.object(Settings(), "get", return_value=20)
    frame = SimpleNamespace(set_log_level_vlc=MagicMock())
    ctx = SimpleNamespace(
        video_blocks=[SimpleNamespace(has_driver=True, video_driver=frame)]
    )
    manager = VideoDriverManager(context=ctx)

    manager.apply_log_level_vlc()

    frame.set_log_level_vlc.assert_called_once_with(20)


def test_set_log_level_vlc_skips_missing_sw_sp_driver(mocker):
    mocker.patch.object(Settings(), "get", return_value=10)
    ctx = SimpleNamespace(video_blocks=[SimpleNamespace(has_driver=False)])
    manager = VideoDriverManager(context=ctx)

    manager.apply_log_level_vlc()


class _StubSWSPFrame(VideoFrameVLCSWSP):
    def driver_setup(self, vlc_options):
        return MagicMock()


def test_sw_sp_frame_surface_and_snapshot():
    frame = _StubSWSPFrame(vlc_options=[])

    assert isinstance(frame.video_surface, SoftwareVideoSurface)

    frame.take_snapshot()
    frame.video_driver.set_pause.assert_called_once_with(True)

    frame.cleanup()
    frame.video_driver.cleanup_start.assert_called_once()
    frame.video_driver.cleanup_wait.assert_called_once()


def _driver_with_mocked_player(mocker):
    player = MagicMock()
    mocker.patch(
        "gridplayer.widgets.video_frame_vlc_sw_sp.PlayerProcessSingleVLCSWSP",
        return_value=player,
    )
    surface = SoftwareVideoSurface()
    driver = VideoDriverVLCSWSP(image_dest=surface, vlc_options=[])
    return driver, surface


def test_sw_sp_driver_uses_threading_lock(mocker):
    driver, _item = _driver_with_mocked_player(mocker)
    try:
        assert isinstance(driver._shared_memory.lock, type(ThreadLock()))
    finally:
        driver.cleanup()


def test_process_image_noop_without_frame_size(mocker):
    driver, surface = _driver_with_mocked_player(mocker)
    try:
        driver.process_image()
        assert not surface.has_frame()
    finally:
        driver.cleanup()


def test_init_frame_sets_dummy_pixmap(mocker):
    driver, surface = _driver_with_mocked_player(mocker)
    try:
        driver.init_frame(4, 6, 4 * 6 * 4)
        assert surface.has_frame()
        assert surface.frame_size() == (4, 6)
    finally:
        driver.cleanup()


def test_process_image_copies_shared_memory_into_pixmap(mocker):
    driver, surface = _driver_with_mocked_player(mocker)
    try:
        driver.init_frame(2, 2, 2 * 2 * 4)
        driver._shared_memory.allocate(2 * 2 * 4)
        driver._shared_memory.memory.buf[:] = b"\x00\x00\xff\xff" * 4
        driver.process_image()
        driver._show_frame()
        assert surface.has_frame()
        assert surface.frame_size() == (2, 2)
    finally:
        driver.cleanup()


def test_process_image_noop_after_cleanup(mocker):
    driver, surface = _driver_with_mocked_player(mocker)
    driver.init_frame(2, 2, 2 * 2 * 4)
    driver.cleanup()
    driver.process_image()
    assert surface.frame_size() == (2, 2)


def test_process_image_handles_closed_mapping(mocker):
    driver, surface = _driver_with_mocked_player(mocker)
    try:
        driver.init_frame(2, 2, 2 * 2 * 4)
        driver._shared_memory.allocate(2 * 2 * 4)
        driver._shared_memory.close()
        driver.process_image()
        driver._show_frame()
        assert surface.frame_size() == (2, 2)
    finally:
        driver.cleanup()


def test_settings_combo_includes_software_sp(mocker):
    from gridplayer.params.settings_fields import choices
    from gridplayer.widgets.settings_form import SettingsForm

    mocker.patch("gridplayer.params.env.IS_MACOS", False)
    non_mac = list(choices.video_drivers())
    assert VideoDriver.VLC_SW in non_mac
    assert VideoDriver.VLC_HW in non_mac

    mocker.patch("gridplayer.params.env.IS_MACOS", True)
    mac = list(choices.video_drivers())
    assert mac == non_mac

    form = SettingsForm(("player/video_driver", "player/video_driver_players"))
    form.set_values({"player/video_driver": VideoDriver.VLC_SW})
    assert form.is_enabled("player/video_driver_players")

    form.set_values({"player/video_driver": VideoDriver.VLC_SW_SP})
    assert not form.is_enabled("player/video_driver_players")


def test_frame_is_copied_when_shown_not_when_delivered(mocker):
    driver, surface = _driver_with_mocked_player(mocker)
    try:
        driver.init_frame(2, 2, 2 * 2 * 4)
        driver._shared_memory.allocate(2 * 2 * 4)
        read = mocker.spy(driver._frame_reader, "read")

        driver._shared_memory.memory.buf[:] = b"\x01\x01\x01\xff" * 4
        driver.process_image()
        driver._shared_memory.memory.buf[:] = b"\x02\x02\x02\xff" * 4
        driver.process_image()
        assert read.call_count == 0

        driver._show_frame()
        assert read.call_count == 1
        assert surface.frame_image().pixel(0, 0) == 0xFF020202
    finally:
        driver.cleanup()


def test_each_kind_of_vlc_process_has_a_manager_of_its_own(mocker):
    """After a change of driver put off until a restart, the videos open play
    on in their processes while the new ones get processes of their kind."""

    # macOS has no Hardware VLC in processes of its own
    mocker.patch("gridplayer.params.env.IS_MACOS", False)
    made = mocker.patch("gridplayer.vlc_player.instance.ProcessManagerVLC")
    made.side_effect = lambda kind: SimpleNamespace(kind=kind, crash=mocker.Mock())
    manager = VideoDriverManager(context=SimpleNamespace())
    driver = mocker.patch.object(Settings(), "get")

    driver.return_value = VideoDriver.VLC_HW
    hardware = manager.video_driver().keywords["process_manager"]
    driver.return_value = VideoDriver.VLC_SW
    software = manager.video_driver().keywords["process_manager"]
    driver.return_value = VideoDriver.VLC_HW
    hardware_again = manager.video_driver().keywords["process_manager"]

    assert hardware.kind.__name__ == "InstanceProcessVLCHW"
    assert software.kind.__name__ == "InstanceProcessVLCSW"
    assert hardware_again is hardware
