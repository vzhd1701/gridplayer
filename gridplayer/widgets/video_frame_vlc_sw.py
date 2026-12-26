from collections.abc import Callable
from ctypes import c_char
from multiprocessing import Array, Lock, Value
from multiprocessing.synchronize import Lock as LockType
from typing import TYPE_CHECKING, Any, TypedDict

from PyQt6.QtCore import QTimer, pyqtSignal

from gridplayer.multiprocess.command_loop import PipeEnd
from gridplayer.multiprocess.process_manager import ProcessManager
from gridplayer.multiprocess.safe_shared_memory import SafeSharedMemory
from gridplayer.params.static import PLAYER_ID_LENGTH, ViewParams
from gridplayer.utils.qt import qt_connect
from gridplayer.utils.there import there
from gridplayer.vlc_player.image_decoder import ImageDecoder
from gridplayer.vlc_player.instance import InstanceProcessVLC
from gridplayer.vlc_player.player_base import software_decoding_options
from gridplayer.vlc_player.player_base_threaded import VlcPlayerThreaded
from gridplayer.vlc_player.rgb_buffer import FrameReader, holding
from gridplayer.vlc_player.video_driver_base_threaded import VLCVideoDriverThreaded
from gridplayer.widgets.video_frame_vlc_process import VideoFrameVLCProcess
from gridplayer.widgets.video_surface_sw import PaintedVideoFrame, SoftwareVideoSurface

if TYPE_CHECKING:
    from multiprocessing.sharedctypes import Synchronized, SynchronizedString


class _PlayerLock(TypedDict):
    """The lock of one player's frames, made before there is a player to take it."""

    lock: LockType
    is_busy: "Synchronized[int]"
    player_id: "SynchronizedString"


class InstanceProcessVLCSW(InstanceProcessVLC):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        # shared data multiprocess
        self._memory_locks: list[_PlayerLock] = [
            {
                "lock": Lock(),
                "is_busy": Value("i", 0),
                "player_id": Array(c_char, PLAYER_ID_LENGTH * 2),
            }
            for _ in range(self.players_per_instance)
        ]

        self._vlc.vlc_options.append("--vout=vdummy")

    def init_player_shared_data(self, player_id: str) -> None:
        available_locks = (ml for ml in self._memory_locks if ml["is_busy"].value == 0)

        player_lock = next(available_locks)

        player_lock["is_busy"].value = 1
        player_lock["player_id"].value = player_id.encode()

        self._players_shared_data[player_id] = self.get_player_shared_memory(player_id)

    def release_player_shared_data(self, player_id: str) -> None:
        player_lock = self.get_player_lock(player_id)

        player_lock["player_id"].value = b""
        player_lock["is_busy"].value = 0

    def get_player_lock(self, player_id: str) -> _PlayerLock:
        return next(
            ml
            for ml in self._memory_locks
            if ml["player_id"].value == player_id.encode()
        )

    def get_player_shared_memory(self, player_id: str) -> SafeSharedMemory:
        player_lock = self.get_player_lock(player_id)
        return SafeSharedMemory(player_id, player_lock["lock"])

    def new_player(
        self, player_id: str, init_data: dict[str, Any], pipe: tuple[PipeEnd, PipeEnd]
    ) -> None:
        init_data["shared_memory"] = self.get_player_shared_memory(player_id)

        player = PlayerProcessSingleVLCSW(
            player_id=player_id,
            release_callback=self.release_player,
            init_data=init_data,
            vlc_instance=self.vlc_instance,
            crash_func=self.crash,
            pipe=pipe,
        )
        self._players[player_id] = player


