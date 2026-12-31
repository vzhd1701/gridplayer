"""What a player is given to play, and what it says is in it: the same for every
driver."""

import random
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

from gridplayer.models.audio_device import AudioDevice
from gridplayer.models.chapter import Chapter
from gridplayer.models.video import Video
from gridplayer.params.static import (
    NO_FILL_LIMIT,
    ROTATION_TRANSFORMS,
    VideoTransform,
    ViewParams,
)

DISABLED_TRACK = -1
NO_TRACK = frozenset((None, DISABLED_TRACK))


@dataclass
class MediaTrack:
    codec: str
    bitrate: int
    language: str | None
    description: str | None

    @property
    def codec_info(self) -> str:
        info = [self.codec]

        if self.bitrate:
            info += [f"{self.bitrate // 1024} kbps"]

        return ", ".join(info)

    @property
    def info(self) -> str:
        info = [self.codec_info]

        if self.language and self.description:
            info += [f"{self.language} ({self.description})"]
        else:
            if self.language:
                info += [f"{self.language}"]

            if self.description:
                info += [f"{self.description}"]

        return ", ".join(info)


@dataclass
class VideoTrack(MediaTrack):
    video_dimensions: tuple[int, int]
    fps: float | None
    # What the file says to turn or flip it by to show it, as a phone
    # records it, and VLC does as it shows it.
    orientation: VideoTransform = VideoTransform.NONE
    # How wide its pixels are for their height, as the video says, stored
    # the way video_dimensions is: 64:45 for a 720x576 picture shown 16:9.
    # None where VLC has not said yet; a stream says once it is decoded.
    sar: tuple[int, int] | None = None

    @property
    def is_turned(self) -> bool:
        """Shown on its side: video_dimensions the other way round."""

        return self.orientation in ROTATION_TRANSFORMS

    @property
    def stored_pixel_aspect(self) -> Fraction:
        """How wide a pixel is for its height, the way the frame is stored.

        Square where the video has not said, as VLC takes it then.
        """

        if self.sar is None:
            return Fraction(1)

        return Fraction(*self.sar)

    @property
    def pixel_aspect(self) -> Fraction:
        """How wide a pixel of the frame VLC shows is, for its height: the
        other way round where VLC turns the frame on its side."""

        aspect = self.stored_pixel_aspect

        return 1 / aspect if self.is_turned else aspect

    @property
    def is_reoriented(self) -> bool:
        """Turned or flipped at all, which VLC 3 crops wrong on hardware
        output; see calc_whole_placement."""

        return self.orientation != VideoTransform.NONE

    @property
    def codec_info(self) -> str:
        info = [self.codec]

        if all(self.video_dimensions):
            info += ["{}x{}".format(*self.video_dimensions)]

        if self.fps:
            info += [f"{self.fps} FPS"]

        if self.bitrate:
            info += [f"{self.bitrate // 1024} kbps"]

        return ", ".join(info)


@dataclass
class AudioTrack(MediaTrack):
    channels: int
    rate: int

    @property
    def codec_info(self) -> str:
        info = [self.codec]

        if self.channels:
            info += [f"{self.channels} ch"]

        if self.rate:
            info += [f"{self.rate // 1000} kHz"]

        if self.bitrate:
            info += [f"{self.bitrate // 1024} kbps"]

        return ", ".join(info)


@dataclass
class SubtitleTrack(MediaTrack):
    """One subtitle track, whether the video carried it or a file brought it.

    ``bitrate`` is nothing here -- libVLC reports zero for every subtitle
    track -- so the codec and the encoding are all there is to show.
    """

    encoding: str | None = None
    # the file it came out of, for a player that says: libVLC doesn't, see
    # SubtitleControl.external_tracks
    file: Path | None = None

    @property
    def codec_info(self) -> str:
        info = [self.codec]

        if self.encoding:
            info += [self.encoding]

        return ", ".join(info)


