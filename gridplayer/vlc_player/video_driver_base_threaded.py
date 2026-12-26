from typing import Any

from gridplayer.drivers.base import VideoDriverBase
from gridplayer.models.audio_device import AudioDevice
from gridplayer.models.audio_effects import AudioEffects
from gridplayer.models.media import MediaInput
from gridplayer.models.subtitle_style import SubtitleStyle
from gridplayer.models.video_picture import VideoPicture
from gridplayer.multiprocess.command_loop import CommandLoopThreaded
from gridplayer.multiprocess.process_manager import describe_exit_code
from gridplayer.params.static import (
    AudioChannelMode,
    SeekAim,
    VideoDeinterlace,
    VideoDeinterlaceMode,
    VideoTransform,
)
from gridplayer.utils.qt import translate


class VLCVideoDriverThreaded(CommandLoopThreaded, VideoDriverBase):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._is_cleanup_started = False

        self.crash_func = self.crash_thread
        self.cmd_loop_start_thread()

    def crash_thread(self, traceback_txt: str) -> None:
        self.crash.emit(traceback_txt)

    def process_crashed(self, exit_code: int | None) -> None:
        """The process the player ran in died, and the player with it.

        Called from the process manager's thread.
        """

        self.player_gone()

        # going anyway, and nobody is waiting to hear about it
        if self._is_cleanup_started:
            return

        self._log.error(
            f"Video process died with exit code {describe_exit_code(exit_code)}"
        )

        self.error.emit(translate("Video Error", "Video process crashed"), ())

    def player_gone(self) -> None:
        """Stop waiting on a player that can no longer answer."""

    def cleanup_start(self) -> None:
        self._is_cleanup_started = True

        self.cmd_send("cleanup")

    def cleanup_wait(self) -> None:
        self.cmd_loop_terminate()

    def load_video(self, media_input: MediaInput) -> None:
        self.cmd_send("load_video", media_input)

    def snapshot(self) -> None:
        self.cmd_send("snapshot")

    def screenshot(self) -> None:
        self.cmd_send("screenshot")

    def play(self) -> None:
        self.cmd_send("play")

    def set_pause(self, is_paused: bool) -> None:
        self.cmd_send("set_pause", is_paused)

    def set_time(self, seek_ms: int, aim: SeekAim = SeekAim.EXACT) -> None:
        self.cmd_send("set_time", seek_ms)

    def set_playback_rate(self, rate: float) -> None:
        self.cmd_send("set_playback_rate", rate)

    def audio_set_mute(self, is_muted: bool) -> None:
        self.cmd_send("audio_set_mute", is_muted)

    def audio_set_volume(self, volume: float) -> None:
        self.cmd_send("audio_set_volume", volume)

    def set_audio_track(self, track_id: int | None) -> None:
        self.cmd_send("set_audio_track", track_id)

    def set_audio_device(self, device: AudioDevice | None) -> None:
        self.cmd_send("set_audio_device", device)

    def add_audio_slave(self, uri: str) -> None:
        self.cmd_send("add_audio_slave", uri)

    def set_video_track(self, track_id: int | None) -> None:
        self.cmd_send("set_video_track", track_id)

    def set_subtitle_track(self, track_id: int | None) -> None:
        self.cmd_send("set_subtitle_track", track_id)

    def add_subtitle_slave(self, uri: str) -> None:
        self.cmd_send("add_subtitle_slave", uri)

    def set_audio_channel_mode(self, mode: AudioChannelMode) -> None:
        self.cmd_send("set_audio_channel_mode", mode)

    def set_deinterlace(
        self, deinterlace: VideoDeinterlace, mode: VideoDeinterlaceMode
    ) -> None:
        self.cmd_send("set_deinterlace", deinterlace, mode)

    def set_picture(self, picture: VideoPicture) -> None:
        self.cmd_send("set_picture", picture)

    def set_transform(self, transform: VideoTransform) -> None:
        self.cmd_send("set_transform", transform)

    def set_audio_delay(self, delay_ms: int) -> None:
        self.cmd_send("set_audio_delay", delay_ms)

    def set_subtitle_delay(self, delay_ms: int) -> None:
        self.cmd_send("set_subtitle_delay", delay_ms)

    def set_subtitle_style(self, style: SubtitleStyle) -> None:
        self.cmd_send("set_subtitle_style", style)

    def set_audio_effects(self, effects: AudioEffects) -> None:
        self.cmd_send("set_audio_effects", effects)
