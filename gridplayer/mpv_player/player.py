"""One mpv instance.

Observers and event callbacks run on python-mpv's event thread, where reading
properties may wait: what the GUI needs goes to it by signal, and everything it
does comes through command(), which never waits.
"""

import collections
import dataclasses
import hashlib
import logging
import os
import re
import threading
import time
from collections import defaultdict
from collections.abc import Callable, Iterable
from contextlib import suppress
from ctypes import c_ulonglong
from fractions import Fraction
from functools import cache, partial
from pathlib import Path
from types import ModuleType
from typing import Any, NamedTuple

from PyQt6.QtCore import QObject, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QImage

from gridplayer.drivers.wanted_tracks import (
    wanted_audio_track_id,
    wanted_subtitle_track_id,
)
from gridplayer.models.audio_device import AudioDevice, resolve_device_id
from gridplayer.models.audio_effects import AudioEffects
from gridplayer.models.chapter import Chapter
from gridplayer.models.media import (
    DISABLED_TRACK,
    AudioTrack,
    Media,
    MediaInput,
    SubtitleTrack,
    VideoTrack,
)
from gridplayer.models.subtitle_selection import SubtitleExternal, track_of_file
from gridplayer.models.subtitle_style import SubtitleStyle, put_style, style_of
from gridplayer.models.video_picture import VideoPicture
from gridplayer.mpv_player import abilities
from gridplayer.mpv_player.audio_effects import (
    effect_filters,
    eq_commands,
    unavailable_effects,
)
from gridplayer.mpv_player.conf import (
    ConfLine,
    Skip,
    Skipped,
    is_taken,
    log_skipped,
    resolve,
)
from gridplayer.mpv_player.deinterlace import (
    deinterlace_options,
    makes_field_pictures,
    unavailable_modes,
)
from gridplayer.mpv_player.picture import (
    lavfi_filter,
    shader,
)
from gridplayer.mpv_player.picture import properties as picture_props
from gridplayer.mpv_player.quality import FAST, high_options, is_high
from gridplayer.mpv_player.subtitles import (
    SubtitleView,
    subtitle_codepage,
    subtitle_limits,
    subtitle_options,
)
from gridplayer.params import env
from gridplayer.params.app_dir import get_app_cache_dir
from gridplayer.params.extensions import is_picture_name
from gridplayer.params.static import (
    LOG_DISABLED,
    VOLUME_MAXIMUMS,
    AudioChannelMode,
    MpvPictureQuality,
    VideoDeinterlace,
    VideoDeinterlaceMode,
    VideoTransform,
)
from gridplayer.utils.misc import is_url, name_of
from gridplayer.utils.players.media_libs import find_libvlc
from gridplayer.utils.qt import MILLISECONDS, translate
from gridplayer.utils.system.glibc_malloc import give_back_freed_memory
from gridplayer.utils.system.video_memory import room as video_memory_room

_log = logging.getLogger(__name__)

# What the file says to turn the picture by, in mpv's degrees clockwise
_ROTATIONS = {
    90: VideoTransform.ROTATE_90,
    180: VideoTransform.ROTATE_180,
    270: VideoTransform.ROTATE_270,
}
_DEGREES = {transform: degrees for degrees, transform in _ROTATIONS.items()}

# What to turn the picture by for a transform, in degrees clockwise, which mpv
# adds to what the file says. The flips are painted: a filter would take away what
# hardware decoding saves. See video_frame_mpv._FLIPS.
_TURNS = {
    VideoTransform.ROTATE_90: 90,
    VideoTransform.ROTATE_180: 180,
    VideoTransform.ROTATE_270: 270,
    VideoTransform.TRANSPOSE: 90,
    VideoTransform.ANTITRANSPOSE: 90,
}

# libmpv's software renderer leaves out a file's rotation and video-rotate, and
# shaders. There, filters turn the picture, after any deinterlacing, and flip it
# where a shader would: see _turn_by and set_flip_in_mpv.
_TURN_FILTERS = {
    90: "lavfi=[transpose=clock]",
    180: "lavfi=[hflip,vflip]",
    270: "lavfi=[transpose=cclock]",
}
_FLIP_FILTERS = {(True, False): "lavfi=[hflip]", (False, True): "lavfi=[vflip]"}

# Flipping what mpv has drawn flips any subtitle in it too. While there is one, mpv
# flips the picture itself, by this. Not always: with any shader mpv leaves its fast
# path, and 4 videos of 1080p60 flipped on an i7-4790K's GPU lost half their frames.
_FLIP_SHADER = """//!HOOK OUTPUT
//!BIND HOOKED
vec4 hook() {{ return HOOKED_tex(vec2({}, {})); }}
"""
_FLIP_COORDS = {
    (True, False): ("1.0 - HOOKED_pos.x", "HOOKED_pos.y"),
    (False, True): ("HOOKED_pos.x", "1.0 - HOOKED_pos.y"),
}

# How often the time goes to the GUI at most: mpv says every frame, VLC about
# four times a second, and what hangs off it was written for that.
TIME_REPORT_MS = 200

# An exact seek keeps a frame up to 5 ms short of its aim: a little more than that
# from the frame shown is the next one, however close it is.
_NEXT_FRAME_S = 0.006

# A step still not landed after this long is taken for one that never will, so as not
# to hold the next back for good. A step back far from a key frame of a big video can
# take a second.
_STEP_GIVE_UP_S = 5

# vd-lavc-skipframe: the decoder leaves out frames nothing else depends on,
# about half of them, where they're there to leave out. mpv's own frame drop
# saves the decoder no work, so past what it can do the video falls apart.
_SKIP_FRAMES = {True: "nonref", False: "default"}

# What mpv is asked to say for each of the log's levels. Its own "debug" is more than
# anyone can read at one line per packet. Errors are always asked for, for when a video
# fails, and only logged if asked for.
_MPV_LOG_LEVELS = {
    logging.DEBUG: "v",
    logging.INFO: "info",
    logging.WARNING: "warn",
}
_LOG_LEVEL_OF_MPVS = {
    "fatal": logging.CRITICAL,
    "error": logging.ERROR,
    "warn": logging.WARNING,
    "info": logging.INFO,
}

# What mpv said last, for when a video fails
_LOG_LINES_KEPT = 20

# How long the reason for a failure takes to follow it: mpv's log comes after its events
_FAILURE_REASON_WAIT_S = 0.1

# What mpv has an option of its own for, which it would otherwise send as well as
# what it's told. The rest it's told as they are: see start.
_HEADER_OPTIONS = {"user-agent": "user-agent", "referer": "referrer"}

# The ways out mpv is to try on Linux: see _options. Pulse first, PipeWire's own
# second, on PipeWire too: started on a sink that had gone to sleep after a few
# quiet seconds, mpv's PipeWire output keeps a clock that runs at three quarters
# of the speed for the first 5 s or so, and the video plays that slow with it
# (libmpv 0.37). Its pulse output starts at speed. A video turned away by the
# server's 64 clients takes PipeWire's output, as it fails at once.
_LINUX_AUDIO_OUTPUTS = ("pulse", "pipewire", "alsa")


def _linux_audio_outputs() -> tuple[str, ...]:
    """Those, PipeWire's left out with no PipeWire server to be had. Giving up on
    one, mpv's output could wait for good on a thread of PipeWire's that never
    stopped (libmpv 0.41, Ubuntu 26.04), and the video with it."""

    if _has_pipewire_server():
        return _LINUX_AUDIO_OUTPUTS

    return tuple(output for output in _LINUX_AUDIO_OUTPUTS if output != "pipewire")


def _has_pipewire_server() -> bool:
    """Whether PipeWire's socket is there, looked for where its library does."""

    remote = Path(os.environ.get("PIPEWIRE_REMOTE") or "pipewire-0")

    if remote.is_absolute():
        return remote.exists()

    runtime_dir = os.environ.get("PIPEWIRE_RUNTIME_DIR") or os.environ.get(
        "XDG_RUNTIME_DIR"
    )

    return bool(runtime_dir) and (Path(runtime_dir) / remote).exists()


# The proxy's links look like no file, and an FFmpeg that's picky about that turns down a
# playlist's segments. Debian 12's is, with a libmpv too old to say otherwise: mpv then
# reads one segment as if it were the video, says it plays, and runs out of it. Left as
# it is for any other playlist: the check keeps one from pointing its player at what's
# no media.
_ANY_SEGMENT_LINK = "extension_picky=0,allowed_segment_extensions=ALL"

# Down to two channels by mpv's own mix first: lavfi's turns a surround track down
_FROM_STEREO = "format=channels=stereo,lavfi=[pan=stereo|{}]"

# What to put on the two channels for each channel mode that moves them about, compared
# with what VLC sends a sound server. Mono is at half of each, as there: mpv's own mix
# would clip whatever is in both. Stereo and Dolby Surround are the plain mix, Dolby being
# that on VLC too, and so is Headphones where there's no _ROOM_FILTER. All of them go out
# on two channels: a sound server is free to turn one down, as PipeWire does.
_CHANNEL_PANS = {
    AudioChannelMode.RSTEREO: "c0=c1|c1=c0",
    AudioChannelMode.LEFT: "c0=c0|c1=c0",
    AudioChannelMode.RIGHT: "c0=c1|c1=c1",
    AudioChannelMode.MONO: "c0=0.5*c0+0.5*c1|c1=0.5*c0+0.5*c1",
}

# Headphones on a surround track, with the file VLC does it with where VLC has one:
# the levels of VLC's own spatialaudio, measured. Where it has none, as on Linux, VLC
# plays the plain mix as well.
_ROOM_FILE = "hrtfs/dodeca_and_7channel_3DSL_HRTF.sofa"
_ROOM_FILTER = "lavfi=[sofalizer=sofa={}:gain=8.1:lfegain=3]"

# What's safe to say inside a filter, and what libmysofa can open
_ROOM_FILE_CHARS = re.compile(r"[A-Za-z0-9 ./:()_-]+")

# mpv's mix turns one channel into two down by 3 dB, where VLC has it as it is. Only
# for a track with one channel: this raises anything else that goes through the mix.
# Two it has to be, as with Mono: left to a sound server it can come out 3 dB down too.
_ONE_CHANNEL_UP = "rematrix_volume=1.41421356"

# what mpv calls whichever way out the machine is using
_SYSTEM_DEVICE = "auto"

# How long the list of those lasts: long enough for a whole grid opening to share one
_AUDIO_DEVICES_KEPT_S = 5
# How long mpv has to list them. Ubuntu 26.04's, with no PipeWire server running,
# could never come back (in pw_thread_loop_stop), and every video waited behind it
_AUDIO_DEVICES_WAIT_S = 5

# Told by what the filter says as it starts, for the whole run: what stops it stops it
# for every video, the file or a libmpv made without the filter
_ROOM_FILTER_BROKE = threading.Event()
# ("No such filter: 'sofalizer'" from FFmpeg without it, as Homebrew's)
_ROOM_FILTER_FAILURES = re.compile(r"Parsed_sofalizer|filter:? 'sofalizer'")

# The deinterlace modes this libmpv can't start, for the whole run, so that no later
# video changes decoder for one. Made without the GPL parts it has no fieldmatch.
_REFUSED_MODES = set()

# Frames still on the GPU stop a filter for good, so these come back to the CPU for it
_HWDEC_TO_CPU = "auto-copy"
_HWDEC_ON_CPU = re.compile(r"no|.*-copy")