@dataclass
class Media:
    length: int

    video_tracks: dict[int, VideoTrack]
    audio_tracks: dict[int, AudioTrack]

    cur_audio_track_id: int | None = None
    cur_video_track_id: int | None = None

    # the tracks that came out of the file attached to this video, in the
    # order libVLC put them in
    external_audio_ids: tuple[int, ...] = ()

    # the track libVLC opened on before anything was asked of it, which is
    # the one the file itself puts forward
    default_audio_track_id: int | None = None

    # Subtitles. Defaulted, unlike the picture and the sound, since a media
    # that has none is the ordinary case rather than a broken one.
    subtitle_tracks: dict[int, SubtitleTrack] = field(default_factory=dict)
    cur_subtitle_track_id: int | None = None

    # the tracks the subtitle files brought, in the order they were opened
    external_subtitle_ids: tuple[int, ...] = ()

    # the track libVLC would have shown had it been left alone, which is
    # the one the container marks default or forced
    default_subtitle_track_id: int | None = None

    # Audio devices. Every way out of the machine the output module in
    # force can reach, read per player rather than per media: the list
    # belongs to the process, and riding along here saves the window a
    # VLC instance of its own to ask.
    audio_devices: tuple[AudioDevice, ...] = ()

    # The chapters of the title that is playing, as the file lists them.
    # libVLC only has them once the input is running, not from the preparse,
    # and a file can list more as it plays, so they can also arrive after
    # the load; see VlcPlayerBase.cb_title_changed.
    chapters: tuple[Chapter, ...] = ()

    # A still picture: no time to it, nothing to seek in, never live (see
    # video_block_still.py). Its length is 0.
    is_still: bool = False

    @property
    def is_live(self) -> bool:
        return self.length == -1

    @property
    def is_audio_only(self) -> bool:
        return not self.video_tracks or self.cur_video_track_id == DISABLED_TRACK

    @property
    def cur_video_track(self) -> VideoTrack | None:
        if self.cur_video_track_id is None or self.cur_video_track_id == DISABLED_TRACK:
            return None
        return self.video_tracks[self.cur_video_track_id]

    @property
    def cur_audio_track(self) -> AudioTrack | None:
        if self.cur_audio_track_id is None or self.cur_audio_track_id == DISABLED_TRACK:
            return None
        return self.audio_tracks[self.cur_audio_track_id]

    @property
    def cur_subtitle_track(self) -> SubtitleTrack | None:
        if self.cur_subtitle_track_id in NO_TRACK:
            return None
        return self.subtitle_tracks.get(self.cur_subtitle_track_id)

    @property
    def has_subtitles(self) -> bool:
        """Whether there is anything to show, picture to show it on included.

        A track with the video switched off has nowhere to be drawn: VLC
        blends subtitles into the picture, and without one there is no
        video output to blend into.
        """

        return bool(self.subtitle_tracks) and not self.is_audio_only


@dataclass(frozen=True)
class StreamAudio:
    """A stream's own sound, at a link of its own."""

    uri: str
    title: str
    language: str | None = None


@dataclass
class MediaInput:
    uri: str
    is_live: bool
    is_audio_only: bool
    size: tuple[int, int]
    video: Video

    video_codec: str | None = None
    is_adaptive: bool = False
    length: int | None = None

    # the audio file to open along with the video, where one was picked.
    # Only ever one: libVLC never says which stream came from which file,
    # so a second would leave the two of them to be told apart by guesswork.
    selected_audio_slave: str | None = None

    # the subtitle files to open along with the video, in the order they
    # were picked. Several is allowed here where audio gets one: libVLC
    # opens each as a track of its own and writes the file's name into the
    # track description, so which came from where is never in doubt.
    selected_subtitle_slaves: tuple[str, ...] = ()

    # what a link handed straight to VLC is fetched with, a channel list's
    # user agent and referrer; VLC's http access takes those two and no more
    http_headers: dict[str, str] = field(default_factory=dict)

    # the sound of a stream, for a driver that opens it apart from the picture
    stream_audio: StreamAudio | None = None

    # see Stream.has_fragmented_file
    has_fragmented_file: bool = False

    # the link is the stream proxy's, not the site's
    is_proxied: bool = False

    # the aspect ratio and the crop shape a channel list says to show it in,
    # shown where none is picked; empty for none
    list_aspect_ratio: str = ""
    list_crop_ratio: str = ""

    # see ViewParams.fill_limit
    fill_limit: int = NO_FILL_LIMIT

    # kept paused by the app for a while, though the viewer wants it to play:
    # see VideoBlock.hold()
    is_held: bool = False

    _initial_seek_ms: int | None = None

    @property
    def is_paused(self) -> bool:
        """To be opened paused."""

        return self.is_held or self.video.is_paused

    @property
    def view(self) -> ViewParams:
        """How the video is fitted into its pane, the list's shapes shown
        where none is picked."""

        video = self.video

        return ViewParams(
            cell_view_mode=video.cell_view_mode,
            scale=video.scale,
            crop=video.crop,
            anchor=video.anchor,
            shift=video.shift,
            is_shift_past_edges=video.is_shift_past_edges,
            aspect_ratio=video.aspect_ratio,
            crop_ratio=video.crop_ratio,
            fill_limit=self.fill_limit,
        ).with_list(self.list_aspect_ratio, self.list_crop_ratio)

    @property
    def initial_time(self) -> int:
        if self._initial_seek_ms is None:
            is_video_start = self.video.current_position == 0

            if not self.is_live and is_video_start and self.video.is_start_random:
                self._initial_seek_ms = self._get_random_position()
            else:
                self._initial_seek_ms = self.video.current_position

        return self._initial_seek_ms

    @initial_time.setter
    def initial_time(self, initial_seek_ms: int) -> None:
        self._initial_seek_ms = initial_seek_ms

    def _get_random_position(self) -> int:
        if self.length is None:
            raise ValueError("Length is not set")

        loop_start = self.video.loop_start or 0
        loop_end = min(self.video.loop_end or self.length, self.length)

        # the file has got shorter since: no loop left in it
        if loop_start >= loop_end:
            return random.randint(0, self.length)

        return random.randint(loop_start, loop_end)
