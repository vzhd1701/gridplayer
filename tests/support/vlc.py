"""VLC with no VLC: a player, what it asks of libVLC recorded, and a frame
with no driver."""

from unittest.mock import MagicMock, Mock

from gridplayer.models.media import MediaInput, VideoTrack
from gridplayer.params.static import (
    VideoAnchor,
    VideoCellViewMode,
    VideoCrop,
    VideoShift,
    VideoTransform,
)
from gridplayer.vlc_player import player_base
from gridplayer.vlc_player.player_base import VlcPlayerBase
from gridplayer.widgets.video_frame_vlc_hw_sp import VideoFrameVLCHWSP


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


class BareVlcPlayer(VlcPlayerBase):
    """A VLC player that does nothing with what it is told: a test has it do
    what it is about."""

    def __init__(self, vlc_instance=None):
        super().__init__(vlc_instance=vlc_instance)

    def notify_update_status(self, status, percent=0): ...
    def notify_error(self, error, vlc_lines=()): ...
    def notify_time_changed(self, new_time): ...
    def notify_playback_status_changed(self, new_status): ...
    def notify_load_video_done(self, media_track): ...
    def notify_snapshot_taken(self, snapshot_path): ...
    def loopback_load_video_st2_set_media(self): ...
    def loopback_load_video_st3_extract_media_track(self): ...
    def loopback_load_video_st4_loaded(self): ...


class _FakeEventManager:
    def event_attach(self, event_type, callback): ...


class FakeVlcMedia:
    """What a player asks of libVLC's media, kept as it was asked."""

    def __init__(self, tracks=()):
        self.options = []
        self.slaves = []
        self.tracks = list(tracks)
        self.parses = 0

    def event_manager(self):
        return _FakeEventManager()

    def add_options(self, *options):
        self.options.extend(options)

    def slaves_add(self, slave_type, priority, uri):
        self.slaves.append((slave_type, priority, uri))
        return 0

    def parse_with_options(self, parse_flag, timeout):
        self.parses += 1

    def tracks_get(self):
        return list(self.tracks)

    def release(self): ...


class FakeVlcInstance:
    """A VLC instance making this media, or a new one each time."""

    def __init__(self, media=None):
        self._media = media

    def media_new(self, uri):
        return self._media or FakeVlcMedia()

    def media_new_path(self, uri):
        return self._media or FakeVlcMedia()


def with_no_driver(frame_class):
    """A VLC frame of this class, its driver a stand-in."""

    class _Frame(frame_class):
        def driver_setup(self, vlc_options):
            return MagicMock()

    return _Frame


def frame_showing(video_dimensions, size=(640, 360)):
    """A frame of this size playing a video of these dimensions."""

    frame = with_no_driver(VideoFrameVLCHWSP)(vlc_options=[])
    frame.resize(*size)
    track = VideoTrack(
        codec="h264",
        bitrate=0,
        language=None,
        description=None,
        video_dimensions=video_dimensions,
        fps=None,
        orientation=VideoTransform.NONE,
    )
    frame.media = MagicMock(is_audio_only=False, video_tracks={0: track})
    frame.media.cur_video_track = track
    return frame


def make_vlc_player(cell_view_mode=VideoCellViewMode.FILL, is_audio_only=False):
    player = BareVlcPlayer()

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
