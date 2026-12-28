from collections import Counter
from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QApplication

from gridplayer.params import env
from gridplayer.params.static import MpvOutput, VideoDriver
from gridplayer.player.managers.base import ManagerBase
from gridplayer.settings import Settings
from gridplayer.utils.players.media_libs import VLC_HW_DRIVERS
from gridplayer.utils.players.video_driver import session_video_driver
from gridplayer.utils.qt import is_modal_open

if TYPE_CHECKING:
    from gridplayer.utils.system.win32_gpu_reset import GpuResetWatch


# what turns the watch on or off
GPU_RESET_SETTINGS = (
    "player/reload_after_gpu_reset",
    "player/video_driver",
    "player/mpv_output",
)

# How long after a reset the videos are opened again: the driver takes a moment
# to come back, and a player opened before it has would be lost with it.
RELOAD_DELAY_MS = 5000
# Then whether they came back. A cell failing that wasn't before is reloaded
# once more.
CHECK_AFTER_MS = 15000
# How long the watch is tried again for, should the driver still not be back
# when the videos are opened again, or the watch turned on: a reset after that
# would go unseen.
RETRY_MS = 5000
RETRIES = 12


class GpuResetManager(ManagerBase):
    """Opens the videos again after a GPU's driver resets, which leaves those
    drawn by VLC Hardware or MPV's Direct output blank for good. Only while
    "Reload videos after a graphics driver crash" is on, on Windows, with one
    of those picked: else nothing runs."""

    name = "gpu_reset"
    platforms = frozenset({"windows"})

    reload_needed = pyqtSignal()
    # from the watch's thread
    _reset_seen = pyqtSignal(str)

    connections = (("reload_needed", "video_blocks.reload_videos"),)

    on_settings = ((GPU_RESET_SETTINGS, "apply_settings"),)

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._watch: GpuResetWatch | None = None

        self._reload_timer = QTimer(self)
        self._reload_timer.setSingleShot(True)
        self._reload_timer.setInterval(RELOAD_DELAY_MS)
        self._reload_timer.timeout.connect(self._reload)

        self._check_timer = QTimer(self)
        self._check_timer.setSingleShot(True)
        self._check_timer.setInterval(CHECK_AFTER_MS)
        self._check_timer.timeout.connect(self._check)

        self._retry_timer = QTimer(self)
        self._retry_timer.setInterval(RETRY_MS)
        self._retry_timer.timeout.connect(self._retry)
        self._retries_left = 0
        # the GPUs watched before a reset, by name, two of a kind being two:
        # one of them may take longer to come back than the others
        self._gpus_before: Counter[str] = Counter()

        # cells failing before the reset, which a reload isn't for
        self._failing_before = 0
        self._is_retried = False

        self._reset_seen.connect(self._on_reset)

        self.apply_settings()

    def apply_settings(self) -> None:
        if self._is_wanted():
            self._watch_again()
        else:
            # nor a reload already on its way, or the check after one
            self._reload_timer.stop()
            self._check_timer.stop()
            self._stop()
            self._gpus_before.clear()

    def stop(self) -> None:
        self._reload_timer.stop()
        self._check_timer.stop()
        self._retry_timer.stop()
        self._stop()

    def _is_wanted(self) -> bool:
        if not env.IS_WINDOWS or not Settings().get("player/reload_after_gpu_reset"):
            return False

        # videos open in windows of their own still: a change of output
        # that only a restart brings in leaves them as they are until then
        if any(vb.has_native_surface() for vb in self._ctx.video_blocks):
            return True

        # what plays, VLC standing in for an MPV that won't load or the
        # other way round
        driver = session_video_driver(Settings().get("player/video_driver"))

        if driver in VLC_HW_DRIVERS:
            return True

        is_direct = Settings().get("player/mpv_output") == MpvOutput.WINDOW
        return driver == VideoDriver.MPV_HW and is_direct

    def _start(self) -> bool:
        """Whether every GPU is watched that was before a reset. Tried again
        with some missing, those watched stay so until there are more."""

        if self._watch is not None and not self._missing_gpus():
            return True

        # imported here: Windows only
        from gridplayer.utils.system.win32_gpu_reset import GpuResetWatch

        try:
            watch = GpuResetWatch(self._reset_seen.emit)
        except OSError as e:
            self._log.warning(f"GPU resets not watched: {e}")
            return False

        if self._watch is not None:
            if len(watch.gpus) <= len(self._watch.gpus):
                watch.close()
                return False
            self._watch.close()

        self._watch = watch
        self._log.debug(f"Watching for GPU resets: {', '.join(watch.gpus)}")

        missing = self._missing_gpus()
        if missing:
            self._log.warning(f"Not back yet to watch: {', '.join(missing.elements())}")
        return not missing

    def _missing_gpus(self) -> Counter[str]:
        watched = self._watch.gpus if self._watch is not None else ()
        return self._gpus_before - Counter(watched)

    def _stop(self) -> None:
        self._retry_timer.stop()

        if self._watch is None:
            return

        self._watch.close()
        self._watch = None

    def _on_reset(self, gpu: str) -> None:
        # told by a watch since closed: turned off, or the player closing,
        # after the reset was seen but before it got here from its thread
        if self._watch is None:
            return

        self._log.warning(f"The graphics driver of {gpu} was reset")

        # with those still missing since a reset before this one
        self._gpus_before |= Counter(self._watch.gpus)

        # its devices are lost: new ones are made once it's back
        self._stop()

        self._check_timer.stop()
        self._is_retried = False
        self._failing_before = self._failing_count()

        self._reload_timer.start()

    def _reload(self) -> None:
        if self._is_in_use():
            self._reload_timer.start()
            return

        # watched again from here: a reset while they open is seen too
        self._watch_again()

        if not any(vb.has_native_surface() for vb in self._ctx.video_blocks):
            return

        self._log.info("Reloading the videos after a GPU reset")
        self.reload_needed.emit()

        self._check_timer.start()

    def _watch_again(self) -> None:
        if not self._is_wanted() or self._start():
            return

        self._retries_left = RETRIES
        self._retry_timer.start()

    def _retry(self) -> None:
        self._retries_left -= 1

        if not self._is_wanted() or self._start():
            self._retry_timer.stop()
        elif self._retries_left <= 0:
            self._retry_timer.stop()
            # gone for good, unplugged say: not waited for after a next reset
            self._gpus_before.clear()

    def _check(self) -> None:
        if self._is_retried or self._failing_count() <= self._failing_before:
            return

        if self._is_in_use():
            self._check_timer.start()
            return

        self._is_retried = True

        self._log.info("Videos failed after a GPU reset, reloading once more")
        self.reload_needed.emit()

    def _is_in_use(self) -> bool:
        """A dialog or a menu open, the List window with changes in it, or
        something dragged: for a video that a reload would close under it.
        Tried again later, till there is none."""

        return (
            is_modal_open()
            or self._app.lists.is_list_window_edited()
            or self._ctx.is_drag_ui
            or QApplication.mouseButtons() != Qt.MouseButton.NoButton
        )

    def _failing_count(self) -> int:
        return sum(1 for vb in self._ctx.video_blocks if vb.is_error)
