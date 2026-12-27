from threading import Event
from typing import Any

from PyQt6.QtCore import Qt, QThread, pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import QWidget

from gridplayer.drivers.base import VideoDriverBase
from gridplayer.models.audio_device import AudioDevice
from gridplayer.models.audio_effects import AudioEffects
from gridplayer.models.chapter import Chapter
from gridplayer.models.media import Media, MediaInput
from gridplayer.models.subtitle_style import SubtitleStyle
from gridplayer.models.video_picture import VideoPicture
from gridplayer.params import env
from gridplayer.params.static import (
    AudioChannelMode,
    SeekAim,
    VideoDeinterlace,
    VideoDeinterlaceMode,
    VideoTransform,
    ViewParams,
)
from gridplayer.settings import Settings
from gridplayer.utils.qt import MILLISECONDS, QABC, qt_connect
from gridplayer.utils.system.glibc_malloc import give_back_freed_memory
from gridplayer.utils.there import there
from gridplayer.vlc_player.instance import InstanceVLC
from gridplayer.vlc_player.player_base import VlcPlayerBase
from gridplayer.widgets.video_frame_base import (
    NATIVE_VIEW_RESIZE_INTERVAL_MS,
    VideoFrameBase,
)


class PlayerProcessSingleVLCHWSP(QThread, VlcPlayerBase, metaclass=QABC):
    is_picture_on_gpu = True
    is_gl_output = env.IS_LINUX
    is_placed_by_vlc = True

    playback_status_changed = pyqtSignal(bool)
    time_changed = pyqtSignal(MILLISECONDS)
    error_signal = pyqtSignal(str, tuple)
    update_status_signal = pyqtSignal(str, int)
    snapshot_taken = pyqtSignal(str)
    screenshot_taken = pyqtSignal(str)
    # the size and the pixels' shape, None for that where not known
    video_dimensions_changed = pyqtSignal(int, int, object)
    playback_started = pyqtSignal()

    load_video_done = pyqtSignal(Media)
    tracks_changed = pyqtSignal(Media)
    chapters_changed = pyqtSignal(tuple)

    loop_load_video_st2_set_media = pyqtSignal()
    loop_load_video_st3_extract_media_track = pyqtSignal()
    loop_load_video_st4_loaded = pyqtSignal()

    _vout_reapply = pyqtSignal()
    _chapters_refresh = pyqtSignal()
    _time_checks = pyqtSignal()

    def __init__(self, win_id: int, vlc_options: list[str], **kwargs: Any) -> None:
        # QThread, first of its bases, passes on what is not its own
        super().__init__(vlc_instance=None, **kwargs)  # ty: ignore[unknown-argument]

        self._instance: InstanceVLC | None = None

        self._instance_ready_event = Event()

        self.win_id = win_id
        self.vlc_options = vlc_options

        # Commands and the steps of a load run on this thread, as a VLC process
        # runs them on its own: they wait for VLC, up to the load timeout each,
        # which on the GUI thread froze the whole app. Before anything connects
        # to it, so every queued call comes here.
        self.moveToThread(self)

        qt_connect(
            (
                self.loop_load_video_st2_set_media,
                self.load_video_st2_set_media,
            ),
            (
                self.loop_load_video_st3_extract_media_track,
                self.load_video_st3_extract_media_track,
            ),
            (
                self.loop_load_video_st4_loaded,
                self.load_video_st4_loaded,
            ),
            (
                self._vout_reapply,
                self._on_vout_reapply,
            ),
            (
                self._chapters_refresh,
                self._on_chapters_refresh,
            ),
            (
                self._time_checks,
                self._on_time_checks,
            ),
        )

    @pyqtSlot()
    def _on_vout_reapply(self) -> None:
        self._reapply_to_output()

    @pyqtSlot()
    def _on_chapters_refresh(self) -> None:
        self._refresh_chapters()

    @pyqtSlot()
    def _on_time_checks(self) -> None:
        self._run_time_checks()

    def _schedule_view_reapply(self) -> None:
        # Emitted from libvlc's event thread; this player object's affinity is its
        # own thread, so Qt delivers via QueuedConnection onto its event loop —
        # off the libvlc callback thread. Avoids re-entering libvlc.
        self._vout_reapply.emit()

    def _schedule_chapters_refresh(self) -> None:
        # the same way off the libvlc callback thread as the view above
        self._chapters_refresh.emit()

    def _schedule_time_checks(self) -> None:
        # and the same again
        self._time_checks.emit()

    def run(self) -> None:
        # No VLC log on Windows. Each message VLC logs comes through a Python
        # callback and needs the GIL, on the thread that owns the window VLC
        # draws in too. The GUI thread keeps the GIL through Qt calls such as
        # raise(), which Windows makes wait for that thread: both then wait
        # for good. Multi-process VLC has a GIL of its own.
        self._instance = InstanceVLC(0, self.vlc_options, is_logged=not env.IS_WINDOWS)

        self._instance.set_log_level_vlc(Settings().get("logging/log_level_vlc"))
        self._instance.init_instance()

        self.instance = self._instance.vlc_instance

        self.init_player()

        self._log.debug("Player initialized")

        self._instance_ready_event.set()

        # until cleanup() quits it
        self.exec()

        # Release from this thread, not from whoever asked for the cleanup:
        # releasing on the GUI thread put every pane's hardware vout teardown
        # there, one pane after another.
        self._log.debug("Releasing player")

        super().cleanup()

        self._log.debug("VLC instance terminating")

        self._instance.cleanup_instance()

        # what the video freed, which glibc would otherwise keep
        give_back_freed_memory()

        self._log.debug("Terminating player thread")

    def init_player(self) -> None:
        super().init_player()

        if env.IS_LINUX:
            self._vlc_player.set_xwindow(self.win_id)
        elif env.IS_WINDOWS:
            self._vlc_player.set_hwnd(self.win_id)
        elif env.IS_MACOS:
            self._vlc_player.set_nsobject(self.win_id)

    def cleanup(self) -> None:
        """Ask the player thread to release VLC. Returns immediately, from the
        GUI thread: a wait for VLC under way is let go of, not waited out, and
        nothing queued after it runs."""
        self._log.debug("cmd_cleanup called")

        self._event_waiter.abort()
        self.quit()

    def notify_update_status(self, status: str, percent: int = 0) -> None:
        self.update_status_signal.emit(status, percent)

    def notify_error(self, error: str, vlc_lines: tuple[str, ...] = ()) -> None:
        self.error_signal.emit(error, tuple(vlc_lines))

    def notify_time_changed(self, new_time: int) -> None:
        self.time_changed.emit(new_time)

    def notify_playback_status_changed(self, is_paused: bool) -> None:
        self.playback_status_changed.emit(is_paused)

    def notify_load_video_done(self, media_track: Media) -> None:
        self.load_video_done.emit(media_track)

    def notify_tracks_changed(self, media_track: Media) -> None:
        self.tracks_changed.emit(media_track)

    def notify_chapters_changed(self, chapters: tuple[Chapter, ...]) -> None:
        self.chapters_changed.emit(chapters)

    def notify_snapshot_taken(self, snapshot_path: str) -> None:
        self.snapshot_taken.emit(snapshot_path)

    def notify_screenshot_taken(self, frame_path: str) -> None:
        self.screenshot_taken.emit(frame_path)

    def notify_video_dimensions(
        self, width: int, height: int, sar: tuple[int, int] | None
    ) -> None:
        self.video_dimensions_changed.emit(width, height, sar)

    def notify_playback_started(self) -> None:
        self.playback_started.emit()

    def loopback_load_video_st2_set_media(self) -> None:
        self.loop_load_video_st2_set_media.emit()

    def loopback_load_video_st3_extract_media_track(self) -> None:
        self.loop_load_video_st3_extract_media_track.emit()

    def loopback_load_video_st4_loaded(self) -> None:
        self.loop_load_video_st4_loaded.emit()

    def set_log_level_vlc(self, log_level: int) -> None:
        there(self._instance, "The player has no VLC instance").set_log_level_vlc(
            log_level
        )

    def wait_for_init(self) -> None:
        self._instance_ready_event.wait()


