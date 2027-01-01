"""What a choice offers, value -> text.

Functions rather than dicts so the texts are translated when a form is
built, not when this is imported.
"""

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING

from PyQt6.QtGui import QFontDatabase

from gridplayer.models.audio_effects import EQ_CUSTOM, EQ_OFF, Levelling
from gridplayer.params import env
from gridplayer.params.static import (
    ASPECT_RATIO_PRESETS,
    CROP_RATIO_PRESETS,
    LOG_DISABLED,
    NO_FILL_LIMIT,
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
    OverlayPart,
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
    TileSnap,
    UnsavedChangesMode,
    UpdateInterval,
    VideoAnchor,
    VideoCellViewMode,
    VideoDeinterlace,
    VideoDeinterlaceMode,
    VideoDriver,
    VideoEndAction,
    VideoInitialState,
    VideoTransform,
    YtdlpChannel,
)
from gridplayer.params.subtitle_encodings import SUBTITLE_ENCODINGS
from gridplayer.utils.qt import translate
from gridplayer.utils.url_resolve import resolvers

if TYPE_CHECKING:
    from gridplayer.mpv_player.abilities import Abilities


def grid_modes() -> dict:
    return {
        GridMode.AUTO_ROWS: translate("Grid Mode", "Auto (Rows First)"),
        GridMode.AUTO_COLS: translate("Grid Mode", "Auto (Columns First)"),
        GridMode.AUTO_SHAPES: translate("Grid Mode", "Auto (Fit Shapes)"),
        GridMode.FIXED: translate("Grid Mode", "Fixed Grid"),
        GridMode.FREE: translate("Grid Mode", "Free Tiles"),
        GridMode.MOSAIC: translate("Grid Mode", "Mosaic"),
    }


def tile_snaps() -> dict:
    return {
        TileSnap.TILE_EDGES: translate("Snap To", "Tile edges"),
        TileSnap.TILE_MIDDLES: translate("Snap To", "Tile middles"),
        TileSnap.WINDOW_EDGES: translate("Snap To", "Window edges"),
        TileSnap.WINDOW_MIDDLE: translate("Snap To", "Window middle"),
        TileSnap.OLD_PLACE: translate("Snap To", "Old place"),
        TileSnap.VIDEO_SHAPE: translate("Snap To", "Video shape"),
        TileSnap.EQUAL_GAPS: translate("Snap To", "Equal gaps"),
    }


def tile_overlap() -> dict:
    return {
        TileOverlap.OFF: translate("Tile Overlap", "Off"),
        TileOverlap.ON: translate("Tile Overlap", "On"),
        TileOverlap.PUSH: translate("Tile Overlap", "Push Aside"),
    }


def tile_pull() -> dict:
    return {
        TilePull.OFF: translate("Pull to Edge", "Off"),
        TilePull.NEAR: translate("Pull to Edge", "Near"),
        TilePull.FAR: translate("Pull to Edge", "Far"),
    }


def tile_resize() -> dict:
    return {
        TileResize.FIT: translate("On Window Resize", "Scale to Fit"),
        TileResize.KEEP: translate("On Window Resize", "Keep Tile Sizes"),
    }


def overlay_shows() -> dict:
    """Shown in the menu too, under Overlay."""

    return {
        OverlayShow.POINTER: translate("Show Overlay", "When the pointer stops"),
        OverlayShow.ALWAYS: translate("Show Overlay", "Always"),
        OverlayShow.NEVER: translate("Show Overlay", "Never"),
    }


def overlay_parts() -> dict:
    return {
        OverlayPart.TITLE: translate("Show Overlay", "Title"),
        OverlayPart.LIST_PLACE: translate("Show Overlay", "Place in list"),
        OverlayPart.SIZE: translate("Show Overlay", "Size buttons"),
        OverlayPart.PARAMETERS: translate("Show Overlay", "Parameters"),
        OverlayPart.CLOSE: translate("Show Overlay", "Close"),
        OverlayPart.PLAY_PAUSE: translate("Show Overlay", "Play/Pause"),
        OverlayPart.PREVIOUS_NEXT: translate("Show Overlay", "Previous/Next"),
        OverlayPart.TIME: translate("Show Overlay", "Time"),
        OverlayPart.SEEK_BAR: translate("Show Overlay", "Seek bar"),
        OverlayPart.VOLUME: translate("Show Overlay", "Volume"),
    }


