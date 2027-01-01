import json
import logging
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Annotated, Any, NoReturn
from uuid import UUID

from pydantic import (
    BaseModel,
    Field,
    PrivateAttr,
    ValidationError,
    model_validator,
)
from pydantic_extra_types.color import Color

from gridplayer.models import setting_defaults
from gridplayer.models.audio_effects import Levelling
from gridplayer.models.audio_selection import AudioExternal
from gridplayer.models.bookmark import Bookmark
from gridplayer.models.file_bookmarks import FileBookmarks
from gridplayer.models.grid_state import GridState
from gridplayer.models.linked_items import linked_items
from gridplayer.models.media_list import ListItem, MediaList, uri_key
from gridplayer.models.overlay_marks import OverlayMarks
from gridplayer.models.overlay_parts import OverlayParts
from gridplayer.models.overlay_rules import overlay_from_legacy
from gridplayer.models.read_what_fits import LeftOut, read_what_fits
from gridplayer.models.subtitle_selection import SubtitleExternal
from gridplayer.models.tile_snaps import TileSnaps
from gridplayer.models.video import Video, migrate_aspect, migrate_end_action
from gridplayer.models.video_uri import parse_uri, relativize_uri
from gridplayer.models.videos_read_with import videos_read_with
from gridplayer.params.settings_bindings import GRID_STATE_ATTR, VIDEO_DEFAULT_ATTRS
from gridplayer.params.static import (
    MAX_RATE,
    MAX_SCALE,
    MIN_RATE,
    MIN_SCALE,
    AddMode,
    AudioChannelMode,
    AudioTrackMode,
    Background,
    DropAction,
    FolderKinds,
    ListEndAction,
    ListFailAction,
    ListUpdate,
    ListView,
    NetworkRetryMode,
    OverlayShow,
    PictureScaling,
    SeekSyncMode,
    StripMode,
    StripSide,
    SubtitleOutline,
    SubtitleTrackMode,
    TileOverlap,
    TilePull,
    UnsavedChangesMode,
    VideoAnchor,
    VideoCellViewMode,
    VideoCrop,
    VideoDeinterlace,
    VideoDeinterlaceMode,
    VideoEndAction,
    VideoInitialState,
    VideoTransform,
    WindowState,
)

logger = logging.getLogger(__name__)

FORMAT_ID = "gridplayer-playlist"
FORMAT_VERSION = 1

VideosList = list[Video]


class UnsupportedPlaylistVersion(ValueError):
    def __init__(self, version: int) -> None:
        self.version = version
        super().__init__(f"Playlist format version {version} is not supported")


def _invalid_playlist() -> NoReturn:
    raise ValueError("Playlist format is not valid")


class Snapshot(BaseModel):
    grid_state: GridState
    videos: VideosList


