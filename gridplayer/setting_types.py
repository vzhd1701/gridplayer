"""The type of each setting by its name, for the type checker.

Made from the defaults of settings.py by `just typing-settings`: not to be edited
by hand. A plugin's settings aren't here, and are Any.
"""

from typing import Any, Literal, overload

from gridplayer.models.audio_effects import Levelling
from gridplayer.models.browser_cookie_source import BrowserCookieSource
from gridplayer.models.grid_templates import OwnGridTemplates
from gridplayer.models.keymap_overrides import KeymapOverrides
from gridplayer.models.overlay_marks import OverlayMarks
from gridplayer.models.overlay_parts import OverlayParts
from gridplayer.models.recent_list import (
    RecentListPlaylists,
    RecentListVideos,
)
from gridplayer.models.resolver_patterns import ResolverPatterns
from gridplayer.models.tile_snaps import TileSnaps
from gridplayer.params.static import (
    AddMode,
    AudioChannelMode,
    AudioTrackMode,
    Background,
    CacheMode,
    ColorScheme,
    DeleteMode,
    DisplayServer,
    DropAction,
    FolderKinds,
    GLLineFix,
    GridMode,
    HWCropBorderOffset,
    ListEndAction,
    ListFailAction,
    ListUpdate,
    ListView,
    MpvCpuDecoding,
    MpvOutput,
    MpvPictureQuality,
    NetworkRetryMode,
    OverlayShow,
    PictureScaling,
    ProxyMode,
    ScreenshotFormat,
    SeekPrecision,
    SeekSyncMode,
    StripMode,
    StripSide,
    SubtitleOutline,
    SubtitleTrackMode,
    TileOverlap,
    TilePull,
    TileResize,
    UnsavedChangesMode,
    UpdateInterval,
    VideoAnchor,
    VideoCellViewMode,
    VideoCrop,
    VideoDeinterlace,
    VideoDeinterlaceMode,
    VideoDriver,
    VideoEndAction,
    VideoInitialState,
    VideoTransform,
    YtdlpChannel,
)