def overlay_marks() -> dict:
    return {
        OverlayMark.PAUSED: translate("Show Overlay", "Paused"),
        OverlayMark.SOUND_ON: translate("Show Overlay", "Sound on"),
        OverlayMark.LOUD: translate("Show Overlay", "Volume above 100%"),
        OverlayMark.LIVE: translate("Show Overlay", "Live"),
        OverlayMark.SPEED: translate("Show Overlay", "Speed"),
        OverlayMark.ZOOMED: translate("Show Overlay", "Zoomed"),
        OverlayMark.SYNC_OFFSET: translate("Show Overlay", "Sync offset"),
        OverlayMark.LOOP: translate("Show Overlay", "Loop"),
        OverlayMark.EFFECTS: translate("Show Overlay", "Effects"),
        OverlayMark.LIST_PLACE: translate("Show Overlay", "Place in list"),
    }


def strip_modes() -> dict:
    return {
        StripMode.OFF: translate("Playlist Settings", "Off"),
        StripMode.SWAP: translate("Playlist Settings", "Strip"),
        StripMode.FIXED: translate("Playlist Settings", "Fixed Strip"),
    }


def strip_sides() -> dict:
    return {
        StripSide.AUTO: translate("Playlist Settings", "Auto"),
        StripSide.RIGHT: translate("Playlist Settings", "Right"),
        StripSide.LEFT: translate("Playlist Settings", "Left"),
        StripSide.BOTTOM: translate("Playlist Settings", "Bottom"),
        StripSide.TOP: translate("Playlist Settings", "Top"),
    }


def single_mode_crops() -> dict:
    """Shown in the menu too, under Crop Limit."""

    return {
        0: translate("Playlist Settings", "Off"),
        10: translate("Playlist Settings", "10%"),
        20: translate("Playlist Settings", "20%"),
        30: translate("Playlist Settings", "30%"),
        50: translate("Playlist Settings", "50%"),
        NO_FILL_LIMIT: translate("Playlist Settings", "Any"),
    }


def levellings() -> dict:
    """Shown in the menu and the Parameters window too, under Even Out
    Volume."""

    return {
        #: the effect turned off
        Levelling.OFF: translate("Even Out Volume", "Off"),
        #: how much the volume is evened out: a little
        Levelling.LIGHT: translate("Even Out Volume", "Light"),
        #: how much the volume is evened out: a lot
        Levelling.STRONG: translate("Even Out Volume", "Strong"),
    }


def eq_presets() -> dict[str, str]:
    """The equalizer's choices, by key, as VLC names its presets."""

    return {
        #: the equalizer turned off
        EQ_OFF: translate("Equalizer", "Off"),
        "flat": translate("Equalizer", "Flat"),
        "classical": translate("Equalizer", "Classical"),
        "club": translate("Equalizer", "Club"),
        "dance": translate("Equalizer", "Dance"),
        "full_bass": translate("Equalizer", "Full bass"),
        "full_bass_treble": translate("Equalizer", "Full bass and treble"),
        "full_treble": translate("Equalizer", "Full treble"),
        "headphones": translate("Equalizer", "Headphones"),
        "large_hall": translate("Equalizer", "Large hall"),
        "live": translate("Equalizer", "Live"),
        "party": translate("Equalizer", "Party"),
        "pop": translate("Equalizer", "Pop"),
        "reggae": translate("Equalizer", "Reggae"),
        "rock": translate("Equalizer", "Rock"),
        "ska": translate("Equalizer", "Ska"),
        "soft": translate("Equalizer", "Soft"),
        "soft_rock": translate("Equalizer", "Soft rock"),
        "techno": translate("Equalizer", "Techno"),
        #: the equalizer's bands as the viewer set them, no preset's
        EQ_CUSTOM: translate("Equalizer", "Custom"),
    }


def equalizer_presets() -> dict:
    """A new video's equalizer: off or a preset, Custom being a video's own
    bands."""

    return {key: name for key, name in eq_presets().items() if key != EQ_CUSTOM}