@cache
def _room_file() -> str | None:
    """VLC's file for Headphones, spelled for a filter. None to play the plain mix."""

    libvlc = find_libvlc()

    if libvlc is None:
        return None

    lib_dir = Path(libvlc).parent
    # beside libVLC, or as VLC.app has it on macOS, in share beside its lib
    places = (lib_dir / _ROOM_FILE, lib_dir.parent / "share" / _ROOM_FILE)
    path = next((place.resolve() for place in places if place.is_file()), None)

    if path is None or not _ROOM_FILE_CHARS.fullmatch(path.as_posix()):
        return None

    return path.as_posix().replace(":", "\\\\:")


def _flip_shader_file(flip: tuple[bool, bool]) -> str | None:
    """Where the shader is: mpv only reads them from a file. Written each time, it
    being only asked for when a flip changes, as clearing the cache takes it away."""

    is_across, _ = flip
    path = get_app_cache_dir() / f"mpv_flip_{'across' if is_across else 'up_down'}.hook"

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_FLIP_SHADER.format(*_FLIP_COORDS[flip]), encoding="ascii")
    except OSError:
        _log.exception("Could not write the shader for a flip")
        return None

    return str(path)


_EFFECTS_SHADER_PREFIX = "mpv_effects_"
_EFFECTS_SHADER_KEPT_S = 24 * 60 * 60
# those written in this run: each cell with a slider moved asks for the same
_effects_shaders_written: set[Path] = set()


def _effects_shader_file(picture: VideoPicture) -> str | None:
    """Where the shader of the picture's effects is, None for none. mpv reads
    a file once and keeps it, so each shader is a file of its own, named by
    what's in it: a slider moved makes a few. Those not written for a day go
    as the first is written in a run."""

    text = shader(picture)

    if text is None:
        return None

    digest = hashlib.sha1(text.encode("ascii")).hexdigest()[:12]
    folder = get_app_cache_dir()
    path = folder / f"{_EFFECTS_SHADER_PREFIX}{digest}.hook"

    # another copy of the player may have cleared it as old
    if path in _effects_shaders_written and path.exists():
        return str(path)

    try:
        folder.mkdir(parents=True, exist_ok=True)
        _clear_old_effects_shaders(folder)
        path.write_text(text, encoding="ascii")
    except OSError:
        _log.exception("Could not write the shader for the picture's effects")
        return None

    _effects_shaders_written.add(path)

    return str(path)


@cache
def _clear_old_effects_shaders(folder: Path) -> None:
    """Once a run."""

    too_old = time.time() - _EFFECTS_SHADER_KEPT_S

    for path in folder.glob(f"{_EFFECTS_SHADER_PREFIX}*.hook"):
        with suppress(OSError):
            if path.stat().st_mtime < too_old:
                path.unlink()


def _screenshot_image(result: Any) -> QImage | None:
    """screenshot-raw's picture, its own copy, as mpv gives it: blue, green, red and
    a byte left out, which is Qt's RGB32 on a little endian CPU."""

    if not result or result.get("format") != "bgr0":
        return None

    width, height, stride = result["w"], result["h"], result["stride"]
    data = result["data"]

    if width <= 0 or height <= 0 or len(data) < stride * height:
        return None

    return QImage(data, width, height, stride, QImage.Format.Format_RGB32).copy()


class WindowPicture(NamedTuple):
    """Where all of the picture goes in mpv's own window, in the window's pixels:
    its size, the margins mpv leaves out at the left, top, right and bottom, and
    the picture's place and size in what's left, past its edges as far as it goes.

    mpv cuts the picture to what's left in whole pixels of the picture and
    stretches that over it: where an edge isn't on one, the picture is up to a
    pixel of it off, 30 px at 10x. See VideoFrameMpvWindow._placed.
    """

    window: tuple[int, int]
    margins: tuple[int, int, int, int]
    picture: tuple[int, int, int, int]


def _placing_options(placed: WindowPicture, dims: tuple[int, int]) -> dict[str, str]:
    """mpv's options for it, its picture at its own size from the top left corner
    to start with (see _own_window_options), each so that mpv's sums, which cut
    to whole pixels, land on the pixel asked for."""

    window_w, window_h = placed.window
    left, top, right, bottom = placed.margins
    x, y, width, height = placed.picture
    picture_w, picture_h = dims

    def share(pixels: int, of: int) -> str:
        # a margin is that share of the window, cut to whole pixels
        return f"{(pixels + 0.5) / of:.9g}"

    return {
        "keepaspect": "yes",
        "video-margin-ratio-left": share(left, window_w),
        "video-margin-ratio-top": share(top, window_h),
        "video-margin-ratio-right": share(right, window_w),
        "video-margin-ratio-bottom": share(bottom, window_h),
        # the scaled size is cut to whole pixels, and the place, moved by a
        # share of that, towards 0
        "video-scale-x": f"{(width + 0.5) / picture_w:.9g}",
        "video-scale-y": f"{(height + 0.5) / picture_h:.9g}",
        "video-pan-x": f"{(x - 0.25) / width:.9g}",
        "video-pan-y": f"{(y - 0.25) / height:.9g}",
    }


def audio_chain(
    mode: AudioChannelMode,
    track_channels: int,
    effects: AudioEffects | None = None,
) -> dict:
    """The options that make a channel mode out of a track with this many channels,
    and the sound's effects after it."""

    audio_filter = ""

    if mode in _CHANNEL_PANS:
        audio_filter = _FROM_STEREO.format(_CHANNEL_PANS[mode])

    elif mode == AudioChannelMode.HEADPHONES and track_channels > 2:
        room_file = None if _ROOM_FILTER_BROKE.is_set() else _room_file()

        if room_file is not None:
            audio_filter = _ROOM_FILTER.format(room_file)

    is_one_channel = track_channels == 1
    is_left_to_mpv = mode == AudioChannelMode.UNSET and not is_one_channel

    if effects is not None:
        chain = [audio_filter] if audio_filter else []
        audio_filter = ",".join(chain + effect_filters(effects, abilities.known()))

    return {
        "audio-swresample-o": _ONE_CHANNEL_UP if is_one_channel else "",
        "af": audio_filter,
        "audio-channels": "auto-safe" if is_left_to_mpv else "stereo",
    }


# mpv's own scripts, which load_scripts leaves running: stats, the console and,
# from 0.39, the menus they share. None of them is used, and each is a Lua
# state on a thread of its own, 5 threads a video on 0.41. The console's option
# took another name in 0.39, the old one kept as a warning. ytdl is the hook
# that hands links to yt-dlp: links are the app's to resolve. A libmpv built
# without Lua, as the Flatpak's, has none of these.
_BUILT_IN_SCRIPTS = (
    "ytdl",
    "load-stats-overlay",
    "load-console",
    "load-auto-profiles",
    "load-commands",
    "load-select",
    "load-positioning",
    "load-context-menu",
)
_OLD_CONSOLE = "load-osd-console"


class _BuiltInScripts:
    """The options that leave mpv's own scripts out, of those this libmpv has:
    asking one it lacks would stop it starting. Read once, from an mpv started
    for it, as nothing can be asked before one has."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._options: dict[str, bool] | None = None

    def off(self, mpv_module: ModuleType) -> dict[str, bool]:
        with self._lock:
            if self._options is None:
                self._options = self._read(mpv_module)

            return self._options

    @staticmethod
    def _read(mpv_module: ModuleType) -> dict[str, bool]:
        try:
            reader = mpv_module.MPV(vo="null", ao="null", load_scripts=False)
        # what a libmpv that won't take what it's asked can raise
        except Exception:
            _log.exception("Could not read mpv's options")
            return {}

        try:
            known = set(reader.options or ())
        except Exception:
            _log.exception("Could not read mpv's options")
            return {}
        finally:
            reader.terminate()

        if "load-console" in known:
            known.discard(_OLD_CONSOLE)

        return {
            name.replace("-", "_"): False
            for name in (*_BUILT_IN_SCRIPTS, _OLD_CONSOLE)
            if name in known
        }


_BUILT_IN_SCRIPTS_OFF = _BuiltInScripts()


class _AudioDevices:
    """The ways out of the machine, read by an mpv that does nothing else.

    One that has read the list stays connected to the sound server for as long as it
    lives. That's a client more for each video, and PulseAudio takes 64: at 32 cells the
    rest fell silent, and nothing else on the machine could connect either.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._read_at: float | None = None
        self._devices: tuple[AudioDevice, ...] = ()
        # mpv never came back with them: not asked again, there'd be a thread
        # stuck for each time
        self._is_stuck = False

    def read(self, mpv_module: ModuleType) -> tuple[AudioDevice, ...]:
        with self._lock:
            if self._is_stuck:
                return ()

            now = time.monotonic()

            if self._read_at is None or now - self._read_at > _AUDIO_DEVICES_KEPT_S:
                devices = self._read_in_time(mpv_module)

                if devices is None:
                    self._is_stuck = True
                    return ()

                self._devices = devices
                self._read_at = now

            return self._devices

    def _read_in_time(self, mpv_module: ModuleType) -> tuple[AudioDevice, ...] | None:
        """None if mpv hasn't said in time, the thread asking left to it."""

        read = []

        def _read() -> None:
            try:
                read.append(self._read_from_mpv(mpv_module))
            except Exception:
                _log.exception("Could not read the audio devices")
                read.append(())

        reader = threading.Thread(target=_read, name="AudioDevices", daemon=True)
        reader.start()
        reader.join(_AUDIO_DEVICES_WAIT_S)

        if not read:
            _log.warning(
                f"mpv didn't list the audio devices in {_AUDIO_DEVICES_WAIT_S} s,"
                " going on without them"
            )
            return None

        return read[0]

    @staticmethod
    def _read_from_mpv(mpv_module: ModuleType) -> tuple[AudioDevice, ...]:
        try:
            reader = mpv_module.MPV(
                vo="null",
                ao="null",
                load_scripts=False,
                **_BUILT_IN_SCRIPTS_OFF.off(mpv_module),
            )
        # what a libmpv that won't take what it's asked can raise
        except Exception:
            _log.exception("Could not read the audio devices")
            return ()

        try:
            return devices_of_first_output(
                reader.audio_device_list or [],
                _linux_audio_outputs() if env.IS_LINUX else None,
            )
        finally:
            reader.terminate()


_AUDIO_DEVICES = _AudioDevices()


def _pixels(size: tuple[int, int] | None) -> int | None:
    return size[0] * size[1] if size else None


def calc_fit_size(
    size: tuple[int, int], box: tuple[int, int] | None
) -> tuple[int, int]:
    """A picture this size fitted into a box, no bigger than it is."""

    width, height = size

    if box is None or not all(box):
        return width, height

    scale = min(1.0, box[0] / width, box[1] / height)

    return max(round(width * scale), 2), max(round(height * scale), 2)


