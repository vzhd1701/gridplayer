from collections.abc import Callable
from multiprocessing import Semaphore
from threading import Event
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QWidget

from gridplayer.models.media import Media
from gridplayer.multiprocess.command_loop import PipeEnd
from gridplayer.multiprocess.process_manager import ProcessManager
from gridplayer.params import env
from gridplayer.params.static import ViewParams
from gridplayer.vlc_player.instance import InstanceProcessVLC
from gridplayer.vlc_player.libvlc import vlc
from gridplayer.vlc_player.player_base_threaded import VlcPlayerThreaded
from gridplayer.vlc_player.video_driver_base_threaded import VLCVideoDriverThreaded
from gridplayer.widgets.video_frame_base import NATIVE_VIEW_RESIZE_INTERVAL_MS
from gridplayer.widgets.video_frame_vlc_process import VideoFrameVLCProcess

# Keep the Qt-owned X window alive until VLC has stopped presenting into it.
HW_PLAYER_RELEASE_TIMEOUT_S = 5


def detach_hw_xwindow(media_player: vlc.MediaPlayer | None) -> None:
    """Stop playback and drop the X drawable before the Qt window is destroyed.

    libvlc can tolerate an invalid handle; GPU drivers (EGL/GLX/VA/VDPAU)
    cannot. The window must stay valid until playback is stopped.
    """
    if media_player is None:
        return

    media_player.stop()
    media_player.set_xwindow(0)


class InstanceProcessVLCHW(InstanceProcessVLC):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.init_semaphore = Semaphore()

    def new_player(
        self, player_id: str, init_data: dict[str, Any], pipe: tuple[PipeEnd, PipeEnd]
    ) -> None:
        init_data["init_semaphore"] = self.init_semaphore

        player = PlayerProcessSingleVLCHW(
            player_id=player_id,
            release_callback=self.release_player,
            init_data=init_data,
            vlc_instance=self.vlc_instance,
            crash_func=self.crash,
            pipe=pipe,
        )
        self._players[player_id] = player


class PlayerProcessSingleVLCHW(VlcPlayerThreaded):
    is_picture_on_gpu = True
    is_gl_output = env.IS_LINUX
    is_placed_by_vlc = True

    def __init__(
        self,
        player_id: str,
        release_callback: Callable[[str], object],
        init_data: dict[str, Any],
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)

        self.id = player_id
        self.release_callback = release_callback

        self.win_id = init_data["win_id"]
        self.init_semaphore = init_data["init_semaphore"]

        self.start()

    def init_player(self) -> None:
        # video loading is not thread safe on linux
        if env.IS_LINUX:
            self.init_semaphore.acquire()
            self._log.debug("Semaphore acquired")

        super().init_player()

        if env.IS_LINUX:
            self._vlc_player.set_xwindow(self.win_id)
        elif env.IS_WINDOWS:
            self._vlc_player.set_hwnd(self.win_id)
        elif env.IS_MACOS:
            self._vlc_player.set_nsobject(self.win_id)

    def notify_load_video_done(self, media_track: Media) -> None:
        if env.IS_LINUX:
            self.init_semaphore.release()
            self._log.debug("Semaphore released")

        super().notify_load_video_done(media_track)

    def cleanup(self) -> None:
        try:
            if env.IS_LINUX:
                self.init_semaphore.release()

            super().cleanup()
        finally:
            # Event/Condition cannot be pickled over this pipe; notify the
            # parent driver through the existing command channel instead.
            try:
                self.cmd_send("player_released")
            except Exception:
                self._log.warning(
                    "Failed to notify parent that player was released",
                    exc_info=True,
                )
            self.release_callback(self.id)

    def _detach_output(self) -> None:
        if env.IS_LINUX:
            detach_hw_xwindow(self._media_player)

    def cleanup_final(self) -> None:
        self.cmd_loop_terminate()


class VideoDriverVLCHW(VLCVideoDriverThreaded):
    def __init__(
        self,
        win_id: int,
        process_manager: ProcessManager,
        vlc_options: list[str],
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)

        self._released = Event()

        self.player = process_manager.init_player(
            {"win_id": win_id},
            self.cmd_child_pipe(),
            vlc_options,
            on_crash=self.process_crashed,
        )

    def player_released(self) -> None:
        self._released.set()

    def player_gone(self) -> None:
        self._released.set()

    def cleanup_wait(self) -> None:
        if not self._released.wait(timeout=HW_PLAYER_RELEASE_TIMEOUT_S):
            self._log.warning(
                "Timed out waiting for VLC player to release the video window"
            )

        super().cleanup_wait()

        self.player.cleanup()

    def adjust_view(self, size: tuple[int, int], view: ViewParams) -> None:
        self.cmd_send("adjust_view", size, view)


class VideoFrameVLCHW(VideoFrameVLCProcess):
    video_driver: VideoDriverVLCHW  # ty: ignore[incompatible-mutable-override]

    resize_view_interval_ms = NATIVE_VIEW_RESIZE_INTERVAL_MS
    is_native_surface = True
    # Not hidden while loading on Windows: the first picture comes out glitchy and
    # takes time to normalize. Possibly related: a short ~100-300ms
    # "freeze-frame" lag before the video starts playing, especially on streams,
    # which happens on Linux too.
    is_shown_while_loading = env.IS_WINDOWS

    def driver_setup(self, vlc_options: list[str]) -> VideoDriverVLCHW:
        return VideoDriverVLCHW(
            win_id=int(self.video_surface.winId()),
            process_manager=self.process_manager,
            vlc_options=vlc_options,
            parent=self,
        )

    def ui_video_surface(self) -> QWidget:
        if env.IS_MACOS:
            # Drawing using window id from another process is not possible on MacOS
            # https://stackoverflow.com/questions/583202/mac-os-x-can-one-process-render-to-another-processs-window
            raise NotImplementedError

        video_surface = QWidget(self.video_clip)
        video_surface.setMouseTracking(True)
        video_surface.setWindowFlags(Qt.WindowType.WindowTransparentForInput)
        video_surface.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        return video_surface

    def adjust_view(self) -> None:
        if super().adjust_view():
            return

        # VLC's windows first: see fit_vlc_vout_windows
        self._place_native_surface()

        size = (self.size().width(), self.size().height())
        self.video_driver.adjust_view(size, self._view)