def unavailable_audio_effect(name: str) -> Callable[[], str | None]:
    """A setting's reason to be greyed out where this MPV's FFmpeg hasn't
    the effect's filters (by its name in AudioEffects); VLC has them all."""

    def unavailable() -> str | None:
        from gridplayer.mpv_player.audio_effects import unavailable_effects

        if name not in unavailable_effects(_mpv_abilities()):
            return None

        #: why a setting is greyed out: the MPV library in use can't do it
        return translate("SettingsDialog", "Not available in this MPV")

    return unavailable


def volume_maximums() -> dict:
    """Shown in the menu too, under Maximum Volume."""

    return {
        100: translate("Maximum Volume", "100%"),
        150: translate("Maximum Volume", "150%"),
        200: translate("Maximum Volume", "200%"),
    }


def picture_times() -> dict:
    """The menu's Show Pictures For choices, by seconds."""

    return {
        0: translate("Show Pictures For", "Keep Showing"),
        3: translate("Show Pictures For", "3 Seconds"),
        5: translate("Show Pictures For", "5 Seconds"),
        10: translate("Show Pictures For", "10 Seconds"),
        15: translate("Show Pictures For", "15 Seconds"),
        30: translate("Show Pictures For", "30 Seconds"),
        60: translate("Show Pictures For", "1 Minute"),
    }


def play_times() -> dict:
    """The menu's Play Each Video For choices, by seconds."""

    return {
        #: a choice of "Play Each Video For": a video plays to its end
        0: translate("Play Time", "Whole Video"),
        10: translate("Play Time", "10 Seconds"),
        20: translate("Play Time", "20 Seconds"),
        30: translate("Play Time", "30 Seconds"),
        60: translate("Play Time", "1 Minute"),
        120: translate("Play Time", "2 Minutes"),
        300: translate("Play Time", "5 Minutes"),
    }


def play_times_in_window() -> dict:
    """The same in the Parameters window, worded as its other lists are."""

    return {
        #: value of "Play each video for" at 0: a video plays to its end
        0: translate("Play Time", "Whole video"),
        10: translate("Play Time", "10 seconds"),
        20: translate("Play Time", "20 seconds"),
        30: translate("Play Time", "30 seconds"),
        60: translate("Play Time", "1 minute"),
        120: translate("Play Time", "2 minutes"),
        300: translate("Play Time", "5 minutes"),
    }


def grid_crops() -> dict:
    return {
        0: translate("Allow Cropping", "Off"),
        5: translate("Allow Cropping", "5%"),
        10: translate("Allow Cropping", "10%"),
        20: translate("Allow Cropping", "20%"),
        30: translate("Allow Cropping", "30%"),
        50: translate("Allow Cropping", "50%"),
    }


def tile_crops() -> dict:
    """Shown in the menu too, under Arrange."""

    return {
        0: translate("Tile Crop", "Off"),
        5: translate("Tile Crop", "5%"),
        10: translate("Tile Crop", "10%"),
        20: translate("Tile Crop", "20%"),
        30: translate("Tile Crop", "30%"),
        50: translate("Tile Crop", "50%"),
    }


def seek_sync_modes() -> dict:
    return {
        SeekSyncMode.DISABLED: translate("Seek Sync", "Disabled"),
        SeekSyncMode.PERCENT: translate("Seek Sync", "Percent"),
        SeekSyncMode.TIMECODE: translate("Seek Sync", "Timecode"),
    }


def mpv_outputs() -> dict:
    outputs = {
        MpvOutput.READBACK: translate("SettingsDialog", "Copy"),
        MpvOutput.GL: translate("SettingsDialog", "Shared"),
    }

    # imported here, it asks the session, which is not there on import
    from gridplayer.utils.system.compositor_linux import is_compositor_running

    # mpv drawing into its own windows: not on macOS so far, and on Linux only
    # with X11 and a compositor (see is_mpv_window_output), and only if this
    # libmpv can (the Flatpak's had no X11)
    known = _mpv_abilities()
    can_draw_into_windows = known is None or known.draws_into_windows()

    if can_draw_into_windows and (
        env.IS_WINDOWS
        or (env.IS_LINUX and env.has_x_server() and is_compositor_running())
    ):
        outputs[MpvOutput.WINDOW] = translate("SettingsDialog", "Direct")

    return outputs


