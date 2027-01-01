from pathlib import Path
from typing import Annotated, Any, TypeGuard
from uuid import UUID, uuid4

from pydantic import UUID4, BaseModel, Field, field_validator, model_validator
from pydantic_extra_types.color import Color

from gridplayer.models.aspect_ratio import parse_aspect_ratio
from gridplayer.models.audio_device import AudioDevice
from gridplayer.models.audio_effects import AudioEffects, Levelling
from gridplayer.models.audio_selection import (
    AudioDefault,
    AudioDisabled,
    AudioPreferred,
    AudioSelection,
)
from gridplayer.models.bookmark import Bookmark
from gridplayer.models.media_list import HttpHeaders, file_name_of
from gridplayer.models.setting_defaults import session_field, video_default
from gridplayer.models.subtitle_selection import (
    SubtitleDefault,
    SubtitleDisabled,
    SubtitlePreferred,
    SubtitleSelection,
)
from gridplayer.models.video_picture import VideoPicture
from gridplayer.models.video_uri import VideoURI
from gridplayer.params.static import (
    LEGACY_VIEW_MODES,
    MAX_AUDIO_DELAY_MS,
    MAX_RATE,
    MAX_SCALE,
    MAX_SUBTITLE_DELAY_MS,
    MIN_AUDIO_DELAY_MS,
    MIN_RATE,
    MIN_SCALE,
    MIN_SUBTITLE_DELAY_MS,
    NO_CROP_RATIO,
    OWN_ASPECT_RATIO,
    VOLUME_MAXIMUMS,
    VOLUME_PERCENT,
    AudioChannelMode,
    AudioTrackMode,
    FolderKinds,
    ListEndAction,
    ListFailAction,
    NetworkRetryMode,
    PictureScaling,
    SubtitleOutline,
    SubtitleTrackMode,
    VideoAnchor,
    VideoCellViewMode,
    VideoCrop,
    VideoDeinterlace,
    VideoDeinterlaceMode,
    VideoEndAction,
    VideoInitialState,
    VideoShift,
    VideoTransform,
)

_LEGACY_END_ACTION = {
    "none": VideoEndAction.STOP,
    "single_file": VideoEndAction.LOOP_FILE,
    "dir": VideoEndAction.NEXT_FILE,
    "dir_shuffle": VideoEndAction.SHUFFLE_FILE,
}


def migrate_end_action(value: Any) -> Any:
    if isinstance(value, str):
        return _LEGACY_END_ACTION.get(value, value)
    return value


def migrate_aspect(data: dict, old_key: str) -> None:
    """Move an "aspect" saved under its old key to the view mode."""

    if old_key not in data:
        return

    value = data.pop(old_key)

    if "cell_view_mode" not in data:
        data["cell_view_mode"] = LEGACY_VIEW_MODES.get(value, value)


# What each mode a video can be set to default to comes out as. Only three
# of the six choices are here: the rest name a track, a language or a file,
# and none of those mean anything until there is a video to name them in.
_DEFAULT_AUDIO_SELECTION = {
    AudioTrackMode.DEFAULT: AudioDefault,
    AudioTrackMode.PREFERRED: AudioPreferred,
    AudioTrackMode.DISABLED: AudioDisabled,
}


def default_audio_selection() -> AudioSelection:
    """The sound a video starts on, as the defaults have it.

    A playlist carries video defaults of its own and can name a mode that
    was never one -- EXPLICIT is a per-video answer -- which is no reason
    to refuse to open it.
    """

    mode = video_default("video_defaults/audio_track_mode")

    return _DEFAULT_AUDIO_SELECTION.get(mode, AudioDefault)()


# The same three for subtitles. The others name a track, a language, a file
# or one of the site's, none of which mean anything until there is a video.
_DEFAULT_SUBTITLE_SELECTION = {
    SubtitleTrackMode.DISABLED: SubtitleDisabled,
    SubtitleTrackMode.PREFERRED: SubtitlePreferred,
    SubtitleTrackMode.DEFAULT: SubtitleDefault,
}


def default_subtitle_selection() -> SubtitleSelection:
    """The subtitles a video starts on, as the defaults have it."""

    mode = video_default("video_defaults/subtitle_track_mode")

    return _DEFAULT_SUBTITLE_SELECTION.get(mode, SubtitleDisabled)()