class PlayerProcessSingleVLCSW(VlcPlayerThreaded):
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

        self.shared_memory = init_data["shared_memory"]
        self.decoder: ImageDecoder | None = None

        self._media_options.extend(software_decoding_options())

        self.start()

    def init_player(self) -> None:
        super().init_player()

        self.decoder = ImageDecoder(
            self.shared_memory,
            frame_ready_cb=self.ready_signal,
            size_ready_cb=self.size_ready,
        )
        self.decoder.attach_media_player(self._vlc_player)

    @property
    def _decoding(self) -> ImageDecoder:
        return there(self.decoder, "The player has no decoder")

    def ready_signal(self) -> None:
        self.cmd_send("process_image")

    def size_ready(self, width: int, height: int, buffer_size: int) -> None:
        self.cmd_send("init_frame", width, height, buffer_size)

    def cleanup(self) -> None:
        super().cleanup()

        self._decoding.stop()

        self.release_callback(self.id)

    def cleanup_final(self) -> None:
        self.cmd_loop_terminate()

    def load_video_st4_loaded(self) -> None:
        self._tracks.set_video_track_id(self._input.video.video_track_id)
        self._tracks.set_audio_track_id(self._wanted_audio_track_id())
        self._apply_wanted_subtitle_track()

        super().load_video_st4_loaded()

    def play(self) -> None:
        self._decoding.is_paused = False

        super().play()

    def stop(self) -> None:
        if self.decoder is not None:
            self.decoder.is_paused = True

        super().stop()

    def set_pause(self, is_paused: bool) -> None:
        self._decoding.is_paused = is_paused

        super().set_pause(is_paused)

    def _sync_decoder_pause(self, is_paused: bool) -> None:
        """Keep the decoder's paused flag on the real playback state.

        play()/stop()/set_pause() only cover explicit commands. Initial load
        and the live-stream unpause failsafe move the player without going
        through them, which used to leave the decoder paused for the whole
        session — every frame then had to survive the paused dedup check.
        """
        if self.decoder is not None:
            self.decoder.is_paused = is_paused

    def _apply_view(self, size: tuple[int, int], view: ViewParams) -> None:
        """Done by the widget"""

    def notify_playback_status_changed(self, is_paused: bool) -> None:
        self._sync_decoder_pause(is_paused)

        super().notify_playback_status_changed(is_paused)


class VideoDriverVLCSW(VLCVideoDriverThreaded):
    set_dummy_frame_sig = pyqtSignal()
    image_ready_sig = pyqtSignal()

    def __init__(
        self,
        image_dest: SoftwareVideoSurface,
        process_manager: ProcessManager,
        vlc_options: list[str],
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)

        self._width: int | None = None
        self._height: int | None = None

        self._image_dest = image_dest
        self._shared_memory: SafeSharedMemory | None = None
        self._frame_reader = FrameReader()
        self._show_scheduled = False

        qt_connect(
            (self.set_dummy_frame_sig, self.set_dummy_frame),
            (self.image_ready_sig, self.image_ready),
        )

        self.player = process_manager.init_player(
            {}, self.cmd_child_pipe(), vlc_options, on_crash=self.process_crashed
        )

    def init_frame(self, width: int, height: int, buffer_size: int) -> None:
        self._shared_memory = self.player.get_player_shared_data()

        # a bigger frame means a new segment, which the player process has
        # already allocated by the time it tells us about it
        try:
            with holding(self._shared_memory.lock) as is_locked:
                if is_locked:
                    self._shared_memory.attach(buffer_size)
        except RuntimeError as err:
            self._log.warning(f"Frame buffer is not there: {err}")

        self._width = width
        self._height = height

        self.set_dummy_frame_sig.emit()

    def set_dummy_frame(self) -> None:
        if self._width is not None and self._height is not None:
            self._image_dest.present_black(self._width, self._height)

    def process_image(self) -> None:
        # the frame is copied when it is about to be shown, so frames that
        # come faster than the window shows them are never copied at all
        if self._shared_memory is None or not self._width or not self._height:
            return

        self.image_ready_sig.emit()

    def image_ready(self) -> None:
        self._schedule_show()

    def _schedule_show(self) -> None:
        if self._show_scheduled:
            return
        self._show_scheduled = True
        QTimer.singleShot(0, self._show_frame)

    def _show_frame(self) -> None:
        self._show_scheduled = False

        # the pipe thread can move these on while we copy
        shared_memory, width, height = self._shared_memory, self._width, self._height
        if shared_memory is None or not width or not height:
            return

        try:
            frame = self._frame_reader.read(shared_memory, width, height)
        except (AttributeError, RuntimeError):
            self._log.warning("Shared memory is cleared already")
            return

        if frame is not None:
            self._image_dest.present_rgb32(frame, width, height)

    def cleanup_start(self) -> None:
        self._show_scheduled = False
        self._frame_reader.clear()
        if self._shared_memory is not None:
            # the mapping closed here is this side's own, so a lock the
            # player died holding is no reason to keep it
            with holding(self._shared_memory.lock) as is_locked:
                if not is_locked:
                    self._log.warning("Frame lock was not given back")
                self._shared_memory.close()
                self._shared_memory = None

        super().cleanup_start()

    def cleanup_wait(self) -> None:
        super().cleanup_wait()

        self.player.cleanup()


class VideoFrameVLCSW(PaintedVideoFrame, VideoFrameVLCProcess):
    video_surface: SoftwareVideoSurface  # ty: ignore[incompatible-mutable-override]

    def driver_setup(self, vlc_options: list[str]) -> VideoDriverVLCSW:
        return VideoDriverVLCSW(
            image_dest=self.video_surface,
            process_manager=self.process_manager,
            vlc_options=vlc_options,
            parent=self,
        )