def display_servers() -> dict:
    return {
        DisplayServer.AUTO: translate("SettingsDialog", "Auto"),
        DisplayServer.X11: "X11",
        DisplayServer.WAYLAND: "Wayland",
    }


def mpv_cpu_decodings() -> dict:
    return {
        MpvCpuDecoding.AUTO: translate("SettingsDialog", "Auto"),
        MpvCpuDecoding.ON: translate("SettingsDialog", "On"),
        MpvCpuDecoding.OFF: translate("SettingsDialog", "Off"),
    }


def mpv_picture_qualities() -> dict:
    return {
        MpvPictureQuality.AUTO: translate("SettingsDialog", "Auto"),
        MpvPictureQuality.FAST: translate("SettingsDialog", "Fast", "Picture quality"),
        MpvPictureQuality.HIGH: translate("SettingsDialog", "High"),
    }


def gl_line_fixes() -> dict:
    return {
        GLLineFix.AUTO: translate("SettingsDialog", "Auto"),
        GLLineFix.ON: translate("SettingsDialog", "On"),
        GLLineFix.OFF: translate("SettingsDialog", "Off"),
    }


def seek_precisions() -> dict:
    return {
        SeekPrecision.EXACT: translate("SettingsDialog", "Exact"),
        SeekPrecision.EXACT_MARKS: translate(
            "SettingsDialog", "Exact for bookmarks and chapters"
        ),
        SeekPrecision.FAST: translate("SettingsDialog", "Fast", "Seeking"),
    }


def unsaved_changes_modes() -> dict:
    return {
        UnsavedChangesMode.ASK: translate("SettingsDialog", "Ask"),
        UnsavedChangesMode.DISCARD: translate("SettingsDialog", "Discard Changes"),
        UnsavedChangesMode.AUTO_SAVE_DISCARD: translate(
            "SettingsDialog", "Auto Save or Discard"
        ),
        UnsavedChangesMode.AUTO_SAVE_ASK: translate(
            "SettingsDialog", "Auto Save or Ask"
        ),
    }


def drop_internal() -> dict:
    return {
        DropAction.INSERT: translate("SettingsDialog", "Move / Swap"),
        DropAction.REPLACE: translate("SettingsDialog", "Replace"),
    }


def drop_external() -> dict:
    return {
        DropAction.INSERT: translate("SettingsDialog", "Add"),
        DropAction.REPLACE: translate("SettingsDialog", "Replace"),
    }


def add_modes() -> dict:
    return {
        AddMode.CELL_EACH: translate("Adding", "One per item"),
        AddMode.ONE_CELL: translate("Adding", "One for all"),
        AddMode.CELL_PER_FILE: translate("Adding", "One per video"),
        AddMode.ASK: translate("Adding", "Ask"),
    }


def delete_modes() -> dict:
    if env.IS_WINDOWS:
        #: Windows only: a choice of where Delete File puts the file
        trash = translate("SettingsDialog", "Recycle Bin")
    else:
        #: macOS and Linux only: a choice of where Delete File puts the file
        trash = translate("SettingsDialog", "Trash")

    return {
        DeleteMode.TRASH: trash,
        #: a choice of what Delete File does: the file deleted for good, not
        #: moved to the Recycle Bin or the Trash
        DeleteMode.PERMANENT: translate("SettingsDialog", "Permanent"),
    }


def list_views() -> dict:
    return {
        ListView.TITLES: translate("SettingsDialog", "Titles"),
        ListView.TITLES_AND_LOCATIONS: translate("SettingsDialog", "Titles and paths"),
        ListView.LOCATIONS: translate("SettingsDialog", "Paths"),
    }


