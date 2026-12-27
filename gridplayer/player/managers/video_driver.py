import contextlib
from functools import partial
from typing import TYPE_CHECKING, Any, Never

from PyQt6.QtCore import QTimer

from gridplayer.exceptions import PlayerException
from gridplayer.mpv_player.window_output import is_mpv_window_output
from gridplayer.params import env
from gridplayer.params.static import MpvCpuDecoding, MpvOutput, VideoDriver
from gridplayer.player.managers.base import ManagerBase
from gridplayer.settings import Settings
from gridplayer.utils.media_libs import MediaLib, lib_of_driver, lib_problem_text
from gridplayer.utils.qt import translate
from gridplayer.utils.there import there
from gridplayer.video_libs.loading import load_session_driver
from gridplayer.widgets.messagebox import QCustomMessageBox
from gridplayer.widgets.video_frame_base import VideoFrameBase
from gridplayer.widgets.video_frame_dummy import VideoFrameDummy

if TYPE_CHECKING:
    from gridplayer.mpv_player.renderer import MpvRenderService
    from gridplayer.vlc_player.instance import InstanceProcessVLC, ProcessManagerVLC


class VideoDriverManager(ManagerBase):
    name = "video_driver"

    on_settings = (
        ("logging/log_level", "apply_log_level"),
        ("logging/log_level_vlc", "apply_log_level_vlc"),
        ("logging/log_level_mpv", "apply_log_level_mpv"),
        ("player/mpv_skip_frames", "apply_mpv_skip_frames"),
        ("player/mpv_picture_quality", "apply_mpv_picture_quality"),
    )

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        # one for each kind of VLC process: after a change of driver put off
        # until a restart, videos of both can be open
        self._process_managers: dict[type[InstanceProcessVLC], ProcessManagerVLC] = {}
        self._mpv_render_service: MpvRenderService | None = None

        # the libraries it has been said about, which is once a run
        self._told_about: set[MediaLib] = set()

    def video_driver(self) -> type[VideoFrameBase] | partial[VideoFrameBase]:
        video_driver = Settings().get("player/video_driver")

        if video_driver == VideoDriver.VLC_HW and env.IS_MACOS:
            video_driver = VideoDriver.VLC_HW_SP
            Settings().set("player/video_driver", video_driver)

        picked_lib = lib_of_driver(video_driver)

        video_driver = load_session_driver(video_driver)

        if video_driver is None:
            self._tell_library_problem(picked_lib, None)
            return VideoFrameDummy

        if lib_of_driver(video_driver) != picked_lib:
            self._tell_library_problem(picked_lib, lib_of_driver(video_driver))

        if video_driver == VideoDriver.DUMMY:
            return VideoFrameDummy

        if lib_of_driver(video_driver) == MediaLib.MPV:
            return self._mpv_video_frame(video_driver)

        return self._vlc_video_frame(video_driver)

    def _tell_library_problem(
        self, picked_lib: MediaLib | None, stand_in_lib: MediaLib | None
    ) -> None:
        # none for the driver that plays nothing: no problem of its own
        if picked_lib is None or picked_lib in self._told_about:
            return

        self._told_about.add(picked_lib)

        text = there(lib_problem_text(picked_lib), "The library has no problem")

        if stand_in_lib == MediaLib.VLC:
            info = translate("SettingsDialog", "Playing with VLC for now.")
        elif stand_in_lib == MediaLib.MPV:
            info = translate("SettingsDialog", "Playing with MPV for now.")
        else:
            info = translate("SettingsDialog", "Videos can't play without VLC or MPV.")

        # a video is being made as this is asked, not the time to wait for an answer
        QTimer.singleShot(
            0,
            lambda: QCustomMessageBox.warning(
                self.parent(), "GridPlayer", text, info=info
            ),
        )

    def _vlc_video_frame(
        self, video_driver: VideoDriver
    ) -> type[VideoFrameBase] | partial[VideoFrameBase]:
        # imported here, python-vlc loads libVLC as it is imported
        if video_driver == VideoDriver.VLC_SW_SP:
            from gridplayer.widgets.video_frame_vlc_sw_sp import VideoFrameVLCSWSP

            return VideoFrameVLCSWSP

        if video_driver == VideoDriver.VLC_HW_SP:
            from gridplayer.widgets.video_frame_vlc_hw_sp import VideoFrameVLCHWSP

            return VideoFrameVLCHWSP

        from gridplayer.vlc_player.instance import ProcessManagerVLC
        from gridplayer.widgets.video_frame_vlc_hw import (
            InstanceProcessVLCHW,
            VideoFrameVLCHW,
        )
        from gridplayer.widgets.video_frame_vlc_sw import (
            InstanceProcessVLCSW,
            VideoFrameVLCSW,
        )

        frame, process_instance = {
            VideoDriver.VLC_SW: (VideoFrameVLCSW, InstanceProcessVLCSW),
            VideoDriver.VLC_HW: (VideoFrameVLCHW, InstanceProcessVLCHW),
        }[video_driver]

        process_manager = self._process_managers.get(process_instance)
        if process_manager is None:
            process_manager = ProcessManagerVLC(process_instance)
            process_manager.crash.connect(self.crash)
            self._process_managers[process_instance] = process_manager

        return partial(frame, process_manager=process_manager)

    def _mpv_video_frame(
        self, video_driver: VideoDriver
    ) -> type[VideoFrameBase] | partial[VideoFrameBase]:
        # likewise libmpv, only when something is going to play with it
        from gridplayer.mpv_player import abilities
        from gridplayer.mpv_player.libmpv import load_mpv
        from gridplayer.mpv_player.renderer import MpvRenderService
        from gridplayer.widgets.video_frame_mpv import VideoFrameMpv

        if self._mpv_render_service is None:
            self._mpv_render_service = MpvRenderService(parent=self)

        # Software MPV decodes and draws on the CPU, with libmpv's software
        # renderer. Hardware MPV draws with OpenGL, or with Direct into a window
        # of its own, and decodes on the GPU unless told not to, or on Auto,
        # when there's no room left there.
        is_software = video_driver == VideoDriver.MPV_SW
        cpu_decoding = Settings().get("player/mpv_cpu_decoding")
        is_cpu_decoding = is_software or cpu_decoding == MpvCpuDecoding.ON

        options = {
            "render_service": self._mpv_render_service,
            "hwdec": "no" if is_cpu_decoding else "auto",
            "cpu_when_low": cpu_decoding == MpvCpuDecoding.AUTO,
        }

        output = Settings().get("player/mpv_output")

        if not is_software and output == MpvOutput.WINDOW:
            # whether this libmpv can, asked before its first video is made
            with contextlib.suppress(OSError):
                abilities.ask(load_mpv())

        if not is_software and is_mpv_window_output(output):
            from gridplayer.widgets.video_frame_mpv_window import VideoFrameMpvWindow

            return partial(VideoFrameMpvWindow, **options)

        return partial(VideoFrameMpv, is_software=is_software, **options)

    def cleanup(self) -> None:
        for process_manager in self._process_managers.values():
            process_manager.cleanup()
        self._process_managers.clear()

        if self._mpv_render_service:
            self._mpv_render_service.cleanup()

    def apply_log_level_vlc(self) -> None:
        log_level = Settings().get("logging/log_level_vlc")

        for process_manager in self._process_managers.values():
            process_manager.set_log_level_vlc(log_level)

        # and each VLC playing in the app's own process, whatever the setting
        # says now: a change of driver may be waiting for a restart
        for vb in self._ctx.video_blocks:
            if not vb.has_driver:
                continue

            set_log_level = getattr(vb.video_driver, "set_log_level_vlc", None)
            if set_log_level is not None:
                set_log_level(log_level)

    def apply_log_level_mpv(self) -> None:
        if self._mpv_render_service:
            self._mpv_render_service.set_log_level(
                Settings().get("logging/log_level_mpv")
            )

    def apply_mpv_skip_frames(self) -> None:
        if self._mpv_render_service:
            self._mpv_render_service.set_skip_frames(
                Settings().get("player/mpv_skip_frames")
            )

    def apply_mpv_picture_quality(self) -> None:
        if self._mpv_render_service:
            self._mpv_render_service.set_picture_quality(
                Settings().get("player/mpv_picture_quality")
            )

    def apply_log_level(self) -> None:
        log_level = Settings().get("logging/log_level")

        for process_manager in self._process_managers.values():
            process_manager.set_log_level(log_level)

    def crash(self, traceback_txt: str) -> Never:
        raise PlayerException(traceback_txt)
