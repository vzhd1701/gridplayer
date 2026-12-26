"""The types of vlc.py, which has none: of what the app uses of it, no more.

vlc.py makes much of itself as it is loaded, the names of its enums among it,
where a type checker can't see them. Only type checkers read this file, in place
of vlc.py. What more of it the app comes to use goes in here too, and
tests/test_vlc_types.py checks each name against vlc.py.
"""

import ctypes
from collections.abc import Callable, Iterable, Iterator
from typing import Any, ClassVar, Self

__version__: str

dll: Any
plugin_path: str | None

Log_ptr: Any

# made by vlc.py's _Enum, a number to ctypes
class _Enum(ctypes.c_uint): ...

class EventType(_Enum):
    MediaParsedChanged: ClassVar[EventType]
    MediaPlayerBuffering: ClassVar[EventType]
    MediaPlayerEncounteredError: ClassVar[EventType]
    MediaPlayerEndReached: ClassVar[EventType]
    MediaPlayerOpening: ClassVar[EventType]
    MediaPlayerPaused: ClassVar[EventType]
    MediaPlayerPlaying: ClassVar[EventType]
    MediaPlayerSnapshotTaken: ClassVar[EventType]
    MediaPlayerStopped: ClassVar[EventType]
    MediaPlayerTimeChanged: ClassVar[EventType]
    MediaPlayerTitleChanged: ClassVar[EventType]
    MediaPlayerVout: ClassVar[EventType]

class LogLevel(_Enum):
    DEBUG: ClassVar[LogLevel]
    ERROR: ClassVar[LogLevel]
    NOTICE: ClassVar[LogLevel]
    WARNING: ClassVar[LogLevel]

class MediaParseFlag(_Enum):
    local: ClassVar[MediaParseFlag]
    network: ClassVar[MediaParseFlag]

class MediaParsedStatus(_Enum):
    done: ClassVar[MediaParsedStatus]
    skipped: ClassVar[MediaParsedStatus]
    timeout: ClassVar[MediaParsedStatus]

class MediaSlaveType(_Enum):
    audio: ClassVar[MediaSlaveType]
    subtitle: ClassVar[MediaSlaveType]

class PlaybackMode(_Enum):
    repeat: ClassVar[PlaybackMode]

class State(_Enum):
    Ended: ClassVar[State]
    Error: ClassVar[State]
    Paused: ClassVar[State]

class TrackType(_Enum):
    audio: ClassVar[TrackType]
    ext: ClassVar[TrackType]
    video: ClassVar[TrackType]

class VideoAdjustOption(_Enum):
    Brightness: ClassVar[VideoAdjustOption]
    Contrast: ClassVar[VideoAdjustOption]
    Enable: ClassVar[VideoAdjustOption]
    Gamma: ClassVar[VideoAdjustOption]
    Hue: ClassVar[VideoAdjustOption]
    Saturation: ClassVar[VideoAdjustOption]

class VideoOrient(_Enum):
    bottom_left: ClassVar[VideoOrient]
    bottom_right: ClassVar[VideoOrient]
    left_bottom: ClassVar[VideoOrient]
    left_top: ClassVar[VideoOrient]
    right_bottom: ClassVar[VideoOrient]
    right_top: ClassVar[VideoOrient]
    top_left: ClassVar[VideoOrient]
    top_right: ClassVar[VideoOrient]

# structures, their fields as ctypes hands them over

class AudioTrack(ctypes.Structure):
    channels: int
    rate: int

class VideoTrack(ctypes.Structure):
    height: int
    width: int
    sar_num: int
    sar_den: int
    frame_rate_num: int
    frame_rate_den: int
    orientation: VideoOrient

class SubtitleTrack(ctypes.Structure):
    encoding: bytes | None

class MediaTrack(ctypes.Structure):
    class U(ctypes.Union):
        audio: ctypes._Pointer[AudioTrack]
        video: ctypes._Pointer[VideoTrack]
        subtitle: ctypes._Pointer[SubtitleTrack]

    codec: int
    id: int
    type: TrackType
    u: U
    bitrate: int
    language: bytes | None
    description: bytes | None

class MediaStats(ctypes.Structure):
    displayed_pictures: int

class ChapterDescription(ctypes.Structure):
    time_offset: int
    name: bytes | None

class AudioOutputDevice(ctypes.Structure):
    next: ctypes._Pointer[AudioOutputDevice]
    device: bytes | None
    description: bytes | None

class EventUnion(ctypes.Union):
    new_status: int
    new_cache: float
    new_time: int

class Event(ctypes.Structure):
    u: EventUnion

class CallbackDecorators:
    LogCb: type[ctypes._CFunctionType]
    VideoCleanupCb: type[ctypes._CFunctionType]
    VideoLockCb: type[ctypes._CFunctionType]
    VideoUnlockCb: type[ctypes._CFunctionType]

# libvlc's objects: a call that makes or finds one gives None where libvlc gives none

class EventManager:
    def event_attach(
        self,
        eventtype: EventType,
        callback: Callable[..., object],
        *args: Any,
        **kwds: Any,
    ) -> int: ...