class MpvPlayer(QObject):
    media_loaded = pyqtSignal(Media)
    playback_restarted = pyqtSignal()
    time_changed = pyqtSignal(MILLISECONDS)
    # a step_frame landed, the time where said just before
    frame_stepped = pyqtSignal()
    paused_changed = pyqtSignal(bool)
    video_size_changed = pyqtSignal(int, int, object)
    failed = pyqtSignal(str, tuple)
    end_reached = pyqtSignal()
    tracks_changed = pyqtSignal(Media)
    chapters_changed = pyqtSignal(Media)

    render_context_ready = pyqtSignal()
    terminated = pyqtSignal(object)
    # Into its own window: held before it makes its output, or lets go of it,
    # until let go on by let_output_start, and then that done. See
    # MpvRenderService.add_own_window.
    output_due = pyqtSignal(object)
    output_done = pyqtSignal()
    # High picture quality taken up or left: Copy and Shared render at the size
    # shown for it, see is_scaling_high
    scaling_changed = pyqtSignal()

    def __init__(
        self,
        mpv_module: ModuleType,
        media_input: MediaInput,
        hwdec: str,
        wake_renderer: Callable[[], object],
        skip_frames: bool = False,
        picture_quality: MpvPictureQuality = MpvPictureQuality.FAST,
        direct_rendering: bool = True,
        is_software: bool = False,
        cpu_when_low: bool = False,
        log_level: int = LOG_DISABLED,
        wid: int | None = None,
        conf: list[ConfLine] | None = None,
    ) -> None:
        super().__init__()

        self._log = logging.getLogger(self.__class__.__name__)

        # once a run, for the menus as well
        abilities.ask(mpv_module)

        self._mpv_module = mpv_module
        self.media_input = media_input
        self._hwdec = hwdec
        self._skip_frames = skip_frames
        self._picture_quality = picture_quality
        # the scaling options as last sent, and High's, mpv's own: see quality.py
        self._quality_sent = FAST
        self._high_quality = FAST
        self._is_scaling_high = False
        # the part of the picture on show, see set_shown_size
        self._shown_size: tuple[int, int] | None = None
        self._shown_source: tuple[int, int] | None = None
        self._direct_rendering = direct_rendering
        # drawn by libmpv's software renderer: see _TURN_FILTERS
        self._is_software = is_software
        # on the CPU if there's no room left on the GPU as it starts: see
        # _pick_decoder
        self._is_decoder_due = cpu_when_low and hwdec != "no"
        # room on the GPU given to it, until its decoder has it
        self._memory_claim: object | None = None
        # the picture as mpv was last told it, for what changed
        self._picture_sent = media_input.video.picture
        # the software renderer's: see _TURN_FILTERS, and picture.py for adjust's
        self._picture_filters = {
            "adjust": self._adjust_filter(media_input.video.picture)
            if is_software
            else "",
            "turn": "",
            "flip": "",
        }
        self._shown_video_track: VideoTrack | None = None
        # degrees clockwise the turn filter turns the picture by, after what
        # video-params says of it
        self._turn = 0
        # the whole of the video filters, as last sent
        self._filters_sent = ""
        self._log_level = log_level
        # mpv drawing into this native window itself, with its own output,
        # rather than through the render API: see video_frame_mpv_window
        self._wid = wid
        # its hook held as it's preloaded, see _hold_output
        self._held_hook: int | None = None
        # a video track turned on with none shown, or off: set in its turn, as
        # it makes or lets go of the output (see _select_video_track)
        self._track_due: int | None = None
        # what the output is to be once let go on: up, or gone for a track off;
        # and what it is, as mpv last said
        self._is_output_wanted = True
        self._is_output_up = False
        self._wake_renderer = wake_renderer
        self._subtitle_view = SubtitleView()
        self._subtitle_options = {}
        self._flip_in_mpv: tuple[bool, bool] | None = None
        # our user shaders, by what they do, and the list as mpv was last told
        # it: see _send_shaders
        self._shader_files: dict[str, str | None] = {
            "effects": None
            if is_software
            else _effects_shader_file(media_input.video.picture),
            "flip": None,
        }
        self._shaders_sent: tuple[str, ...] = ()
        # where all of the picture goes in its own window, see set_window_picture
        self._window_picture: WindowPicture | None = None
        self._window_options: dict[str, str] = {}

        # GUI thread. python-mpv sends async commands through a handle that
        # shutdown destroys: one sent after terminate() is a use-after-free in
        # libmpv, not an error. See command().
        self._is_closing = False
        # terminate() on its way, nothing more to be sent: see _let_hook_go
        self._is_terminating = False

        # the picture's size as mpv draws it, turned as the file says
        self._dims: tuple[int, int] | None = None
        # the box a frame fits into until the view says better, and then that
        self._box: tuple[int, int] | None = None
        self._render_size: tuple[int, int] | None = None
        # the size wanted over all of those for now, see hold_render_size
        self._held_size: tuple[int, int] | None = None
        # the cell isn't hidden: see set_on_show
        self.is_on_show = True

        self.is_paused = media_input.video.is_paused
        # what it was last told, which it says it is only a moment later
        self.is_pause_asked = media_input.video.is_paused
        self._last_time_sent: int | None = None
        # mpv says the time as it changes only while paused: see _follow_time
        self._is_time_observed = False
        self._time_reads = QTimer(self)
        self._time_reads.setInterval(TIME_REPORT_MS)
        self._time_reads.timeout.connect(self._read_time)
        # What a restart asks: where it landed, and whether its frames are
        # interlaced. See _AskedOneAtATime
        self._landing_asks = _AskedOneAtATime(
            lambda on_read: self._ask_time(on_read=on_read)
        )
        self._frame_asks = _AskedOneAtATime(self._ask_frame_interlaced)
        # a seek to a key frame forwards, as (from, exactly), once mpv has it: see
        # seek_key_frame. Counted, so only the last one made is.
        self._forward_seek: tuple[float, float] | None = None
        self._seeks_made = 0
        # The seek that is a step_frame on its way, the same once mpv has taken it
        # (a restart before that is another seek's), and the steps asked for since,
        # to go one after another: mpv adds a seek to one on its way, and turns down
        # a step back.
        self._step_seek: int | None = None
        self._step_taken: int | None = None
        self._steps_due: collections.deque[int] = collections.deque()
        self._step_sent_at = 0.0
        # a live stream stopped for being paused, or opening again after it, with the
        # last picture still up: mpv only has black to draw until it's playing again
        self.is_picture_held = False

        self._is_media_read = False
        self._media: Media | None = None
        self._audio_devices: tuple[AudioDevice, ...] = ()
        self.has_restarted = False
        self._channel_mode = media_input.video.audio_channel_mode
        self._effects = media_input.video.audio_effects
        # of the track being heard, 0 for none or not saying
        self._heard_channels = 0
        self._audio_chain = audio_chain(AudioChannelMode.UNSET, 0)
        self._log_lines = collections.deque(maxlen=_LOG_LINES_KEPT)
        self._has_failed = False
        # a yes or no before 0.40, to be asked once there's an mpv to ask
        self._has_auto_deinterlace = False
        # a frame has said so, for as long as this video is open
        self._is_interlaced = False
        # mpv's own deinterlacer at work, with "auto": None until mpv says
        self._is_own_deinterlacing: bool | None = None
        self._hwdec_current = hwdec
        # Held for anything sent to mpv or read from it, from whichever thread, with
        # _is_closing looked at inside. What's worked out goes in that order, and never
        # with no handle: terminate() takes it away at once, while the event thread goes
        # on being told things, and that's a crash, not an error.
        self._telling = threading.RLock()
        # what mpv was last told
        self._deinterlace_options = {
            "deinterlace": "no",
            "vf": "",
            "hwdec": self._hwdec_for(self._deinterlace_wanted()["vf"]),
        }

        self.mpv = mpv_module.MPV(
            log_handler=self._on_log,
            loglevel=_mpv_log_level(log_level),
            # how the picture is scaled, Fast to start with: see _apply_quality
            **{
                **{name.replace("-", "_"): value for name, value in FAST.items()},
                **self._options(),
            },
        )

        # read now, for the renderer's first render context: see FrameFences
        if env.MPV_VERSION is None:
            env.MPV_VERSION = (self.mpv.mpv_version or "").removeprefix("mpv ") or None

        # nothing's loading yet, so this has nothing to wait for
        self._subtitle_limits = subtitle_limits(self.mpv.option_info)
        deinterlace_info = self.mpv.option_info("deinterlace") or {}
        self._high_quality = high_options(self.mpv.option_info)
        self._has_auto_deinterlace = "auto" in deinterlace_info.get("choices", ())
        # mpv.conf's options, see _apply_conf, and the names set from it
        self._conf, skipped = resolve(
            conf or [], self.mpv.option_info, is_direct=self._wid is not None
        )
        log_skipped(skipped)
        self._conf_names: set[str] = set()

        self.mpv.register_event_callback(self._on_event)
        self.mpv.observe_property("video-params", self._on_video_params)
        self._follow_time()
        self._time_reads.start()
        self.mpv.observe_property("pause", self._on_pause)
        self.mpv.observe_property("hwdec-current", self._on_hwdec)
        self.mpv.observe_property("chapter-list", self._on_chapter_list)
        self.mpv.observe_property("eof-reached", self._on_eof)

        if self._has_auto_deinterlace:
            self.mpv.observe_property("deinterlace-active", self._on_deinterlace_active)

        if self._wid is not None:
            self.mpv.observe_property("vo-configured", self._on_vo_configured)

        self._hook_add("on_preloaded")

    def _options(self) -> dict:
        media_input = self.media_input

        options = {
            "vo": "libmpv",
            # d3d11va has no OpenGL interop on desktop GL: asking for it gives
            # silent CPU decoding. "auto" lands on nvdec on NVIDIA.
            "hwdec": self._deinterlace_options["hwdec"],
            # The default of 6 costs 130 MB VRAM per 1080p 10-bit video. If the
            # pool does run out mpv falls back to a -copy mode by itself:
            # hwdec-current says so, see _on_hwdec. Deinterlacing holds more
            # frames, and was no trouble at 9 cells of 1080i on NVDEC or VAAPI.
            # Not for Direct, see below.
            "hwdec_extra_frames": 0,
            # Software decoding only. The default is a thread per core, and
            # each holds frames: 110 MB more RAM per 1080p video, 290 at 4K,
            # for no fewer dropped frames in anything measured.
            "vd_lavc_threads": 4,
            "vd_lavc_skipframe": _SKIP_FRAMES[self._skip_frames],
            # see VideoRenderer._render
            "video_timing_offset": 0,
            # The picture fills the frame, the surface places it
            "keepaspect": False,
            "loop_file": "inf",
            "keep_open": "always",
            # the only pause that's not asked for, and it would be kept with the video
            "keep_open_pause": False,
            # a picture stays: the cell says when to move on, see
            # video_block_still.py
            "image_display_duration": "inf",
            "mute": True,
            # mpv refuses a volume past 130% otherwise: as far as a video's
            # maximum may go
            "volume_max": max(VOLUME_MAXIMUMS),
            "osd_level": 0,
            "demuxer_max_bytes": "32MiB",
            "demuxer_max_back_bytes": "16MiB",
            "input_default_bindings": False,
            "input_vo_keyboard": False,
            # files beside a video are only offered once asked for
            "audio_file_auto": "no",
            "sub_auto": "no",
            "cover_art_auto": "no",
            # what the settings say reaches ASS and SSA no more than on VLC, but for
            # where they stand: see subtitles.py
            "sub_ass_override": "yes",
            "load_scripts": False,
            **_BUILT_IN_SCRIPTS_OFF.off(self._mpv_module),
            "pause": media_input.video.is_paused,
        }

        if env.IS_LINUX:
            # On a machine with no sound to be had, mpv otherwise tries every
            # output it knows: JACK and SDL don't take being started by several
            # videos at once, which hangs or crashes.
            options["ao"] = ",".join(_linux_audio_outputs())

        # Without a sound device a video plays on silently, a sound only so:
        # mpv otherwise ends a file that is only sound with an error, as VLC
        # doesn't (a Windows runner of CI, with no sound device at all).
        options["audio_fallback_to_null"] = True

        # The software renderer scales with zimg by default, lanczos with
        # dithering: on 4 cores of a Haswell, 190% of a core for one 1080p video
        # against 107% this way, and 22 fps at 16 against 30. swscale's fast
        # bilinear looks as the OpenGL renderer's bilinear does. It works on the
        # render thread, at a third of a core for 16 of 1080p60 on Windows.
        if self._is_software:
            options["sws_allow_zimg"] = False
            options["sws_scaler"] = "fast-bilinear"

        # Where the CPU decodes into what OpenGL draws from. NVIDIA's driver on Windows
        # keeps about 1.5 MB of those buffers for each video closed; without them, a
        # copy a frame, which costs only once the CPU is short. On is mpv's own default.
        if not self._direct_rendering:
            options["vd_lavc_dr"] = "no"

        if self._wid is not None:
            # the render API's, see VideoRenderer._render: mpv's own timing here
            del options["video_timing_offset"]
            # Direct decodes into a fixed pool of frames (d3d11va), and with none
            # extra AV1 runs out at once: of 1080p60 from YouTube, mpv went
            # through every decoder in 7 s, to the CPU's. Two were enough for
            # a clip made by libaom; mpv's own default of 6 leaves room for more.
            del options["hwdec_extra_frames"]
            options.update(self._own_window_options())

        if media_input.is_audio_only:
            options["vid"] = "no"

        if media_input.is_proxied:
            options["demuxer_lavf_o"] = _ANY_SEGMENT_LINK

        # Going into what's cached sends mpv on to where that ends, a fragment at a time,
        # to carry on from there, and the next seek waits for it. On a YouTube file, a seek
        # back after one into the cache stopped the video for 25 s and more. Only for these:
        # on HLS of TS segments, seeks with no cache leave the sound up to 0.8 s behind,
        # catching up over 6 s, which they don't here, on YouTube's HLS with a file for
        # the sound either.
        if media_input.has_fragmented_file:
            options["demuxer_seekable_cache"] = "no"

        video = media_input.video

        # as it starts, rather than starting the sound over once it has. The channel
        # mode goes by the track: see _pick_tracks
        options["audio_delay"] = video.audio_delay_ms / 1000
        options["sub_delay"] = video.subtitle_delay_ms / 1000

        # as with VLC, for what isn't UTF-8 already. Nothing named, mpv works it out.
        if video.subtitle_encoding:
            options["sub_codepage"] = subtitle_codepage(video.subtitle_encoding)

        if self._is_software:
            # turned by a filter instead, as it starts: see _pick_turn
            options["video_rotate"] = "no"
        elif video.transform in _TURNS:
            options["video_rotate"] = _TURNS[video.transform]

        # the software renderer's are filters, sent with the turn
        if not self._is_software:
            options.update(
                {
                    name: value
                    for name, value in picture_props(video.picture).items()
                    if value
                }
            )

        # a random start is only known with the length: see _pick_random_start
        if video.current_position and not media_input.is_live:
            options["start"] = str(video.current_position / 1000)

        return options

    def _own_window_options(self) -> dict:
        """mpv's own output, into the window it's given: on Windows Direct3D 11,
        where hardware decoding stays on the GPU (d3d11va), unlike into OpenGL."""

        options = {
            "vo": "gpu",
            "wid": self._wid,
            # its own window's: the cell's overlay, on top, takes the mouse
            "input_cursor": False,
            "cursor_autohide": "no",
            # for set_window_picture: the picture at its own size, from the top
            # left corner, before it's scaled and moved
            "video_unscaled": True,
            "video_align_x": -1,
            "video_align_y": -1,
            # The line laid out by all of the picture, as where the window is over
            # all of it, rather than by the window over the part on show. With the
            # picture past the window's edges mpv up to 0.38 shrank it as much
            # again (fixed by 42e9f302df): 14 px wide on 0.37, turned in Fill.
            "sub_use_margins": False,
            "sub_scale_with_window": False,
        }

        if env.IS_WINDOWS:
            options["gpu_api"] = "d3d11"
        else:
            # The window is an X11 one. Left to itself, mpv on a Wayland desktop
            # takes Wayland, which knows nothing of it: a surface of its own,
            # over the whole screen.
            options["gpu_context"] = "x11egl"

        return options

    def _hook_add(self, name: str) -> None:
        # python-mpv doesn't have these. Hooks are the client's that added them,
        # and its events are on this handle.
        self._mpv_module.backend.mpv_hook_add(
            self.mpv._event_handle, c_ulonglong(0), name.encode(), 0
        )

    def _hook_continue(self, hook_id: int) -> None:
        self._mpv_module.backend.mpv_hook_continue(
            self.mpv._event_handle, c_ulonglong(hook_id)
        )

    # Render thread --------------------------------------------------------

    def render_size(self) -> tuple[int, int] | None:
        """The size of the next frame, None while the picture's isn't known."""

        if self._dims is None or self.is_picture_held:
            return None

        return (
            self._held_size or self._render_size or calc_fit_size(self._dims, self._box)
        )

    def is_drawn(self) -> bool:
        """Whether its frames are drawn: on show, or a screenshot waiting on one."""

        return self.is_on_show or self._held_size is not None

    def on_render_context_ready(self) -> None:
        # not from here: this thread never waits on the core
        self.render_context_ready.emit()

    def on_render_context_gone(self) -> None:
        """The last of the render side, so mpv can go. It can take a moment."""

        self._is_closing = True

        threading.Thread(
            target=self._terminate, name="mpv terminate", daemon=True
        ).start()

    def _terminate(self) -> None:
        with self._telling:
            # mpv's quit waits on it
            hook_id, self._held_hook = self._held_hook, None
            if hook_id is not None:
                self._let_hook_go(hook_id)

            self._is_terminating = True

        self.mpv.terminate()

        # what the video freed, which glibc would otherwise keep
        give_back_freed_memory()

        self._log.debug("mpv terminated")

        self.terminated.emit(self)

    # GUI thread -----------------------------------------------------------

    def start(self, box: tuple[int, int]) -> None:
        self._box = box

        self._apply_quality()
        self._apply_subtitle_options()
        self._apply_deinterlace()
        self._apply_conf()

        if self._shader_files["effects"] is not None:
            self._send_shaders()

        stream_audio = self.media_input.stream_audio
        audio_file = self.media_input.selected_audio_slave

        if stream_audio is not None:
            self.command("change-list", "audio-files", "append", stream_audio.uri)

        if audio_file is not None:
            self.command("change-list", "audio-files", "append", audio_file)

        for subtitle_file in self.media_input.selected_subtitle_slaves:
            self.command("change-list", "sub-files", "append", _path_of(subtitle_file))

        for name, value in self.media_input.http_headers.items():
            option = _HEADER_OPTIONS.get(name.lower())

            if option is not None:
                self.set_option(option, value)
            else:
                self.command(
                    "change-list", "http-header-fields", "append", f"{name}: {value}"
                )

        self.command("loadfile", self.media_input.uri)

    def close(self) -> None:
        self._is_closing = True
        self._time_reads.stop()

        self._memory_taken()

    def stop_playing(self) -> None:
        """Left with a render thread that's stuck holding its render context,
        which mpv can't go before: the core stays, but quiet. Closed or not."""

        with self._telling:
            self.mpv.command_async("stop")

    def command(self, *args: Any, **kwargs: Any) -> bool:
        """Whether it was sent: not closing, nor with mpv's queue full, which a
        flood of its own events can fill."""

        with self._telling:
            if self._is_closing:
                return False

            try:
                self.mpv.command_async(*args, **kwargs)
            except MemoryError:
                self._log.warning(f"mpv took no more commands: {args[0]} not sent")
                return False

            return True

    def set_option(self, name: str, value: object) -> None:
        # mpv.conf's own, but for the decoder, which deinterlacing needs its way
        if name in self._conf_names and name != "hwdec":
            return

        self.command("set", name, value)

    def _apply_conf(self) -> None:
        """Over the app's own, before the file opens. Each at once, for what mpv
        says of its value."""

        skipped = []

        for line in self._conf:
            # deinterlacing in a filter, with the frames on the CPU for it
            if line.name == "hwdec" and self._deinterlace_options["vf"]:
                skipped.append(Skipped(line.number, line.text, Skip.APP_OWN))
                continue

            if is_taken(self.mpv, line):
                self._conf_names.add(line.name)
            else:
                skipped.append(Skipped(line.number, line.text, Skip.BAD_VALUE))

        log_skipped(skipped)

    def seek_exact(self, at_s: float) -> None:
        self._seeks_made += 1
        self._forward_seek = None
        self._drop_steps()

        self.command("seek", at_s, "absolute+exact")

    def seek_key_frame(self, at_s: float, exact_s: float, from_s: float | None) -> None:
        """To the key frame at or before it, short of it as VLC lands, and never past
        the end. Forwards, it can be where it was or behind it, the one it was going
        from: then exactly, to exact_s, or a seek key would go nowhere or back.

        Not by so much to the key frame past it: with none after it mpv goes to the
        start, and where it's counted from is where mpv is, a little on from what it
        last said.
        """

        self._seeks_made += 1
        self._forward_seek = None
        self._drop_steps()

        if from_s is None or at_s <= from_s:
            self.command("seek", at_s, "absolute+keyframes")
            return

        # Not until mpv has it. It says so in turn with its events, so the next to say
        # playback has restarted is this one: one made before that may still say it, and
        # where that one landed is nothing to go by.
        self.command(
            "seek",
            at_s,
            "absolute+keyframes",
            callback=partial(
                self._on_forward_seek_taken, self._seeks_made, (from_s, exact_s)
            ),
        )

    @property
    def is_stepping_fields(self) -> bool:
        """Whether step_frame would go half a frame, a picture being made of each
        field: see makes_field_pictures."""

        return makes_field_pictures(
            self._deinterlace_options, self._is_own_deinterlacing
        )

    def step_frame(self, direction: int) -> None:
        """To the next frame of the video's own (1) or the one before (-1), however
        long either lasts. Asked for again before it has landed, after it: each a
        frame. frame_stepped says once the last has landed.

        Not mpv's frame-step forwards, which plays the frame: as long as the frame
        lasts, unpaused for that long."""

        with self._telling:
            is_stuck = time.monotonic() - self._step_sent_at > _STEP_GIVE_UP_S

            if self._step_seek is not None and not is_stuck:
                self._steps_due.append(direction)
            else:
                self._steps_due.clear()
                self._send_step(direction)

    def _send_step(self, direction: int) -> None:
        self._seeks_made += 1
        self._forward_seek = None
        self._step_seek = self._seeks_made
        self._step_sent_at = time.monotonic()

        taken = partial(self._on_step_taken, self._seeks_made)

        if direction > 0:
            self.command("seek", _NEXT_FRAME_S, "relative+exact", callback=taken)
        else:
            self.command("frame-back-step", callback=taken)

    def _on_step_taken(
        self, seek_no: int, error: Exception | None, _result: object
    ) -> None:
        with self._telling:
            if seek_no != self._step_seek:
                return

            if error is None:
                self._step_taken = seek_no
            else:
                # nothing to land: where it is is where the steps got to
                self._drop_steps()
                self._ask_time(is_step=True)

    def _on_step_landed(self) -> None:
        self._step_seek = self._step_taken = None

        if self._steps_due:
            self._send_step(self._steps_due.popleft())
        else:
            self._ask_time(is_step=True)

    def _drop_steps(self) -> None:
        self._step_seek = None
        self._steps_due.clear()

    def _on_forward_seek_taken(
        self,
        seek_no: int,
        forward_seek: tuple[float, float],
        error: Exception | None,
        _result: object,
    ) -> None:
        if error is None and seek_no == self._seeks_made:
            self._forward_seek = forward_seek

    def _check_forward_seek(self) -> None:
        forward_seek, self._forward_seek = self._forward_seek, None

        if forward_seek is None:
            return

        from_s, exact_s = forward_seek
        landed_s = self.mpv.time_pos

        if landed_s is not None and landed_s <= from_s:
            self.command("seek", exact_s, "absolute+exact")

    def set_pause(self, is_paused: bool) -> None:
        self.is_pause_asked = is_paused

        if self.media_input.is_live:
            self._set_live_stopped(is_paused)
        else:
            self.set_option("pause", "yes" if is_paused else "no")

    def _set_live_stopped(self, is_stopped: bool) -> None:
        """Paused, a live stream is let go of, as on VLC, and opened again wherever
        it has got to by then. Held on to, it goes on being fetched and plays on behind.
        """

        self.is_picture_held = True

        if is_stopped:
            self._stop_live()
        else:
            self.set_option("pause", "no")
            self.command("loadfile", self.media_input.uri)

        # mpv itself isn't paused, so it won't be saying
        self.is_paused = is_stopped
        self._follow_time()
        self.paused_changed.emit(is_stopped)

    def _stop_live(self) -> None:
        with self._telling:
            # Held for its turn, it's let go of now, stopped: no output is
            # wanted, and its turn passes at once (see let_output_start).
            if self._held_hook is not None and not self._is_closing:
                hook_id, self._held_hook = self._held_hook, None
                self._let_hook_go(hook_id, is_stopped=True)
            else:
                self.command("stop")

            # stopped, mpv makes no output for it: set now, not in a turn
            if self._track_due is not None:
                track_id, self._track_due = self._track_due, None
                self._set_video_track(track_id, self._video_track(track_id))

    def select_track(self, option: str, track_id: int) -> None:
        if option == "aid":
            tracks = {} if self._media is None else self._media.audio_tracks
            self._heard_channels = _track_channels(tracks, track_id)

            self._apply_audio_chain()

        if option == "vid":
            self._select_video_track(track_id)
            return

        self.set_option(option, _track_option(track_id))

    def _select_video_track(self, track_id: int) -> None:
        # its tracks not read yet: nothing to tell what's shown by
        if self._media is None:
            self.set_option("vid", _track_option(track_id))
            return

        track = self._video_track(track_id)

        with self._telling:
            # another track can be turned another way, which only the filter does here
            if self._is_software:
                self._turn_by(track)
                self._send_filters()

            # Into its own window, a picture where there was none makes an output, and
            # none where there was one lets go of it: in its turn, as it was made.
            # Another track keeps it. Held, it has none yet.
            is_due = (
                self._wid is not None
                and self._held_hook is None
                and (track is None) != (self._shown_video_track is None)
            )

            self._track_due = track_id if is_due else None

            if not is_due:
                self._set_video_track(track_id, track)

        if is_due:
            self.output_due.emit(self)

    def _set_video_track(self, track_id: int, track: VideoTrack | None) -> None:
        was_off = self._shown_video_track is None
        self._shown_video_track = track
        self.set_option("vid", _track_option(track_id))

        # Back on while paused, mpv draws a black picture and nothing after it
        # (Hardware MPV, 2 times in 4): asked to go where it is, it shows its
        # frame. A paused live stream isn't held, so has none to show.
        if (
            was_off
            and track is not None
            and self.is_paused
            and self._is_media_read
            and not self.media_input.is_live
        ):
            self.command("seek", 0, "relative+exact")

    def add_audio_file(self, uri: str) -> None:
        self._keep_for_reopening("audio-files", uri)

        # selected once it's known how many channels it has: see _on_audio_file_added
        self.command("audio-add", uri, "auto", callback=self._on_audio_file_added)

    def add_subtitle_file(self, uri: str) -> None:
        self._keep_for_reopening("sub-files", _path_of(uri))

        # not selected here: the video may be being watched with its subtitles off
        self.command(
            "sub-add", _path_of(uri), "auto", callback=self._on_subtitle_file_added
        )

    def _keep_for_reopening(self, option: str, path: str) -> None:
        """A file added goes with only what's open: a live stream opened again after a
        pause would be without it. Listed, it's opened with it, in the same place."""

        if self.media_input.is_live:
            self.command("change-list", option, "append", path)

    def set_audio_device(self, device: AudioDevice | None) -> None:
        if device is None:
            self.set_option("audio-device", _SYSTEM_DEVICE)
            return

        device_id = self._audio_device_id(device)

        if device_id is not None:
            self.set_option("audio-device", device_id)

    def set_channel_mode(self, mode: AudioChannelMode) -> None:
        self._channel_mode = mode

        self._apply_audio_chain()

    def set_audio_effects(self, effects: AudioEffects) -> None:
        """The equalizer's bands and preamp changed where they are, the rest
        with the chain set anew."""

        was, self._effects = self._effects, effects
        if effects == was:
            return

        commands = eq_commands(was, effects)
        if commands is None or "eq_preset" in unavailable_effects(abilities.known()):
            self._apply_audio_chain()
            return

        # mpv's af keeps the bands it was set with (_audio_chain): set anew
        # as the sound starts over (a track, a file), they're heard there too
        for command in commands:
            self.command(*command, callback=self._on_eq_command)

    def _on_eq_command(self, error: Exception | None, _result: object) -> None:
        # a chain mpv hasn't made yet takes none: set anew, with them
        if error:
            self._apply_audio_chain()

    def _apply_audio_chain(self) -> None:
        for option, value in self._audio_chain_changes():
            self.set_option(option, value)

    def _audio_chain_changes(self) -> list[tuple[str, str]]:
        """Only what changed: it's asked on every load, and telling mpv starts the
        sound over."""

        chain = audio_chain(self._channel_mode, self._heard_channels, self._effects)
        changes = [
            (option, value)
            for option, value in chain.items()
            if value != self._audio_chain[option]
        ]

        self._audio_chain = chain

        return changes

    def set_flip_in_mpv(self, flip: tuple[bool, bool] | None) -> bool:
        """Have mpv flip the picture, None for it not to. Whether it flips it now."""

        if flip == self._flip_in_mpv:
            return flip is not None

        if self._is_software:
            with self._telling:
                self._picture_filters["flip"] = _FLIP_FILTERS.get(flip, "")
                self._flip_in_mpv = flip
                self._send_filters()

            return flip is not None

        shader = None if flip is None else _flip_shader_file(flip)

        if flip is not None and shader is None:
            return False

        self._flip_in_mpv = flip
        self._shader_files["flip"] = shader
        self._send_shaders()

        return flip is not None

    def set_transform(self, transform: VideoTransform) -> None:
        """A turn as it plays: video-rotate, or the software renderer's filter.
        The flips are the frame's (see video_frame_mpv._FLIPS)."""

        self.media_input.video.transform = transform

        if self._is_software:
            with self._telling:
                was_turn = self._turn
                self._turn_by(self._shown_video_track)
                self._send_filters()

                # video-params, before the filters, says nothing of it: see
                # _on_video_params
                if self._dims is not None and (self._turn - was_turn) % 180:
                    self._dims = self._dims[::-1]
                    self._place_picture()
            return

        self.set_option("video-rotate", _TURNS.get(transform, 0))

    def set_picture(self, picture: VideoPicture) -> None:
        self.media_input.video.picture = picture

        was_sent = self._picture_sent
        self._picture_sent = picture

        if self._is_software:
            with self._telling:
                self._picture_filters["adjust"] = self._adjust_filter(picture)
                self._send_filters()
            return

        sent = picture_props(was_sent)
        for name, value in picture_props(picture).items():
            if value != sent[name]:
                self.set_option(name, value)

        if shader(picture) != shader(was_sent):
            self._shader_files["effects"] = _effects_shader_file(picture)
            self._send_shaders()

    def _send_shaders(self) -> None:
        """Ours, after any of mpv.conf's: the effects', on the picture as it
        is, then the flip's, on what's drawn. Ours are taken out and put
        back in that order; mpv.conf's are left as they are."""

        shaders = tuple(path for path in self._shader_files.values() if path)

        if shaders == self._shaders_sent:
            return

        for path in self._shaders_sent:
            self.command("change-list", "glsl-shaders", "remove", path)
        for path in shaders:
            self.command("change-list", "glsl-shaders", "append", path)

        self._shaders_sent = shaders

    @staticmethod
    def _adjust_filter(picture: VideoPicture) -> str:
        found = abilities.known()

        return lavfi_filter(
            picture, found.has_filters if found is not None else lambda _names: True
        )

    def take_screenshot(self, on_taken: Callable[[QImage | None], object]) -> None:
        """The picture mpv has on show, at its own size, turned and flipped as it's
        drawn, without subtitles: on_taken(QImage | None), on mpv's event thread.
        Asked for, not waited for. Commands go in the order they're sent, so it's
        the picture before any sent after it."""

        def taken(error: Exception | None, result: Any) -> None:
            on_taken(None if error else _screenshot_image(result))

        with self._telling:
            if not self._is_closing:
                self.mpv.command_async("screenshot-raw", "video", callback=taken)
                return

        on_taken(None)

    def set_window_picture(self, picture: WindowPicture | None) -> None:
        """Where all of the picture goes in mpv's own window, see WindowPicture.
        None for the picture stretched over the window, which follows its size by
        itself with nothing to tell mpv."""

        with self._telling:
            self._window_picture = picture
            self._place_picture()

    def _place_picture(self) -> None:
        if self._wid is None:
            return

        picture = self._window_picture

        # a window with no room to place it in, as a cell squashed to nothing
        if picture is None or self._dims is None or min(picture.window) < 1:
            options = {"keepaspect": "no"}
        else:
            options = _placing_options(picture, self._dims)

        for option, value in options.items():
            if self._window_options.get(option) != value:
                self.set_option(option, value)

        self._window_options.update(options)

    def set_subtitle_style(self, style: SubtitleStyle) -> None:
        """Live, the line on screen too."""

        put_style(self.media_input.video, style)

        self._apply_subtitle_options()

    def set_subtitle_view(self, view: SubtitleView) -> None:
        if view == self._subtitle_view:
            return

        self._subtitle_view = view

        self._apply_subtitle_options()

    def _apply_subtitle_options(self) -> None:
        """Only what changed. Each goes on its own, as an option an older libmpv hasn't
        got is then only that one left out."""

        options = subtitle_options(
            style_of(self.media_input.video),
            self._subtitle_view,
            self._subtitle_limits,
        )

        for option, value in options.items():
            if value != self._subtitle_options.get(option):
                self.set_option(option, value)

        self._subtitle_options = options

    def set_deinterlace(
        self, deinterlace: VideoDeinterlace, mode: VideoDeinterlaceMode
    ) -> None:
        video = self.media_input.video

        with self._telling:
            video.deinterlace = deinterlace
            video.deinterlace_mode = mode

            self._apply_deinterlace()

        # paused, there's no time report to go by
        self._check_frames_interlaced()

    def _deinterlace_wanted(self) -> dict[str, str]:
        video = self.media_input.video
        mode = video.deinterlace_mode

        return deinterlace_options(
            video.deinterlace,
            VideoDeinterlaceMode.AUTO if self._is_refused(mode) else mode,
            self._has_auto_deinterlace,
            self._is_interlaced,
        )

    @staticmethod
    def _is_refused(mode: VideoDeinterlaceMode) -> bool:
        return mode in _REFUSED_MODES or mode in unavailable_modes(abilities.known())

    def _hwdec_for(self, video_filter: str) -> str:
        return _HWDEC_TO_CPU if video_filter and self._hwdec != "no" else self._hwdec

    def _apply_deinterlace(self) -> None:
        with self._telling:
            wanted = self._deinterlace_wanted()
            video_filter = wanted["vf"]

            self._tell_deinterlace("deinterlace", wanted["deinterlace"])

            if not video_filter:
                self._tell_filter("")

            self._tell_decoder(self._hwdec_for(video_filter))

            # With the file open, as one mpv can't start ends the file before that,
            # where after it's only left out
            if (
                video_filter
                and self._is_media_read
                and _HWDEC_ON_CPU.fullmatch(self._hwdec_current)
            ):
                self._tell_filter(video_filter)

    def _tell_deinterlace(self, option: str, value: str) -> None:
        if value != self._deinterlace_options[option]:
            self._deinterlace_options[option] = value
            self.set_option(option, value)

    def _tell_decoder(self, hwdec: str) -> None:
        """Changed twice in a moment, as it is when a filter's refused, mpv doesn't go
        back to where it was: the picture stopped until the next keyframe, 8 s here,
        in 2 runs of 16. So it's told to."""

        if hwdec == self._deinterlace_options["hwdec"]:
            return

        self._tell_deinterlace("hwdec", hwdec)

        if self._is_media_read and not self.media_input.is_live:
            self.command("seek", 0, "relative+exact")

    def _tell_filter(self, video_filter: str) -> None:
        """Not by setting the option, which says nothing of a filter that can't start
        and leaves it in the list."""

        if video_filter == self._deinterlace_options["vf"]:
            return

        self._deinterlace_options["vf"] = video_filter

        self._send_filters()

    def _filter_chain(self) -> str:
        filters = (self._deinterlace_options["vf"], *self._picture_filters.values())

        return ",".join(f for f in filters if f)

    def _send_filters(self, is_waited: bool = False) -> None:
        """All of them, as the one list mpv has: deinterlacing's and the picture's.
        Waited for in a hook, where mpv is waiting too."""

        chain = self._filter_chain()

        if chain == self._filters_sent:
            return

        if is_waited:
            try:
                self.mpv.command("vf", "set", chain)
            except self._mpv_module.ShutdownError:
                raise
            except Exception:
                # it plays on with the list it had
                self._log.exception(f"Video filters {chain} refused")
                return

            self._filters_sent = chain
            return

        self._filters_sent = chain

        # The picture's are lavfi's own, always there: only deinterlacing's can
        # fail to start, with a mode the build hasn't got
        is_deinterlacing = bool(self._deinterlace_options["vf"])
        mode = self.media_input.video.deinterlace_mode

        self.command(
            "vf",
            "set",
            chain,
            callback=partial(self._on_filter_told, mode) if is_deinterlacing else None,
        )

    def _on_filter_told(
        self, mode: VideoDeinterlaceMode, error: Exception | None, _result: object
    ) -> None:
        if error is None or self._is_closing:
            return

        self._log.warning(f"Deinterlace mode {mode} can't start: {error}")

        _REFUSED_MODES.add(mode)

        with self._telling:
            # mpv kept the list it had, and the next one goes whatever it is
            self._filters_sent = None
            self._apply_deinterlace()

    def _check_frames_interlaced(self) -> None:
        """Automatic with mpv not going by the frames itself. Not every frame of a
        video need say so, so this goes on until one does. One through a deinterlacer
        never does, whichever, so a video can only say once that's off.

        Asked for rather than read, as the GUI thread doesn't wait on the core."""

        if (
            self.media_input.video.deinterlace != VideoDeinterlace.AUTO
            or self._is_interlaced
            or self._deinterlace_wanted()["deinterlace"] == "auto"
        ):
            return

        self._frame_asks.ask()

    def _ask_frame_interlaced(self, on_read: Callable[[], object]) -> bool:
        return self.command(
            "expand-text",
            "${=video-frame-info/interlaced}",
            callback=partial(self._on_frame_read, on_read),
        )

    def _on_frame_read(
        self,
        on_read: Callable[[], object],
        _error: Exception | None,
        frame_says: str | None,
    ) -> None:
        on_read()

        if frame_says == "yes":
            self._is_interlaced = True

            self._apply_deinterlace()

    def set_log_level(self, log_level: int) -> None:
        self._log_level = log_level

        with self._telling:
            if not self._is_closing:
                self.mpv.set_loglevel(_mpv_log_level(log_level))

    def set_skip_frames(self, is_skipping: bool) -> None:
        self.set_option("vd-lavc-skipframe", _SKIP_FRAMES[is_skipping])

    def set_render_size(self, size: tuple[int, int]) -> None:
        if size != self._render_size:
            self._render_size = size
            self._wake_renderer()

    def set_picture_quality(self, quality: MpvPictureQuality) -> None:
        self._picture_quality = quality
        self._apply_quality()

    def set_shown_size(
        self, size: tuple[int, int], source_size: tuple[int, int]
    ) -> None:
        """How big the part of the picture on show is on the screen, in device
        pixels, and in the video's own, zoomed or cropped: what Auto picture
        quality goes by."""

        if (size, source_size) != (self._shown_size, self._shown_source):
            self._shown_size = size
            self._shown_source = source_size
            self._apply_quality()

    @property
    def is_scaling_high(self) -> bool:
        """With High picture quality: worth rendering at the size shown, for mpv
        to make it bigger rather than the surface's bilinear."""

        return self._is_scaling_high

    def _apply_quality(self) -> None:
        """Only what changed, as each change makes mpv build its shaders again.
        Software MPV scales on the CPU, with options of its own."""

        if self._is_software:
            return

        with self._telling:
            was_high = self._is_scaling_high
            # nothing to take up where this mpv said none of its own
            self._is_scaling_high = self._high_quality != FAST and is_high(
                self._picture_quality,
                _pixels(self._shown_size),
                _pixels(self._shown_source),
                was_high,
            )
            options = self._high_quality if self._is_scaling_high else FAST

            for option, value in options.items():
                if self._quality_sent.get(option) != value:
                    self.set_option(option, value)

            self._quality_sent = options

        if self._is_scaling_high != was_high:
            self.scaling_changed.emit()

    def hold_render_size(self, size: tuple[int, int] | None) -> None:
        """Render at this size whatever the view says, until told None."""

        self._held_size = size
        self._wake_renderer()

    def set_on_show(self, is_on_show: bool) -> None:
        """Hidden, it plays on with its frames not drawn: see is_drawn."""

        if is_on_show != self.is_on_show:
            self.is_on_show = is_on_show
            self._wake_renderer()

    # Event thread ---------------------------------------------------------

    def _on_log(self, level: str, component: str, message: str) -> None:
        line = f"{component}: {message.strip()}"
        log_level = _LOG_LEVEL_OF_MPVS.get(level, logging.DEBUG)

        if log_level >= logging.ERROR:
            self._log_lines.append(line)

            # one that won't start leaves no sound at all
            if _ROOM_FILTER_FAILURES.search(message):
                _ROOM_FILTER_BROKE.set()
                self._apply_audio_chain()

        if log_level >= self._log_level:
            self._log.log(log_level, line)

    def _on_event(self, event: Any) -> None:
        event_id = event.event_id.value
        ids = self._mpv_module.MpvEventID

        # mpv waits on this one, closing or not
        if event_id == ids.HOOK:
            self._on_preloaded(event.data.id)
            return

        with self._telling:
            if self._is_closing:
                return

            if event_id == ids.FILE_LOADED:
                self._read_media()
                self._apply_deinterlace()
            elif event_id == ids.PLAYBACK_RESTART:
                self._memory_taken()
                self.has_restarted = True
                # a live stream played and stopped again before this was told
                # has only mpv's black left to draw: its last picture stays up
                if not (self.media_input.is_live and self.is_pause_asked):
                    self.is_picture_held = False
                self._wake_renderer()
                self.playback_restarted.emit()
                # where a seek landed, with no wait for the next read
                if self._step_seek is not None and self._step_taken == self._step_seek:
                    self._on_step_landed()
                elif not self.is_paused:
                    self._landing_asks.ask()
                self._check_forward_seek()
                # the frame a deinterlacer coming off leaves, paused or not
                self._check_frames_interlaced()
            elif event_id == ids.END_FILE:
                self._on_end_file(event.data)

    def _on_preloaded(self, hook_id: int) -> None:
        """The tracks and the length are known now, and nothing has started.

        At file-loaded it's too late. The video's first frame is on its way by then,
        to be shown as loaded before a random start lands, and being told a device
        while the sound starts up leaves mpv never saying it's playing.
        """

        is_held = False

        try:
            with self._telling:
                if not self._is_closing:
                    self._pick_random_start()
                    self._pick_tracks()
                    self._pick_decoder()
                    self._pick_turn()
                    self._pick_audio_device()

                    is_held = self._hold_output(hook_id)
        except self._mpv_module.ShutdownError:
            pass
        finally:
            if not is_held:
                with self._telling:
                    self._let_hook_go(hook_id)

        if is_held:
            self.output_due.emit(self)

    def _let_hook_go(self, hook_id: int, is_stopped: bool | None = None) -> None:
        """mpv on from on_preloaded, stopped first if it's closing (or told to
        be). Let go on as it is, a closing mpv makes its output on its way out
        (seen on Windows: all of a Direct3D 11 output), alongside the mpv whose
        turn it is; stopped, it makes none. Under _telling.

        Once terminate() is on its way nothing can be sent, and needn't be: mpv
        quits before it makes anything."""

        if is_stopped is None:
            is_stopped = self._is_closing

        if is_stopped and not self._is_terminating:
            with suppress(self._mpv_module.ShutdownError):
                self.mpv.command("stop")

        self._hook_continue(hook_id)

    def _hold_output(self, hook_id: int) -> bool:
        """Into its own window, with a picture to show: held here, before it
        makes its output, for its turn (see MpvRenderService.add_own_window).
        Opening, reading and the network go on side by side meanwhile; what
        it's told is taken, a pause or a seek."""

        if (
            self._wid is None
            or self._shown_video_track is None
            or self.media_input.is_audio_only
        ):
            return False

        self._held_hook = hook_id

        return True

    def let_output_start(self) -> bool:
        """Its turn: on to make its output and play, or to its video track
        turned on or off. Whether there's an output to wait for (output_done):
        not if it's no longer held, a live stream stopped meanwhile, its video
        turned off as it was held, nothing is due any more, or it's closing
        (let go of as it terminates). GUI thread."""

        with self._telling:
            if self._is_closing:
                return False

            if self._held_hook is not None:
                hook_id, self._held_hook = self._held_hook, None
                # before it goes on: mpv's thread may say its output is up at once
                self._is_output_wanted = True
                self._hook_continue(hook_id)

                return self._shown_video_track is not None

            if self._track_due is None:
                return False

            track_id, self._track_due = self._track_due, None
            track = self._video_track(track_id)
            self._is_output_wanted = track is not None
            self._set_video_track(track_id, track)

            # a live stream stopped had let go of it already
            return self._is_output_up != self._is_output_wanted

    @property
    def is_output_held(self) -> bool:
        """Held as its file opens, rather than due to turn its video on or off."""

        return self._held_hook is not None

    def _video_track(self, track_id: int) -> VideoTrack | None:
        return None if self._media is None else self._media.video_tracks.get(track_id)

    def _on_vo_configured(self, _name: str, is_configured: bool | None) -> None:
        self._is_output_up = is_configured

        # only the change its turn was for: a stop lets go of the output too
        if is_configured == self._is_output_wanted:
            self.output_done.emit()

    def _pick_random_start(self) -> None:
        media_input = self.media_input
        video = media_input.video

        if not video.is_start_random or video.current_position or media_input.is_live:
            return

        duration = self.mpv.duration

        # none and it counts as live, which has no random start: see _read_media
        if duration:
            media_input.length = int(duration * 1000)

            self.mpv.start = str(media_input.initial_time / 1000)

    def _pick_tracks(self) -> None:
        """Only what's asked for: left alone, mpv takes the track the file marks."""

        tracks = self._read_tracks()
        video_id = self._wanted_video_track_id(tracks)
        audio_id = self._wanted_audio_track_id(tracks)

        # with no picture either, mpv would have nothing to play and end the file
        if audio_id == DISABLED_TRACK and (
            video_id == DISABLED_TRACK
            or not tracks.video_tracks
            or self.media_input.is_audio_only
        ):
            audio_id = None

        # nothing is selected yet as it preloads
        shown_id = self._file_video_track_id() if video_id is None else video_id
        self._shown_video_track = tracks.video_tracks.get(shown_id)
        # picked again for the file, as it's held for its turn
        self._track_due = None

        picks = {"vid": video_id, "aid": audio_id}

        # no subtitles in it is the ordinary case, with nothing to switch off
        if tracks.subtitle_tracks:
            subtitle_id = self._wanted_subtitle_track_id(tracks)

            # the one the file marks, or none: left to itself mpv takes a file over it
            if subtitle_id is None:
                subtitle_id = tracks.default_subtitle_track_id

            picks["sid"] = DISABLED_TRACK if subtitle_id is None else subtitle_id

        heard_id = tracks.default_audio_track_id if audio_id is None else audio_id

        self._heard_channels = _track_channels(tracks.audio_tracks, heard_id)

        options = self._audio_chain_changes() + [
            (option, _track_option(track_id))
            for option, track_id in picks.items()
            if track_id is not None
        ]

        for option, value in options:
            self.mpv.command("set", option, value)

    def _pick_decoder(self) -> None:
        """Decode on the CPU set to Auto: the GPU only if there's room left for the
        video there. Once, as it first starts: a decoder changed later would take
        moving the frames over, and a hitch."""

        if not self._is_decoder_due:
            return

        self._is_decoder_due = False

        track = self._shown_video_track
        if track is None or self.media_input.is_audio_only:
            return

        self._memory_claim = video_memory_room().take(track.video_dimensions)

        if self._memory_claim is not None:
            return

        self._hwdec = "no"
        self._deinterlace_options["hwdec"] = "no"

        self.mpv.command("set", "hwdec", "no")

    def _memory_taken(self) -> None:
        """Its first frame is decoded, so its decoder has its memory, and that
        shows in what's read of the GPU now. Or it's closing."""

        claim, self._memory_claim = self._memory_claim, None

        if claim is not None:
            video_memory_room().started(claim)

    def _file_video_track_id(self) -> int | None:
        """The video track mpv takes when left alone: the first the file marks,
        or the first."""

        listed = [
            track
            for track in self.mpv.track_list or []
            if track.get("type") == "video" and not track.get("albumart")
        ]
        marked = [track for track in listed if track.get("default")]

        return (marked or listed or [{}])[0].get("id")

    def _pick_turn(self) -> None:
        """The software renderer's turn, before the picture starts: waited for,
        as the tracks are."""

        if self._is_software:
            self._turn_by(self._shown_video_track)
            self._send_filters(is_waited=True)

    def _turn_by(self, track: VideoTrack | None) -> None:
        """What the file says to turn the picture by and what it's told to, as a
        filter for the software renderer."""

        file_turn = _DEGREES.get(track.orientation, 0) if track else 0

        self._turn = (file_turn + _TURNS.get(self.media_input.video.transform, 0)) % 360
        self._picture_filters["turn"] = _TURN_FILTERS.get(self._turn, "")

    def _pick_audio_device(self) -> None:
        self._audio_devices = _AUDIO_DEVICES.read(self._mpv_module)

        wanted = self.media_input.video.audio_device
        device_id = None if wanted is None else self._audio_device_id(wanted)

        if device_id is not None:
            self.mpv.audio_device = device_id

    def _on_end_file(self, data: Any) -> None:
        if data.reason != self._mpv_module.MpvEventEndFile.ERROR:
            return

        self._log.error(f"mpv ended the file with error {data.error}")

        self.fail(translate("Video Error", "Player error"))

    def fail(self, message: str) -> None:
        """Once: the video has no more use for this mpv after that."""

        if self._has_failed:
            return

        self._has_failed = True

        timer = threading.Timer(
            _FAILURE_REASON_WAIT_S, self._report_failure, args=(message,)
        )
        timer.daemon = True
        timer.start()

    def _report_failure(self, message: str) -> None:
        if not self._is_closing:
            self.failed.emit(message, tuple(self._log_lines))

    def _on_video_params(self, _name: str, params: dict[str, Any] | None) -> None:
        if not params or not params.get("dw") or not params.get("dh"):
            return

        # dw and dh leave the rotation out. They're of the picture before the
        # filters, where the software renderer's is turned.
        width, height = params["dw"], params["dh"]
        turn = self._turn if self._is_software else params.get("rotate", 0)
        if turn % 180 == 90:
            width, height = height, width

        with self._telling:
            self._dims = (width, height)
            # what the picture is placed by in its own window, turned
            self._place_picture()

        self._wake_renderer()

        self.video_size_changed.emit(
            params.get("w", 0), params.get("h", 0), _params_sar(params)
        )

    def _follow_time(self) -> None:
        """Paused, mpv says the time as it changes, from a frame step or a seek.
        Playing, it would say it with every frame: an event for each, for the
        event thread to take, of which only one in 200 ms is sent on. About 6% of
        a core at 36 cells. So then it's asked for that often instead."""

        with self._telling:
            if self._is_closing or self.is_paused == self._is_time_observed:
                return

            if self.is_paused:
                self.mpv.observe_property("time-pos", self._on_time)
            else:
                self.mpv.unobserve_property("time-pos", self._on_time)

            self._is_time_observed = self.is_paused

    def _read_time(self) -> None:
        if self._is_media_read and not self.is_paused:
            self._ask_time(is_seek_landed=False)

    def _ask_time(
        self,
        is_seek_landed: bool = True,
        is_step: bool = False,
        on_read: Callable[[], object] | None = None,
    ) -> bool:
        # the time, or nothing while there's none
        return self.command(
            "expand-text",
            "${=time-pos:}",
            callback=partial(self._on_time_read, is_seek_landed, is_step, on_read),
        )

    def _on_time_read(
        self,
        is_seek_landed: bool,
        is_step: bool,
        on_read: Callable[[], object] | None,
        error: Exception | None,
        text: str | None,
    ) -> None:
        if on_read is not None:
            on_read()

        try:
            seconds = float(text) if error is None and text else None
        except ValueError:
            seconds = None

        if seconds is not None:
            self._on_time(
                "time-pos", seconds, is_asked=True, is_seek_landed=is_seek_landed
            )

        # landed all the same, wherever that is
        if is_step:
            self.frame_stepped.emit()

    def _on_time(
        self,
        _name: str,
        seconds: float | None,
        is_asked: bool = False,
        is_seek_landed: bool = False,
    ) -> None:
        if seconds is None or not self._is_media_read:
            return

        # Going round, libmpv 0.37 starts the next pass while the sound of the
        # last is still queued, and counts that as before the start. Said as
        # it is, the block would seek to the loop's start, and drop the end of
        # the last pass not yet heard (#129).
        seconds = max(seconds, 0)

        # A frame's start can be up to half a millisecond off its true one, in
        # whichever direction, and the time has to be in the frame: the frame
        # is worked out from it, see SeekControl.step_frame.
        new_time = round(seconds * 1000) + 1

        last_time = self._last_time_sent

        # Asked for, it's said as it's had, but for a time standing still, as a
        # stream waiting for more: mpv would say nothing. Not where a seek
        # landed, which is said wherever that is.
        if is_asked and not is_seek_landed and new_time == last_time:
            return

        if (
            last_time is not None
            and 0 <= new_time - last_time < TIME_REPORT_MS
            # paused, a frame step has only the one report to make
            and not self.is_paused
            and not is_asked
        ):
            return

        self._last_time_sent = new_time

        self.time_changed.emit(new_time)

        self._check_frames_interlaced()

    def _on_deinterlace_active(self, _name: str, is_active: bool | None) -> None:
        self._is_own_deinterlacing = None if is_active is None else bool(is_active)

    def _on_eof(self, _name: str, is_at_end: bool | None) -> None:
        if is_at_end and not self._is_closing:
            self.end_reached.emit()

    def _on_pause(self, _name: str, is_paused: bool | None) -> None:
        if is_paused is None:
            return

        # A live stream is stopped, not paused, and that's told as it's done (see
        # _set_live_stopped). Loaded paused and played, mpv says it's no longer
        # paused, which may come once it's stopped again: not that it plays.
        if self.media_input.is_live:
            return

        self.is_paused = bool(is_paused)
        self._follow_time()

        self.paused_changed.emit(self.is_paused)

    def _on_hwdec(self, _name: str, value: str | None) -> None:
        # None isn't sure to be followed by what it is now, with no hardware for the codec
        # above all, so waiting on the next would leave a filter out for good
        if value is not None:
            self._log.info(f"Decoding with: {value}")

            self._memory_taken()

            with self._telling:
                self._hwdec_current = value

                self._apply_deinterlace()

    def _on_chapter_list(self, _name: str, listed: list[dict[str, Any]] | None) -> None:
        """Any that turn up or change once the load has read them."""

        if self._media is None:
            return

        chapters = _chapters(listed)

        if chapters != self._media.chapters:
            # in place: the frame and the driver have this one too, for the tracks chosen
            self._media.chapters = chapters

            self.chapters_changed.emit(self._media)

    def _read_media(self) -> None:
        try:
            media = self._media_from_tracks()
        except self._mpv_module.ShutdownError:
            return

        # a live stream opened again: the same, but for its tracks, which are new ones
        if self._is_media_read:
            self._media = media
            self.tracks_changed.emit(media)
            return

        # no length to go by, here as in VLC: a random start has none to pick from
        if media.length == -1:
            self.media_input.is_live = True
            # or at its end it's taken as a video to go round
            self.set_option("loop-file", "no")

        self.media_input.length = media.length

        self._is_media_read = True
        self._media = media

        self.media_loaded.emit(media)

    def _tracks_with_file_added(
        self, error: Exception | None, kind: str
    ) -> Media | None:
        """What's listed now, None if there's nothing more to do about it."""

        with self._telling:
            if self._is_closing or self._media is None:
                return None

            # the video plays on as it was, and nothing else has changed
            if error is not None:
                self._log.warning(f"Failed to add the {kind} file: {error}")
                return None

            try:
                return self._read_tracks()
            except self._mpv_module.ShutdownError:
                return None

    def _on_audio_file_added(self, error: Exception | None, _result: object) -> None:
        tracks = self._tracks_with_file_added(error, "audio")

        if tracks is None or self._media is None:
            return

        wanted = self._wanted_audio_track_id(tracks)

        self._media = dataclasses.replace(
            self._media,
            audio_tracks=tracks.audio_tracks,
            cur_audio_track_id=tracks.cur_audio_track_id if wanted is None else wanted,
            external_audio_ids=tracks.external_audio_ids,
        )

        if wanted is not None:
            self.select_track("aid", wanted)

        self.tracks_changed.emit(self._media)

    def _on_subtitle_file_added(self, error: Exception | None, _result: object) -> None:
        tracks = self._tracks_with_file_added(error, "subtitle")

        if tracks is None or self._media is None:
            return

        wanted = self._wanted_subtitle_track_id(tracks)

        self._media = dataclasses.replace(
            self._media,
            subtitle_tracks=tracks.subtitle_tracks,
            cur_subtitle_track_id=(
                tracks.cur_subtitle_track_id if wanted is None else wanted
            ),
            external_subtitle_ids=tracks.external_subtitle_ids,
        )

        if wanted is not None:
            self.select_track("sid", wanted)

        self.tracks_changed.emit(self._media)

    def _read_tracks(self) -> Media:
        """All of what mpv lists. The length and the devices aren't read here."""

        tracks = {kind: {} for kind in _TRACK_READERS}
        selected = {}
        external = defaultdict(list)
        # the first of those it's told to open on and the first of the others
        own_audio = {}
        default_subtitle = None
        stream_audio = self.media_input.stream_audio

        for track in self.mpv.track_list or []:
            kind = track.get("type")
            track_id = track.get("id")

            # the picture in a song is no video, here as in VLC
            if kind not in tracks or track.get("albumart"):
                continue

            tracks[kind][track_id] = _TRACK_READERS[kind](track)

            if track.get("selected"):
                selected[kind] = track_id

            is_stream_audio = (
                kind == "audio"
                and stream_audio is not None
                and track.get("external-filename") == stream_audio.uri
            )

            if is_stream_audio:
                # it's the video's own sound, only opened apart
                tracks[kind][track_id].description = stream_audio.title
                tracks[kind][track_id].language = stream_audio.language

            if track.get("external") and not is_stream_audio:
                external[kind].append(track_id)
            elif kind == "audio":
                own_audio.setdefault(bool(track.get("default")), track_id)
            elif (
                kind == "sub"
                and default_subtitle is None
                and (track.get("default") or track.get("forced"))
            ):
                default_subtitle = track_id

        def current(kind: str) -> int | None:
            return _cur_track_id(selected.get(kind), tracks[kind])

        return Media(
            length=-1,
            video_tracks=tracks["video"],
            audio_tracks=tracks["audio"],
            cur_video_track_id=current("video"),
            cur_audio_track_id=current("audio"),
            external_audio_ids=tuple(external["audio"]),
            default_audio_track_id=own_audio.get(True, own_audio.get(False)),
            subtitle_tracks=tracks["sub"],
            cur_subtitle_track_id=current("sub"),
            external_subtitle_ids=tuple(external["sub"]),
            default_subtitle_track_id=default_subtitle,
        )

    def _media_from_tracks(self) -> Media:
        media = self._read_tracks()
        duration = self.mpv.duration

        if duration and not self.media_input.is_live:
            media.length = int(duration * 1000)

        # no length either, but not live: a camera's MJPEG feed may be marked
        # an image too
        if not self.media_input.is_live and _is_still(
            self.mpv.track_list or [], media, self.media_input.uri, duration
        ):
            media.length = 0
            media.is_still = True

        media.audio_devices = self._audio_devices
        media.chapters = _chapters(self.mpv.chapter_list)

        # told to leave the picture out, here as in VLC, and none will come
        if self.media_input.is_audio_only:
            media.video_tracks = {}
            media.cur_video_track_id = None

        return media

    def _wanted_video_track_id(self, tracks: Media) -> int | None:
        # it's off from the start, see _options
        if self.media_input.is_audio_only:
            return None

        wanted = self.media_input.video.video_track_id

        if wanted == DISABLED_TRACK:
            # with no sound either, nothing would be left to play
            return DISABLED_TRACK if tracks.audio_tracks else None

        # an id from another driver, or a file changed since
        return wanted if wanted in tracks.video_tracks else None

    def _wanted_audio_track_id(self, tracks: Media) -> int | None:
        return wanted_audio_track_id(
            self.media_input.video, tracks.audio_tracks, tracks.external_audio_ids
        )

    def _wanted_subtitle_track_id(self, tracks: Media) -> int | None:
        selection = self.media_input.video.subtitle_selection

        if isinstance(selection, SubtitleExternal):
            from_file = [
                track_id
                for track_id, track in tracks.subtitle_tracks.items()
                if track.file == selection.file
            ]

            picked = track_of_file(selection, from_file)

            if picked is not None:
                return picked

        return wanted_subtitle_track_id(
            self.media_input.video, tracks.subtitle_tracks, tracks.external_subtitle_ids
        )

    def _audio_device_id(self, device: AudioDevice) -> str | None:
        device_id = resolve_device_id(device, self._audio_devices)

        if device_id is None:
            self._log.warning(
                f"Audio device {device.name or device.id} is not here,"
                " leaving the sound where the machine puts it"
            )

        return device_id