_AddMode = Literal["playlist/add_mode"]
_AudioChannelMode = Literal["video_defaults/audio_mode"]
_AudioTrackMode = Literal["video_defaults/audio_track_mode"]
_Background = Literal["playlist/background"]
_BrowserCookieSource = Literal["cookies/browser_source"]
_CacheMode = Literal["cache/mode"]
_ColorScheme = Literal["player/color_scheme"]
_DeleteMode = Literal["player/delete_mode"]
_DisplayServer = Literal["player/display_server"]
_DropAction = Literal[
    "playlist/drop_action_external",
    "playlist/drop_action_internal",
]
_FolderKinds = Literal["video_defaults/folder_kinds"]
_GLLineFix = Literal["internal/gl_line_fix"]
_GridMode = Literal["playlist/grid_mode"]
_HWCropBorderOffset = Literal["internal/hw_crop_border_offset"]
_KeymapOverrides = Literal["player/keymap"]
_Levelling = Literal["video_defaults/audio_levelling"]
_ListEndAction = Literal["video_defaults/list_end_action"]
_ListFailAction = Literal["video_defaults/list_fail_action"]
_ListUpdate = Literal["playlist/list_update"]
_ListView = Literal["playlist/list_view"]
_MpvCpuDecoding = Literal["player/mpv_cpu_decoding"]
_MpvOutput = Literal["player/mpv_output"]
_MpvPictureQuality = Literal["player/mpv_picture_quality"]
_NetworkRetryMode = Literal["video_defaults/network_retry_mode"]
_OverlayMarks = Literal["playlist/overlay_marks_shown"]
_OverlayParts = Literal["playlist/overlay_parts"]
_OverlayShow = Literal["playlist/overlay_show"]
_OwnGridTemplates = Literal["player/grid_templates"]
_PictureScaling = Literal["video_defaults/picture_scaling"]
_ProxyMode = Literal["network/proxy_mode"]
_RecentListPlaylists = Literal["recent_list_playlists"]
_RecentListVideos = Literal["recent_list_videos"]
_ResolverPatterns = Literal["streaming/resolver_patterns"]
_ScreenshotFormat = Literal["screenshots/format"]
_SeekPrecision = Literal["player/mpv_seek_precision"]
_SeekSyncMode = Literal["playlist/seek_sync_mode"]
_StripMode = Literal["playlist/single_mode_strip"]
_StripSide = Literal["playlist/single_mode_strip_side"]
_SubtitleOutline = Literal["video_defaults/subtitle_outline"]
_SubtitleTrackMode = Literal["video_defaults/subtitle_track_mode"]
_TileOverlap = Literal["playlist/tile_overlap"]
_TilePull = Literal["playlist/tile_pull"]
_TileResize = Literal["playlist/tile_resize"]
_TileSnaps = Literal["playlist/tile_snaps"]
_UnsavedChangesMode = Literal["playlist/unsaved_changes"]
_UpdateInterval = Literal[
    "player/update_check_interval",
    "streaming/ytdlp_update_interval",
]
_VideoAnchor = Literal["video_defaults/anchor"]
_VideoCellViewMode = Literal["video_defaults/cell_view_mode"]
_VideoCrop = Literal["video_defaults/crop"]
_VideoDeinterlace = Literal["video_defaults/deinterlace"]
_VideoDeinterlaceMode = Literal["video_defaults/deinterlace_mode"]
_VideoDriver = Literal["player/video_driver"]
_VideoEndAction = Literal["video_defaults/end_action"]
_VideoInitialState = Literal["video_defaults/initial_state"]
_VideoTransform = Literal["video_defaults/transform"]
_YtdlpChannel = Literal["streaming/ytdlp_channel"]
_Bool = Literal[
    "cookies/allow_update",
    "cookies/enabled",
    "internal/fake_overlay_invisibility",
    "internal/force_native_drag_events",
    "logging/log_limit",
    "misc/mouse_hide",
    "network/allow_http_in_playlists",
    "network/force_ipv4",
    "network/verify_tls",
    "player/ask_before_delete",
    "player/close_to_tray",
    "player/equalizer_bands_shown",
    "player/hide_taskbar",
    "player/inhibit_screensaver",
    "player/media_keys_background",
    "player/minimize_to_tray",
    "player/mpv_conf",
    "player/mpv_direct_rendering",
    "player/mpv_skip_frames",
    "player/one_instance",
    "player/recent_list_enabled",
    "player/reload_after_gpu_reset",
    "player/reopen_last_playlist",
    "player/start_fullscreen",
    "player/start_maximized",
    "player/stay_on_top",
    "player/tray_icon",
    "player/tray_note_shown",
    "player/tray_stop_video",
    "player/update_check",
    "player/update_check_dev",
    "player/video_title_in_window",
    "playlist/background_title_bar_theme",
    "playlist/bookmarks_shared",
    "playlist/disable_mouse_click_events",
    "playlist/disable_mouse_wheel_events",
    "playlist/folder_skip_hidden",
    "playlist/grid_fit",
    "playlist/grid_line_snap",
    "playlist/grid_link",
    "playlist/grid_match_shapes",
    "playlist/grid_preallocate",
    "playlist/grid_reorder",
    "playlist/list_get_info",
    "playlist/list_thumbnails",
    "playlist/overlay_delayed",
    "playlist/overlay_fade",
    "playlist/overlay_keep_pointed",
    "playlist/overlay_line",
    "playlist/overlay_marks",
    "playlist/overlay_on_keys",
    "playlist/overlay_on_load",
    "playlist/pause_background_videos",
    "playlist/pause_minimized",
    "playlist/pause_sync",
    "playlist/rate_sync",
    "playlist/save_all_settings",
    "playlist/save_paths_relative",
    "playlist/save_position",
    "playlist/save_state",
    "playlist/save_window",
    "playlist/show_grid_lines",
    "playlist/show_overlay_border",
    "playlist/shuffle_avoid_open",
    "playlist/shuffle_on_load",
    "playlist/tile_animate",
    "playlist/tile_ask_arrange",
    "playlist/tile_auto_lock",
    "playlist/view_sync",
    "playlist/warn_many_cells",
    "playlist/zoom_proportional",
    "streaming/hls_via_streamlink",
    "streaming/ytdlp_update",
    "video_defaults/dir_recursive",
    "video_defaults/external_audio_autodiscover",
    "video_defaults/external_subtitle_autodiscover",
    "video_defaults/muted",
    "video_defaults/night_mode",
    "video_defaults/random_loop",
    "video_defaults/shift_past_edges",
    "video_defaults/subtitle_background",
    "video_defaults/subtitle_bold",
    "video_defaults/subtitle_shadow",
    "video_defaults/zoom_to_cursor",
]
_Float = Literal[
    "player/update_last_check",
    "playlist/overlay_delay",
    "playlist/seek_step_long",
    "playlist/seek_step_medium",
    "playlist/seek_step_short",
    "streaming/ytdlp_update_last_check",
    "video_defaults/rate",
    "video_defaults/scale",
    "video_defaults/volume",
]
_Int = Literal[
    "cache/max_mb",
    "logging/log_level",
    "logging/log_level_mpv",
    "logging/log_level_vlc",
    "logging/log_limit_backups",
    "logging/log_limit_size",
    "misc/mouse_hide_timeout",
    "network/buffering_timeout",
    "network/timeout",
    "player/list_max_mb",
    "player/recent_list_max_size",
    "player/video_driver_players",
    "player/video_init_timeout",
    "playlist/folder_max_entries",
    "playlist/grid_cols",
    "playlist/grid_crop",
    "playlist/grid_rows",
    "playlist/grid_size",
    "playlist/overlay_opacity",
    "playlist/overlay_timeout",
    "playlist/single_mode_crop",
    "playlist/tile_crop",
    "playlist/zoom_step",
    "screenshots/jpg_quality",
    "video_defaults/auto_reload_timer",
    "video_defaults/list_fail_wait",
    "video_defaults/network_retry_times",
    "video_defaults/picture_time",
    "video_defaults/play_time",
    "video_defaults/quality_adapt_delay",
    "video_defaults/subtitle_margin",
    "video_defaults/subtitle_size",
    "video_defaults/volume_max",
]
_Str = Literal[
    "last_playlist",
    "misc/vlc_options",
    "network/proxy_url",
    "network/user_agent",
    "player/language",
    "player/update_skipped",
    "playlist/background_color",
    "screenshots/dir",
    "screenshots/filename_template",
    "streaming/js_runtime_path",
    "streaming/resolver_priority",
    "video_defaults/aspect_ratio",
    "video_defaults/audio_languages",
    "video_defaults/color",
    "video_defaults/crop_ratio",
    "video_defaults/equalizer",
    "video_defaults/stream_quality",
    "video_defaults/subtitle_background_color",
    "video_defaults/subtitle_color",
    "video_defaults/subtitle_encoding",
    "video_defaults/subtitle_font",
    "video_defaults/subtitle_languages",
    "video_defaults/subtitle_outline_color",
    "video_defaults/subtitle_shadow_color",
]