class PlaylistVideoDefaults(BaseModel):
    cell_view_mode: VideoCellViewMode | None = None
    aspect_ratio: str | None = None
    transform: VideoTransform | None = None
    deinterlace: VideoDeinterlace | None = None
    deinterlace_mode: VideoDeinterlaceMode | None = None
    end_action: VideoEndAction | None = None
    picture_time: int | None = None
    play_time: int | None = None
    dir_recursive: bool | None = None
    folder_kinds: FolderKinds | None = None
    list_end_action: ListEndAction | None = None
    list_fail_action: ListFailAction | None = None
    list_fail_wait: int | None = None
    audio_mode: AudioChannelMode | None = None
    audio_track_mode: AudioTrackMode | None = None
    audio_languages: str | None = None
    external_audio_autodiscover: bool | None = None
    # New Videos' Subtitles
    subtitle_track_mode: SubtitleTrackMode | None = None
    subtitle_languages: str | None = None
    subtitle_encoding: str | None = None
    external_subtitle_autodiscover: bool | None = None
    # ...Subtitle Look
    subtitle_size: int | None = None
    subtitle_margin: int | None = None
    subtitle_color: str | None = None
    subtitle_font: str | None = None
    subtitle_bold: bool | None = None
    # ...and Subtitle Effects
    subtitle_outline: SubtitleOutline | None = None
    subtitle_outline_color: str | None = None
    subtitle_shadow: bool | None = None
    subtitle_shadow_color: str | None = None
    subtitle_background: bool | None = None
    subtitle_background_color: str | None = None

    random_loop: bool | None = None
    muted: bool | None = None
    initial_state: VideoInitialState | None = None
    rate: Annotated[float, Field(ge=MIN_RATE, le=MAX_RATE)] | None = None
    scale: Annotated[float, Field(ge=MIN_SCALE, le=MAX_SCALE)] | None = None
    zoom_to_cursor: bool | None = None
    picture_scaling: PictureScaling | None = None
    volume: float | None = None
    volume_max: int | None = None
    audio_levelling: Levelling | None = None
    night_mode: bool | None = None
    equalizer: str | None = None
    color: Color | None = None
    crop: VideoCrop | None = None
    crop_ratio: str | None = None
    anchor: VideoAnchor | None = None
    shift_past_edges: bool | None = None
    stream_quality: str | None = None
    quality_adapt_delay: int | None = None
    network_retry_mode: NetworkRetryMode | None = None
    network_retry_times: int | None = None
    auto_reload_timer: int | None = None

    @model_validator(mode="before")
    @classmethod
    def _migrate_paused_default(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        paused = data.pop("paused", None)
        if paused is not None and "initial_state" not in data:
            data["initial_state"] = (
                VideoInitialState.PAUSED if paused else VideoInitialState.PLAYING
            )
        if "end_action" not in data and "repeat" in data:
            data["end_action"] = data.pop("repeat")
        else:
            data.pop("repeat", None)
        if "end_action" in data:
            data["end_action"] = migrate_end_action(data["end_action"])
        migrate_aspect(data, "aspect")
        return data


class Playlist(BaseModel):
    grid_state: GridState = Field(default_factory=GridState)
    window_state: WindowState | None = None
    videos: VideosList | None = None
    snapshots: dict[int, Snapshot] | None = None
    bookmarks: list[FileBookmarks] | None = None
    lists: list[MediaList] | None = None
    seek_sync_mode: SeekSyncMode | None = None
    view_sync: bool | None = None
    pause_sync: bool | None = None
    rate_sync: bool | None = None
    bookmarks_shared: bool | None = None
    seek_step_short: float | None = None
    seek_step_medium: float | None = None
    seek_step_long: float | None = None
    zoom_step: int | None = None
    zoom_proportional: bool | None = None
    folder_skip_hidden: bool | None = None
    folder_max_entries: int | None = None
    shuffle_avoid_open: bool | None = None
    shuffle_on_load: bool | None = None
    disable_mouse_click_events: bool | None = None
    disable_mouse_wheel_events: bool | None = None
    pause_background_videos: bool | None = None
    single_mode_strip: StripMode | None = None
    single_mode_strip_side: StripSide | None = None
    single_mode_crop: int | None = None
    pause_minimized: bool | None = None
    show_overlay_border: bool | None = None
    show_grid_lines: bool | None = None
    grid_line_snap: bool | None = None
    tile_snaps: TileSnaps | None = None
    tile_overlap: TileOverlap | None = None
    tile_pull: TilePull | None = None
    tile_animate: bool | None = None
    tile_auto_lock: bool | None = None
    tile_ask_arrange: bool | None = None
    background: Background | None = None
    background_color: str | None = None
    background_title_bar_theme: bool | None = None
    overlay_show: OverlayShow | None = None
    overlay_delayed: bool | None = None
    overlay_delay: float | None = None
    overlay_timeout: int | None = None
    overlay_keep_pointed: bool | None = None
    overlay_fade: bool | None = None
    overlay_on_load: bool | None = None
    overlay_on_keys: bool | None = None
    overlay_line: bool | None = None
    overlay_marks: bool | None = None
    overlay_marks_shown: OverlayMarks | None = None
    overlay_opacity: int | None = None
    overlay_parts: OverlayParts | None = None
    unsaved_changes: UnsavedChangesMode | None = None
    save_window: bool | None = None
    save_position: bool | None = None
    save_state: bool | None = None
    save_paths_relative: bool | None = None
    save_all_settings: bool | None = None
    drop_action_internal: DropAction | None = None
    drop_action_external: DropAction | None = None
    add_mode: AddMode | None = None
    warn_many_cells: bool | None = None
    list_view: ListView | None = None
    list_thumbnails: bool | None = None
    list_get_info: bool | None = None
    list_update: ListUpdate | None = None
    video_defaults: PlaylistVideoDefaults = Field(default_factory=PlaylistVideoDefaults)

    _left_out: tuple[str, ...] = PrivateAttr(default=())

    @property
    def left_out(self) -> tuple[str, ...]:
        """What of the file read couldn't be, and is gone from it once saved."""

        return self._left_out

    @model_validator(mode="before")
    @classmethod
    def _migrate_legacy_mouse_flags(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data

        if "disable_click_pause" in data and "disable_mouse_click_events" not in data:
            data["disable_mouse_click_events"] = data.pop("disable_click_pause")
        else:
            data.pop("disable_click_pause", None)

        if "disable_wheel_seek" in data and "disable_mouse_wheel_events" not in data:
            data["disable_mouse_wheel_events"] = data.pop("disable_wheel_seek")
        else:
            data.pop("disable_wheel_seek", None)

        return data

    @model_validator(mode="before")
    @classmethod
    def _migrate_legacy_overlay(cls, data: Any) -> Any:
        """Disable overlay and Hide overlay after timeout, now Show
        overlay's Never and Always (see Settings._migrate_overlay_show)."""

        if not isinstance(data, dict):
            return data

        settings = overlay_from_legacy(
            data.pop("disable_overlay", None),
            data.pop("overlay_hide_on_timeout", None),
        )

        if "overlay_show" not in data:
            for name, value in settings.items():
                data.setdefault(name, value)

        return data

    @model_validator(mode="before")
    @classmethod
    def _migrate_legacy_track_changes(cls, data: Any) -> Any:
        """Legacy bool "warn about unsaved changes" flag → close mode enum."""
        if not isinstance(data, dict):
            return data

        if "track_changes" not in data:
            return data

        legacy_flag = data.pop("track_changes")

        if "unsaved_changes" not in data:
            if legacy_flag is False:
                data["unsaved_changes"] = UnsavedChangesMode.DISCARD
            elif legacy_flag is True:
                data["unsaved_changes"] = UnsavedChangesMode.ASK

        return data

    @classmethod
    def read(cls, filename: Path | str) -> "Playlist":
        playlist_txt = Path(filename).read_text(encoding="utf-8-sig")
        return cls.parse(playlist_txt, base_dir=_playlist_base_dir(filename))

    @classmethod
    def parse(cls, playlist_txt: str, base_dir: Path | None = None) -> "Playlist":
        text = playlist_txt.lstrip("\ufeff")
        stripped = text.lstrip()
        if stripped.startswith("{"):
            return cls._parse_json(stripped, base_dir)
        return cls._parse_legacy(text, base_dir)

    def save(self, filename: Path) -> None:
        Path(filename).write_text(
            self.dumps(base_dir=_playlist_base_dir(filename)), encoding="utf-8"
        )

    def dumps(self, base_dir: Path | None = None) -> str:
        relative = base_dir is not None and self._effective_flag(
            "save_paths_relative", "playlist/save_paths_relative"
        )
        params = self._params_data(base_dir, relative)
        snapshots = params.pop("snapshots", None)

        videos = []
        for video in self.videos or []:
            data = self._video_data(video)
            data["uri"] = _dump_uri(video.uri, relative, base_dir)
            _dump_dir_root(data, relative, base_dir)
            _dump_file_positions(data, relative, base_dir)
            _dump_external_files(
                data, "external_audio", video.external_audio, relative, base_dir
            )
            _dump_file_selection(data, "audio_selection", relative, base_dir)
            _dump_external_files(
                data,
                "external_subtitles",
                video.external_subtitles,
                relative,
                base_dir,
            )
            _dump_file_selection(data, "subtitle_selection", relative, base_dir)
            videos.append(data)

        bookmarks = [
            _file_bookmarks_data(entry, relative, base_dir)
            for entry in self.bookmarks or []
            if entry.bookmarks
        ]

        lists = [
            _media_list_data(media_list, relative, base_dir)
            for media_list in self.lists_as_saved()
        ]

        doc: dict[str, Any] = {
            "format": FORMAT_ID,
            "version": FORMAT_VERSION,
        }
        if params:
            doc["settings"] = params
        if videos:
            doc["videos"] = videos
        if bookmarks:
            doc["bookmarks"] = bookmarks
        if lists:
            doc["lists"] = lists
        if snapshots:
            doc["snapshots"] = snapshots

        return json.dumps(doc, ensure_ascii=False, indent=2) + "\n"

    def lists_as_saved(self) -> list[MediaList]:
        """The lists as the playlist keeps them: a linked one with only what
        was done to it and the items its cells play, read again from its
        source as the playlist opens."""

        playing = _playing_on_lists(self.videos or [])

        return [
            media_list.model_copy(
                update={
                    "items": linked_items(
                        media_list, playing.get(media_list.id, frozenset())
                    )
                }
            )
            if media_list.is_linked and media_list.source is not None
            else media_list
            for media_list in self.lists or []
        ]

    @classmethod
    def _parse_json(cls, playlist_txt: str, base_dir: Path | None) -> "Playlist":
        try:
            doc = json.loads(playlist_txt)
        except json.JSONDecodeError as e:
            raise ValueError("Playlist format is not valid") from e

        if not isinstance(doc, dict) or doc.get("format") != FORMAT_ID:
            _invalid_playlist()

        # Omitted version is JSON v1, not "whatever FORMAT_VERSION is now".
        version = doc.get("version", 1)
        if isinstance(version, bool) or not isinstance(version, int) or version < 1:
            _invalid_playlist()
        if version > FORMAT_VERSION:
            raise UnsupportedPlaylistVersion(version)

        settings = doc.get("settings")
        if settings is None:
            settings = {}
        if not isinstance(settings, dict):
            _invalid_playlist()

        payload = dict(settings)
        payload.pop("videos", None)
        payload.pop("snapshots", None)
        payload.pop("bookmarks", None)
        payload.pop("lists", None)
        left_out = LeftOut()
        payload["lists"] = _parse_json_lists(doc.get("lists"), base_dir, left_out)
        payload["bookmarks"] = _parse_json_bookmarks(
            doc.get("bookmarks"), base_dir, left_out
        )

        playlist = _playlist(payload, left_out)
        with videos_read_with(_own_video_defaults(playlist)):
            playlist.videos = cls._parse_json_videos(
                doc.get("videos"),
                base_dir,
                {str(ml.id): ml for ml in playlist.lists or []},
                left_out,
            )
            playlist.snapshots = _snapshots(doc.get("snapshots"), left_out)
        playlist._left_out = tuple(left_out)
        _resolve_snapshot_uris(playlist.snapshots, base_dir)
        return playlist

    @classmethod
    def _parse_json_videos(
        cls, videos_in: Any, base_dir: Path | None, lists: dict, left_out: LeftOut
    ) -> list[Video]:
        if videos_in is None:
            return []
        if not isinstance(videos_in, list):
            _invalid_playlist()

        videos = []
        for index, video_args in enumerate(videos_in):
            if not isinstance(video_args, dict):
                left_out.add(f"videos.{index}", "not an object")
                continue

            uri = video_args.get("uri")
            try:
                video_args = dict(video_args)
                if uri is not None:
                    video_args["uri"] = _parsed_video_uri(video_args, base_dir)
                _resolve_dir_root(video_args, base_dir)
                _resolve_file_positions(video_args, base_dir)
                _resolve_external_files(video_args, "external_audio", base_dir)
                _resolve_file_selection(video_args, "audio_selection", base_dir)
                _resolve_external_files(video_args, "external_subtitles", base_dir)
                _resolve_file_selection(video_args, "subtitle_selection", base_dir)
                videos.append(_video_on_its_list(video_args, lists, left_out))
            except (TypeError, ValidationError, ValueError) as e:
                _say_video_left_out(uri, video_args, left_out, e)

        return videos

    @classmethod
    def _parse_legacy(cls, playlist_txt: str, base_dir: Path | None) -> "Playlist":
        playlist_in = [pl.strip() for pl in playlist_txt.splitlines() if pl.strip()]

        if not playlist_in or playlist_in[0] != "#GRIDPLAYER":
            raise ValueError("Playlist format is not valid")

        left_out = LeftOut()
        params = cls._parse_params(playlist_in)
        snapshots = params.pop("snapshots", None)
        playlist = _playlist(params, left_out)
        with videos_read_with(_own_video_defaults(playlist)):
            playlist.videos = cls._parse_videos(playlist_in, base_dir, left_out)
            playlist.snapshots = _snapshots(snapshots, left_out)
        playlist._left_out = tuple(left_out)
        _resolve_snapshot_uris(playlist.snapshots, base_dir)

        return playlist

    @classmethod
    def _parse_params(cls, playlist_in: list[str]) -> dict:
        params = next((c[3:] for c in playlist_in if c.startswith("#P:")), "{}")
        params = json.loads(params)
        if not isinstance(params, dict):
            _invalid_playlist()
        return params

    @classmethod
    def _parse_videos(
        cls, playlist_in: list[str], base_dir: Path | None, left_out: LeftOut
    ) -> list[Video]:
        videos = []
        video_params = _parse_video_params(playlist_in)

        for idx, uri in enumerate(_parse_video_paths(playlist_in)):
            video_args = video_params.get(idx, {})
            if not isinstance(video_args, dict):
                left_out.add(f"videos.{idx}", "not an object")
                video_args = {}

            video_args["uri"] = parse_uri(uri, base_dir)
            _resolve_dir_root(video_args, base_dir)
            _resolve_external_files(video_args, "external_audio", base_dir)
            _resolve_file_selection(video_args, "audio_selection", base_dir)
            _resolve_external_files(video_args, "external_subtitles", base_dir)
            _resolve_file_selection(video_args, "subtitle_selection", base_dir)

            try:
                videos.append(_video(video_args, left_out))
            except ValidationError as e:
                _say_video_left_out(uri, video_args, left_out, e)

        return videos

    def _effective_flag(self, attr: str, settings_key: str) -> bool:
        value = getattr(self, attr)
        if value is None:
            return setting_defaults.stored(settings_key)
        return value

    def _params_data(
        self, base_dir: Path | None = None, relative: bool = False
    ) -> dict:
        # videos are a top-level array, and so are the bookmarks and the
        # lists: not written out here only to be thrown away, a channel list
        # taking a tenth of a second
        data = self.model_dump(
            mode="json", exclude_none=True, exclude={"videos", "bookmarks", "lists"}
        )

        if not self._effective_flag("save_window", "playlist/save_window"):
            data.pop("window_state", None)
        if not data.get("snapshots"):
            data.pop("snapshots", None)
        if not data.get("video_defaults"):
            data.pop("video_defaults", None)

        if data.get("snapshots"):
            _relativize_snapshot_uris(data["snapshots"], relative, base_dir)

        grid = self._grid_state_data()
        if grid is None:
            data.pop("grid_state", None)
        else:
            data["grid_state"] = grid

        return data

    def _grid_state_data(self) -> dict | None:
        state = self.grid_state
        data = state.model_dump(mode="json", exclude_none=True)

        # Inherited keys are omitted: the next load takes them from global settings.
        for attr in GRID_STATE_ATTR.values():
            if attr not in state.model_fields_set:
                data.pop(attr, None)
        if not state.cells:
            data.pop("cells", None)
        if not state.video_order:
            data.pop("video_order", None)
        for listed in (
            "sizes",
            "tiles",
            "locked_tiles",
            "locked_homes",
            "col_weights",
            "row_weights",
            "line_weights",
        ):
            if not data.get(listed):
                data.pop(listed, None)

        return data or None

    def _video_data(self, video: Video) -> dict:
        data = video.model_dump(mode="json", exclude_none=True)

        if not self._effective_flag("save_position", "playlist/save_position"):
            data.pop("current_position", None)
            data.pop("file_positions", None)
        if not self._effective_flag("save_state", "playlist/save_state"):
            data.pop("playback_state", None)

        return data


def _say_video_left_out(
    uri: Any, video_args: dict, left_out: LeftOut, reason: Exception
) -> None:
    file = video_args.get("uri")

    # gone, or on a drive not there now: nothing wrong with the playlist
    if isinstance(file, Path) and not file.exists():
        logger.error(f"Failed to add video '{uri}'")
        logger.debug(reason)
    else:
        left_out.add(str(uri), reason)


def _parse_video_params(playlist_in: list[str]) -> dict[int, Any]:
    video_param_lines = (c for c in playlist_in if c.startswith("#V"))

    video_params = {}
    for vp in video_param_lines:
        v_idx, v_params = vp[2:].split(":", maxsplit=1)

        video_params[int(v_idx)] = json.loads(v_params)

    return video_params


def _parse_video_paths(playlist_in: list[str]) -> list[str]:
    return [line for line in playlist_in if line and not line.startswith("#")]


def _playlist_base_dir(filename: Path | str) -> Path:
    return Path(filename).absolute().parent


def _file_bookmarks_data(
    entry: FileBookmarks, relative: bool, base_dir: Path | None
) -> dict:
    """A file's bookmarks, its path written the way the videos' are."""

    data = entry.model_dump(mode="json", exclude_none=True)
    data["uri"] = _dump_uri(entry.uri, relative, base_dir)

    return data


def saved_list_bytes(media_list: MediaList, sample: int = 200) -> int:
    """About how much a list kept whole makes a playlist's file bigger:
    some of its items written out, spread over it, as many times over as
    it has. Writing out a channel list whole takes a second."""

    items = media_list.items

    if not items:
        return 0

    picked = items[:: max(1, len(items) // sample)][:sample]

    def written(some: Sequence[ListItem]) -> int:
        kept = media_list.model_copy(update={"is_linked": False, "items": some})
        return len(Playlist(lists=[kept]).dumps().encode("utf-8"))

    per_item = (written(picked) - written(())) / len(picked)

    return int(per_item * len(items))


def _playing_on_lists(videos: Iterable[Video]) -> dict[UUID, set[str]]:
    """The files and links the cells play, by uri_key, by the lists they
    play them from."""

    playing = {}

    for video in videos:
        if video.list_id is not None:
            playing.setdefault(video.list_id, set()).add(uri_key(video.uri))

    return playing


def _parsed_video_uri(video_args: dict, base_dir: Path | None) -> Path | str:
    """A video's file or link; for a cell waiting for a folder to be read,
    the folder by its path as text, as it waits for it."""

    uri = parse_uri(video_args["uri"], base_dir)

    if video_args.get("read_as_list") and isinstance(uri, Path) and not uri.is_file():
        return str(uri)

    return uri


def _playlist(payload: dict, left_out: LeftOut) -> Playlist:
    """All of it but the videos, and the snapshots of them: what those lack
    is as this has it for new videos."""

    if isinstance(payload.get("grid_state"), dict):
        payload["grid_state"] = _grid_state(payload["grid_state"], left_out)

    return read_what_fits(Playlist, payload, left_out)


def _own_video_defaults(playlist: Playlist) -> dict:
    values = {
        key: getattr(playlist.video_defaults, attr)
        for key, attr in VIDEO_DEFAULT_ATTRS.items()
    }
    return {key: value for key, value in values.items() if value is not None}


def _snapshots(snapshots_in: Any, left_out: LeftOut) -> dict[int, Snapshot] | None:
    if snapshots_in is None:
        return None

    if not isinstance(snapshots_in, dict):
        left_out.add("snapshots", "not an object")
        return None

    snapshots = {}
    for number, snapshot in snapshots_in.items():
        name = f"snapshots.{number}"
        try:
            snapshots[int(number)] = _snapshot(snapshot, left_out, name)
        except (KeyError, TypeError, ValueError) as e:
            left_out.add(name, e)
    return snapshots


def _snapshot(snapshot: dict, left_out: LeftOut, name: str) -> Snapshot:
    """Of all its videos or not at all: it goes only with a playlist of the
    same ones, known by their ids."""

    return Snapshot(
        grid_state=_grid_state(snapshot["grid_state"], left_out, name),
        videos=[
            _video(video, left_out, f"{name}.videos.{index}", needed=("uri", "id"))
            for index, video in enumerate(snapshot["videos"])
        ],
    )


def _grid_state(state: dict, left_out: LeftOut, name: str = "") -> GridState:
    """A field with one thing wrong goes whole: its lists go by place, or
    together, and are of no use with one item out."""

    name = f"{name}.grid_state".lstrip(".")
    return read_what_fits(GridState, state, left_out, name, is_whole=True)


def _video(
    video_args: dict,
    left_out: LeftOut,
    name: str | None = None,
    needed: tuple[str, ...] = ("uri",),
) -> Video:
    """The video, what else of it can't be read at its default: it plays
    the same."""

    if name is None:
        name = str(video_args.get("uri"))
    return read_what_fits(Video, dict(video_args), left_out, name, needed)


def _video_on_its_list(video_args: dict, lists: dict, left_out: LeftOut) -> Video:
    """The video; for a cell that plays a list, even where the file it was
    on is gone, for the cell to go on along the list from there.

    A file is gone for the day more often than for good, its drive not
    plugged in, and a cell playing a list has the rest of the list to go
    on with; one playing a file of its own has nothing else, and goes.
    Which item is next is the cell's to find: a linked list has only the
    items cells play until it is read again.
    """

    try:
        return _video(video_args, left_out)
    except ValidationError:
        uri = video_args.get("uri")

        if not isinstance(uri, Path) or str(video_args.get("list_id")) not in lists:
            raise

        logger.warning(f"Not found, going on along its list: {uri}")

    # checked as any other but for being there
    video = _video({**video_args, "uri": str(uri)}, left_out)
    video.uri = uri

    return video


def _media_list_data(
    media_list: MediaList, relative: bool, base_dir: Path | None
) -> dict:
    """A list, the paths on it written the way the videos' are."""

    data = _without_defaults(
        media_list.model_dump(mode="json", exclude_none=True),
        is_linked=False,
        is_reversed=False,
        removed_names=[],
    )

    data["items"] = [
        _item_data(item, item_data, relative, base_dir)
        for item, item_data in zip(media_list.items, data["items"], strict=True)
    ]

    if media_list.removed:
        data["removed"] = [
            _dump_uri(uri, relative, base_dir) for uri in media_list.removed
        ]
    else:
        data.pop("removed", None)

    if media_list.source is not None:
        data["source"]["location"] = _dump_uri(
            media_list.source.location, relative, base_dir
        )

    return data


def _item_data(
    item: ListItem, item_data: dict, relative: bool, base_dir: Path | None
) -> dict:
    data = _without_defaults(
        {**item_data, "uri": _dump_uri(item.uri, relative, base_dir)},
        is_added=False,
        is_renamed=False,
    )

    if "details" in data:
        data["details"] = _without_defaults(data["details"], is_published_exact=False)

    return data


def _without_defaults(data: dict, **defaults: object) -> dict:
    """What is said only where it is not the usual, as most items are."""

    return {
        key: value
        for key, value in data.items()
        if key not in defaults or value != defaults[key]
    }


def _parse_json_lists(
    lists_in: Any, base_dir: Path | None, left_out: LeftOut
) -> list[MediaList]:
    """The lists, any that make no sense left out, and so are their items.

    No reason to turn the whole playlist down: the cells play their files
    the same without them.
    """

    if lists_in is None:
        return []

    if not isinstance(lists_in, list):
        left_out.add("lists", "not a list")
        return []

    lists = []

    for index, list_args in enumerate(lists_in):
        name = f"lists.{index}"
        if not isinstance(list_args, dict):
            left_out.add(name, "not an object")
            continue

        try:
            list_args = dict(list_args)
            items = list_args.get("items")
            if isinstance(items, list):
                list_args["items"] = [_resolved_item(item, base_dir) for item in items]
            removed = list_args.get("removed")
            if isinstance(removed, list):
                list_args["removed"] = [
                    parse_uri(uri, base_dir) if isinstance(uri, str) else uri
                    for uri in removed
                ]
            source = list_args.get("source")
            if isinstance(source, dict) and isinstance(source.get("location"), str):
                list_args["source"] = {
                    **source,
                    "location": parse_uri(source["location"], base_dir),
                }
            media_list = MediaList(**list_args)
        except (TypeError, ValidationError, ValueError) as e:
            left_out.add(name, e)
            continue

        lists.append(media_list)
        # the list leaves out those that make no sense itself
        if isinstance(items, list) and len(media_list.items) < len(items):
            left_out.add(f"{name}.items", "not all of them")

    return lists


def _resolved_item(item: Any, base_dir: Path | None) -> Any:
    if isinstance(item, dict) and isinstance(item.get("uri"), str):
        return {**item, "uri": parse_uri(item["uri"], base_dir)}

    return item


def _parse_json_bookmarks(
    entries_in: Any, base_dir: Path | None, left_out: LeftOut
) -> list:
    """The files' bookmarks, any that make no sense left out.

    They are no reason to turn the whole playlist down: its videos play the
    same without them.
    """

    if entries_in is None:
        return []

    if not isinstance(entries_in, list):
        left_out.add("bookmarks", "not a list")
        return []

    entries = []

    for index, entry_args in enumerate(entries_in):
        name = f"bookmarks.{index}"
        if not isinstance(entry_args, dict):
            left_out.add(name, "not an object")
            continue

        uri = entry_args.get("uri")

        try:
            entry_args = dict(entry_args)
            if isinstance(uri, str):
                entry_args["uri"] = parse_uri(uri, base_dir)
            if isinstance(entry_args.get("bookmarks"), list):
                entry_args["bookmarks"] = _bookmarks(
                    entry_args["bookmarks"], left_out, name
                )
            entries.append(FileBookmarks(**entry_args))
        except (TypeError, ValidationError, ValueError) as e:
            left_out.add(name, e)

    return entries


def _bookmarks(bookmarks_in: list, left_out: LeftOut, name: str) -> list[Bookmark]:
    bookmarks = []
    for index, bookmark in enumerate(bookmarks_in):
        try:
            bookmarks.append(Bookmark.model_validate(bookmark))
        except ValidationError as e:
            left_out.add(f"{name}.bookmarks.{index}", e)
    return bookmarks


def _dump_external_files(
    video_data: dict,
    key: str,
    files: Sequence[Path],
    relative: bool,
    base_dir: Path | None,
) -> None:
    """Write files kept beside a video the way the video itself is written.

    They sit next to it, so a playlist that travels with the videos has to
    carry them the same way or they would be looked for where they are not.
    The same for the audio files and for the subtitle ones, which differ
    only in the key they are written under.
    """

    if not files:
        video_data.pop(key, None)
        return

    video_data[key] = [_dump_uri(file_path, relative, base_dir) for file_path in files]


def _dump_dir_root(video_data: dict, relative: bool, base_dir: Path | None) -> None:
    """Write the folder a video steps through the way the video is written."""

    dir_root = video_data.get("dir_root")

    if dir_root is not None:
        video_data["dir_root"] = _dump_uri(dir_root, relative, base_dir)


def _resolve_dir_root(video_args: dict, base_dir: Path | None) -> None:
    dir_root = video_args.get("dir_root")

    if isinstance(dir_root, str):
        video_args["dir_root"] = parse_uri(dir_root, base_dir)


def _dump_file_positions(
    video_data: dict, relative: bool, base_dir: Path | None
) -> None:
    """Write the files a cell left somewhere the way the video is written."""

    positions = video_data.pop("file_positions", None)

    if positions:
        video_data["file_positions"] = {
            _dump_uri(uri, relative, base_dir): position
            for uri, position in positions.items()
        }


def _resolve_file_positions(video_args: dict, base_dir: Path | None) -> None:
    positions = video_args.get("file_positions")

    if isinstance(positions, dict):
        video_args["file_positions"] = {
            parse_uri(uri, base_dir): position for uri, position in positions.items()
        }


def _dump_file_selection(
    video_data: dict, key: str, relative: bool, base_dir: Path | None
) -> None:
    """Write a chosen file the same way the list it came from is written."""

    selection = video_data.get(key)

    if not isinstance(selection, dict) or selection.get("kind") != "external":
        return

    selection["file"] = _dump_uri(selection["file"], relative, base_dir)


def _resolve_file_selection(video_args: dict, key: str, base_dir: Path | None) -> None:
    selection = video_args.get(key)

    if not isinstance(selection, dict) or selection.get("kind") != "external":
        return

    # what is no path is for the video to turn down, as below
    if isinstance(selection.get("file"), str):
        selection["file"] = parse_uri(selection["file"], base_dir)


def _resolve_external_files(video_args: dict, key: str, base_dir: Path | None) -> None:
    files = video_args.get(key)

    if not files or not isinstance(files, list):
        return

    video_args[key] = [
        parse_uri(file_path, base_dir) if isinstance(file_path, str) else file_path
        for file_path in files
    ]


def _dump_uri(uri: Path | str, relative: bool, base_dir: Path | None) -> str:
    if isinstance(uri, str) and "://" in uri:
        return uri
    if relative and base_dir is not None and Path(uri).is_absolute():
        return relativize_uri(uri, base_dir)
    return str(uri)


def _resolve_snapshot_uris(
    snapshots: dict[int, Snapshot] | None, base_dir: Path | None
) -> None:
    # JSON file URIs stay str; parse_uri so they match video Path URIs.
    if not snapshots:
        return

    for snapshot in snapshots.values():
        for video in snapshot.videos:
            if isinstance(video.uri, str):
                video.uri = parse_uri(video.uri, base_dir)

            if video.dir_root is not None:
                video.dir_root = Path(parse_uri(str(video.dir_root), base_dir))

            video.file_positions = {
                parse_uri(str(uri), base_dir): position
                for uri, position in video.file_positions.items()
            }

            if video.external_audio:
                video.external_audio = [
                    Path(parse_uri(str(file_path), base_dir))
                    for file_path in video.external_audio
                ]

            if video.external_subtitles:
                video.external_subtitles = [
                    Path(parse_uri(str(file_path), base_dir))
                    for file_path in video.external_subtitles
                ]

            selection = video.audio_selection

            if isinstance(selection, AudioExternal):
                video.audio_selection = selection.model_copy(
                    update={"file": Path(parse_uri(str(selection.file), base_dir))}
                )

            subtitles = video.subtitle_selection

            if isinstance(subtitles, SubtitleExternal):
                video.subtitle_selection = subtitles.model_copy(
                    update={"file": Path(parse_uri(str(subtitles.file), base_dir))}
                )


def _relativize_snapshot_uris(
    snapshots: dict[Any, Any], relative: bool, base_dir: Path | None
) -> None:
    for snapshot in snapshots.values():
        for video in snapshot.get("videos") or []:
            uri = video.get("uri")
            if uri is not None:
                video["uri"] = _dump_uri(uri, relative, base_dir)

            _dump_dir_root(video, relative, base_dir)
            _dump_file_positions(video, relative, base_dir)

            _dump_external_files(
                video,
                "external_audio",
                video.get("external_audio") or [],
                relative,
                base_dir,
            )
            _dump_file_selection(video, "audio_selection", relative, base_dir)
            _dump_external_files(
                video,
                "external_subtitles",
                video.get("external_subtitles") or [],
                relative,
                base_dir,
            )
            _dump_file_selection(video, "subtitle_selection", relative, base_dir)