def list_update_txts() -> dict:
    """How often linked lists are read again, as the playlist's setting
    and each list's own choice in its List window say it."""

    return {
        ListUpdate.ON_LOAD: translate("Lists", "On playlist load"),
        ListUpdate.FIVE_MINUTES: translate("Lists", "Every 5 minutes"),
        ListUpdate.FIFTEEN_MINUTES: translate("Lists", "Every 15 minutes"),
        #: how often the list is read again from its source
        ListUpdate.HOURLY: translate("Lists", "Every hour"),
        ListUpdate.SIX_HOURS: translate("Lists", "Every 6 hours"),
        #: how often the list is read again from its source
        ListUpdate.DAILY: translate("Lists", "Every day"),
        ListUpdate.MANUAL: translate("Lists", "Manually"),
    }


def cell_view_modes() -> dict:
    return {
        VideoCellViewMode.FILL: translate("View Mode", "Fill"),
        VideoCellViewMode.FIT: translate("View Mode", "Fit"),
        VideoCellViewMode.STRETCH: translate("View Mode", "Stretch"),
    }


def aspect_ratios() -> dict:
    return {
        "": translate("Aspect Ratio", "Default"),
        **{ratio: ratio for ratio in ASPECT_RATIO_PRESETS},
    }


def crop_ratios() -> dict:
    return {
        "": translate("Crop", "Margins"),
        **{ratio: ratio for ratio in CROP_RATIO_PRESETS},
    }


def anchors() -> dict:
    return {
        VideoAnchor.CENTER: translate("Alignment", "Center"),
        VideoAnchor.TOP: translate("Alignment", "Top"),
        VideoAnchor.BOTTOM: translate("Alignment", "Bottom"),
        VideoAnchor.LEFT: translate("Alignment", "Left"),
        VideoAnchor.RIGHT: translate("Alignment", "Right"),
        VideoAnchor.TOP_LEFT: translate("Alignment", "Top Left"),
        VideoAnchor.TOP_RIGHT: translate("Alignment", "Top Right"),
        VideoAnchor.BOTTOM_LEFT: translate("Alignment", "Bottom Left"),
        VideoAnchor.BOTTOM_RIGHT: translate("Alignment", "Bottom Right"),
    }


def transforms() -> dict:
    return {
        VideoTransform.ROTATE_90: translate("Transform", "Rotate 90"),
        VideoTransform.ROTATE_180: translate("Transform", "Rotate 180"),
        VideoTransform.ROTATE_270: translate("Transform", "Rotate 270"),
        VideoTransform.HFLIP: translate("Transform", "Flip Horizontally"),
        VideoTransform.VFLIP: translate("Transform", "Flip Vertically"),
        VideoTransform.TRANSPOSE: translate("Transform", "Transpose"),
        VideoTransform.ANTITRANSPOSE: translate("Transform", "Anti-transpose"),
        VideoTransform.NONE: translate("Transform", "No Transform"),
    }


def deinterlace_states() -> dict:
    # in the menu's own contexts, so each string is translated once for both
    return {
        VideoDeinterlace.AUTO: translate("Deinterlace", "Automatic"),
        VideoDeinterlace.ON: translate("Deinterlace", "On"),
        VideoDeinterlace.OFF: translate("Deinterlace", "Off"),
    }


def deinterlace_modes() -> dict:
    return {
        VideoDeinterlaceMode.AUTO: translate("Deinterlace Mode", "Auto"),
        VideoDeinterlaceMode.DISCARD: translate("Deinterlace Mode", "Discard"),
        VideoDeinterlaceMode.BLEND: translate("Deinterlace Mode", "Blend"),
        VideoDeinterlaceMode.MEAN: translate("Deinterlace Mode", "Mean"),
        VideoDeinterlaceMode.BOB: translate("Deinterlace Mode", "Bob"),
        VideoDeinterlaceMode.LINEAR: translate("Deinterlace Mode", "Linear"),
        VideoDeinterlaceMode.X: translate("Deinterlace Mode", "X"),
        VideoDeinterlaceMode.YADIF: translate("Deinterlace Mode", "Yadif"),
        VideoDeinterlaceMode.YADIF2X: translate("Deinterlace Mode", "Yadif (2x)"),
        VideoDeinterlaceMode.PHOSPHOR: translate("Deinterlace Mode", "Phosphor"),
        VideoDeinterlaceMode.IVTC: translate("Deinterlace Mode", "Film NTSC (IVTC)"),
    }


