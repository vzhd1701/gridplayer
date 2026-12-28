"""A VLC player with no VLC: what it asks of its media player is recorded."""

from unittest.mock import Mock

from gridplayer.models.media import MediaInput
from gridplayer.params.static import (
    VideoAnchor,
    VideoCellViewMode,
    VideoCrop,
    VideoShift,
)
from gridplayer.vlc_player import player_base
from gridplayer.vlc_player.player_base import VlcPlayerBase


class _RecordingMediaPlayer:
    """Fake libvlc media player recording the three view setter calls."""

    def __init__(self):
        self.calls = []

    def video_get_size(self, num=0):
        return (640, 360)

    def video_set_aspect_ratio(self, value):
        self.calls.append(("aspect_ratio", value))

    def video_set_crop_geometry(self, value):
        self.calls.append(("crop_geometry", value))

    def video_set_scale(self, value):
        self.calls.append(("scale", value))


class _MinimalPlayer(VlcPlayerBase):
    """Concrete VlcPlayerBase with the 9 abstractmethods stubbed as no-ops."""

    def notify_update_status(self, status, percent=0): ...
    def notify_error(self, error, vlc_lines=()): ...
    def notify_time_changed(self, new_time): ...
    def notify_playback_status_changed(self, new_status): ...
    def notify_load_video_done(self, media_track): ...
    def notify_snapshot_taken(self, snapshot_path): ...
    def loopback_load_video_st2_set_media(self): ...
    def loopback_load_video_st3_extract_media_track(self): ...
    def loopback_load_video_st4_loaded(self): ...


def make_vlc_player(cell_view_mode=VideoCellViewMode.FILL, is_audio_only=False):
    player = _MinimalPlayer(vlc_instance=None)

    media_player = _RecordingMediaPlayer()
    player._media_player = media_player

    media = Mock()
    media.is_audio_only = is_audio_only
    player.media = media

    media_input = MediaInput(
        uri="file:///video.mp4",
        is_live=False,
        is_audio_only=is_audio_only,
        size=(640, 360),
        video=Mock(),
    )
    media_input.video.cell_view_mode = cell_view_mode
    media_input.video.scale = 1.0
    media_input.video.crop = VideoCrop(0, 0, 0, 0)
    media_input.video.anchor = VideoAnchor.CENTER
    media_input.video.shift = VideoShift(0, 0)
    media_input.video.transform = None
    media_input.video.aspect_ratio = ""
    media_input.video.crop_ratio = ""
    player.media_input = media_input

    return player, media_player


def recorded_geometry(monkeypatch):
    geometry = Mock(return_value=("", ""))
    monkeypatch.setattr(player_base, "calc_view_geometry", geometry)
    return geometry