class Instance:
    def __new__(cls, *args: Any) -> Self | None: ...
    def log_set(
        self, cb: ctypes._CFunctionType, data: ctypes.c_void_p | None
    ) -> None: ...
    def media_list_new(self, mrls: Iterable[str] | None = None) -> MediaList: ...
    def media_list_player_new(self) -> MediaListPlayer: ...
    def media_new(self, mrl: str, *options: str) -> Media | None: ...
    def media_new_path(self, path: str) -> Media | None: ...
    def media_player_new(self, uri: str | None = None) -> MediaPlayer: ...
    def release(self) -> None: ...
    def set_user_agent(self, name: str, http: str) -> None: ...

class Media:
    def add_options(self, *options: str) -> None: ...
    def event_manager(self) -> EventManager: ...
    def get_duration(self) -> int: ...
    def get_parsed_status(self) -> MediaParsedStatus: ...
    def get_stats(self, p_stats: MediaStats) -> int: ...
    def parse_with_options(self, parse_flag: MediaParseFlag, timeout: int) -> int: ...
    def release(self) -> None: ...
    def slaves_add(
        self, i_type: MediaSlaveType, i_priority: int, psz_uri: str
    ) -> int: ...
    def tracks_get(self) -> Iterator[MediaTrack] | None: ...

class MediaList:
    def add_media(self, mrl: Media | str) -> int: ...
    def release(self) -> None: ...

class MediaListPlayer:
    def get_media_player(self) -> MediaPlayer: ...
    def play_item_at_index(self, i_index: int) -> int: ...
    def release(self) -> None: ...
    def set_media_list(self, p_mlist: MediaList) -> None: ...
    def set_playback_mode(self, e_mode: PlaybackMode) -> None: ...

class MediaPlayer:
    def add_slave(
        self, i_type: MediaSlaveType, psz_uri: str, b_select: bool
    ) -> int: ...
    def audio_get_track(self) -> int: ...
    def audio_get_track_description(self) -> list[tuple[int, bytes | None]]: ...
    def audio_output_device_enum(self) -> ctypes._Pointer[AudioOutputDevice]: ...
    def audio_output_device_get(self) -> str | None: ...
    def audio_output_device_set(
        self, module: str | None, device_id: str | None
    ) -> None: ...
    def audio_set_channel(self, channel: int) -> int: ...
    def audio_set_delay(self, i_delay: int) -> int: ...
    def audio_set_mute(self, status: bool) -> None: ...
    def audio_set_track(self, i_track: int) -> int: ...
    def audio_set_volume(self, i_volume: int) -> int: ...
    def event_manager(self) -> EventManager: ...
    def get_state(self) -> State: ...
    def get_time(self) -> int: ...
    def has_vout(self) -> int: ...
    def play(self) -> int: ...
    def release(self) -> None: ...
    def set_hwnd(self, drawable: int) -> None: ...
    def set_media(self, p_md: Media) -> None: ...
    def set_nsobject(self, drawable: int) -> None: ...
    def set_pause(self, do_pause: bool) -> None: ...
    def set_rate(self, rate: float) -> int: ...
    def set_time(self, i_time: int) -> None: ...
    def set_xwindow(self, drawable: int) -> None: ...
    def stop(self) -> None: ...
    def video_get_size(self, num: int = 0) -> tuple[int, int]: ...
    def video_get_spu(self) -> int: ...
    def video_get_spu_description(self) -> list[tuple[int, bytes | None]]: ...
    def video_get_track(self) -> int: ...
    def video_get_track_description(self) -> list[tuple[int, bytes | None]]: ...
    def video_set_adjust_float(
        self, option: VideoAdjustOption, value: float
    ) -> None: ...
    def video_set_adjust_int(self, option: VideoAdjustOption, value: int) -> None: ...
    def video_set_aspect_ratio(self, psz_aspect: str | None) -> None: ...
    def video_set_callbacks(
        self,
        lock: ctypes._CFunctionType,
        unlock: ctypes._CFunctionType | None,
        display: ctypes._CFunctionType | None,
        opaque: ctypes.c_void_p | None,
    ) -> None: ...
    def video_set_crop_geometry(self, psz_geometry: str | None) -> None: ...
    def video_set_deinterlace(self, psz_mode: str | None) -> None: ...
    def video_set_format_callbacks(
        self, setup: ctypes._CFunctionType, cleanup: ctypes._CFunctionType | None
    ) -> None: ...
    def video_set_key_input(self, on: bool) -> None: ...
    def video_set_mouse_input(self, on: bool) -> None: ...
    def video_set_scale(self, f_factor: float) -> None: ...
    def video_set_spu(self, i_spu: int) -> int: ...
    def video_set_spu_delay(self, i_delay: int) -> int: ...
    def video_set_track(self, i_track: int) -> int: ...
    def video_take_snapshot(
        self, num: int, psz_filepath: str, i_width: int, i_height: int
    ) -> int: ...

def libvlc_audio_output_device_list_release(
    p_list: ctypes._Pointer[AudioOutputDevice],
) -> None: ...
def libvlc_chapter_descriptions_release(p_chapters: Any, i_count: int) -> None: ...
def libvlc_free(ptr: Any) -> None: ...
def libvlc_get_version() -> bytes: ...
def libvlc_log_get_context(ctx: Any) -> tuple[bytes | None, bytes | None, int]: ...
def libvlc_media_get_codec_description(
    i_type: TrackType, i_codec: int
) -> bytes | None: ...
def libvlc_media_player_get_full_chapter_descriptions(
    p_mi: MediaPlayer, i_chapters_of_title: int, pp_chapters: Any
) -> int: ...