class VideoDriverVLCHWSP(VideoDriverBase):
    cmd_load_video = pyqtSignal(MediaInput)
    cmd_snapshot = pyqtSignal()
    cmd_screenshot = pyqtSignal()
    cmd_play = pyqtSignal()
    cmd_set_pause = pyqtSignal(bool)
    cmd_set_time = pyqtSignal(MILLISECONDS)
    cmd_set_playback_rate = pyqtSignal(float)
    cmd_audio_set_mute = pyqtSignal(bool)
    cmd_audio_set_volume = pyqtSignal(float)
    cmd_set_video_track = pyqtSignal(int)
    cmd_set_audio_track = pyqtSignal(int)
    cmd_set_audio_device = pyqtSignal(object)
    cmd_set_subtitle_track = pyqtSignal(int)
    cmd_add_subtitle_slave = pyqtSignal(str)
    cmd_add_audio_slave = pyqtSignal(str)
    cmd_set_audio_channel_mode = pyqtSignal(AudioChannelMode)
    cmd_set_deinterlace = pyqtSignal(VideoDeinterlace, VideoDeinterlaceMode)
    cmd_set_picture = pyqtSignal(object)
    cmd_set_transform = pyqtSignal(VideoTransform)
    cmd_set_audio_delay = pyqtSignal(int)
    cmd_set_subtitle_delay = pyqtSignal(int)
    cmd_set_subtitle_style = pyqtSignal(object)
    cmd_set_audio_effects = pyqtSignal(object)
    cmd_adjust_view = pyqtSignal(tuple, ViewParams)
    cmd_set_log_level_vlc = pyqtSignal(int)

    cmd_init_player = pyqtSignal()
    cmd_cleanup = pyqtSignal()

    def __init__(self, win_id: int, vlc_options: list[str], **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.player = PlayerProcessSingleVLCHWSP(win_id=win_id, vlc_options=vlc_options)

        qt_connect(
            (self.player.load_video_done, self.load_video_done),
            (self.player.tracks_changed, self.tracks_changed_emit),
            (self.player.chapters_changed, self.chapters_changed_emit),
            (self.player.snapshot_taken, self.snapshot_taken_emit),
            (self.player.screenshot_taken, self.screenshot_taken_emit),
            (self.player.video_dimensions_changed, self.set_video_dimensions),
            (self.player.playback_started, self.playback_started_emit),
            (self.player.playback_status_changed, self.playback_status_changed_emit),
            (self.player.time_changed, self.time_changed),
            (self.player.error_signal, self.error),
            (self.player.update_status_signal, self.update_status),
            (self.cmd_load_video, self.player.load_video),
            (self.cmd_snapshot, self.player.snapshot),
            (self.cmd_screenshot, self.player.screenshot),
            (self.cmd_play, self.player.play),
            (self.cmd_set_pause, self.player.set_pause),
            (self.cmd_set_time, self.player.set_time),
            (self.cmd_set_playback_rate, self.player.set_playback_rate),
            (self.cmd_audio_set_mute, self.player.audio_set_mute),
            (self.cmd_audio_set_volume, self.player.audio_set_volume),
            (self.cmd_set_video_track, self.player.set_video_track),
            (self.cmd_set_audio_track, self.player.set_audio_track),
            (self.cmd_set_audio_device, self.player.set_audio_device),
            (self.cmd_set_subtitle_track, self.player.set_subtitle_track),
            (self.cmd_add_subtitle_slave, self.player.add_subtitle_slave),
            (self.cmd_add_audio_slave, self.player.add_audio_slave),
            (self.cmd_set_audio_channel_mode, self.player.set_audio_channel_mode),
            (self.cmd_set_deinterlace, self.player.set_deinterlace),
            (self.cmd_set_picture, self.player.set_picture),
            (self.cmd_set_transform, self.player.set_transform),
            (self.cmd_set_audio_delay, self.player.set_audio_delay),
            (self.cmd_set_subtitle_delay, self.player.set_subtitle_delay),
            (self.cmd_set_subtitle_style, self.player.set_subtitle_style),
            (self.cmd_set_audio_effects, self.player.set_audio_effects),
            (self.cmd_adjust_view, self.player.adjust_view),
            (self.cmd_set_log_level_vlc, self.player.set_log_level_vlc),
        )
        # at once, on this thread, not queued behind a wait for VLC
        self.cmd_cleanup.connect(
            self.player.cleanup, Qt.ConnectionType.DirectConnection
        )

        self.player.start()
        self.player.wait_for_init()

    def cleanup_start(self) -> None:
        self.cmd_cleanup.emit()

    def cleanup_wait(self) -> None:
        self.player.wait()

    def load_video(self, media_input: MediaInput) -> None:
        self.cmd_load_video.emit(media_input)

    def snapshot(self) -> None:
        self.cmd_snapshot.emit()

    def screenshot(self) -> None:
        self.cmd_screenshot.emit()

    def play(self) -> None:
        self.cmd_play.emit()

    def set_pause(self, is_paused: bool) -> None:
        self.cmd_set_pause.emit(is_paused)

    def set_time(self, seek_ms: int, aim: SeekAim = SeekAim.EXACT) -> None:
        self.cmd_set_time.emit(seek_ms)

    def set_playback_rate(self, rate: float) -> None:
        self.cmd_set_playback_rate.emit(rate)

    def audio_set_mute(self, is_muted: bool) -> None:
        self.cmd_audio_set_mute.emit(is_muted)

    def audio_set_volume(self, volume: float) -> None:
        self.cmd_audio_set_volume.emit(volume)

    def set_video_track(self, track_id: int | None) -> None:
        self.cmd_set_video_track.emit(track_id)

    def set_audio_track(self, track_id: int | None) -> None:
        self.cmd_set_audio_track.emit(track_id)

    def set_audio_device(self, device: AudioDevice | None) -> None:
        self.cmd_set_audio_device.emit(device)

    def set_subtitle_track(self, track_id: int | None) -> None:
        self.cmd_set_subtitle_track.emit(track_id)

    def add_subtitle_slave(self, uri: str) -> None:
        self.cmd_add_subtitle_slave.emit(uri)

    def add_audio_slave(self, uri: str) -> None:
        self.cmd_add_audio_slave.emit(uri)

    def set_audio_channel_mode(self, mode: AudioChannelMode) -> None:
        self.cmd_set_audio_channel_mode.emit(mode)

    def set_deinterlace(
        self, deinterlace: VideoDeinterlace, mode: VideoDeinterlaceMode
    ) -> None:
        self.cmd_set_deinterlace.emit(deinterlace, mode)

    def set_picture(self, picture: VideoPicture) -> None:
        self.cmd_set_picture.emit(picture)

    def set_transform(self, transform: VideoTransform) -> None:
        self.cmd_set_transform.emit(transform)

    def set_audio_delay(self, delay_ms: int) -> None:
        self.cmd_set_audio_delay.emit(delay_ms)

    def set_subtitle_delay(self, delay_ms: int) -> None:
        self.cmd_set_subtitle_delay.emit(delay_ms)

    def set_subtitle_style(self, style: SubtitleStyle) -> None:
        self.cmd_set_subtitle_style.emit(style)

    def set_audio_effects(self, effects: AudioEffects) -> None:
        self.cmd_set_audio_effects.emit(effects)

    def adjust_view(self, size: tuple[int, int], view: ViewParams) -> None:
        self.cmd_adjust_view.emit(size, view)

    def set_log_level_vlc(self, log_level: int) -> None:
        self.cmd_set_log_level_vlc.emit(log_level)


class VideoFrameVLCHWSP(VideoFrameBase):
    video_driver: VideoDriverVLCHWSP  # ty: ignore[incompatible-mutable-override]

    resize_view_interval_ms = NATIVE_VIEW_RESIZE_INTERVAL_MS
    is_native_surface = True
    # Not hidden while loading on Windows: the first picture comes out glitchy and
    # takes time to normalize. Possibly related: a short ~100-300ms
    # "freeze-frame" lag before the video starts playing, especially on streams,
    # which happens on Linux too.
    is_shown_while_loading = env.IS_WINDOWS

    def driver_setup(self, vlc_options: list[str]) -> VideoDriverVLCHWSP:
        return VideoDriverVLCHWSP(
            win_id=int(self.video_surface.winId()),
            vlc_options=vlc_options,
            parent=self,
        )

    def ui_video_surface(self) -> QWidget:
        # a native widget: its winId() is the HWND, X11 window or NSView VLC
        # draws into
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

    def load_video_finish(self, media: Media) -> None:
        if env.IS_MACOS:
            # Need an explicit resize for adjustment to work on MacOS
            size = self.size()
            size.setWidth(size.width() + 1)
            size.setHeight(size.height() + 1)
            self.resize(size)

        super().load_video_finish(media)

    def set_log_level_vlc(self, log_level: int) -> None:
        self.video_driver.set_log_level_vlc(log_level)