class SettingReader:
    """What gives settings by their names."""

    @overload
    def get(self, setting: _AddMode) -> AddMode: ...
    @overload
    def get(self, setting: _AudioChannelMode) -> AudioChannelMode: ...
    @overload
    def get(self, setting: _AudioTrackMode) -> AudioTrackMode: ...
    @overload
    def get(self, setting: _Background) -> Background: ...
    @overload
    def get(self, setting: _BrowserCookieSource) -> BrowserCookieSource: ...
    @overload
    def get(self, setting: _CacheMode) -> CacheMode: ...
    @overload
    def get(self, setting: _ColorScheme) -> ColorScheme: ...
    @overload
    def get(self, setting: _DeleteMode) -> DeleteMode: ...
    @overload
    def get(self, setting: _DisplayServer) -> DisplayServer: ...
    @overload
    def get(self, setting: _DropAction) -> DropAction: ...
    @overload
    def get(self, setting: _FolderKinds) -> FolderKinds: ...
    @overload
    def get(self, setting: _GLLineFix) -> GLLineFix: ...
    @overload
    def get(self, setting: _GridMode) -> GridMode: ...
    @overload
    def get(self, setting: _HWCropBorderOffset) -> HWCropBorderOffset: ...
    @overload
    def get(self, setting: _KeymapOverrides) -> KeymapOverrides: ...
    @overload
    def get(self, setting: _Levelling) -> Levelling: ...
    @overload
    def get(self, setting: _ListEndAction) -> ListEndAction: ...
    @overload
    def get(self, setting: _ListFailAction) -> ListFailAction: ...
    @overload
    def get(self, setting: _ListUpdate) -> ListUpdate: ...
    @overload
    def get(self, setting: _ListView) -> ListView: ...
    @overload
    def get(self, setting: _MpvCpuDecoding) -> MpvCpuDecoding: ...
    @overload
    def get(self, setting: _MpvOutput) -> MpvOutput: ...
    @overload
    def get(self, setting: _MpvPictureQuality) -> MpvPictureQuality: ...
    @overload
    def get(self, setting: _NetworkRetryMode) -> NetworkRetryMode: ...
    @overload
    def get(self, setting: _OverlayMarks) -> OverlayMarks: ...
    @overload
    def get(self, setting: _OverlayParts) -> OverlayParts: ...
    @overload
    def get(self, setting: _OverlayShow) -> OverlayShow: ...
    @overload
    def get(self, setting: _OwnGridTemplates) -> OwnGridTemplates: ...
    @overload
    def get(self, setting: _PictureScaling) -> PictureScaling: ...
    @overload
    def get(self, setting: _ProxyMode) -> ProxyMode: ...
    @overload
    def get(self, setting: _RecentListPlaylists) -> RecentListPlaylists: ...
    @overload
    def get(self, setting: _RecentListVideos) -> RecentListVideos: ...
    @overload
    def get(self, setting: _ResolverPatterns) -> ResolverPatterns: ...
    @overload
    def get(self, setting: _ScreenshotFormat) -> ScreenshotFormat: ...
    @overload
    def get(self, setting: _SeekPrecision) -> SeekPrecision: ...
    @overload
    def get(self, setting: _SeekSyncMode) -> SeekSyncMode: ...
    @overload
    def get(self, setting: _StripMode) -> StripMode: ...
    @overload
    def get(self, setting: _StripSide) -> StripSide: ...
    @overload
    def get(self, setting: _SubtitleOutline) -> SubtitleOutline: ...
    @overload
    def get(self, setting: _SubtitleTrackMode) -> SubtitleTrackMode: ...
    @overload
    def get(self, setting: _TileOverlap) -> TileOverlap: ...
    @overload
    def get(self, setting: _TilePull) -> TilePull: ...
    @overload
    def get(self, setting: _TileResize) -> TileResize: ...
    @overload
    def get(self, setting: _TileSnaps) -> TileSnaps: ...
    @overload
    def get(self, setting: _UnsavedChangesMode) -> UnsavedChangesMode: ...
    @overload
    def get(self, setting: _UpdateInterval) -> UpdateInterval: ...
    @overload
    def get(self, setting: _VideoAnchor) -> VideoAnchor: ...
    @overload
    def get(self, setting: _VideoCellViewMode) -> VideoCellViewMode: ...
    @overload
    def get(self, setting: _VideoCrop) -> VideoCrop: ...
    @overload
    def get(self, setting: _VideoDeinterlace) -> VideoDeinterlace: ...
    @overload
    def get(self, setting: _VideoDeinterlaceMode) -> VideoDeinterlaceMode: ...
    @overload
    def get(self, setting: _VideoDriver) -> VideoDriver: ...
    @overload
    def get(self, setting: _VideoEndAction) -> VideoEndAction: ...
    @overload
    def get(self, setting: _VideoInitialState) -> VideoInitialState: ...
    @overload
    def get(self, setting: _VideoTransform) -> VideoTransform: ...
    @overload
    def get(self, setting: _YtdlpChannel) -> YtdlpChannel: ...
    @overload
    def get(self, setting: _Bool) -> bool: ...
    @overload
    def get(self, setting: _Float) -> float: ...
    @overload
    def get(self, setting: _Int) -> int: ...
    @overload
    def get(self, setting: _Str) -> str: ...
    @overload
    def get(self, setting: str) -> Any: ...
    def get(self, setting: str) -> Any:
        return self._value(setting)

    def _value(self, setting: str) -> Any:
        raise NotImplementedError
