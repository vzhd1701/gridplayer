import random
from typing import Any

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QColor, QPainter, QPaintEvent
from PyQt6.QtWidgets import QWidget

from gridplayer.drivers.base import VideoDriverBase
from gridplayer.models.audio_device import AudioDevice
from gridplayer.models.audio_effects import AudioEffects
from gridplayer.models.media import Media, MediaInput, VideoTrack
from gridplayer.models.subtitle_style import SubtitleStyle
from gridplayer.models.video_picture import VideoPicture
from gridplayer.params.static import (
    AudioChannelMode,
    SeekAim,
    VideoDeinterlace,
    VideoDeinterlaceMode,
    VideoTransform,
)
from gridplayer.widgets.video_frame_base import VideoFrameBase

FAKE_VIDEO_LENGTH = 100000
FAKE_VIDEO_FPS = 25


class VideoDriverDummy(VideoDriverBase):
    def load_video(self, media_input: MediaInput) -> None: ...

    def snapshot(self) -> None:
        self.snapshot_taken_emit("")

    def screenshot(self) -> None:
        self.screenshot_taken_emit("")

    def play(self) -> None: ...

    def set_pause(self, is_paused: bool) -> None: ...

    def set_time(self, seek_ms: int, aim: SeekAim = SeekAim.EXACT) -> None: ...

    def set_playback_rate(self, rate: float) -> None: ...

    def audio_set_mute(self, is_muted: bool) -> None: ...

    def audio_set_volume(self, volume: float) -> None: ...

    def set_audio_track(self, track_id: int | None) -> None: ...

    def set_audio_device(self, device: AudioDevice | None) -> None: ...

    def add_audio_slave(self, uri: str) -> None: ...

    def set_video_track(self, track_id: int | None) -> None: ...

    def set_subtitle_track(self, track_id: int | None) -> None: ...

    def add_subtitle_slave(self, uri: str) -> None: ...

    def set_audio_channel_mode(self, mode: AudioChannelMode) -> None: ...

    def set_deinterlace(
        self, deinterlace: VideoDeinterlace, mode: VideoDeinterlaceMode
    ) -> None: ...

    def set_picture(self, picture: VideoPicture) -> None: ...

    def set_transform(self, transform: VideoTransform) -> None: ...

    def set_audio_delay(self, delay_ms: int) -> None: ...

    def set_subtitle_delay(self, delay_ms: int) -> None: ...

    def set_subtitle_style(self, style: SubtitleStyle) -> None: ...

    def set_audio_effects(self, effects: AudioEffects) -> None: ...


class VideoFrameDummy(VideoFrameBase):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._color = QColor(random.choice(QColor.colorNames()))

        self._fake_media_track = Media(
            length=FAKE_VIDEO_LENGTH,
            video_tracks={
                0: VideoTrack(
                    video_dimensions=(640, 480),
                    fps=FAKE_VIDEO_FPS,
                    codec="Dummy",
                    bitrate=0,
                    description=None,
                    language=None,
                )
            },
            audio_tracks={},
            cur_video_track_id=0,
            cur_audio_track_id=None,
        )

        self._fake_player_time = 0
        self._ms_per_frame = 100

        self._fake_player_timer = QTimer(self)
        self._fake_player_timer.timeout.connect(self._fake_player_forward)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.fillRect(event.rect(), self._color)

    def driver_setup(self, vlc_options: list[str]) -> VideoDriverBase:
        return VideoDriverDummy(parent=self)

    def ui_video_surface(self) -> QWidget:
        return QWidget(self)

    def load_video(self, media_input: MediaInput) -> None:
        self.load_video_finish(self._fake_media_track)

        self.time_changed.emit(0)
        self.playback_status_changed.emit(media_input.video.is_paused)
        if not media_input.video.is_paused:
            self.play()

    def play(self) -> None:
        self._fake_player_timer.start(self._ms_per_frame)
        self.playback_status_changed.emit(False)

    def set_pause(self, is_paused: bool) -> None:
        if is_paused:
            self._fake_player_timer.stop()
        else:
            self._fake_player_timer.start(self._ms_per_frame)

        self.playback_status_changed.emit(is_paused)

    def set_time(self, seek_ms: int, aim: SeekAim = SeekAim.EXACT) -> None:
        self._fake_player_time = seek_ms

    def get_ms_per_frame(self) -> float:
        return self._ms_per_frame

    def cleanup_start(self) -> None:
        # Stopped, as a player is: a frame let go of has no media, and is
        # deleted only once the event loop gets to it. A tick in between,
        # on a slow runner, raised in a slot and aborted the tests (macOS,
        # 2026-11-20)
        self._fake_player_timer.stop()

        super().cleanup_start()

    def _fake_player_forward(self) -> None:
        if self._fake_player_time + self._ms_per_frame > self.length:
            self._fake_player_time = 0
        else:
            self._fake_player_time += self._ms_per_frame

        self.time_changed.emit(self._fake_player_time)
        self.update()
