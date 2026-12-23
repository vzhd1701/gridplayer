"""Where each setting is shown: the settings index and every page in it.

A setting is named here by its key and defined in gridplayer.params.settings_fields,
the way a menu names its actions in gridplayer.params.menu. A Slot is a place the
dialog fills itself, for what isn't a setting.

The Playlist and Video pages are the Playlist window's first two pages too.
"""

from collections.abc import Callable
from functools import partial

from gridplayer.params.settings_fields.general import tray_text
from gridplayer.params.settings_fields.kinds import (
    Group,
    Indented,
    Note,
    Page,
    Row,
    Section,
    Slot,
)
from gridplayer.params.sponsorblock import CATEGORY_COLORS, category_setting
from gridplayer.utils.qt import translate

SPONSORBLOCK_URL = "https://sponsor.ajay.app/"

PLAYLIST_PAGE = (
    Section(
        translate("SettingsDialog", "Saving / Restoring"),
        "playlist/save_all_settings",
        "playlist/unsaved_changes",
        "playlist/save_window",
        "playlist/save_position",
        "playlist/save_state",
        "playlist/save_paths_relative",
    ),
    Section(
        translate("SettingsDialog", "Playback"),
        "playlist/pause_minimized",
        "playlist/bookmarks_shared",
    ),
    Section(
        translate("SettingsDialog", "Single Mode"),
        "playlist/pause_background_videos",
        "playlist/single_mode_strip",
        "playlist/single_mode_strip_side",
        "playlist/single_mode_crop",
    ),
    Section(
        translate("SettingsDialog", "Step Sizes"),
        "playlist/seek_step_short",
        "playlist/seek_step_medium",
        "playlist/seek_step_long",
        "playlist/zoom_step",
        "playlist/zoom_proportional",
    ),
    Section(
        translate("SettingsDialog", "Folder Navigation"),
        "playlist/folder_skip_hidden",
        "playlist/folder_max_entries",
        "playlist/shuffle_avoid_open",
    ),
    Section(
        translate("SettingsDialog", "Sync"),
        "playlist/seek_sync_mode",
        "playlist/view_sync",
        "playlist/pause_sync",
        "playlist/rate_sync",
    ),
    Section(
        translate("SettingsDialog", "Input"),
        "playlist/disable_mouse_click_events",
        "playlist/disable_mouse_wheel_events",
    ),
    Section(
        translate("SettingsDialog", "Overlay"),
        "playlist/overlay_show",
        Indented("playlist/overlay_delayed"),
        Indented("playlist/overlay_delay"),
        Indented("playlist/overlay_timeout"),
        Indented("playlist/overlay_keep_pointed"),
        "playlist/overlay_fade",
        "playlist/overlay_on_load",
        "playlist/overlay_on_keys",
    ),
    Section(
        translate("SettingsDialog", "Overlay look"),
        "playlist/overlay_parts",
        "playlist/overlay_opacity",
        "playlist/show_overlay_border",
        "playlist/overlay_line",
        "playlist/overlay_marks",
        Indented("playlist/overlay_marks_shown"),
        "playlist/show_grid_lines",
    ),
    Section(
        translate("SettingsDialog", "Grid"),
        "playlist/shuffle_on_load",
        "playlist/grid_mode",
        "playlist/grid_size",
        "playlist/grid_fit",
        "playlist/grid_match_shapes",
        "playlist/grid_crop",
        "playlist/grid_reorder",
        "playlist/grid_rows",
        "playlist/grid_cols",
        "playlist/grid_preallocate",
        "playlist/grid_link",
        "playlist/grid_line_snap",
        "playlist/tile_snaps",
        "playlist/tile_overlap",
        "playlist/tile_resize",
        "playlist/tile_crop",
        "playlist/tile_pull",
        "playlist/tile_animate",
        "playlist/tile_auto_lock",
        "playlist/tile_ask_arrange",
        "playlist/background",
        Indented("playlist/background_color"),
        Indented("playlist/background_title_bar_theme"),
    ),
    Section(
        translate("SettingsDialog", "Drag-n-Drop"),
        "playlist/drop_action_internal",
        "playlist/drop_action_external",
        "playlist/add_mode",
        "playlist/warn_many_cells",
    ),
    Section(
        translate("SettingsDialog", "Lists"),
        "playlist/list_view",
        "playlist/list_thumbnails",
        "playlist/list_get_info",
        "playlist/list_update",
    ),
)