def devices_of_first_output(
    listed: Iterable[dict[str, Any]], outputs: Iterable[str] | None = None
) -> tuple[AudioDevice, ...]:
    """The ways out of the machine of the first output that has any, in the order
    these are tried. mpv lists every output it has, and which it will use is only
    known once the sound has started: too late to have the list with the media.

    An entry that names no device is left out, standing for whichever way out the
    machine is using, as with VLC.
    """

    by_output = {}

    for device in listed:
        output, _, name = device["name"].partition("/")

        if name:
            by_output.setdefault(output, []).append(
                AudioDevice(id=device["name"], name=device.get("description") or "")
            )

    if outputs is None:
        outputs = by_output

    return next(
        (tuple(by_output[output]) for output in outputs if output in by_output), ()
    )


class _AskedOneAtATime:
    """What each restart asks mpv: one ask out at a time, and one more once
    it's answered if restarts came meanwhile. A stream gone bad has mpv seek
    and restart thousands of times a second, and an ask for each filled its
    queue, till it took no more commands.

    send(on_read) sends the ask, its answer calling on_read first; it says
    whether it was sent. Asked from mpv's event thread and the GUI's: sent
    outside the lock, as sending takes the player's own."""

    def __init__(self, send: Callable[[Callable[[], None]], bool]) -> None:
        self._send = send
        self._lock = threading.Lock()
        self._is_out = False
        self._is_wanted_again = False

    def ask(self) -> None:
        with self._lock:
            if self._is_out:
                self._is_wanted_again = True
                return

            self._is_out = True
            self._is_wanted_again = False

        if not self._send(self._on_read):
            with self._lock:
                self._is_out = False

    def _on_read(self) -> None:
        with self._lock:
            self._is_out = False
            is_wanted_again = self._is_wanted_again

        if is_wanted_again:
            self.ask()


