import json
import logging
import os
import threading
from collections.abc import Callable, Mapping
from contextlib import suppress
from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field
from PyQt6.QtCore import QSettings

from gridplayer.models.audio_effects import EQ_OFF, Levelling
from gridplayer.models.browser_cookie_source import BrowserCookieSource
from gridplayer.models.grid_templates import OwnGridTemplates
from gridplayer.models.keymap_overrides import KeymapOverrides
from gridplayer.models.overlay_marks import OverlayMarks
from gridplayer.models.overlay_parts import OverlayParts
from gridplayer.models.overlay_rules import overlay_from_legacy
from gridplayer.models.recent_list import (
    RecentList,
    RecentListPlaylists,
    RecentListVideos,
)
from gridplayer.models.resolver_patterns import ResolverPatterns
from gridplayer.models.tile_snaps import TileSnaps
from gridplayer.params import env
from gridplayer.params.action_ids import action_id_of, old_name_of
from gridplayer.params.gestures import (
    GESTURE_DROP_SWITCH,
    GESTURE_PAN,
    GESTURE_ZOOM_SELECT,
)
from gridplayer.params.languages import get_system_language
from gridplayer.params.static import (
    LEGACY_VIEW_MODES,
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
    OverlayMark,
    OverlayShow,
    PictureScaling,
    ProxyMode,
    ScreenshotFormat,
    SeekPrecision,
    SeekSyncMode,
    SponsorBlockMode,
    StripMode,
    StripSide,
    SubtitleOutline,
    SubtitleTrackMode,
    TileOverlap,
    TilePull,
    TileResize,
    TileSnap,
    UnsavedChangesMode,
    UpdateInterval,
    URLResolver,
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
from gridplayer.params.subtitle_encodings import DEFAULT_ENCODING
from gridplayer.utils.app_dir import get_app_data_dir
from gridplayer.utils.log_config import DISABLED

SETTINGS = None


_default_settings = {
    "player/video_driver": VideoDriver.MPV_HW,
    "player/video_driver_players": 4,
    "player/mpv_skip_frames": False,
    "player/mpv_cpu_decoding": MpvCpuDecoding.AUTO,
    "player/mpv_picture_quality": MpvPictureQuality.AUTO,
    "player/mpv_conf": False,
    "player/reload_after_gpu_reset": False,
    "player/mpv_direct_rendering": True,
    "player/mpv_seek_precision": SeekPrecision.EXACT,
    "player/mpv_output": MpvOutput.READBACK,
    "player/display_server": DisplayServer.AUTO,
    "player/video_init_timeout": 120,
    "player/inhibit_screensaver": True,
    "player/media_keys_background": True,
    # a video shown alone named in the window's title, as mpv does
    "player/video_title_in_window": True,
    "player/delete_mode": DeleteMode.TRASH,
    "player/ask_before_delete": True,
    "player/one_instance": True,
    "player/stay_on_top": False,
    "player/start_maximized": False,
    "player/start_fullscreen": False,
    # the icon in the tray (the menu bar on macOS), and what goes there
    "player/tray_icon": False,
    "player/minimize_to_tray": False,
    "player/close_to_tray": False,
    "player/hide_taskbar": False,
    "player/tray_stop_video": False,
    # the note that the player is still running, shown the first time it
    # is closed to the tray
    "player/tray_note_shown": False,
    "player/equalizer_bands_shown": False,
    "player/language": get_system_language(),
    "player/color_scheme": ColorScheme.SYSTEM,
    "player/keymap": KeymapOverrides({}),
    # the Fixed Grid templates of one's own, saved from the menu
    "player/grid_templates": OwnGridTemplates(),
    "player/recent_list_enabled": True,
    "player/recent_list_max_size": 10,
    "player/reopen_last_playlist": False,
    # asking GitHub whether a newer version is out: only if asked to
    "player/update_check": False,
    "player/update_check_interval": UpdateInterval.WEEKLY,
    "player/update_check_dev": False,
    # when GitHub last answered, in seconds since the epoch
    "player/update_last_check": 0.0,
    # the version the user said not to be told of again
    "player/update_skipped": "",
    "player/list_max_mb": 512,
    # empty means the screenshots folder in the app data folder, worked out
    # when a screenshot is taken so it follows a portable or moved data dir
    "screenshots/dir": "",
    # in the style of mpv screenshot-template, see gridplayer.utils.screenshots
    "screenshots/filename_template": "%F_%P",
    "screenshots/format": ScreenshotFormat.PNG,
    "screenshots/jpg_quality": 90,
    # thumbnails and the like, kept so they are not downloaded again;
    # see gridplayer.utils.cache
    "cache/mode": CacheMode.DISK,
    "cache/max_mb": 1024,
    "playlist/grid_mode": GridMode.AUTO_ROWS,
    "playlist/grid_fit": True,
    # on Auto, the column count goes by the videos' shapes and the window's
    "playlist/grid_match_shapes": True,
    # in Fit Shapes, the percent of each video its tile may cut off to fill
    # the window
    "playlist/grid_crop": 0,
    # in Fit Shapes, the videos put in the order that shows them biggest,
    # those of like shapes together
    "playlist/grid_reorder": False,
    # on Auto, the lines between a row's videos go across all the rows, else
    # each row's are its own
    "playlist/grid_link": True,
    "playlist/grid_size": 0,
    "playlist/grid_rows": 3,
    "playlist/grid_cols": 3,
    "playlist/grid_preallocate": False,
    # a line between cells being dragged stops where a video fits its cell or
    # the cells on either side are even
    "playlist/grid_line_snap": True,
    # what a tile moved or sized in Free Tiles snaps to: all but the gaps
    "playlist/tile_snaps": TileSnaps(
        frozenset(
            {
                TileSnap.TILE_EDGES,
                TileSnap.TILE_MIDDLES,
                TileSnap.WINDOW_EDGES,
                TileSnap.WINDOW_MIDDLE,
                TileSnap.OLD_PLACE,
                TileSnap.VIDEO_SHAPE,
            }
        )
    ),
    "playlist/tile_overlap": TileOverlap.OFF,
    # in Free Tiles, the tiles scaled together to fill the window as it is
    # resized, or kept as big as they were made
    "playlist/tile_resize": TileResize.FIT,
    # in Mosaic, and Free Tiles' Arrange, how much of each picture may be
    # cut to fill the room, in percent
    "playlist/tile_crop": 20,
    # in Mosaic, a tile moved lands against the window's edge it is let go
    # of near, leaving no strip too thin for the others
    "playlist/tile_pull": TilePull.NEAR,
    # in Mosaic, the others slide to their places around a tile moved or
    # sized, not jump there
    "playlist/tile_animate": True,
    # in Mosaic, a tile moved by hand is locked once let go of (one sized
    # by hand is, whatever this says)
    "playlist/tile_auto_lock": False,
    # in Free Tiles and Mosaic, asked before all the tiles are arranged
    # anew to make room for new videos, where that loses tiles placed by
    # hand, or for the tiles Make Room moves
    "playlist/tile_ask_arrange": True,
    # what is behind the videos, around and between the cells and on those
    # with no picture: the colour scheme's, or the colour below
    "playlist/background": Background.THEME,
    "playlist/background_color": "#000000",
    # on Windows 11, the title bar in the theme's colour, not that one
    "playlist/background_title_bar_theme": False,
    "playlist/save_paths_relative": False,
    # every setting written into the playlist, not only those it changes
    "playlist/save_all_settings": False,
    "playlist/save_position": False,
    "playlist/save_state": False,
    "playlist/save_window": False,
    "playlist/seek_sync_mode": SeekSyncMode.DISABLED,
    "playlist/view_sync": False,
    "playlist/pause_sync": False,
    "playlist/rate_sync": False,
    "playlist/bookmarks_shared": True,
    "playlist/seek_step_short": 5.0,
    "playlist/seek_step_medium": 15.0,
    "playlist/seek_step_long": 30.0,
    "playlist/zoom_step": 10,
    "playlist/zoom_proportional": False,
    "playlist/folder_skip_hidden": True,
    "playlist/folder_max_entries": 50000,
    "playlist/shuffle_avoid_open": False,
    "playlist/unsaved_changes": UnsavedChangesMode.ASK,
    "playlist/shuffle_on_load": False,
    "playlist/drop_action_internal": DropAction.INSERT,
    "playlist/drop_action_external": DropAction.INSERT,
    "playlist/add_mode": AddMode.CELL_EACH,
    "playlist/warn_many_cells": True,
    "playlist/list_view": ListView.TITLES,
    "playlist/list_thumbnails": True,
    "playlist/list_get_info": False,
    "playlist/list_update": ListUpdate.ON_LOAD,
    "playlist/disable_mouse_click_events": False,
    "playlist/disable_mouse_wheel_events": False,
    "playlist/pause_background_videos": True,
    # in Single Mode, the other videos in a strip beside the one shown big
    "playlist/single_mode_strip": StripMode.OFF,
    "playlist/single_mode_strip_side": StripSide.AUTO,
    # in Single Mode, the most of the video shown big, as a percentage, cut
    # to fill the window where it is in Fill; more, and it is shown whole
    "playlist/single_mode_crop": 20,
    "playlist/pause_minimized": True,
    "playlist/show_overlay_border": True,
    # the line between two cells shown when the pointer is on it, not only
    # once pressed to move it
    "playlist/show_grid_lines": True,
    "playlist/overlay_show": OverlayShow.POINTER,
    "playlist/overlay_delayed": True,
    # how long the pointer stays on a cell before its overlay shows, in s
    "playlist/overlay_delay": 0.3,
    "playlist/overlay_timeout": 3,
    # not hidden after it while the pointer rests on the controls, until a
    # click
    "playlist/overlay_keep_pointed": True,
    "playlist/overlay_fade": True,
    "playlist/overlay_on_load": False,
    "playlist/overlay_on_keys": True,
    # what stays with the controls gone: a line for where it is, and marks
    # for what is unusual about it
    "playlist/overlay_line": False,
    "playlist/overlay_marks": False,
    # which marks: those that change what is seen or heard, unnoticed
    "playlist/overlay_marks_shown": OverlayMarks(
        frozenset(
            {
                OverlayMark.PAUSED,
                OverlayMark.SOUND_ON,
                OverlayMark.LOUD,
                OverlayMark.ZOOMED,
                OverlayMark.SYNC_OFFSET,
            }
        )
    ),
    # how much of the picture the boxes' fill hides, in percent
    "playlist/overlay_opacity": 70,
    # the parts it shows over a video: all of them
    "playlist/overlay_parts": OverlayParts(),
    "video_defaults/cell_view_mode": VideoCellViewMode.FILL,
    "video_defaults/aspect_ratio": "",
    "video_defaults/transform": VideoTransform.NONE,
    "video_defaults/deinterlace": VideoDeinterlace.AUTO,
    "video_defaults/deinterlace_mode": VideoDeinterlaceMode.AUTO,
    "video_defaults/end_action": VideoEndAction.LOOP_FILE,
    "video_defaults/picture_time": 5,
    "video_defaults/dir_recursive": False,
    "video_defaults/folder_kinds": FolderKinds.SAME,
    "video_defaults/list_end_action": ListEndAction.START_OVER,
    "video_defaults/list_fail_action": ListFailAction.PLAY_NEXT,
    "video_defaults/list_fail_wait": 2,
    "video_defaults/audio_mode": AudioChannelMode.UNSET,
    "video_defaults/audio_track_mode": AudioTrackMode.DEFAULT,
    "video_defaults/audio_languages": "",
    "video_defaults/external_audio_autodiscover": False,
    "video_defaults/subtitle_track_mode": SubtitleTrackMode.DISABLED,
    "video_defaults/subtitle_languages": "",
    "video_defaults/subtitle_encoding": DEFAULT_ENCODING,
    "video_defaults/external_subtitle_autodiscover": False,
    "video_defaults/random_loop": False,
    "video_defaults/muted": True,
    "video_defaults/initial_state": VideoInitialState.PLAYING,
    "video_defaults/rate": 1.0,
    "video_defaults/scale": 1.0,
    "video_defaults/zoom_to_cursor": False,
    "video_defaults/picture_scaling": PictureScaling.SMOOTH,
    "video_defaults/volume": 1.0,
    "video_defaults/volume_max": 100,
    "video_defaults/audio_levelling": Levelling.OFF,
    "video_defaults/night_mode": False,
    "video_defaults/equalizer": EQ_OFF,
    "video_defaults/color": "#ffffff",
    "video_defaults/crop": VideoCrop(0, 0, 0, 0),
    "video_defaults/crop_ratio": "",
    "video_defaults/anchor": VideoAnchor.CENTER,
    "video_defaults/shift_past_edges": False,
    "video_defaults/stream_quality": "best",
    "video_defaults/quality_adapt_delay": 15,
    "video_defaults/network_retry_mode": NetworkRetryMode.TIMES,
    "video_defaults/network_retry_times": 3,
    "video_defaults/auto_reload_timer": 0,
    # how text subtitles look, VLC's own; see models/subtitle_style.py
    "video_defaults/subtitle_font": "",
    "video_defaults/subtitle_size": 100,
    "video_defaults/subtitle_color": "#ffffff",
    "video_defaults/subtitle_bold": False,
    "video_defaults/subtitle_margin": 0,
    "video_defaults/subtitle_outline": SubtitleOutline.NORMAL,
    "video_defaults/subtitle_outline_color": "#000000",
    "video_defaults/subtitle_shadow": True,
    "video_defaults/subtitle_shadow_color": "#000000",
    "video_defaults/subtitle_background": False,
    "video_defaults/subtitle_background_color": "#000000",
    "misc/mouse_hide": True,
    "misc/mouse_hide_timeout": 5,
    "misc/vlc_options": "",
    "logging/log_level": logging.WARNING,
    "logging/log_level_vlc": DISABLED,
    "logging/log_level_mpv": DISABLED,
    "logging/log_limit": False,
    "logging/log_limit_size": 10,
    "logging/log_limit_backups": 1,
    "internal/fake_overlay_invisibility": False,
    "internal/force_native_drag_events": False,
    "internal/hw_crop_border_offset": HWCropBorderOffset.AUTO,
    "internal/gl_line_fix": GLLineFix.AUTO,
    "streaming/hls_via_streamlink": True,
    "streaming/resolver_priority": URLResolver.STREAMLINK,
    "streaming/resolver_patterns": ResolverPatterns([]),
    # empty means look in the usual places, which is most of them.
    # See gridplayer.utils.js_runtime for what those are and why
    "streaming/js_runtime_path": "",
    "streaming/ytdlp_update": False,
    "streaming/ytdlp_update_interval": UpdateInterval.WEEKLY,
    "streaming/ytdlp_channel": YtdlpChannel.STABLE,
    "streaming/ytdlp_update_last_check": 0.0,
    # Off until asked for: every YouTube video played would otherwise be
    # looked up on a server that is neither YouTube nor ours. Only sponsors
    # are skipped out of the box, as in the extension; the plugs and the
    # reminders are only marked. See gridplayer.params.sponsorblock
    "sponsorblock/enabled": False,
    "sponsorblock/sponsor": SponsorBlockMode.SKIP,
    "sponsorblock/selfpromo": SponsorBlockMode.SHOW,
    "sponsorblock/interaction": SponsorBlockMode.SHOW,
    "sponsorblock/intro": SponsorBlockMode.OFF,
    "sponsorblock/outro": SponsorBlockMode.OFF,
    "sponsorblock/preview": SponsorBlockMode.OFF,
    "sponsorblock/hook": SponsorBlockMode.OFF,
    "sponsorblock/filler": SponsorBlockMode.OFF,
    "sponsorblock/music_offtopic": SponsorBlockMode.OFF,
    "sponsorblock/poi_highlight": SponsorBlockMode.SHOW,
    "cookies/enabled": True,
    "cookies/allow_update": True,
    # where the cookies of some sites were last taken from a browser, to
    # take them again as the app starts (see browser_cookies)
    "cookies/browser_source": BrowserCookieSource(),
    "network/proxy_mode": ProxyMode.SYSTEM,
    "network/proxy_url": "",
    # empty means the one built in, which is what every request goes out
    # with unless the user has a reason to say otherwise
    "network/user_agent": "",
    # IPv6 that is advertised but does not work stalls every request until
    # it times out, and nothing here races the two families the way a
    # browser does. Forcing IPv4 is the way out of that.
    "network/force_ipv4": False,
    # zero leaves each library on its own default rather than imposing one
    # number on clients that have thought about it separately
    "network/timeout": 0,
    # a network video playing that stops moving, before it's loaded again
    "network/buffering_timeout": 30,
    "network/verify_tls": True,
    # Streamlink refuses an http link in an https playlist; VLC, mpv and
    # ffmpeg follow it, and some IPTV hosts depend on that
    "network/allow_http_in_playlists": True,
    "recent_list_videos": RecentListVideos(),
    "recent_list_playlists": RecentListPlaylists(),
    # the playlist file open when the player was last closed, empty for none
    "last_playlist": "",
}

# Every package carries libmpv. Without it, from source, VLC stands in.
# Before macOS 12 the package's won't load: VLC there from the start, rather
# than a box saying so at every launch. macOS can't draw another process's
# video.
if env.IS_MACOS_BEFORE_12:
    _default_settings["player/video_driver"] = VideoDriver.VLC_HW_SP

# mpv into a window of its own a cell, the least work for the CPU and the GPU.
# On Linux it takes X11, and Copy works on Wayland too.
if env.IS_WINDOWS:
    _default_settings["player/mpv_output"] = MpvOutput.WINDOW

# macOS has no Direct; Shared reads no frame back, which on a Mac with an
# Intel HD 4600 played 9 videos at 39 fps where Copy did 27
if env.IS_MACOS:
    _default_settings["player/mpv_output"] = MpvOutput.GL


# What the players open at once have in common, read anew each time: each adds
# to the lists, and to what was shown or looked for already, and the cookies
# are one file for all. With the switches that say whether to keep them: one
# turned off in one player is not to be kept by the other
SHARED_SETTINGS = frozenset(
    {
        "recent_list_videos",
        "recent_list_playlists",
        "player/recent_list_enabled",
        "player/recent_list_max_size",
        "last_playlist",
        "player/reopen_last_playlist",
        "player/grid_templates",
        "player/one_instance",
        "player/tray_note_shown",
        "player/update_last_check",
        "player/update_skipped",
        "streaming/ytdlp_update_last_check",
        "cookies/enabled",
        "cookies/allow_update",
        "cookies/browser_source",
    }
)


class _Settings:
    """The settings, saved in a file all the players open at once share.

    QSettings reads the file again whenever it saves to it, and so has what
    another player saved: a setting would change at any moment, telling
    nobody. A player holds them (`hold`): they are as they were when it
    started, but for what it changed itself. VLC's processes, which hold
    nothing, get from the file what their player saved."""

    # each setting as this player has it, once held
    _held: dict[str, Any] | None = None

    # One QSettings for every thread, which isn't made for that: a list is
    # saved and read in a group of its own, and a key read on another thread
    # meanwhile was looked for in there. One thread at a time, then
    _lock = threading.RLock()

    @classmethod
    def hold_for_fork(cls):
        """Linux: a process forked while another thread held the lock would
        wait for it for good, that thread not being there to let it go. Taken
        by the one that forks, no other has it then."""

        cls._lock.acquire()

    @classmethod
    def forked(cls):
        cls._lock.release()

    @classmethod
    def forked_in_child(cls):
        cls._lock = threading.RLock()

        # the player's, as they were at this moment
        if SETTINGS is not None:
            SETTINGS._held = None

    def __init__(self):
        settings_path = get_app_data_dir() / "settings.ini"

        self.settings = QSettings(str(settings_path), QSettings.Format.IniFormat)

        logging.getLogger("Settings").debug(f"Settings path: {settings_path}")

        self._migrate_legacy_keys()

    def _migrate_legacy_keys(self):
        """Rename obsolete setting keys once; write only new names."""
        renames = {
            "playlist/disable_click_pause": "playlist/disable_mouse_click_events",
            "playlist/disable_wheel_seek": "playlist/disable_mouse_wheel_events",
            "player/pause_background_videos": "playlist/pause_background_videos",
            "player/pause_minimized": "playlist/pause_minimized",
            "player/show_overlay_border": "playlist/show_overlay_border",
            "misc/overlay_hide": "playlist/overlay_hide_on_timeout",
            "misc/overlay_timeout": "playlist/overlay_timeout",
            # 0.6.0's subtitle style, for every video; now New Videos'
            "subtitles/font": "video_defaults/subtitle_font",
            "subtitles/size_scale": "video_defaults/subtitle_size",
            "subtitles/color": "video_defaults/subtitle_color",
            "subtitles/bold": "video_defaults/subtitle_bold",
            "subtitles/margin": "video_defaults/subtitle_margin",
            "subtitles/outline": "video_defaults/subtitle_outline",
            "subtitles/outline_color": "video_defaults/subtitle_outline_color",
            "subtitles/shadow": "video_defaults/subtitle_shadow",
            "subtitles/shadow_color": "video_defaults/subtitle_shadow_color",
            "subtitles/background": "video_defaults/subtitle_background",
            "subtitles/background_color": "video_defaults/subtitle_background_color",
        }
        for old_key, new_key in renames.items():
            if self.settings.contains(old_key) and not self.settings.contains(new_key):
                self.settings.setValue(new_key, self.settings.value(old_key))
            if self.settings.contains(old_key):
                self.settings.remove(old_key)

        # gone with nothing in their place: the opaque overlay, for X11 with
        # no compositor
        self.settings.remove("internal/opaque_hw_overlay")

        self._migrate_overlay_show()
        self._migrate_track_changes_flag()
        self._migrate_paused_to_initial_state()
        self._migrate_repeat_to_end_action()
        self._migrate_mouse_triggers()
        self._migrate_aspect_to_cell_view_mode()
        self._migrate_action_names()
        self._migrate_resolver_patterns()

    def _migrate_resolver_patterns(self):
        """URL Regex patterns were matched from the start of the link, and
        are now matched anywhere in it: those saved before get a ^, so they
        go on picking the links they did. The key is new so that this is
        done once."""

        old_key = "streaming/resolver_priority_patterns"
        new_key = "streaming/resolver_patterns"

        if not self.settings.contains(old_key):
            return

        if not self.settings.contains(new_key):
            try:
                patterns = ResolverPatterns.model_validate_json(
                    self.settings.value(old_key)
                )
            except (ValueError, TypeError):
                # kept as it is, for a version that can read it
                return

            anchored = patterns.anchored()
            # none at all, the default: not written, for a later default to
            # reach it
            if anchored != _default_settings[new_key]:
                self.set(new_key, anchored)

        self.settings.remove(old_key)

    def _migrate_overlay_show(self):
        """Disable overlay and Hide overlay after timeout, now Show
        overlay's Never and Always. One that had it disabled keeps the
        cells as clean: no border either, unless set."""

        old_keys = ("playlist/disable_overlay", "playlist/overlay_hide_on_timeout")
        is_disabled, is_hidden_on_timeout = (
            self.settings.value(key, type=bool) if self.settings.contains(key) else None
            for key in old_keys
        )

        if not self.settings.contains("playlist/overlay_show"):
            settings = overlay_from_legacy(is_disabled, is_hidden_on_timeout)
            for name, value in settings.items():
                key = f"playlist/{name}"
                if not self.settings.contains(key):
                    self.settings.setValue(key, getattr(value, "value", value))

        for key in old_keys:
            self.settings.remove(key)

    def _migrate_track_changes_flag(self):
        """Legacy bool "warn about unsaved changes" flag → close mode enum."""
        old_key = "playlist/track_changes"
        new_key = "playlist/unsaved_changes"

        if not self.settings.contains(old_key):
            return

        if not self.settings.contains(new_key):
            legacy_value = str(self.settings.value(old_key)).lower()
            mode = "discard" if legacy_value == "false" else "ask"
            self.settings.setValue(new_key, mode)

        self.settings.remove(old_key)

    def _migrate_paused_to_initial_state(self):
        """Legacy bool paused default → Playing / Paused initial state."""
        old_key = "video_defaults/paused"
        new_key = "video_defaults/initial_state"

        if not self.settings.contains(old_key):
            return

        if not self.settings.contains(new_key):
            legacy_value = str(self.settings.value(old_key)).lower()
            state = "paused" if legacy_value in {"true", "1"} else "playing"
            self.settings.setValue(new_key, state)

        self.settings.remove(old_key)

    def _migrate_repeat_to_end_action(self):
        """Legacy Repeat enum + key → When finished / end_action."""
        old_key = "video_defaults/repeat"
        new_key = "video_defaults/end_action"
        aliases = {
            "none": VideoEndAction.STOP.value,
            "single_file": VideoEndAction.LOOP_FILE.value,
            "dir": VideoEndAction.NEXT_FILE.value,
            "dir_shuffle": VideoEndAction.SHUFFLE_FILE.value,
        }

        if self.settings.contains(old_key) and not self.settings.contains(new_key):
            value = self.settings.value(old_key)
            if isinstance(value, str):
                value = aliases.get(value, value)
            self.settings.setValue(new_key, value)
        if self.settings.contains(old_key):
            self.settings.remove(old_key)

        if not self.settings.contains(new_key):
            return
        current = self.settings.value(new_key)
        if isinstance(current, str) and current in aliases:
            self.settings.setValue(new_key, aliases[current])

    def _migrate_aspect_to_cell_view_mode(self):
        """The Aspect, now the View Mode, under its new names: the old
        "fit" covered the cell, which is Fill now, and "none" showed the
        whole picture, which is Fit."""

        old_key = "video_defaults/aspect"
        new_key = "video_defaults/cell_view_mode"
        if self.settings.contains(old_key):
            value = str(self.settings.value(old_key))
            if not self.settings.contains(new_key) and value in LEGACY_VIEW_MODES:
                self.settings.setValue(new_key, LEGACY_VIEW_MODES[value].value)
            self.settings.remove(old_key)

    def _migrate_action_names(self):
        """Shortcuts saved by the actions' old names, up to 0.7, to their ids.

        One saved by both keeps the id's, and one saved by two old names the
        later one's. What is no old name stays as it is: a gesture's, or that
        of a version yet to come.
        """

        saved = self.get("player/keymap").root
        ids = {name: action_id_of(name) for name in saved}

        if not any(ids.values()):
            return

        overrides = {name: keys for name, keys in saved.items() if not ids[name]}
        renamed = [(name, action_id) for name, action_id in ids.items() if action_id]
        # by its last name first
        renamed.sort(key=lambda pair: old_name_of(pair[1]) != pair[0])
        for name, action_id in renamed:
            overrides.setdefault(action_id, saved[name])

        self.set("player/keymap", KeymapOverrides(overrides))

    def _migrate_mouse_triggers(self):
        """The drags once picked from lists, and the key held to switch a
        drop, into the keymap, where they are set alongside the shortcuts.

        One set to its old default is left to the keymap's, the same.
        """
        drags = {
            "middle": "Middle-Drag",
            "ctrl": "Ctrl+Drag",
            "shift": "Shift+Drag",
            "alt": "Alt+Drag",
        }
        holds = {"shift": "Hold Shift", "ctrl": "Hold Ctrl", "alt": "Hold Alt"}
        moved = {
            "player/pan_trigger": (GESTURE_PAN, "middle", drags),
            "player/zoom_select_trigger": (GESTURE_ZOOM_SELECT, "none", drags),
            "playlist/drop_modifier": (GESTURE_DROP_SWITCH, "shift", holds),
        }

        if not any(self.settings.contains(old_key) for old_key in moved):
            return

        overrides = dict(self.get("player/keymap").root)

        for old_key, (gesture_id, old_default, keys) in moved.items():
            if not self.settings.contains(old_key):
                continue

            value = str(self.settings.value(old_key))
            if value != old_default and gesture_id not in overrides:
                overrides[gesture_id] = [keys[value]] if value in keys else []

            self.settings.remove(old_key)

        self.set("player/keymap", KeymapOverrides(overrides))

    def hold(self):
        """Keep them as they are from now on, whatever another player saves,
        all but the shared ones."""

        with self._lock:
            self._held = {
                key: self._read(key)
                for key in _default_settings
                if key not in SHARED_SETTINGS
            }

    def get(self, setting):
        with self._lock:
            if self._held is not None and setting in self._held:
                return self._held[setting]

            return self._read(setting)

    def _read(self, setting):
        setting_type = type(_default_settings[setting])

        if issubclass(setting_type, Enum):
            return self._parse_enum(setting_type, setting)

        if issubclass(setting_type, BaseModel):
            return self._parse_pydantic(setting_type, setting)

        if issubclass(setting_type, RecentList):
            return self._parse_list(setting_type, setting)

        if issubclass(setting_type, tuple):
            return self._parse_named_tuple(setting_type, setting)

        try:
            return self.settings.value(
                setting, _default_settings[setting], type=setting_type
            )
        except TypeError:
            # not a number, where one is due
            return _default_settings[setting]

    def set(self, setting_name, setting_value):
        with self._lock:
            self._save(setting_name, setting_value)
            self._changed_here(setting_name)

    def _changed_here(self, setting_name):
        # read back at once, before the file is: it is this player's value yet
        if self._held is not None and setting_name in self._held:
            self._held[setting_name] = self._read(setting_name)

    def _save(self, setting_name, setting_value):
        setting_type = type(_default_settings[setting_name])

        if setting_type is not type(setting_value):
            raise ValueError(
                f"Setting {setting_name} is of type {setting_type}"
                f" but value is of type {type(setting_value)}"
            )

        if issubclass(setting_type, RecentList):
            self._save_list(setting_name, setting_value)
            return

        setting_value = self._get_storage_value(setting_value)

        self.settings.setValue(setting_name, setting_value)

    def reset(self, setting_name):
        """Back to the default by forgetting it, so that a default changed
        in a later version reaches it too."""

        with self._lock:
            self.settings.remove(setting_name)
            self._changed_here(setting_name)

    def forget_default(self, setting_name):
        """Taken out of the file where that has it at its default, as older
        versions wrote it. Another player's own value stays."""

        with self._lock:
            if (
                self.settings.contains(setting_name)
                and self._read(setting_name) == _default_settings[setting_name]
            ):
                self.settings.remove(setting_name)

    def saved(self, setting):
        """As the file has it now, another player's change with it."""

        with self._lock:
            self.settings.sync()
            return self._read(setting)

    def take_on(self, setting, value):
        """This player's from now on, the file left as it is: a value read
        there (`saved`)."""

        with self._lock:
            if self._held is not None and setting in self._held:
                self._held[setting] = value

    def get_all(self):
        return {k: self.get(k) for k in _default_settings}

    def sync(self):
        with self._lock:
            self.settings.sync()

    def sync_get(self, setting):
        self.sync()
        return self.get(setting)

    @property
    def filename(self):
        return self.settings.fileName()

    def _parse_enum(self, setting_type, setting):
        setting_value = self.settings.value(setting)

        if isinstance(setting_value, str):
            with suppress(ValueError):
                return setting_type(setting_value)

        return _default_settings[setting]

    def _parse_pydantic(self, setting_type, setting):
        setting_value = self.settings.value(setting)

        if isinstance(setting_value, str):
            with suppress(ValueError, TypeError):
                if hasattr(setting_type, "model_validate_json"):
                    return setting_type.model_validate_json(setting_value)
                return setting_type.parse_raw(setting_value)

        return _default_settings[setting]

    def _parse_list(self, setting_type, setting):
        res_list = []

        self.settings.beginGroup(setting)
        res_list.extend(self.settings.value(key) for key in self.settings.childKeys())
        self.settings.endGroup()

        return setting_type(res_list)

    def _parse_named_tuple(self, setting_type, setting):
        setting_value = self.settings.value(setting)

        if isinstance(setting_value, str):
            with suppress(ValueError, TypeError):
                values = setting_value.split(",")
                if len(values) == len(setting_type._fields):
                    return setting_type(*(json.loads(v) for v in values))

        return _default_settings[setting]

    def _save_list(self, setting_name, setting_value):
        self.settings.remove(setting_name)

        if not setting_value:
            return

        self.settings.beginGroup(setting_name)
        for i, item in enumerate(setting_value):
            self.settings.setValue(str(i), self._get_storage_value(item))
        self.settings.endGroup()

    def _get_storage_value(self, setting_value):
        if isinstance(setting_value, Enum):
            return setting_value.value

        if isinstance(setting_value, BaseModel):
            return setting_value.model_dump_json()

        if isinstance(setting_value, tuple):
            return ",".join(str(v) for v in setting_value)

        if isinstance(setting_value, (Path, str)):
            return str(setting_value)

        return str(setting_value)


if hasattr(os, "register_at_fork"):
    os.register_at_fork(
        before=_Settings.hold_for_fork,
        after_in_parent=_Settings.forked,
        after_in_child=_Settings.forked_in_child,
    )


def Settings():
    global SETTINGS

    if not SETTINGS:
        SETTINGS = _Settings()

    return SETTINGS


def register(defaults: Mapping[str, Any]) -> Callable[[], None]:
    """More settings, each with its default, whose type is the setting's: a
    plugin's. Before a player holds them (`hold`). Gives what takes them out
    again, as do the other lists' `register`."""

    taken = _default_settings.keys() & defaults.keys()
    if taken:
        raise ValueError(f"There is a setting {sorted(taken)} already")

    _default_settings.update(defaults)

    def undo():
        for key in defaults:
            del _default_settings[key]

    return undo


def default_value(setting_name):
    """What a setting is out of the box, on this system."""

    return _default_settings[setting_name]


def has_default(setting_name) -> bool:
    return setting_name in _default_settings


def default_field(setting_name):
    return Field(default_factory=lambda: Settings().get(setting_name))