def unavailable_deinterlace_modes() -> dict:
    """The modes this MPV's FFmpeg hasn't the filters for, value -> reason, as
    MPVKit's in the macOS package. VLC has every mode. Asks libmpv, loading it,
    if no video has yet: once a run."""

    from gridplayer.mpv_player.deinterlace import unavailable_modes

    known = _mpv_abilities()

    if known is None:
        return {}

    #: why a setting is greyed out: the MPV library in use can't do it
    reason = translate("SettingsDialog", "Not available in this MPV")

    return dict.fromkeys(unavailable_modes(known), reason)


def _mpv_abilities() -> "Abilities | None":
    """What this libmpv can do, None with MPV not playing. Asks it, loading
    it, if no video has yet: once a run."""

    # imported here, it asks the session, which is not there on import
    from gridplayer.mpv_player import abilities
    from gridplayer.mpv_player.libmpv import load_mpv
    from gridplayer.settings import Settings
    from gridplayer.utils.players.media_libs import MediaLib, lib_of_driver, lib_problem
    from gridplayer.utils.players.video_driver import session_video_driver

    driver = session_video_driver(Settings().get("player/video_driver"))

    if lib_of_driver(driver) != MediaLib.MPV or lib_problem(MediaLib.MPV):
        return None

    known = abilities.known()

    if known is None:
        try:
            known = abilities.ask(load_mpv())
        except OSError:
            return None

    return known


def end_actions() -> dict:
    return {
        VideoEndAction.LOOP_FILE: translate("When Finished", "Loop this file"),
        VideoEndAction.NEXT_FILE: translate("When Finished", "Play next file"),
        VideoEndAction.PREVIOUS_FILE: translate("When Finished", "Play previous file"),
        VideoEndAction.SHUFFLE_FILE: translate("When Finished", "Play random file"),
        VideoEndAction.PAUSE: translate("When Finished", "Pause at start"),
        VideoEndAction.STOP: translate("When Finished", "Stop"),
        VideoEndAction.CLOSE: translate("When Finished", "Close"),
    }


def picture_scalings() -> dict:
    return {
        PictureScaling.SMOOTH: translate("Picture Scaling", "Smooth"),
        PictureScaling.PIXELATED: translate("Picture Scaling", "Pixelated"),
    }


def folder_kinds() -> dict:
    return {
        FolderKinds.SAME: translate("Play From Folder", "Same kind"),
        FolderKinds.VIDEOS: translate("Play From Folder", "Videos"),
        FolderKinds.MUSIC: translate("Play From Folder", "Music"),
        FolderKinds.PICTURES: translate("Play From Folder", "Pictures"),
        FolderKinds.VIDEOS_MUSIC: translate("Play From Folder", "Videos and music"),
        FolderKinds.VIDEOS_PICTURES: translate(
            "Play From Folder", "Videos and pictures"
        ),
        FolderKinds.MUSIC_PICTURES: translate("Play From Folder", "Music and pictures"),
        FolderKinds.EVERYTHING: translate("Play From Folder", "Everything"),
    }


def list_end_actions() -> dict:
    return {
        ListEndAction.START_OVER: translate("Lists", "Start over"),
        ListEndAction.PAUSE: translate("Lists", "Pause at start"),
        ListEndAction.STOP: translate("Lists", "Stop"),
        ListEndAction.CLOSE: translate("Lists", "Close"),
    }


def list_fail_actions() -> dict:
    return {
        ListFailAction.SHOW_ERROR: translate("When Video Fails", "Show error"),
        ListFailAction.PLAY_NEXT: translate("When Video Fails", "Play next"),
    }


def initial_states() -> dict:
    return {
        VideoInitialState.PLAYING: translate("SettingsDialog", "Playing"),
        VideoInitialState.PAUSED: translate("SettingsDialog", "Paused"),
        VideoInitialState.STOPPED: translate("SettingsDialog", "Stopped"),
    }