VIDEO_PAGE = (
    Section(
        translate("SettingsDialog", "Overlay"),
        "video_defaults/color",
    ),
    Section(
        translate("SettingsDialog", "Audio"),
        "video_defaults/audio_track_mode",
        Indented("video_defaults/audio_languages"),
        "video_defaults/external_audio_autodiscover",
        "video_defaults/audio_mode",
        "video_defaults/volume",
        "video_defaults/volume_max",
        "video_defaults/muted",
        "video_defaults/audio_levelling",
        "video_defaults/night_mode",
        "video_defaults/equalizer",
    ),
    Section(
        translate("SettingsDialog", "Video"),
        "video_defaults/scale",
        "video_defaults/zoom_to_cursor",
        "video_defaults/picture_scaling",
        "video_defaults/cell_view_mode",
        "video_defaults/aspect_ratio",
        "video_defaults/crop_ratio",
        Indented("video_defaults/crop"),
        "video_defaults/anchor",
        "video_defaults/shift_past_edges",
        "video_defaults/transform",
        "video_defaults/deinterlace",
        Indented("video_defaults/deinterlace_mode"),
    ),
    Section(
        translate("SettingsDialog", "Playback"),
        "video_defaults/end_action",
        "video_defaults/picture_time",
        "video_defaults/dir_recursive",
        "video_defaults/folder_kinds",
        "video_defaults/list_end_action",
        "video_defaults/list_fail_action",
        Indented("video_defaults/list_fail_wait"),
        "video_defaults/random_loop",
        "video_defaults/initial_state",
        "video_defaults/rate",
    ),
    Section(
        translate("SettingsDialog", "Streaming Videos"),
        "video_defaults/stream_quality",
        Indented("video_defaults/quality_adapt_delay"),
        "video_defaults/network_retry_mode",
        Indented("video_defaults/network_retry_times"),
        "video_defaults/auto_reload_timer",
    ),
    Section(
        translate("SettingsDialog", "Subtitles"),
        "video_defaults/subtitle_track_mode",
        Indented("video_defaults/subtitle_languages"),
        "video_defaults/subtitle_encoding",
        "video_defaults/external_subtitle_autodiscover",
    ),
    Section(
        translate("SettingsDialog", "Subtitle Look"),
        Note(
            translate(
                "SettingsDialog",
                "Applies to text subtitles. ASS and SSA subtitles keep their own"
                " style, except the position.",
            )
        ),
        "video_defaults/subtitle_size",
        "video_defaults/subtitle_margin",
        "video_defaults/subtitle_color",
        "video_defaults/subtitle_font",
        "video_defaults/subtitle_bold",
    ),
    Section(
        translate("SettingsDialog", "Subtitle Effects"),
        "video_defaults/subtitle_outline",
        Indented("video_defaults/subtitle_outline_color"),
        "video_defaults/subtitle_shadow",
        Indented("video_defaults/subtitle_shadow_color"),
        "video_defaults/subtitle_background",
        Indented("video_defaults/subtitle_background_color"),
    ),
)

# in the Settings dialog as the defaults, and in the Playlist window as
# the playlist's own
PLAYLIST = Page(
    "playlist",
    translate("SettingsDialog", "Playlist"),
    *PLAYLIST_PAGE,
    icon="page-playlist",
)
VIDEO = Page(
    "video",
    translate("SettingsDialog", "New Videos"),
    *VIDEO_PAGE,
    icon="page-video",
)