def _mpv_log_level(log_level: int) -> str:
    """What mpv's asked to say for an app's log level: its errors at least, kept for
    a failure."""

    return _MPV_LOG_LEVELS.get(log_level, "error")


def _path_of(uri: str) -> str:
    """What mpv is to be given for a subtitle file: asked for a VobSub index by its
    URI, it can't then find the pictures that go with it."""

    return str(Path(QUrl(uri).toLocalFile()))


def _track_option(track_id: int) -> str:
    return "no" if track_id == DISABLED_TRACK else str(track_id)


def _track_channels(tracks: dict[int, AudioTrack], track_id: int | None) -> int:
    track = tracks.get(track_id)

    return track.channels if track is not None else 0


def _cur_track_id(selected: int | None, tracks: dict[int, Any]) -> int | None:
    """None where there's nothing of the kind, as opposed to it being switched off."""

    if selected is None and tracks:
        return DISABLED_TRACK

    return selected


def _chapters(listed: list[dict[str, Any]] | None) -> tuple[Chapter, ...]:
    return tuple(
        Chapter(start_ms=round(chapter["time"] * 1000), name=chapter.get("title"))
        for chapter in listed or ()
    )


def _params_sar(params: dict[str, Any]) -> tuple[int, int] | None:
    """How wide the pixels are for their height, as a fraction of the sizes."""

    stored_w, stored_h = params.get("w"), params.get("h")
    shown_w, shown_h = params.get("dw"), params.get("dh")

    if not (stored_w and stored_h and shown_w and shown_h):
        return None

    sar = Fraction(shown_w * stored_h, shown_h * stored_w)

    return sar.numerator, sar.denominator