def audio_modes() -> dict:
    return {
        AudioChannelMode.UNSET: translate("Audio Mode", "Original"),
        AudioChannelMode.STEREO: translate("Audio Mode", "Stereo"),
        AudioChannelMode.RSTEREO: translate("Audio Mode", "Reverse Stereo"),
        AudioChannelMode.LEFT: translate("Audio Mode", "Left"),
        AudioChannelMode.RIGHT: translate("Audio Mode", "Right"),
        AudioChannelMode.DOLBYS: translate("Audio Mode", "Dolby Surround"),
        AudioChannelMode.HEADPHONES: translate("Audio Mode", "Headphones"),
        AudioChannelMode.MONO: translate("Audio Mode", "Mono"),
    }


def subtitle_track_modes() -> dict:
    return {
        SubtitleTrackMode.DISABLED: translate("Subtitle Track", "Off"),
        SubtitleTrackMode.PREFERRED: translate("Subtitle Track", "Preferred Language"),
        SubtitleTrackMode.DEFAULT: translate("Subtitle Track", "Default"),
    }


def subtitle_encodings() -> dict:
    return {"": translate("Subtitle Encoding", "Default"), **SUBTITLE_ENCODINGS}


def audio_track_modes() -> dict:
    return {
        AudioTrackMode.DEFAULT: translate("Audio Track", "Default"),
        AudioTrackMode.PREFERRED: translate("Audio Track", "Preferred Language"),
        AudioTrackMode.DISABLED: translate("Audio Track", "Disable Audio"),
    }


def network_retry_modes() -> dict:
    return {
        NetworkRetryMode.OFF: translate("On Network Error", "Show error"),
        NetworkRetryMode.TIMES: translate("On Network Error", "Reload a few times"),
        NetworkRetryMode.INFINITE: translate("On Network Error", "Keep reloading"),
    }


def stream_qualities() -> dict:
    named = {
        "auto": translate("Stream Quality", "Auto (fit to pane)"),
        "best": translate("Stream Quality", "Best"),
        "best_audio_only": translate("Stream Quality", "Audio Only"),
    }
    codes = (
        "2160p",
        "2160p60",
        "1440p",
        "1440p60",
        "1080p",
        "1080p60",
        "720p60",
        "720p",
        "480p",
        "360p",
        "240p",
        "144p",
    )
    return {**named, **{code: code for code in codes}}


def font_families() -> dict:
    """Every font on this machine, with VLC's own pick at the top.

    Default is an empty name rather than a font: VLC takes its own family
    for it, MPV is given its own (mpv_player/subtitles.py).
    """

    families = QFontDatabase.families()

    return {
        "": translate("SettingsDialog", "Default"),
        **{family: family for family in families},
    }


def subtitle_outlines() -> dict:
    return {
        SubtitleOutline.NONE: translate("SettingsDialog", "None"),
        SubtitleOutline.THIN: translate("SettingsDialog", "Thin"),
        SubtitleOutline.NORMAL: translate("SettingsDialog", "Normal"),
        SubtitleOutline.THICK: translate("SettingsDialog", "Thick"),
    }


def color_schemes() -> dict:
    return {
        ColorScheme.SYSTEM: translate("SettingsDialog", "System"),
        ColorScheme.LIGHT: translate("SettingsDialog", "Light"),
        ColorScheme.DARK: translate("SettingsDialog", "Dark"),
    }


def backgrounds() -> dict:
    return {
        #: value of Background: the color scheme's own color
        Background.THEME: translate("SettingsDialog", "Theme"),
        Background.CUSTOM: translate("SettingsDialog", "Custom"),
    }


def cache_modes() -> dict:
    return {
        CacheMode.DISK: translate("SettingsDialog", "On disk"),
        CacheMode.MEMORY: translate("SettingsDialog", "In memory"),
    }


def update_intervals() -> dict:
    return {
        #: how often to check for updates
        UpdateInterval.DAILY: translate("SettingsDialog", "Daily"),
        #: how often to check for updates
        UpdateInterval.WEEKLY: translate("SettingsDialog", "Weekly"),
        #: how often to check for updates
        UpdateInterval.MONTHLY: translate("SettingsDialog", "Monthly"),
    }


def ytdlp_channels() -> dict:
    return {
        #: yt-dlp's releases, about monthly
        YtdlpChannel.STABLE: translate("SettingsDialog", "Stable"),
        #: yt-dlp's builds made each day it changes
        YtdlpChannel.NIGHTLY: translate("SettingsDialog", "Nightly"),
    }