def _audio_selection_from_legacy(data: dict) -> dict | None:
    """Read a pick that was spread over the three keys it used to take.

    The words are the ones those playlists were written with, "explicit"
    among them, which said a track had been picked by hand and left the
    other two keys to say which. Nothing recorded which of the tracks was
    an external file's, so a pick of one comes back as the id it had: the
    same track where the files are still the same, and the preference
    where they are not.
    """

    mode = data.get("audio_track_mode")
    mode = getattr(mode, "value", mode)

    if mode is None:
        return None

    if mode == "disabled":
        return {"kind": "disabled"}

    if mode == "explicit":
        language = data.get("audio_language")

        if language:
            return {"kind": "language", "tag": language}

        track_id = data.get("audio_track_id")

        if track_id is not None and track_id != -1:
            return {"kind": "track", "id": track_id}

    return {"kind": "preferred"}


def _playback_state_from_legacy(data: dict) -> VideoInitialState | None:
    if data.get("is_stopped"):
        return VideoInitialState.STOPPED
    if "is_paused" in data:
        if data["is_paused"]:
            return VideoInitialState.PAUSED
        return VideoInitialState.PLAYING
    return None


def new_video_effects() -> AudioEffects:
    """A new video's effects: the defaults for new videos."""

    return AudioEffects(
        levelling=Levelling(video_default("video_defaults/audio_levelling")),
        is_night_mode=video_default("video_defaults/night_mode"),
    ).with_setting("eq_preset", video_default("video_defaults/equalizer"))