def _track_sar(track: dict) -> tuple[int, int] | None:
    par = track.get("demux-par")

    if not par:
        return None

    sar = Fraction(par).limit_denominator(1000)

    return sar.numerator, sar.denominator


def _is_still(
    track_list: list[dict[str, Any]], media: Media, uri: str, duration: float | None
) -> bool:
    """A still picture, not a video: its one picture mpv marks an image (not a
    song's cover, which isn't listed), with no sound; a link only if named a
    picture, a camera's MJPEG feed not marked live being marked an image too.
    Or a picture file with no length at all, as the AppImage's libmpv opens a
    HEIC unmarked."""

    if media.audio_tracks or len(media.video_tracks) != 1:
        return False

    pictures = [
        track
        for track in track_list
        if track.get("type") == "video" and not track.get("albumart")
    ]

    name = name_of(uri)

    if pictures and pictures[0].get("image"):
        return not is_url(uri) or is_picture_name(name)

    return not duration and is_picture_name(name)


def _video_track(track: dict) -> VideoTrack:
    return VideoTrack(
        video_dimensions=(track.get("demux-w") or 0, track.get("demux-h") or 0),
        fps=track.get("demux-fps"),
        orientation=_ROTATIONS.get(track.get("demux-rotation"), VideoTransform.NONE),
        sar=_track_sar(track),
        bitrate=track.get("demux-bitrate") or 0,
        language=track.get("lang"),
        description=track.get("title"),
        codec=track.get("codec") or "",
    )


def _audio_track(track: dict) -> AudioTrack:
    return AudioTrack(
        channels=track.get("demux-channel-count") or 0,
        rate=track.get("demux-samplerate") or 0,
        bitrate=track.get("demux-bitrate") or 0,
        language=track.get("lang"),
        description=track.get("title"),
        codec=track.get("codec") or "",
    )


def _subtitle_track(track: dict) -> SubtitleTrack:
    file = track.get("external-filename")

    return SubtitleTrack(
        bitrate=0,
        language=track.get("lang"),
        # for a file it's only mpv making a title out of the name
        description=None if file else track.get("title"),
        codec=track.get("codec") or "",
        file=Path(file) if file else None,
    )


_TRACK_READERS = {
    "video": _video_track,
    "audio": _audio_track,
    "sub": _subtitle_track,
}
