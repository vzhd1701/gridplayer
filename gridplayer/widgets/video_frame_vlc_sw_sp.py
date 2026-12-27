from threading import Event
from typing import Any

from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal, pyqtSlot

from gridplayer.drivers.base import VideoDriverBase
from gridplayer.models.audio_device import AudioDevice
from gridplayer.models.audio_effects import AudioEffects
from gridplayer.models.chapter import Chapter
from gridplayer.models.media import Media, MediaInput
from gridplayer.models.subtitle_style import SubtitleStyle
from gridplayer.models.video_picture import VideoPicture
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
from gridplayer.vlc_player.image_decoder import ImageDecoder
from gridplayer.vlc_player.instance import InstanceVLC
from gridplayer.vlc_player.player_base import (
    VlcPlayerBase,
    software_decoding_options,
)
from gridplayer.vlc_player.rgb_buffer import FrameReader, InProcessRgbBuffer
from gridplayer.widgets.video_frame_base import VideoFrameBase
from gridplayer.widgets.video_surface_sw import PaintedVideoFrame, SoftwareVideoSurface


class PlayerProcessSingleVLCSWSP(QThread, VlcPlayerBase, metaclass=QABC):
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

    init_frame_signal = pyqtSignal(int, int, int)
    process_image_signal = pyqtSignal()

    _vout_reapply = pyqtSignal()
    _chapters_refresh = pyqtSignal()
    _time_checks = pyqtSignal()

    def __init__(
        self, vlc_options: list[str], shared_memory: InProcessRgbBuffer, **kwargs: Any
    ) -> None:
        # QThread, first of its bases, passes on what is not its own
        super().__init__(vlc_instance=None, **kwargs)  # ty: ignore[unknown-argument]

        self._instance: InstanceVLC | None = None

        self._instance_ready_event = Event()

        self.vlc_options = vlc_options
        self.shared_memory = shared_memory
        self.decoder: ImageDecoder | None = None

        self._media_options.extend(software_decoding_options())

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
        options = [*self.vlc_options, "--vout=vdummy"]
        self._instance = InstanceVLC(0, options)

        self._instance.set_log_level_vlc(Settings().get("logging/log_level_vlc"))
        self._instance.init_instance()

        self.instance = self._instance.vlc_instance

        self.init_player()

        self._log.debug("Player initialized")

        self._instance_ready_event.set()

        # until cleanup() quits it
        self.exec()

        self._log.debug("Releasing player")

        super().cleanup()

        if self.decoder is not None:
            self.decoder.stop()

        self._log.debug("VLC instance terminating")

        self._instance.cleanup_instance()

        # what the video freed, its frames most of all, which glibc would
        # otherwise keep
        give_back_freed_memory()

        self._log.debug("Terminating player thread")

    def init_player(self) -> None:
        super().init_player()

        self.decoder = ImageDecoder(
            self.shared_memory,
            frame_ready_cb=self.ready_signal,
            size_ready_cb=self.size_ready,
        )
        self.decoder.attach_media_player(self._vlc_player)

    def ready_signal(self) -> None:
        self.process_image_signal.emit()

    def size_ready(self, width: int, height: int, buffer_size: int) -> None:
        self.init_frame_signal.emit(width, height, buffer_size)

    def cleanup(self) -> None:
        """Ask the player thread to release VLC. Returns immediately, from the
        GUI thread: a wait for VLC under way is let go of, not waited out, and
        nothing queued after it runs."""
        self._log.debug("cmd_cleanup called")

        self._event_waiter.abort()
        self.quit()

    def load_video_st4_loaded(self) -> None:
        self._tracks.set_video_track_id(self._input.video.video_track_id)
        self._tracks.set_audio_track_id(self._wanted_audio_track_id())
        self._apply_wanted_subtitle_track()

        super().load_video_st4_loaded()

    def play(self) -> None:
        if self.decoder is not None:
            self.decoder.is_paused = False

        super().play()

    def stop(self) -> None:
        if self.decoder is not None:
            self.decoder.is_paused = True

        super().stop()

    def set_pause(self, is_paused: bool) -> None:
        if self.decoder is not None:
            self.decoder.is_paused = is_paused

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

    def notify_update_status(self, status: str, percent: int = 0) -> None:
        self.update_status_signal.emit(status, percent)

    def notify_error(self, error: str, vlc_lines: tuple[str, ...] = ()) -> None:
        self.error_signal.emit(error, tuple(vlc_lines))

    def notify_time_changed(self, new_time: int) -> None:
        self.time_changed.emit(new_time)

    def notify_playback_status_changed(self, is_paused: bool) -> None:
        self._sync_decoder_pause(is_paused)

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