class Video(BaseModel):
    id: UUID4 = Field(default_factory=uuid4)
    uri: VideoURI

    # Presentation
    title: str | None = None
    color: Color = session_field("video_defaults/color", validate=True)

    # Seekable video
    current_position: int = 0
    loop_start: int | None = None
    loop_end: int | None = None
    # where seeks synced by the time put it: the same moment this much later
    # in its file than at 0 (#284, #321); back to 0 on another file
    sync_offset_ms: int = 0

    end_action: VideoEndAction = session_field("video_defaults/end_action")
    # how long a still picture is shown before the end action, in seconds;
    # 0 for as long as it is left there (see video_block_still.py)
    picture_time_sec: int = session_field("video_defaults/picture_time")
    # how long each video is played before the next one takes its place, in
    # seconds; 0 to its end (see video_block_rotation.py)
    play_time_sec: int = session_field("video_defaults/play_time")
    # where the files and links played for that time were left
    file_positions: dict[Path | str, Annotated[int, Field(ge=0)]] = Field(
        default_factory=dict
    )
    # whether the next, previous or a random file is looked for in the
    # folders under the one they started in as well; see utils/media_lists/next_file.py
    is_dir_recursive: bool = session_field("video_defaults/dir_recursive")
    folder_kinds: FolderKinds = session_field("video_defaults/folder_kinds")
    # the folder they started in: the one the file playing was in when
    # subfolders were included, None until then
    dir_root: Path | None = None
    # the list this cell plays from, one the playlist keeps (see
    # models/media_list.py), and where on it the video playing is: the
    # same file may be on it more than once. None for a cell with no list,
    # which goes through the folder of its file instead
    list_id: UUID | None = None
    list_index: int | None = None
    # what is done once the list has been played through
    list_end_action: ListEndAction = session_field("video_defaults/list_end_action")
    # what is done when an item of the list won't play, and how many seconds
    # its error shows before the next one
    list_fail_action: ListFailAction = session_field("video_defaults/list_fail_action")
    list_fail_wait_sec: int = session_field("video_defaults/list_fail_wait")
    # the cell waits for what uri is to be read, a folder, a list file or a
    # link to a list, to play that; read again as the playlist opens where
    # it was saved before it was. None for a video
    read_as_list: bool | None = None
    # what a channel list says to fetch it with, for one of its channels
    # played on its own: in a cell of its own, or the cell left the list.
    # Played from the list, the item's are
    http_headers: HttpHeaders | None = None
    is_start_random: bool = session_field("video_defaults/random_loop")
    rate: Annotated[float, Field(ge=MIN_RATE, le=MAX_RATE)] = session_field(
        "video_defaults/rate"
    )

    # Generic
    cell_view_mode: VideoCellViewMode = session_field("video_defaults/cell_view_mode")
    # the shape the picture is shown in, as it is shown: "16:9", or empty
    # for its own (see ViewParams)
    aspect_ratio: str = session_field("video_defaults/aspect_ratio")
    is_muted: bool = session_field("video_defaults/muted")
    playback_state: VideoInitialState = session_field("video_defaults/initial_state")
    scale: Annotated[float, Field(ge=MIN_SCALE, le=MAX_SCALE)] = session_field(
        "video_defaults/scale"
    )
    # whether a zoom goes about the point under the pointer, rather than
    # about the anchor's place, while the pointer is over the video
    is_zoom_to_cursor: bool = session_field("video_defaults/zoom_to_cursor")
    # how a picture Qt draws is drawn bigger than it is
    picture_scaling: PictureScaling = session_field("video_defaults/picture_scaling")
    crop: VideoCrop = session_field("video_defaults/crop")
    # the shape the picture is cut to, as it is shown: "2.35:1", or empty
    # for the crop's margins. One or the other, never both
    crop_ratio: str = session_field("video_defaults/crop_ratio")
    anchor: VideoAnchor = session_field("video_defaults/anchor")
    # where the picture is moved from the anchor, in video pixels; like the
    # place it was left playing at, nothing a default could say for another
    shift: VideoShift = VideoShift(0, 0)
    is_shift_past_edges: bool = session_field("video_defaults/shift_past_edges")
    volume: float = session_field("video_defaults/volume")
    # how loud it may be set, in percent (VOLUME_MAXIMUMS); one lowered
    # below its volume holds it there as it plays, its volume kept
    volume_max: int = session_field("video_defaults/volume_max")
    transform: VideoTransform = session_field("video_defaults/transform")
    deinterlace: VideoDeinterlace = session_field("video_defaults/deinterlace")
    deinterlace_mode: VideoDeinterlaceMode = session_field(
        "video_defaults/deinterlace_mode"
    )
    # brightness and the rest; the video's own, with no default for new
    # ones (see models/video_picture.py)
    picture: VideoPicture = Field(default_factory=VideoPicture)

    # Streamable
    stream_quality: str = session_field("video_defaults/stream_quality")
    quality_adapt_delay_sec: int = session_field("video_defaults/quality_adapt_delay")
    network_retry_mode: NetworkRetryMode = session_field(
        "video_defaults/network_retry_mode"
    )
    network_retry_times: int = session_field("video_defaults/network_retry_times")
    auto_reload_timer_min: int = session_field("video_defaults/auto_reload_timer")

    # Tracks
    video_track_id: int | None = None

    # what this video's sound was chosen to be, whichever of the five ways
    # it was chosen; see models/audio_selection.py
    audio_selection: AudioSelection = Field(default_factory=default_audio_selection)

    audio_channel_mode: AudioChannelMode = session_field("video_defaults/audio_mode")

    # how far the sound runs behind the picture, positive for later. An
    # audio file cut from another release of the same film is the reason
    # this exists, so it belongs to the video rather than to any preference:
    # back to 0 on another file
    audio_delay_ms: Annotated[
        int, Field(ge=MIN_AUDIO_DELAY_MS, le=MAX_AUDIO_DELAY_MS)
    ] = 0

    # its volume evened out, night mode and the equalizer; the video's own,
    # the defaults for new videos' to start with (see
    # models/audio_effects.py)
    audio_effects: AudioEffects = Field(default_factory=new_video_effects)

    # the languages to go by where nothing was picked by hand, which is a
    # standing preference rather than a choice of track
    audio_languages: str = session_field("video_defaults/audio_languages")

    # the way out of the machine this video's sound is sent, None for
    # whichever one everything else is using. Not a default anybody can
    # set: an id names a jack on one machine and nothing at all on the
    # next, and every video going one way is what the machine already
    # does; see models/audio_device.py
    audio_device: AudioDevice | None = None

    # External audio
    # files picked to play alongside this video, in the order they were
    # picked, which is the order their tracks come back in
    external_audio: list[Path] = Field(default_factory=list)
    is_external_audio_autodiscover: bool = session_field(
        "video_defaults/external_audio_autodiscover"
    )

    # Subtitles
    # what this video's subtitles were chosen to be, whichever of the seven
    # ways they were chosen; see models/subtitle_selection.py
    subtitle_selection: SubtitleSelection = Field(
        default_factory=default_subtitle_selection
    )

    # how far the subtitles run behind the picture, positive for later. A
    # file cut for another release of the same video is why this exists, so
    # it belongs to the video rather than to any preference: back to 0 on
    # another file
    subtitle_delay_ms: Annotated[
        int, Field(ge=MIN_SUBTITLE_DELAY_MS, le=MAX_SUBTITLE_DELAY_MS)
    ] = 0

    # how its text subtitles look (models/subtitle_style.py): the Look card
    subtitle_size: int = session_field("video_defaults/subtitle_size")
    subtitle_margin: int = session_field("video_defaults/subtitle_margin")
    subtitle_color: str = session_field("video_defaults/subtitle_color")
    subtitle_font: str = session_field("video_defaults/subtitle_font")
    subtitle_bold: bool = session_field("video_defaults/subtitle_bold")
    # ...and the Effects card
    subtitle_outline: SubtitleOutline = session_field("video_defaults/subtitle_outline")
    subtitle_outline_color: str = session_field("video_defaults/subtitle_outline_color")
    subtitle_shadow: bool = session_field("video_defaults/subtitle_shadow")
    subtitle_shadow_color: str = session_field("video_defaults/subtitle_shadow_color")
    subtitle_background: bool = session_field("video_defaults/subtitle_background")
    subtitle_background_color: str = session_field(
        "video_defaults/subtitle_background_color"
    )

    # the languages to go by where nothing was picked by hand
    subtitle_languages: str = session_field("video_defaults/subtitle_languages")

    # what a text subtitle file is read as where it is not UTF-8. Settled
    # when the file opens, so changing it reloads the video
    subtitle_encoding: str = session_field("video_defaults/subtitle_encoding")

    # subtitle files picked for this video, in the order they were picked,
    # which is the order their tracks come back in
    external_subtitles: list[Path] = Field(default_factory=list)
    is_external_subtitle_autodiscover: bool = session_field(
        "video_defaults/external_subtitle_autodiscover"
    )

    @field_validator("aspect_ratio")
    @classmethod
    def _known_aspect_ratio(cls, value: str) -> str:
        """One that is no shape at all is the video's own."""

        if value == OWN_ASPECT_RATIO:
            return value

        return value if parse_aspect_ratio(value) is not None else ""

    @field_validator("file_positions")
    @classmethod
    def _files_as_paths(cls, value: dict[Path | str, int]) -> dict[Path | str, int]:
        """JSON has text for both: a file is looked up by its path, a link by
        its text."""

        return {
            uri if isinstance(uri, Path) or "://" in uri else Path(uri): position
            for uri, position in value.items()
        }

    @field_validator("volume_max")
    @classmethod
    def _known_volume_max(cls, value: int) -> int:
        """One edited by hand to another: the nearest offered."""

        return min(VOLUME_MAXIMUMS, key=lambda known: abs(known - value))

    @field_validator("crop_ratio")
    @classmethod
    def _known_crop_ratio(cls, value: str) -> str:
        """One that is no shape at all is no cut."""

        if value == NO_CROP_RATIO:
            return value

        return value if parse_aspect_ratio(value) is not None else ""

    @model_validator(mode="after")
    def _loop_of_some_length(self) -> "Video":
        """A loop that ends where it starts goes nowhere: saved by a version
        that let one be set, it is left without its end."""

        if self.loop_end is not None and self.loop_end <= (self.loop_start or 0):
            self.loop_end = None

        return self

    @model_validator(mode="after")
    def _crop_one_way(self) -> "Video":
        """Cut to a shape or by margins, never both: the shape, if any."""

        if self.crop_ratio:
            self.crop = VideoCrop(0, 0, 0, 0)

        return self

    @model_validator(mode="before")
    @classmethod
    def _migrate_legacy_fields(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        if "playback_state" not in data:
            legacy_state = _playback_state_from_legacy(data)
            if legacy_state is not None:
                data["playback_state"] = legacy_state
        data.pop("is_paused", None)
        data.pop("is_stopped", None)
        if "end_action" not in data and "repeat_mode" in data:
            data["end_action"] = data.pop("repeat_mode")
        else:
            data.pop("repeat_mode", None)
        if "end_action" in data:
            data["end_action"] = migrate_end_action(data["end_action"])

        migrate_aspect(data, "aspect_mode")

        if "audio_selection" not in data:
            legacy_audio = _audio_selection_from_legacy(data)

            if legacy_audio is not None:
                data["audio_selection"] = legacy_audio

        for legacy_audio_key in (
            "audio_track_mode",
            "audio_track_id",
            "audio_language",
        ):
            data.pop(legacy_audio_key, None)

        return data

    @property
    def volume_limit(self) -> float:
        """Its maximum as a volume: 1.0 for 100%."""

        return self.volume_max / VOLUME_PERCENT

    @property
    def played_volume(self) -> float:
        """Its volume as it plays: held to its maximum."""

        return min(self.volume, self.volume_limit)

    @property
    def is_paused(self) -> bool:
        return self.playback_state != VideoInitialState.PLAYING

    @property
    def is_stopped(self) -> bool:
        return self.playback_state == VideoInitialState.STOPPED

    @property
    def uri_name(self) -> str:
        if isinstance(self.uri, Path):
            return file_name_of(self.uri)

        return str(self.uri)

    @property
    def is_local_file(self) -> bool:
        return isinstance(self.uri, Path) and self.uri.is_absolute()

    @property
    def is_http_url(self) -> bool:
        return is_http_url(self.uri)


def is_http_url(uri: object) -> TypeGuard[str]:
    """A link to resolve: one of the web, not a file or a stream such as
    RTSP that the player opens itself."""

    return isinstance(uri, str) and uri.startswith("http")


class VideoBlockMime(BaseModel):
    id: str
    video: Video

    # the playlist keeps these apart from the video, and another player
    # would get the video without them
    bookmarks: list[Bookmark] = Field(default_factory=list)