PAGES = (
    Group(
        translate("SettingsDialog", "General"),
        Page(
            "player",
            translate("SettingsDialog", "Player"),
            Section(
                translate("SettingsDialog", "General"),
                "player/color_scheme",
                "player/one_instance",
                "player/stay_on_top",
                "player/start_maximized",
                "player/start_fullscreen",
                "player/inhibit_screensaver",
                "player/media_keys_background",
                "player/video_title_in_window",
            ),
            Section(
                translate("SettingsDialog", "File Operations"),
                "player/delete_mode",
                "player/ask_before_delete",
            ),
            Section(
                tray_text(
                    translate("SettingsDialog", "Tray"),
                    #: section title; macOS only, where the tray icon sits in the menu
                    #: bar at the top of the screen
                    translate("SettingsDialog", "Menu bar"),
                ),
                "player/tray_icon",
                Indented(
                    "player/minimize_to_tray",
                    "player/close_to_tray",
                    "player/hide_taskbar",
                    "player/tray_stop_video",
                ),
            ),
            Section(
                translate("SettingsDialog", "History"),
                "player/recent_list_enabled",
                Indented("player/recent_list_max_size"),
                "player/reopen_last_playlist",
            ),
            Section(
                translate("SettingsDialog", "Updates"),
                "player/update_check",
                Indented("player/update_check_interval", "player/update_check_dev"),
                Slot("update_check_now"),
            ),
            Section(
                translate("SettingsDialog", "Timeouts"),
                "player/video_init_timeout",
                "misc/mouse_hide",
                Indented("misc/mouse_hide_timeout"),
            ),
            Section(
                translate("SettingsDialog", "Memory"),
                "player/list_max_mb",
            ),
            Section(
                translate("SettingsDialog", "Cache"),
                "cache/mode",
                "cache/max_mb",
                Slot("cache_clear", label=translate("SettingsDialog", "Used")),
            ),
            Section(
                translate("SettingsDialog", "Screenshots"),
                "screenshots/dir",
                Row("screenshots/filename_template", Slot("screenshot_template_help")),
                "screenshots/format",
                Indented("screenshots/jpg_quality"),
            ),
            icon="page-player",
        ),
        Page(
            "shortcuts",
            translate("SettingsDialog", "Shortcuts"),
            "player/keymap",
            scroll=False,
            icon="page-shortcuts",
        ),
        Page(
            "language",
            translate("SettingsDialog", "Language"),
            "player/language",
            Note(
                translate(
                    "SettingsDialog",
                    '<p>If you have a handful of free time and a desire to support this project, please <a href="https://crowdin.com/project/gridplayer">help with the translation</a>. No coding skills or special software is required!</p><p><a href="https://github.com/vzhd1701/gridplayer#translations">Full list of translators</a></p>',
                )
            ),
            scroll=False,
            icon="page-language",
        ),
    ),
    Group(
        translate("SettingsDialog", "Defaults"),
        PLAYLIST,
        VIDEO,
    ),
    Group(
        translate("SettingsDialog", "Streaming"),
        Page(
            "resolution",
            translate("SettingsDialog", "Link Resolution"),
            Section(
                translate("SettingsDialog", "Resolvers"),
                "streaming/hls_via_streamlink",
                "streaming/resolver_priority",
            ),
            Section(
                translate("SettingsDialog", "Resolver priority patterns"),
                "streaming/resolver_patterns",
            ),
            scroll=False,
            icon="page-resolution",
        ),
        Page(
            "ytdlp",
            "yt-dlp",
            Slot("ytdlp_in_use", wide=True),
            Slot("ytdlp_bundled", wide=True),
            Section(
                translate("SettingsDialog", "Updates"),
                "streaming/ytdlp_channel",
                "streaming/ytdlp_update",
                Indented("streaming/ytdlp_update_interval"),
            ),
            Section(
                "YouTube",
                "streaming/js_runtime_path",
                Slot("youtube_test"),
            ),
            icon="page-ytdlp",
        ),
        Page(
            "sponsorblock",
            "SponsorBlock",
            "sponsorblock/enabled",
            Section(
                translate("SettingsDialog", "Categories"),
                *(category_setting(category) for category in CATEGORY_COLORS),
            ),
            note=translate(
                "SettingsDialog",
                '<p>Every YouTube video you play is checked on SponsorBlock, where viewers mark sponsors, self-promotion and similar segments. Only a short prefix of a hash of the video\'s ID is sent.</p><p>Segments from <a href="{URL}">SponsorBlock</a>, under CC BY-NC-SA 4.0.</p>',
            ).format(URL=SPONSORBLOCK_URL),
            icon="page-sponsorblock",
        ),
        Page(
            "cookies",
            translate("SettingsDialog", "Cookies"),
            "cookies/enabled",
            "cookies/allow_update",
            Section(
                translate("SettingsDialog", "From browser"),
                Slot("browser_cookies", under_card=True),
            ),
            Section(
                translate("SettingsDialog", "Stored cookies"),
                Slot("cookies_list", fills=True),
                Note(
                    translate(
                        "SettingsDialog",
                        "Cookies are login credentials. Anyone with access to this"
                        " computer can read them.",
                    )
                ),
            ),
            scroll=False,
            icon="page-cookies",
        ),
        Page(
            "network",
            translate("SettingsDialog", "Network"),
            Section(
                translate("SettingsDialog", "Proxy"),
                "network/proxy_mode",
                Indented("network/proxy_url"),
            ),
            Section(
                translate("SettingsDialog", "Connection"),
                "network/timeout",
                "network/buffering_timeout",
                "network/user_agent",
                "network/force_ipv4",
                Slot("network_test"),
            ),
            Section(
                translate("SettingsDialog", "Security"),
                "network/verify_tls",
                "network/allow_http_in_playlists",
            ),
            icon="page-network",
            note=translate(
                "SettingsDialog",
                "These settings apply to http and https links. Other links,"
                " such as rtsp and rtmp, are opened by the player itself,"
                " and only the user agent and the buffering timeout apply to them.",
            ),
        ),
    ),
    Group(
        translate("SettingsDialog", "Advanced"),
        Page(
            "decoder",
            translate("SettingsDialog", "Video Decoder"),
            Section(
                translate("SettingsDialog", "Video Decoder"),
                "player/video_driver",
                Indented("player/video_driver_players"),
                Indented(Row("player/mpv_output", Slot("mpv_output_help"))),
                Indented("player/mpv_picture_quality"),
                Indented("player/mpv_cpu_decoding"),
                Indented("player/mpv_direct_rendering"),
                Indented("player/mpv_skip_frames"),
                Indented("player/mpv_seek_precision"),
                "player/display_server",
                Slot("driver_notice", under_card=True),
            ),
            Section(
                translate(
                    "SettingsDialog",
                    'VLC Options [<a href="https://wiki.videolan.org/VLC_command-line_help/">reference</a>]',
                ),
                "misc/vlc_options",
            ),
            Section(
                translate("SettingsDialog", "Experimental"),
                Row(
                    Slot("mpv_conf_open", before_field=True),
                    Slot("mpv_conf_check", before_field=True),
                    "player/mpv_conf",
                ),
                "player/reload_after_gpu_reset",
                "internal/fake_overlay_invisibility",
                "internal/force_native_drag_events",
                "internal/hw_crop_border_offset",
                "internal/gl_line_fix",
            ),
            icon="page-decoder",
        ),
        Page(
            "logging",
            translate("SettingsDialog", "Logging"),
            Section(
                translate("SettingsDialog", "Log file"),
                "logging/log_limit",
                Indented("logging/log_limit_size", "logging/log_limit_backups"),
            ),
            Section(
                translate("SettingsDialog", "Logging levels"),
                "logging/log_level",
                "logging/log_level_vlc",
                "logging/log_level_mpv",
            ),
            icon="page-logging",
        ),
    ),
)


def register(page: Page, *, after: str) -> Callable[[], None]:
    """One more page, a plugin's: after the one named by its id, in the same
    group."""

    if any(p.id == page.id for group in PAGES for p in group.pages):
        raise ValueError(f"There is a page {page.id!r} already")

    for group in PAGES:
        for index, other in enumerate(group.pages, 1):
            if other.id == after:
                before = group.pages
                group.pages = (*before[:index], page, *before[index:])
                return partial(setattr, group, "pages", before)

    raise ValueError(f"No page {after!r} to put {page.id!r} after")