class VideoDriverVLCSWSP(VideoDriverBase):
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
    cmd_set_log_level_vlc = pyqtSignal(int)

    cmd_cleanup = pyqtSignal()

    def __init__(
        self, image_dest: SoftwareVideoSurface, vlc_options: list[str], **kwargs: Any
    ) -> None:
        super().__init__(**kwargs)

        self._width: int | None = None
        self._height: int | None = None

        self._image_dest = image_dest
        self._frame_reader = FrameReader()
        self._show_scheduled = False

        self._shared_memory: InProcessRgbBuffer | None = InProcessRgbBuffer()
        self._shared_memory_closing: InProcessRgbBuffer | None = None

        self.player = PlayerProcessSingleVLCSWSP(
            vlc_options=vlc_options,
            shared_memory=self._shared_memory,
        )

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
            (self.player.init_frame_signal, self.init_frame),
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
            (self.cmd_set_log_level_vlc, self.player.set_log_level_vlc),
        )
        # at once, on this thread, not queued behind a wait for VLC
        self.cmd_cleanup.connect(
            self.player.cleanup, Qt.ConnectionType.DirectConnection
        )
        # Unlock callback runs on a libvlc native thread. AutoConnection can
        # look like DirectConnection from ctypes and deadlock on the frame lock.
        self.player.process_image_signal.connect(
            self.process_image, Qt.ConnectionType.QueuedConnection
        )

        self.player.start()
        self.player.wait_for_init()

    def cleanup_start(self) -> None:
        self._show_scheduled = False
        self._frame_reader.clear()
        # Drop the driver ref first so queued process_image slots no-op while
        # the player thread tears down the allocator-side mapping.
        self._shared_memory_closing = self._shared_memory
        self._shared_memory = None
        self.cmd_cleanup.emit()

    def cleanup_wait(self) -> None:
        self.player.wait()

        shared = self._shared_memory_closing
        self._shared_memory_closing = None
        if shared is not None:
            shared.close()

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

    def set_log_level_vlc(self, log_level: int) -> None:
        self.cmd_set_log_level_vlc.emit(log_level)

    @pyqtSlot(int, int, int)
    def init_frame(self, width: int, height: int, buffer_size: int) -> None:
        if self._shared_memory is not None:
            with self._shared_memory:
                self._shared_memory.attach(buffer_size)

        self._width = width
        self._height = height

        self._image_dest.present_black(self._width, self._height)

    @pyqtSlot()
    def process_image(self) -> None:
        # the frame is copied when it is about to be shown, so frames that
        # come faster than the window shows them are never copied at all
        if self._shared_memory is None or not self._width or not self._height:
            return

        self._schedule_show()

    def _schedule_show(self) -> None:
        if self._show_scheduled:
            return
        self._show_scheduled = True
        QTimer.singleShot(0, self._show_frame)

    def _show_frame(self) -> None:
        self._show_scheduled = False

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


class VideoFrameVLCSWSP(PaintedVideoFrame, VideoFrameBase):
    video_driver: VideoDriverVLCSWSP  # ty: ignore[incompatible-mutable-override]
    video_surface: SoftwareVideoSurface  # ty: ignore[incompatible-mutable-override]

    def driver_setup(self, vlc_options: list[str]) -> VideoDriverVLCSWSP:
        return VideoDriverVLCSWSP(
            image_dest=self.video_surface,
            vlc_options=vlc_options,
            parent=self,
        )

    def set_log_level_vlc(self, log_level: int) -> None:
        self.video_driver.set_log_level_vlc(log_level)