def screenshot_formats() -> dict:
    return {
        ScreenshotFormat.PNG: "PNG",
        ScreenshotFormat.JPG: "JPG",
    }


def url_resolvers() -> dict:
    return resolvers.titles()


def proxy_modes() -> dict:
    return {
        ProxyMode.SYSTEM: translate("SettingsDialog", "System"),
        ProxyMode.NONE: translate("SettingsDialog", "None"),
        ProxyMode.CUSTOM: translate("SettingsDialog", "Custom"),
    }


def video_drivers() -> dict:
    """All of them, always: what this system can't run is greyed out, see
    unavailable_video_drivers."""

    hardware = translate("SettingsDialog", "Hardware")
    software = translate("SettingsDialog", "Software")

    return {
        VideoDriver.VLC_HW: f"{hardware} <VLC>",
        VideoDriver.VLC_SW: f"{software} <VLC>",
        VideoDriver.MPV_HW: f"{hardware} <MPV>",
        VideoDriver.MPV_SW: f"{software} <MPV>",
        VideoDriver.DUMMY: translate("SettingsDialog", "Dummy"),
    }


def unavailable_video_drivers() -> dict:
    """What this system can't run and why, value -> reason. Looks for the
    libraries, without loading them, so only when a form is being built."""

    # imported here, it asks the session, which is not there on import
    from gridplayer.utils.players.media_libs import lib_of_driver, lib_problem_text
    from gridplayer.utils.players.video_driver import is_hw_video_possible
    from gridplayer.utils.system.compositor_linux import is_compositor_running

    reasons = {}

    for driver in video_drivers():
        lib = lib_of_driver(driver)
        said = lib and lib_problem_text(lib)
        if said:
            reasons[driver] = said

    # Installing a library wouldn't help with this, so it goes over it. With
    # an X server, a restart on X11 does: see the notice
    if not is_compositor_running():
        #: why VLC Hardware is greyed out on Linux: X11 with nothing to
        #: compose windows, so the controls would hide the video
        reasons[VideoDriver.VLC_HW] = translate("SettingsDialog", "Needs a compositor")
    elif not is_hw_video_possible():
        #: why VLC Hardware is greyed out on Linux
        reasons[VideoDriver.VLC_HW] = translate("SettingsDialog", "Needs X11")

    return reasons


def video_driver_processes() -> dict:
    return {
        False: translate("SettingsDialog", "Multi-process"),
        True: translate("SettingsDialog", "Single process"),
    }


def hw_crop_borders() -> dict:
    return {
        HWCropBorderOffset.AUTO: translate("SettingsDialog", "Auto"),
        HWCropBorderOffset.DISABLED: translate("SettingsDialog", "Disabled"),
        HWCropBorderOffset.PX2: translate("SettingsDialog", "2 px"),
        HWCropBorderOffset.PX4: translate("SettingsDialog", "4 px"),
        HWCropBorderOffset.PX6: translate("SettingsDialog", "6 px"),
        HWCropBorderOffset.PX8: translate("SettingsDialog", "8 px"),
        HWCropBorderOffset.PX10: translate("SettingsDialog", "10 px"),
        HWCropBorderOffset.PX12: translate("SettingsDialog", "12 px"),
    }


def log_levels() -> dict:
    return {
        LOG_DISABLED: translate("ErrorLevel", "None"),
        logging.CRITICAL: translate("ErrorLevel", "Critical"),
        logging.ERROR: translate("ErrorLevel", "Error"),
        logging.WARNING: translate("ErrorLevel", "Warning"),
        logging.INFO: translate("ErrorLevel", "Info"),
        logging.DEBUG: translate("ErrorLevel", "Debug"),
    }


def vlc_log_levels() -> dict:
    return {
        LOG_DISABLED: translate("ErrorLevel", "None"),
        logging.ERROR: translate("ErrorLevel", "Error"),
        logging.WARNING: translate("ErrorLevel", "Warning"),
        logging.INFO: translate("ErrorLevel", "Info"),
        logging.DEBUG: translate("ErrorLevel", "Debug"),
    }
