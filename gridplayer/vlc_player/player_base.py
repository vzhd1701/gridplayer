import ctypes
import dataclasses
import logging
import tempfile
import threading
from abc import ABC, abstractmethod
from collections.abc import Callable
from functools import partial
from pathlib import Path
from time import sleep, time
from types import MappingProxyType
from typing import Any, Concatenate, ParamSpec, TypeVar, cast

from gridplayer.drivers.seek_landing import is_loop_wrapped
from gridplayer.drivers.wanted_tracks import (
    wanted_audio_track_id,
    wanted_subtitle_track_id,
)
from gridplayer.models.audio_device import (
    SYSTEM_DEFAULT_DEVICE_ID,
    AudioDevice,
    resolve_device_id,
)
from gridplayer.models.audio_effects import AudioEffects
from gridplayer.models.chapter import Chapter
from gridplayer.models.media import Media, MediaInput, VideoTrack
from gridplayer.models.subtitle_selection import SubtitleExternal
from gridplayer.models.subtitle_selection import track_of_file as subtitle_track_of_file
from gridplayer.models.subtitle_style import SubtitleStyle, put_style, style_of
from gridplayer.models.video_picture import VideoPicture
from gridplayer.params import env
from gridplayer.params.extensions import is_picture_name, is_picture_vlc_cant_show
from gridplayer.params.static import (
    ROTATION_TRANSFORMS,
    AudioChannelMode,
    VideoCrop,
    VideoDeinterlace,
    VideoDeinterlaceMode,
    VideoTransform,
    ViewParams,
    is_crop_unpicked,
)
from gridplayer.settings import Settings
from gridplayer.utils.aspect_calc import (
    calc_ratio_crop,
    calc_shown_pixel_aspect,
    calc_view_geometry,
    calc_whole_geometry,
)
from gridplayer.utils.libvlc_options_parser import DeinterlaceModeMap
from gridplayer.utils.misc import is_url, name_of
from gridplayer.vlc_player import core_vars
from gridplayer.vlc_player.audio_effects import VlcAudioEffects
from gridplayer.vlc_player.instance import typed_option_names
from gridplayer.vlc_player.libvlc import vlc
from gridplayer.vlc_player.picture import (
    ADJUST,
    GRAIN_VARIANCE,
    adjust_values,
    filter_chain,
    grain_variance,
    listed_filters,
    users_own_filters,
    uses_adjust,
)
from gridplayer.vlc_player.player_event_manager import EventManager
from gridplayer.vlc_player.player_event_waiter import (
    EventWaiter,
    async_timer,
    async_wait,
)
from gridplayer.vlc_player.player_tracks_manager import TracksManager, track_sar
from gridplayer.vlc_player.static import VLC_OUTPUT_DROPS_DEVICES, NotPausedError
from gridplayer.vlc_player.subtitle_style import VlcSubtitleStyle
from gridplayer.vlc_player.vlc_errors import note_video_thread, vlc_errors_since

MEDIA_EXTRACT_RETRY_TIME = 0.1

# one video output opened anew at a time in a process, see _restart_video_output.
# Only in one: 9 player processes, one video each, opened theirs anew within
# 15 ms of each other on i965 without a crash, in 3 runs
_OUTPUT_RESTARTS = threading.Lock()
RESTART_WAIT_S = 1.5
RESTART_POLL_S = 0.05

# How long a paused video's output has to take a turned picture, before the
# view is set again: it shows no new pictures to wait for
PAUSED_TURN_WAIT_S = 0.2

# How much of a file VLC 3 reads ahead after a seek before it says it has
# buffered (its file-caching, 1 s unless told): paused, with less than that
# left before the end, it never says so, and a paused video loaded there
# waited out the whole load time
FILE_CACHING_MS = 1000

# How long VLC has to know a video's length, past which it's taken for a live
# stream: no seeking, and pausing stops it. 1 s was too little: an HLS video
# through the proxy took up to 1 s on a quiet machine, now and then more
LENGTH_WAIT_S = 3

# What VLC sends on the threads it opens, reads and decodes a video on.
# Not Stopped: that comes on whichever thread stopped the player, which is
# the one every player of the process is driven from.
VLC_THREAD_EVENTS = (
    "opening",
    "buffering",
    "playing",
    "paused",
    "end_reached",
    "encountered_error",
    "time_changed",
    "title_changed",
    "vout",
)

# once a video plays, how far back what VLC said is about why it stopped
VLC_SAID_PLAYING_S = 10

# An audio file attached to a video that is already playing is opened in
# VLC's own time, and the track it brings shows up whenever that is done.
# Asking again until it does beats guessing how long a disk takes.
SLAVE_TRACK_RETRY_TIME = 0.1

# Nothing rides on the number: only one file is ever attached, and libVLC
# opens it whatever priority it was handed.
SLAVE_PRIORITY = 4

# How often a video that has not said how wide its pixels are is asked
# again, as its time comes in: an MPEG-TS stream says a few frames after
# its picture is up. Past that its pixels are taken to be square.
SAR_READS = 20

# A file that opens at all is measured in tens of milliseconds; one that
# never will is better handed back quickly, so the video can be loaded with
# it instead while the viewer is still looking at the pane they clicked.
SLAVE_TRACK_RETRIES = 6

# how many of the events around a restart to try putting the tracks back on
RESTART_REAPPLY_TRIES = 12

# How many times, as the time comes in, to see that a device took, about 3 s of them:
# see VLC_OUTPUT_DROPS_DEVICES. VLC first says it has it, so all of them are looked at.
AUDIO_DEVICE_CHECKS = 12

# VLC loops the input in place: it seeks back inside the same input thread, so
# there is no end of media, no demuxer or decoder teardown and no new video
# output -- unlike the media list player's repeat, which restarts the item.
# Nothing has to be cut off the end to beat the time event round trip, so even
# a 400ms clip loops cleanly, and a finished pass shows up as nothing but the
# time going backwards.
#
# The count has to be positive (a negative one reads as "do not repeat"), and
# it cannot be one no playback will reach: VLC repeats an input that stopped
# playing too, a pass every fraction of a millisecond with nothing to show
# for it. One that never started is caught early (see DEAD_INPUT_PASSES);
# one that stalls once it is up, like a seek past where a file really ends,
# is left to run out of passes, which takes well under a second for a few
# thousand and ends the media, and the media list player's repeat starts it
# over. A real loop that uses them all up goes on the same way: one restart
# every 10000 passes, over an hour of even a 400ms clip.
#
# Adaptive media loops this way too, but the wrap is a seek, and that demuxer
# restarts its elementary streams on one and renumbers them (see
# Stream.is_adaptive). A track picked by hand is held by the number it had, so
# it comes back selecting nothing at all -- hence
# _arm_tracks_reapply_if_renumbered, since no end of media arrives to arm it.
INPUT_REPEAT_PASSES = 10_000

# How a dead input is caught before it runs out of passes. Every pass VLC
# makes over an input that never plays starts its buffering over from
# nothing, and says so -- a "Buffering" event at exactly zero, thousands of
# them a second, while the time never moves. A file whose header survived
# gets its streams added and even buffers up a little on each pass, so the
# time is the one thing to go by. A healthy load reports zero once or twice
# before its time starts, however slow the host, and a seek or a loop two
# more before it moves again. After this many the input is taken for dead,
# milliseconds in rather than seconds.
DEAD_INPUT_PASSES = 50

# VLC's adaptive demuxer restarts the video decoder on every seek, and picking
# that decoder rebuilds the video output -- once per hardware format avcodec
# tries before settling. Every driver pays for that, each in its own way: the
# ones drawing into our window handle lose it to VLC's own window while the
# outgoing output still holds it, and the ones taking frames through shared
# memory re-negotiate the buffer under a decoder that is still writing to it.
# Naming the decoder up front keeps the output alive across a restart.
#
# "avcodec-hw=none" makes it worse rather than better: avcodec still walks
# every hardware format, and rebuilds the video output for each one it rejects.
SOFTWARE_DECODERS = MappingProxyType({"av01": "dav1d"})


def software_decoding_options() -> list[str]:
    """Media options that keep VLC decoding on the CPU.

    Media options, as libvlc ignores avcodec-hw passed as an instance option,
    where the hw decoder lookup silently falls back to "any" and decodes on
    the GPU anyway. On macOS VideoToolbox is a decoder of its own beside
    avcodec, taken first for H.264: its frames can't be turned, so a file
    that says to turn it got no video output at all.
    """

    options = ["avcodec-hw=none"]
    if env.IS_MACOS:
        options.append("no-videotoolbox")
    return options


# the headers VLC's http access lets an input set, by its options' names
HTTP_HEADER_OPTIONS = MappingProxyType(
    {"user-agent": "http-user-agent", "referer": "http-referrer"}
)

# https://github.com/videolan/vlc/blob/c650ce1a4e352cc04192229a8878b8b6c312527d/include/vlc_aout.h#L92
AUDIO_CHANNEL_MODE_MAP = MappingProxyType(
    {
        AudioChannelMode.UNSET: 0,
        AudioChannelMode.STEREO: 1,
        AudioChannelMode.RSTEREO: 2,
        AudioChannelMode.LEFT: 3,
        AudioChannelMode.RIGHT: 4,
        AudioChannelMode.DOLBYS: 5,
        AudioChannelMode.HEADPHONES: 6,
        AudioChannelMode.MONO: 7,
    }
)


# the filters in front of adjust, and whether it is on
PictureTold = tuple[tuple[str, ...], bool]

P = ParamSpec("P")
PlayerT = TypeVar("PlayerT", bound="VlcPlayerBase")
ThingT = TypeVar("ThingT")


def translate(context: str, text: str) -> str:
    """
    This is just a dummy to make strings discoverable via pylupdate,
    actual translation takes place in Qt app
    """
    return text


def only_initialized_player(
    func: Callable[Concatenate[PlayerT, P], None],
) -> Callable[Concatenate[PlayerT, P], None]:
    def wrapper(self: PlayerT, *args: P.args, **kwargs: P.kwargs) -> None:
        if self._media_player is not None:
            func(self, *args, **kwargs)

    return wrapper


def _there(thing: ThingT | None, name: str) -> ThingT:
    """What is there by the time it's asked for, or an error that says it isn't."""

    if thing is None:
        raise RuntimeError(f"The VLC player has no {name}, not yet or no longer")

    return thing


class VlcPlayerBase(ABC):
    is_preparse_required = False
    is_video_size_required = False

    # the pictures can come decoded on the GPU, where VLC's adjust is its
    # GPU's: see vlc_player/picture.py
    is_picture_on_gpu = False

    # VLC's OpenGL output, which takes the GPU's pictures as they are (VAAPI
    # on Linux). Opened so, it has a picture brought to the CPU by a filter
    # sent back to the GPU, and Intel's VAAPI driver (i965) crashes on that
    # as soon as a few videos play. With a filter on the CPU it's told to
    # take the CPU's pictures: see _set_gl_pictures_on_cpu.
    is_gl_output = False

    # VLC places the picture in a window of its own (the hardware drivers):
    # see set_transform
    is_placed_by_vlc = False

    def __init__(self, vlc_instance: vlc.Instance | None, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.instance = vlc_instance

        self.is_video_initialized = False

        self._is_paused = False

        self._timeout_init_start: float | None = None
        self._timeout_init: int | None = None

        # how long a live stream played again may take to go on
        self._timeout_buffering: int | None = None
        self._get_time_retries = 0

        # the threads VLC opens, reads and decodes this load on, told by
        # its events coming on them, for what VLC says on them to be told
        # apart from what it says of the other videos of the process
        self._vlc_threads: set[int] = set()

        self._timer_unpause_failsafe: threading.Timer | None = None
        self._timer_extract_media_track: threading.Timer | None = None
        self._timer_audio_slave: threading.Timer | None = None
        self._timer_subtitle_slave: threading.Timer | None = None

        # how many audio tracks the file has of its own, counted before any
        # external audio went on; None where it could not be counted
        self._own_audio_count: int | None = None

        # the same for subtitles, counted in the same pass
        self._own_subtitle_count: int | None = None

        self._is_parse_for_slaves = False

        # zero-buffering passes since the time last moved, see DEAD_INPUT_PASSES
        self._dead_input_passes = 0

        # the device asked for, until it took; see _check_audio_device
        self._asked_audio_device: str | None = None
        self._audio_device_checks_left = 0

        self.media_input: MediaInput | None = None
        self.media: Media | None = None

        self._playlist_player: vlc.MediaListPlayer | None = None
        self._media_player: vlc.MediaPlayer | None = None
        self._media_input_vlc: vlc.Media | None = None
        self._media_list: vlc.MediaList | None = None
        self._media_options: list[str] = []
        self._tracks_manager: TracksManager | None = None
        self._last_video_size = (0, 0)

        # the players above are gone, freed by libVLC; see cleanup
        self._is_released = False

        # the view was last applied with no frame size to work it out from,
        # or not knowing yet how wide its pixels are; see cb_time_changed
        self._is_view_unsized = False

        # see _fill_missing_track_sars
        self._sar_reads_left = SAR_READS
        self._is_sar_read_due = True

        # the load is playing pictures, and has been said to be; see
        # _check_playback_started
        self._is_playback_reported = False

        # counts down the events after the media ends, while the tracks are
        # put back on the new pass; see _reapply_tracks_after_restart
        self._restart_reapply_tries = 0

        # last time update seen, to tell a finished pass from a running one
        self._last_time: int | None = None

        # the filters in front of adjust and whether it's on, as last told to
        # the player, kept from one load to the next as the player keeps
        # them; None for as the instance starts it. See _apply_picture
        self._picture_told: PictureTold | None = None
        self._picture_at_start: PictureTold | None = None
        # the transform in the chain told: on a single process the media
        # input's video is the cell's own, changed before the player is told
        self._transform_told = VideoTransform.NONE
        # told something else once: an output VLC kept may have it, and one
        # coming up gets the picture again, even if it's back to the start
        self._is_picture_ever_changed = False
        # the user's own filters the player started with: see _apply_picture
        self._users_filters: tuple[str, ...] = ()

        # the OpenGL output takes the CPU's pictures: see is_gl_output
        self._is_gl_on_cpu = False
        self._has_glconv_var = False
        # what the player was told of the video's subtitle style
        self._subtitle_vars = VlcSubtitleStyle(typed_option_names())
        # ...and of its sound's effects
        self._effect_vars = VlcAudioEffects(typed_option_names())
        # its output to be opened anew once the video plays again: see
        # _restart_video_output
        self._is_output_restart_due = False

        self._event_manager = EventManager()
        self._event_waiter = EventWaiter()

        self.init_event_manager()

        self._log = logging.getLogger(self.__class__.__name__)

    # What a video being opened or played has, for what is done only then. None
    # in the attributes behind these before that, and once the player is let go

    @property
    def _vlc(self) -> vlc.Instance:
        return _there(self.instance, "VLC instance")

    @property
    def _vlc_player(self) -> vlc.MediaPlayer:
        return _there(self._media_player, "media player")

    @property
    def _vlc_media(self) -> vlc.Media:
        return _there(self._media_input_vlc, "media")

    @property
    def _input(self) -> MediaInput:
        return _there(self.media_input, "video to open")

    @property
    def _loaded(self) -> Media:
        return _there(self.media, "loaded video")

    @property
    def _tracks(self) -> TracksManager:
        return _there(self._tracks_manager, "tracks")

    @property
    def init_time_left(self) -> int:
        if not self._timeout_init or not self._timeout_init_start:
            return 0

        return max(int(self._timeout_init - (time() - self._timeout_init_start)), 0)

    def init_player(self) -> None:
        self._playlist_player = self._vlc.media_list_player_new()

        # backstop for whatever :input-repeat does not cover: restarting the
        # item beats ending on a black frame, even though every pass costs a
        # decoder and video output rebuild
        self._playlist_player.set_playback_mode(vlc.PlaybackMode.repeat)

        self._media_player = self._playlist_player.get_media_player()

        self._media_player.audio_set_mute(True)
        self._media_player.video_set_mouse_input(False)
        self._media_player.video_set_key_input(False)

        self._event_manager.attach_to_media_player(self._media_player)

    def init_event_manager(self) -> None:
        # first, for the error event's thread to be known as it is told
        for event_name in VLC_THREAD_EVENTS:
            self._event_manager.subscribe(event_name, self._note_vlc_thread)

        self._event_waiter.subscribe(self._event_manager)

        callbacks = {
            "playing": self.cb_playing,
            "paused": self.cb_paused,
            "stopped": self.cb_stopped,
            "end_reached": self.cb_end_reached,
            "encountered_error": self.cb_error,
            "time_changed": self.cb_time_changed,
            "media_parsed_changed": self.cb_parse_changed,
            "buffering": self.cb_buffering,
            "title_changed": self.cb_title_changed,
            "vout": self.cb_vout,
        }

        for event_name, callback in callbacks.items():
            self._event_manager.subscribe(event_name, callback)

    def _note_vlc_thread(self, event: vlc.Event) -> None:
        self._vlc_threads.add(threading.get_ident())
        note_video_thread()

    def cb_buffering(self, event: vlc.Event) -> None:
        # exactly zero, not rounded down to it: a slow host starts at a
        # fraction of a percent, which is buffering all the same
        if event.u.new_cache == 0:
            self._dead_input_passes += 1

            if self._dead_input_passes == DEAD_INPUT_PASSES:
                self._on_dead_input()

        # the passes keep coming until whoever was told tears the player
        # down, and each would be another status to send
        if self._dead_input_passes >= DEAD_INPUT_PASSES:
            return

        buffered_percent = int(event.u.new_cache)
        self.notify_update_status(
            #: what the player says while it fills its buffer
            translate("Video Status", "Buffering"),
            buffered_percent,
        )

    def _on_dead_input(self) -> None:
        """VLC going round an input that plays nothing, see DEAD_INPUT_PASSES.

        Once the video is up this is left to run out of passes instead,
        which ends the media and has the media list player restart it:
        a seek past where a file really ends does this, and playing on
        from the start beats an error.
        """

        if self.is_video_initialized:
            self._log.debug("Input is going round without playing, waiting it out")
            return

        self._log.debug("Input is going round without playing anything")

        self.error(translate("Video Error", "Video stopped before initialization"))

    def cb_vout(self, event: vlc.Event) -> None:
        # macOS: _adjust_view_initial skips the synchronous vout wait, so
        # its initial crop/aspect calls run before the video output exists and
        # are dropped — the video renders uncropped until the next resize.
        # Re-apply once the output is up. Setting the crop doesn't change
        # the vout count, so this won't re-fire itself.
        #
        # Linux: synchronous vout wait doesn't help sometimes
        # Windows: seems fine with sync wait, but re-apply here too just in case
        #
        # The re-apply is DEFERRED off the libvlc event thread via
        # _schedule_view_reapply: cb_vout runs inside a libvlc event callback,
        # so re-entering libvlc setters synchronously here risks a deadlock.

        if self.media is None or self.media.is_audio_only or self.media_input is None:
            return
        self._log.debug(
            f"Video output ready, re-applying view at {self.media_input.size}"
        )

        self._schedule_view_reapply()

        # A video output arriving once the media is up is the decoder having
        # been restarted under us. Nothing else announces it.
        self._arm_tracks_reapply_if_renumbered()

        self._reapply_tracks_after_restart()

    def cb_title_changed(self, event: vlc.Event) -> None:
        # The input lists the chapters a file declares as it opens, before
        # the buffering the load waits on, so the load finds those itself.
        # This is for the ones listed later: a chained Ogg lists each link's
        # own as playback reaches it, and a disc image moves between titles
        # with chapters of their own. An mkv sends one on every seek too,
        # with nothing new in it.
        #
        # Deferred for the same reason as the view: this runs inside a
        # libvlc event callback and must not re-enter libvlc.
        self._schedule_chapters_refresh()

    def cb_playing(self, event: vlc.Event) -> None:
        self._log.debug("Media playing")

        if not self.is_video_initialized:
            return

        self._reapply_tracks_after_restart()

        # some formats have unreliable time_change (rtp)
        # this creates a failsafe to avoid video being paused while playing
        if self._loaded.is_live:
            self._timer_unpause_failsafe = async_timer(5, self.unpause)
            self._event_waiter.async_wait_for(
                event="buffering",
                on_completed=self._timer_unpause_failsafe.start,
                on_timeout=lambda: self.error(
                    translate("Video Error", "Buffering timeout")
                ),
                timeout=self._timeout_buffering,
            )

    def cb_paused(self, event: vlc.Event) -> None:
        self._log.debug("Media paused")

        if not self.is_video_initialized:
            # a picture's length is 0: see _get_duration
            if self._input.is_live or self._get_duration() == -1:
                # live video paused = something went wrong
                # video with no duration = file is bad
                self.error(
                    translate("Video Error", "Video stopped before initialization")
                )
            return

        if self._input.is_live:
            self.error(translate("Video Error", "Live stream ended"))
            return

        self._is_paused = True
        self.notify_playback_status_changed(True)

    def cb_stopped(self, event: vlc.Event) -> None:
        self._log.debug("Media stopped")

        if not self.is_video_initialized:
            return

        if not self._input.is_live:
            # only live videos can stop
            self.error(translate("Video Error", "Video stopped unexpectedly"))
            return

        self._is_paused = True
        self.notify_playback_status_changed(True)

    def cb_end_reached(self, event: vlc.Event) -> None:
        self._log.debug("Media end reached")

        if not self.is_video_initialized:
            self.error(translate("Video Error", "Video stopped before initialization"))
            return

        # the player is set to repeat, so this is the start of a new pass
        self._arm_tracks_reapply()

    def cb_error(self, event: vlc.Event) -> None:
        self.error(translate("Video Error", "Player error"))

    def cb_parse_changed(self, event: vlc.Event) -> None:
        self._log.debug("Media parse changed")

        if self._is_parse_for_slaves:
            self._load_video_with_slaves(event.u.new_status)
            return

        if event.u.new_status == vlc.MediaParsedStatus.skipped:
            self._log.debug("Media parsing skipped")

        elif event.u.new_status == vlc.MediaParsedStatus.done:
            self._init_media_tracks()

        elif event.u.new_status == vlc.MediaParsedStatus.timeout:
            return self.error(translate("Video Error", "Media parse timeout"))

        else:
            return self.error(translate("Video Error", "Media parse failed"))

        if self.is_preparse_required:
            self.loopback_load_video_st2_set_media()

    def cb_time_changed(self, event: vlc.Event) -> None:
        # A stream can come with no frame size of its own, and VLC finds it
        # only a few tens of ms after the video output is up, which is when
        # the view is applied. Worked out without it, the view is the whole
        # frame with bars at its sides, Fill or not, until the next resize.
        # Nothing announces the size, but time starts coming in right after
        # it, the first at 0, so keep trying until it is there.
        if self._is_view_unsized:
            self._is_sar_read_due = True
            self._schedule_view_reapply()

        # counted along with the time, so looked at as it comes
        if self._is_playback_pending or self._audio_device_checks_left > 0:
            self._schedule_time_checks()

        new_time = int(event.u.new_time)

        if new_time == 0:
            return

        self._dead_input_passes = 0

        if not self.is_video_initialized:
            if self._input.is_live:
                self._input.initial_time = new_time
            return

        if self._is_paused:
            self.unpause()

        # a pass ending without a picture to rebuild -- audio only -- leaves
        # the time falling back as the only sign the streams were restarted
        if self.media is not None:
            if is_loop_wrapped(self._last_time, new_time, self.media.length):
                self._arm_tracks_reapply_if_renumbered()

        self._last_time = new_time

        self.notify_time_changed(new_time)

        self._reapply_tracks_after_restart()

    def unpause(self) -> None:
        if not self._is_paused:
            return

        if self._timer_unpause_failsafe is not None:
            self._timer_unpause_failsafe.cancel()
            self._timer_unpause_failsafe = None

        self._is_paused = False
        self.notify_playback_status_changed(False)

    def cleanup(self) -> None:
        self.is_video_initialized = False

        # Anything still queued for this player, such as the re-applies VLC's
        # events ask for, would reach it after libVLC frees it, through the
        # tracks manager's reference if not ours: an access violation.
        self._is_released = True

        # the stop is ours, not the video's: not one to report
        self._detach_output()

        if self._timer_extract_media_track is not None:
            self._timer_extract_media_track.cancel()

        if self._timer_audio_slave is not None:
            self._timer_audio_slave.cancel()

        if self._timer_subtitle_slave is not None:
            self._timer_subtitle_slave.cancel()

        if self._timer_unpause_failsafe is not None:
            self._timer_unpause_failsafe.cancel()

        self._event_waiter.abort()

        if self._playlist_player is not None:
            self._log.debug("Releasing playlist player")

            playlist_player = self._playlist_player
            self._playlist_player = None

            playlist_player.release()

            self._log.debug("Playlist player released")

        if self._media_player is not None:
            self._log.debug("Releasing player")

            media_player = self._media_player
            self._media_player = None

            media_player.release()

            self._log.debug("Player released")

        self._release_media()

        # all of it released: nothing left to call back
        self._event_manager.forget()

    def _release_media(self) -> None:
        """Let go of the video and its list. Each holds the VLC instance: kept,
        they kept it from being freed when released, with its threads and its
        memory, for every video ever opened."""

        if self._media_list is not None:
            media_list = self._media_list
            self._media_list = None

            media_list.release()

        if self._media_input_vlc is not None:
            media = self._media_input_vlc
            self._media_input_vlc = None

            media.release()

    def error(self, message: str) -> None:
        self._log.error(message)

        self.notify_error(message, tuple(self._vlc_said()))

    def _vlc_said(self) -> list[str]:
        """What VLC said went wrong with this video: since it began to open
        it, or once it plays, in the moments before."""

        opened_at = self._timeout_init_start or 0
        since = opened_at

        if self.is_video_initialized:
            since = max(since, time() - VLC_SAID_PLAYING_S)

        return vlc_errors_since(since, self._vlc_threads, opened_at=opened_at)

    @abstractmethod
    def notify_update_status(self, status: str, percent: int = 0) -> None: ...

    @abstractmethod
    def notify_error(self, error: str, vlc_lines: tuple[str, ...] = ()) -> None: ...

    @abstractmethod
    def notify_time_changed(self, new_time: int) -> None: ...

    @abstractmethod
    def notify_playback_status_changed(self, is_paused: bool) -> None: ...

    @abstractmethod
    def notify_load_video_done(self, media_track: Media) -> None: ...

    @abstractmethod
    def notify_snapshot_taken(self, snapshot_path: str) -> None: ...

    def notify_screenshot_taken(self, frame_path: str) -> None:  # noqa: B027
        """Hand over the PNG a screenshot grabbed, empty if none. No-op by default."""

    def notify_tracks_changed(self, media_track: Media) -> None:  # noqa: B027
        """Forward a track list that changed after the load. No-op by default."""

    def notify_chapters_changed(self, chapters: tuple[Chapter, ...]) -> None:  # noqa: B027
        """Forward chapters that arrived or changed after the load. No-op by default."""

    def notify_video_dimensions(  # noqa: B027
        self, width: int, height: int, sar: tuple[int, int] | None
    ) -> None:
        """Forward decoded size and pixel shape to the widget. Default is a no-op."""

    def notify_playback_started(self) -> None:  # noqa: B027
        """Tell the widget VLC is playing pictures. Default is a no-op."""

    @abstractmethod
    def loopback_load_video_st2_set_media(self) -> None: ...

    @abstractmethod
    def loopback_load_video_st3_extract_media_track(self) -> None: ...

    @abstractmethod
    def loopback_load_video_st4_loaded(self) -> None: ...

    def load_video(self, media_input: MediaInput) -> None:
        """Step 1. Load & parse video file"""

        self._timeout_init = Settings().sync_get("player/video_init_timeout")
        self._timeout_buffering = Settings().sync_get("network/buffering_timeout")
        self._timeout_init_start = time()
        self._get_time_retries = 0
        self._vlc_threads.clear()

        self.media_input = media_input
        self._last_video_size = (0, 0)
        self._is_view_unsized = False
        self._sar_reads_left = SAR_READS
        self._is_sar_read_due = True
        self._is_playback_reported = False
        self._last_time = None
        self._own_audio_count = None
        self._own_subtitle_count = None
        self._dead_input_passes = 0

        self._log.info(f"Loading {self.media_input.uri}")

        self._release_media()

        # not tried: see VLC_UNSHOWN_PICTURE_EXT
        if is_picture_vlc_cant_show(name_of(self.media_input.uri)):
            return self.error(translate("Video Error", "VLC can't show this picture"))

        if is_url(self.media_input.uri):
            self._log.debug("Loading URL")
            parse_flag = vlc.MediaParseFlag.network
            parse_timeout = 60 * 1000
            self._media_input_vlc = self._vlc.media_new(self._input.uri)
        else:
            self._log.debug("Loading local file")
            parse_flag = vlc.MediaParseFlag.local
            parse_timeout = -1
            self._media_input_vlc = self._vlc.media_new_path(self._input.uri)

        if self._media_input_vlc is None:
            return self.error(translate("Video Error", "Failed to load media"))

        self._event_manager.attach_to_media(self._media_input_vlc)

        if not self.media_input.is_live:
            # let VLC wrap the input around on its own, seamlessly
            self._media_options.append(f":input-repeat={INPUT_REPEAT_PASSES}")

        # A picture Qt left to it (see utils/pictures.py) stays, with no
        # length: the cell says when to move on, see video_block_still.py.
        if is_picture_name(name_of(self.media_input.uri)):
            self._media_options.append(":image-duration=-1")

        if self.media_input.is_audio_only:
            self._media_options.append(":no-video")

        self._media_options.extend(_http_header_options(self.media_input.http_headers))

        if self._preferred_decoder is not None:
            # a preference, not a demand -- VLC still falls back to the rest
            self._log.debug(
                f"Preferring {self._preferred_decoder}"
                f" for {self.media_input.video_codec}"
            )
            self._media_options.append(f"codec={self._preferred_decoder}")

        if self.media_input.video.subtitle_encoding:
            # a fallback rather than an override: VLC reads the file as UTF-8
            # wherever it is valid UTF-8 and only reaches for this when it is
            # not, so a file that was already UTF-8 comes out the same either
            # way. Text subtitles only -- ASS and SSA go through libass, which
            # this never reaches.
            self._media_options.append(
                f":subsdec-encoding={self.media_input.video.subtitle_encoding}"
            )

        self._media_input_vlc.add_options(*self._media_options)

        self._apply_deinterlace(
            self.media_input.video.deinterlace,
            self.media_input.video.deinterlace_mode,
        )

        self._is_output_restart_due = False
        self._apply_picture(is_loaded=False)

        # Files of their own have to go on before the video starts, and what
        # the video has of its own has to be counted before that -- afterwards
        # there is no telling the two apart. Reading the file is the only way
        # to count them, so a video with either kind attached is parsed first.
        self._is_parse_for_slaves = (
            self.media_input.selected_audio_slave is not None
            or bool(self.media_input.selected_subtitle_slaves)
        )

        if self.is_preparse_required or self._is_parse_for_slaves:
            self._media_input_vlc.parse_with_options(parse_flag, parse_timeout)

            self.notify_update_status(translate("Video Status", "Parsing media"))
        else:
            self.loopback_load_video_st2_set_media()

    def _load_video_with_slaves(self, parse_status: int) -> None:
        """Step 1b. Count what the video has of its own, then add the files.

        A video that will not parse still plays: it only loses the ability
        to say which of its tracks came from where.
        """

        self._is_parse_for_slaves = False

        if parse_status == vlc.MediaParsedStatus.done:
            self._count_own_tracks()
        else:
            self._log.warning(f"Media parse came back {parse_status}")

        self._attach_audio_slave()
        self._attach_subtitle_slaves()

        self.loopback_load_video_st2_set_media()

    def _count_own_tracks(self) -> None:
        media_tracks = self._read_media_tracks()

        if media_tracks is None:
            return

        self._own_audio_count = sum(
            1 for track in media_tracks if track.type == vlc.TrackType.audio
        )

        self._own_subtitle_count = sum(
            1 for track in media_tracks if track.type == vlc.TrackType.ext
        )

        self._log.debug(
            f"Video has {self._own_audio_count} audio"
            f" and {self._own_subtitle_count} subtitle tracks of its own"
        )

    def _attach_audio_slave(self) -> None:
        """Hand VLC the audio file this video is to be played with."""

        uri = self._input.selected_audio_slave

        if uri is None:
            return

        self._log.debug(f"Attaching audio slave {uri}")

        self._vlc_media.slaves_add(vlc.MediaSlaveType.audio, SLAVE_PRIORITY, uri)

    def _attach_subtitle_slaves(self) -> None:
        """Hand VLC the subtitle files this video is to be shown with.

        As many as were picked, where the sound gets one: libVLC opens each
        as a track of its own and writes the file's name into the track
        description, so nothing has to be told apart by counting alone.
        """

        for uri in self._input.selected_subtitle_slaves:
            self._log.debug(f"Attaching subtitle slave {uri}")

            self._vlc_media.slaves_add(vlc.MediaSlaveType.subtitle, SLAVE_PRIORITY, uri)

    @only_initialized_player
    def add_subtitle_slave(self, uri: str) -> None:
        """Show a subtitle file on a video that is already loaded.

        No reload is needed for this, unlike an audio file: the tracks a
        subtitle file brings can be told from the video's own whatever else
        is attached, so there is never a reason to start over.
        """

        if self.media is None or not uri:
            return

        if uri in self._input.selected_subtitle_slaves:
            return

        self._log.debug(f"Adding subtitle slave {uri}")

        # not selected here: which subtitle to show is settled by what was
        # picked for this video, once the track it brought has turned up.
        # Letting libVLC choose would put the file on screen even where the
        # video is being watched with its subtitles off.
        if self._vlc_player.add_slave(vlc.MediaSlaveType.subtitle, uri, False) != 0:
            self._log.warning(f"Failed to add subtitle slave {uri}")
            return

        self._input.selected_subtitle_slaves = (
            *self._input.selected_subtitle_slaves,
            uri,
        )

        self._await_subtitle_slave_track(
            len(self.media.subtitle_tracks) + 1, SLAVE_TRACK_RETRIES
        )

    def _await_subtitle_slave_track(self, wanted_count: int, tries_left: int) -> None:
        """Wait for VLC to open what it was handed, then take the list again.

        The same wait an audio file needs, and for the same reason: the
        file is opened in VLC's own time and the track shows up whenever
        that is done.
        """

        media_tracks = self._read_media_tracks()

        is_arrived = media_tracks is not None and (
            sum(1 for t in media_tracks if t.type == vlc.TrackType.ext) >= wanted_count
        )

        if not is_arrived and tries_left > 0:
            self._timer_subtitle_slave = async_wait(
                SLAVE_TRACK_RETRY_TIME,
                partial(self._await_subtitle_slave_track, wanted_count, tries_left - 1),
            )
            return

        if media_tracks is None:
            return

        if not is_arrived:
            self._log.warning("Subtitle slave brought no track")

        # Which track to show is the block's to say, once it hears of this
        # one (SubtitleControl.tracks_changed): a player in a process of its
        # own still has the pick it loaded with, and would show that first.
        self._refresh_media_tracks(media_tracks)

    @only_initialized_player
    def add_audio_slave(self, uri: str) -> None:
        """Play an audio file alongside a video that is already loaded.

        The same thing _attach_audio_slave does at load, done without
        taking the video down and putting it back up for it. Only sound to
        be heard right away comes this way: a video that already has a file
        attached is loaded again instead, since libVLC will not take one
        back and two of them cannot be told apart.
        """

        if self.media is None or not uri:
            return

        self._log.debug(f"Adding audio slave {uri}")

        if self._vlc_player.add_slave(vlc.MediaSlaveType.audio, uri, True) != 0:
            self._log.warning(f"Failed to add audio slave {uri}")
            return

        self._input.selected_audio_slave = uri

        self._await_audio_slave_track(
            len(self.media.audio_tracks) + 1, SLAVE_TRACK_RETRIES
        )

    def _await_audio_slave_track(self, wanted_count: int, tries_left: int) -> None:
        """Wait for VLC to open what it was handed, then take the list again.

        A file is opened in VLC's own time and the tracks show up whenever
        that is done, so there is nothing to do but ask again.
        """

        media_tracks = self._read_media_tracks()

        is_arrived = media_tracks is not None and (
            sum(1 for t in media_tracks if t.type == vlc.TrackType.audio)
            >= wanted_count
        )

        if not is_arrived and tries_left > 0:
            self._timer_audio_slave = async_wait(
                SLAVE_TRACK_RETRY_TIME,
                partial(self._await_audio_slave_track, wanted_count, tries_left - 1),
            )
            return

        if media_tracks is None:
            # released meanwhile: nobody left to tell
            if self._media_player is None:
                return

            # VLC listing no track at all as it takes the file, which a slow
            # Mac did past every try (CI): told as a file that brought none,
            # which the video then opens with it instead
            self._log.warning("Audio slave brought no track, VLC listed none")
            self.notify_tracks_changed(self._loaded)
            return

        if not is_arrived:
            self._log.warning("Audio slave brought no track")
        elif self._tracks_manager is not None:
            self._tracks_manager.update_tracks(media_tracks)
            self._play_audio_slave()

        self._refresh_media_tracks(media_tracks)

    def _play_audio_slave(self) -> None:
        """Switch to the attached file's sound. libVLC switches to it too
        (add_slave's select), but in its own time: under load after the
        track is listed, the old one read as playing, and nothing tells of
        the switch after (CI's Mac)."""

        external = self._external_audio_ids()
        if not external:
            return

        wanted = self._wanted_audio_track_id()
        self._tracks.set_audio_track_id(wanted if wanted in external else external[0])

    def _read_media_tracks(self) -> list[vlc.MediaTrack] | None:
        # the player is released before the media is, and a wait that
        # outlived it has nothing left to ask
        if self._media_input_vlc is None or self._media_player is None:
            return None

        media_tracks = self._media_input_vlc.tracks_get()

        return list(media_tracks) if media_tracks else None

    def _refresh_media_tracks(self, media_tracks: list[vlc.MediaTrack]) -> None:
        """Take the track list again, after something changed what is in it."""

        if self._tracks_manager is None or self.media is None:
            return

        if self._media_player is None:
            return

        self._tracks_manager.update_tracks(media_tracks)

        self.media = dataclasses.replace(
            self.media,
            video_tracks=self._tracks_manager.video_tracks,
            audio_tracks=self._tracks_manager.audio_tracks,
            cur_video_track_id=self._tracks_manager.current_video_track_id,
            cur_audio_track_id=self._tracks_manager.current_audio_track_id,
            external_audio_ids=self._external_audio_ids(),
            subtitle_tracks=self._tracks_manager.subtitle_tracks,
            cur_subtitle_track_id=self._tracks_manager.current_subtitle_track_id,
            external_subtitle_ids=self._external_subtitle_ids(),
        )

        self.notify_tracks_changed(self.media)

    def _wanted_audio_track_id(self) -> int | None:
        """Which track this video's settings call for, its own file included."""

        return wanted_audio_track_id(
            self._input.video,
            self._tracks.audio_tracks,
            self._external_audio_ids(),
        )

    def _external_audio_ids(self) -> tuple[int, ...]:
        """Which audio tracks came out of the file attached to the video.

        The video's own are counted before anything goes on, and libVLC
        puts what a file brings after them, so everything past that count
        is the file's. One file is attached at a time for exactly this
        reason: libVLC never says which stream came from where, and with
        one file there is nothing left to say -- all of these are its own,
        however many it turns out to hold.
        """

        if self._own_audio_count is None:
            return ()

        return tuple(self._tracks.audio_tracks)[self._own_audio_count :]

    def _wanted_subtitle_track_id(self) -> int | None:
        """Which subtitle this video's settings call for, its own files included.

        Only the player knows which track came out of which file, so a pick
        of one is answered here; everything else the video can answer for
        itself.
        """

        selection = self._input.video.subtitle_selection

        if isinstance(selection, SubtitleExternal):
            picked = subtitle_track_of_file(selection, self._external_subtitle_ids())

            if picked is not None:
                return picked

        return wanted_subtitle_track_id(
            self._input.video,
            self._tracks.subtitle_tracks,
            self._external_subtitle_ids(),
        )

    def _external_subtitle_ids(self) -> tuple[int, ...]:
        """Which subtitle tracks came out of the files attached to the video.

        Counted the same way the audio's are: what the video has of its own
        is counted before anything goes on, and libVLC puts what a file
        brings after that. Several files can be attached here where audio
        takes one, since each is named in its own track description and the
        order they were attached in is the order they come back in.
        """

        if self._own_subtitle_count is None:
            return ()

        return tuple(self._tracks.subtitle_tracks)[self._own_subtitle_count :]

    @property
    def _audio_devices(self) -> tuple[AudioDevice, ...]:
        """Every way out of the machine the output module in force offers.

        Asked of the player rather than of the instance, which is where
        libVLC keeps it, and answerable before anything has played. The
        entry with no id of its own is left out: it stands for whichever
        way out the machine is using, which is what a video that chose
        nothing is already getting.
        """

        devices = []

        devices_head = self._vlc_player.audio_output_device_enum()

        device_ptr = devices_head

        while device_ptr:
            device = device_ptr.contents

            if device.device:
                devices.append(
                    AudioDevice(
                        id=_decode_device_field(device.device),
                        name=_decode_device_field(device.description),
                    )
                )

            device_ptr = device.next

        if devices_head:
            vlc.libvlc_audio_output_device_list_release(devices_head)

        return tuple(devices)

    def _apply_wanted_audio_device(self, available: tuple[AudioDevice, ...]) -> None:
        """Send this video's sound the way it was told to, if it still can.

        Asked for on every load because the player forgets it: stopping one
        drops the choice, and what opens next comes back on the machine's
        own way out with nothing anywhere to say it ever moved.
        """

        wanted = self._input.video.audio_device

        if wanted is None:
            return

        device_id = resolve_device_id(wanted, available)

        if device_id is None:
            # the window says so too, having been handed the same list;
            # here it is worth a line because silence is the alternative
            self._log.warning(
                f"Audio device {wanted.name or wanted.id} is not here,"
                " leaving the sound where the machine puts it"
            )
            return

        self._log.debug(f"Set audio device {device_id}")

        self._vlc_player.audio_output_device_set(None, device_id)

        if VLC_OUTPUT_DROPS_DEVICES:
            self._asked_audio_device = device_id
            self._audio_device_checks_left = AUDIO_DEVICE_CHECKS

    def _check_audio_device(self) -> None:
        """Ask again for a device that didn't take; see AUDIO_DEVICE_CHECKS."""

        if self._audio_device_checks_left <= 0 or self._media_player is None:
            return

        self._audio_device_checks_left -= 1

        if self._media_player.audio_output_device_get() == self._asked_audio_device:
            return

        self._log.debug(f"Set audio device again {self._asked_audio_device}")

        self._media_player.audio_output_device_set(None, self._asked_audio_device)

    def _apply_wanted_subtitle_track(self) -> None:
        """Show whichever subtitle this video's settings call for.

        A media with none to show is left alone rather than switched off:
        there is nothing to switch off, and leaving it alone is what keeps
        a video with no subtitles in it from paying for them on every loop.
        """

        if self._tracks_manager is None or not self._tracks_manager.subtitle_tracks:
            return

        self._tracks_manager.set_subtitle_track_id(self._wanted_subtitle_track_id())

    @property
    def _preferred_decoder(self) -> str | None:
        """Decoder to ask for, where the one VLC would pick costs us the window."""

        if not self._input.is_adaptive:
            return None

        return SOFTWARE_DECODERS.get(self._input.video_codec or "")

    def load_video_st2_set_media(self) -> None:
        """Step 2. Start video player with parsed file"""

        # Can happen if spam reload
        if not self._playlist_player:
            return

        self._log.debug("Setting parsed media to player and waiting for buffering")

        self._media_list = self._vlc.media_list_new()
        self._media_list.add_media(self._vlc_media)

        self._playlist_player.set_media_list(self._media_list)

        # before the output opens, which takes most of it as it does
        self._subtitle_vars.apply(self._media_player, self._styled())
        # the sound's filters before the sound output opens: put in later,
        # they start it over
        self._effect_vars.start(self._vlc_player, self._input.video.audio_effects)

        self._event_waiter.async_wait_for(
            event="buffering",
            on_completed=self.loopback_load_video_st3_extract_media_track,
            on_timeout=lambda: self.error(
                translate("Video Error", "Buffering timeout")
            ),
            timeout=self.init_time_left,
        )

        self._playlist_player.play_item_at_index(0)

    def load_video_st3_extract_media_track(self) -> None:
        """Step 3. Extract media track"""

        self.notify_update_status(translate("Video Status", "Preparing video output"))

        self._log.debug("Extracting media track")

        self._init_media_tracks()

        if not self.media:
            # video not loaded yet, happens with live streams
            # waiting for decoder to catch first frame
            # usually time begins to tick after that

            # this can take a while
            if self.init_time_left == 0:
                self.error(translate("Video Error", "Timed out to extract media track"))
                return

            self._log.debug("No media track yet, waiting...")

            # could async_wait_for "time_changed", but some formats are unreliable (rtp)
            self._timer_extract_media_track = async_wait(
                MEDIA_EXTRACT_RETRY_TIME,
                self.loopback_load_video_st3_extract_media_track,
            )

            return

        self.loopback_load_video_st4_loaded()

    def load_video_st4_loaded(self) -> None:
        """Step 4. Setting initial video params"""

        self._log.debug("Load finished")

        if not self._try_set_initial_state():
            return

        self._fill_missing_track_dimensions()

        # the input listed them as it opened, before the buffering step 3
        # waited on; any it lists later are sent on by _refresh_chapters
        self.media = dataclasses.replace(self._loaded, chapters=self._read_chapters())

        self.is_video_initialized = True

        self.notify_load_video_done(self.media)

        self.notify_playback_status_changed(self._is_paused)
        self.notify_time_changed(self._input.initial_time)

    def _grab_frame(self) -> Path | None:
        """Write the frame on show to a PNG in a temp folder of its own.

        The frame is the one VLC hands to its video output: at the size it
        was decoded, after the video filters (deinterlace, transform) and,
        where VLC does the cropping, as the view crops it. libVLC 3 writes
        PNG whatever the file is called.
        """

        tmp_root = env.FLATPAK_RUNTIME_DIR if env.IS_FLATPAK else None

        file_path = Path(tempfile.mkdtemp(dir=tmp_root)) / "snapshot.png"

        self._log.debug(f"Grabbing frame to {file_path}")

        # libvlc_video_take_snapshot returns 0 whenever a vout exists, even if
        # the vout-side grab times out (VLC waits 500ms) and nothing is
        # written. The save is synchronous in VLC 3.x, so the file itself is
        # the reliable result. The MediaPlayerSnapshotTaken event can't be
        # used: it is only emitted on success and it is broadcast to every
        # media player sharing the libvlc instance, so another player's
        # snapshot would wake this player's waiter.
        res = self._vlc_player.video_take_snapshot(0, str(file_path), 0, 0)

        if res != 0 or not file_path.is_file():
            file_path.unlink(missing_ok=True)
            file_path.parent.rmdir()
            return None

        return file_path

    @only_initialized_player
    def snapshot(self) -> None:
        file_path = self._grab_frame()

        if file_path is None:
            self._log.error("Failed to take snapshot")
            self.notify_snapshot_taken("")
            return

        self.notify_snapshot_taken(str(file_path))

    def screenshot(self) -> None:
        # answered even with no player to ask, so the side waiting on it
        # always hears back
        file_path = None
        if self._media_player is not None:
            file_path = self._grab_frame()

        if file_path is None:
            self._log.warning("Failed to grab frame for screenshot")
            self.notify_screenshot_taken("")
            return

        self.notify_screenshot_taken(str(file_path))

    @only_initialized_player
    def stop(self) -> None:
        self._vlc_player.stop()

    @only_initialized_player
    def play(self) -> None:
        self._vlc_player.play()

    @only_initialized_player
    def set_pause(self, is_paused: bool) -> None:
        self._log.debug(f"Set pause {is_paused}")

        if self._input.is_live:
            if is_paused:
                self.stop()
            else:
                self.play()
            return

        self._vlc_player.set_pause(is_paused)

        if not is_paused and self._is_output_restart_due:
            self._restart_video_output()

    @only_initialized_player
    def set_time(self, seek_ms: int) -> None:
        if self._input.is_live:
            return

        # Seeks close to the end used to be dropped, to keep the player from
        # running the media out; with :input-repeat it wraps instead of ending,
        # so clamping is enough -- and a video shorter than the old margin can
        # be seeked at all now.
        seek_ms = max(seek_ms, 0)

        # a media with no length known yet has no end to clamp to
        if self._loaded.length > 0:
            seek_ms = min(seek_ms, self._loaded.length - 1)

        self._vlc_player.set_time(seek_ms)

        # An adaptive seek restarts the streams and renumbers them whether it
        # came from a loop or from the viewer dragging the bar. A video stream
        # says so by rebuilding its output; one without a picture says nothing
        # at all, and a seek forward leaves the time no lower than it found it,
        # so nothing else here would notice.
        self._arm_tracks_reapply_if_renumbered()

    @only_initialized_player
    def set_playback_rate(self, rate: float) -> None:
        if self._input.is_live:
            return

        self._vlc_player.set_rate(rate)

    @only_initialized_player
    def audio_set_mute(self, is_muted: bool) -> None:
        self._vlc_player.audio_set_mute(is_muted)

    @only_initialized_player
    def audio_set_volume(self, volume_percent: float) -> None:
        volume = round(volume_percent * 100)

        self._vlc_player.audio_set_volume(volume)

    @only_initialized_player
    def set_audio_track(self, track_id: int | None) -> None:
        self._tracks.set_audio_track_id(track_id)

    @only_initialized_player
    def set_video_track(self, track_id: int | None) -> None:
        self._tracks.set_video_track_id(track_id)

    @only_initialized_player
    def set_subtitle_track(self, track_id: int | None) -> None:
        self._tracks.set_subtitle_track_id(track_id)

    @only_initialized_player
    def set_audio_device(self, device: AudioDevice | None) -> None:
        """Send this video's sound another way out, while it plays.

        It moves at once, which the track and the delay do not: passing no
        module name asks libVLC to move the sound rather than to note it
        down for whatever opens next.

        Kept on the media input as well, since that is what the next load
        reads, and a load is where the choice would otherwise be dropped.
        """

        self._input.video.audio_device = device

        if device is None:
            self._log.debug("Set audio device to the machine's own")

            self._audio_device_checks_left = 0

            # an id of nothing at all, which is not the same as asking for
            # nothing: asking for nothing leaves the player where it is
            self._vlc_player.audio_output_device_set(None, SYSTEM_DEFAULT_DEVICE_ID)
            return

        self._apply_wanted_audio_device(self._audio_devices)

    @only_initialized_player
    def set_audio_channel_mode(self, mode: AudioChannelMode) -> None:
        self._vlc_player.audio_set_channel(AUDIO_CHANNEL_MODE_MAP[mode])

    @only_initialized_player
    def set_deinterlace(
        self, deinterlace: VideoDeinterlace, mode: VideoDeinterlaceMode
    ) -> None:
        self._input.video.deinterlace = deinterlace
        self._input.video.deinterlace_mode = mode

        self._apply_deinterlace(deinterlace, mode)

    def _apply_deinterlace(
        self, deinterlace: VideoDeinterlace, mode: VideoDeinterlaceMode
    ) -> None:
        # Kept on the media player rather than on its video output, so it
        # holds for outputs made later too, such as the one a live stream
        # gets back after stop/play. Auto is where every player starts, and
        # libVLC 3 has no call to go back to it: a player once switched on
        # or off has to be made anew for that, which is reloading the video.
        if deinterlace == VideoDeinterlace.ON:
            # libVLC 3 turns "auto" away here, and every deinterlacer that
            # reads the mode, software or GPU, takes "auto" to mean "x"
            if mode == VideoDeinterlaceMode.AUTO:
                mode = VideoDeinterlaceMode.X

            self._vlc_player.video_set_deinterlace(DeinterlaceModeMap[mode])
        elif deinterlace == VideoDeinterlace.OFF:
            self._vlc_player.video_set_deinterlace(None)

    @only_initialized_player
    def set_picture(self, picture: VideoPicture) -> None:
        self._input.video.picture = picture

        self._apply_picture(is_loaded=True)

    @only_initialized_player
    def set_transform(self, transform: VideoTransform) -> None:
        """Turned or flipped as it plays: the transform is the first filter
        of the chain. The view after it, which the frame sends next, goes
        by the transform too (_apply_view)."""

        was = self._transform_told
        self._input.video.transform = transform

        self._apply_picture(is_loaded=True)

        # VLC places the picture in its window by the format its output has
        # as the view is set, and a picture turned on its side comes only
        # with the next pictures: placed for the one before, it was 1-2 px
        # narrower than after a reload. So the view goes once it is shown:
        # two counts, the first can be of pictures from before. Paused, there
        # are none: the output takes the still one again at once.
        is_side_changed = (was in ROTATION_TRANSFORMS) != (
            transform in ROTATION_TRANSFORMS
        )
        if not (
            self.is_placed_by_vlc
            and is_side_changed
            and self._vlc_player.has_vout() > 0
        ):
            return

        if self._vlc_player.get_state() == vlc.State.Paused:
            sleep(PAUSED_TURN_WAIT_S)
        else:
            self._wait_for_pictures(counts=2)

    def _apply_picture(self, is_loaded: bool) -> None:
        """Kept on the media player, as deinterlacing is, for the outputs it
        opens later too. VLC's own adjust calls put adjust on or take it off
        the chain, and send the chain to the outputs open; the filters in
        front of it are set on the player first."""

        video = self._input.video
        picture = video.picture
        player = self._vlc_player

        chain = filter_chain(video.transform, picture, self.is_picture_on_gpu)
        self._transform_told = video.transform
        is_adjusted = uses_adjust(picture)

        is_restart_due = self.is_gl_output and self._set_gl_pictures_on_cpu(
            bool(chain), is_loaded
        )

        if self._picture_told is None:
            started = self._started_filters()
            self._users_filters = users_own_filters(started)
            self._picture_told = (started, False)
            self._picture_at_start = self._picture_told

        if is_adjusted:
            self._send_adjust_values()

        # the user's own, from the VLC options in Settings, kept in front
        told = ((*self._users_filters, *chain), is_adjusted)
        is_changed = told != self._picture_told
        if is_changed and picture.grain:
            # read by grain only from what it inherits, as it opens: as the
            # new chain, its variance in it, opens it again
            core_vars.set_float(player, GRAIN_VARIANCE, grain_variance(picture))
        self._picture_told = told
        if told != self._picture_at_start:
            self._is_picture_ever_changed = True

        if is_restart_due and player.get_state() != vlc.State.Paused:
            # On the player only: the output open takes the GPU's pictures,
            # and a filter on the CPU in front of it is the crash. The one
            # opened anew gets the chain as it comes up (_resend_picture).
            if is_changed:
                core_vars.set_string(player, "video-filter", _listed_chain(told))
            self._restart_video_output()
            return

        if is_changed:
            self._send_filter_chain(told)

        if is_restart_due:
            self._is_output_restart_due = True

    def _started_filters(self) -> tuple[str, ...]:
        """The player's chain as the instance gave it: the user's own from
        Settings' VLC options, none of ours."""

        listed = core_vars.get_string(self._vlc_player, "video-filter")

        return () if listed is None else listed_filters(listed)

    def _send_adjust_values(self) -> None:
        for option, value in adjust_values(self._input.video.picture):
            self._vlc_player.video_set_adjust_float(option, value)

    def _send_filter_chain(self, told: PictureTold) -> None:
        player = self._vlc_player
        chain, is_adjusted = told

        # adjust is put on only where it isn't, and taken off only where it
        # is, and only that sends the chain on to the outputs
        listed = chain if is_adjusted else (*chain, ADJUST)
        core_vars.set_string(player, "video-filter", ":".join(listed))
        player.video_set_adjust_int(vlc.VideoAdjustOption.Enable, int(is_adjusted))

    def _resend_picture(self) -> None:
        """The picture again, to an output that came up. The one a video
        track turned off and on gets is the one VLC kept from before, with
        the chain it had: one sent with the track off never reached it."""

        told = self._picture_told
        if told is None or not self._is_picture_ever_changed:
            return

        _, is_adjusted = told
        if is_adjusted:
            self._send_adjust_values()

        self._send_filter_chain(told)

    def _reapply_to_output(self) -> None:
        """What the player sets on its output, again once one is up."""

        self._apply_media_input_view()
        self._resend_picture()

    def _set_gl_pictures_on_cpu(self, is_on_cpu: bool, is_loaded: bool) -> bool:
        """Read as an output opens. Whether the one open has to be opened
        again for it.

        Back to the GPU's pictures only when the video is opened: once it's
        loaded, that would cost a restart for nothing worse than a copy."""

        if is_on_cpu == self._is_gl_on_cpu or (is_loaded and not is_on_cpu):
            return False

        player = self._vlc_player

        if not self._has_glconv_var:
            self._has_glconv_var = core_vars.create_string(player, "glconv")

        if not core_vars.set_string(player, "glconv", "none" if is_on_cpu else "any"):
            return False

        self._is_gl_on_cpu = is_on_cpu

        return is_loaded and player.has_vout() > 0

    def _restart_video_output(self) -> None:
        """The video track off and on, which opens its decoder and output
        anew, then a seek to where it was: the new decoder starting between
        key frames shows nothing until the next one.

        One output at a time in a process, each until it shows pictures:
        several opened at once crashed Intel's VAAPI driver, in 2 runs of 3
        with 9 videos.

        Not while paused: an output opened then never takes a snapshot, so
        the screenshot fails until it plays. The chain goes to the output as
        it is meanwhile, the paused picture with it, which is one picture
        through the path that crashes under load. Done once it plays.
        """

        self._is_output_restart_due = False

        player = self._vlc_player

        track = player.video_get_track()
        if track < 0:
            return

        at = player.get_time()

        with _OUTPUT_RESTARTS:
            self._log.debug(f"Restarting the video output at {at} ms")

            player.video_set_track(-1)
            player.video_set_track(track)

            if not self._input.is_live and at >= 0:
                player.set_time(at)

            self._wait_for_pictures()

    def _wait_for_pictures(self, counts: int = 1) -> None:
        """Until the output shows a couple more, or a while has gone. VLC
        counts them every quarter of a second, so the first count that goes
        up can be of pictures shown before the wait: `counts` is how many
        times it has to."""

        started = time()
        shown_before = self._displayed_pictures()

        while time() - started < RESTART_WAIT_S:
            sleep(RESTART_POLL_S)

            shown = self._displayed_pictures()
            if shown is None or shown_before is None:
                return

            if shown >= shown_before + 2 and self._vlc_player.has_vout() > 0:
                counts -= 1
                if counts == 0:
                    return
                shown_before = shown

        self._log.debug("The output shows no new pictures yet")

    def _displayed_pictures(self) -> int | None:
        if self._media_input_vlc is None:
            return None

        stats = vlc.MediaStats()
        if not self._media_input_vlc.get_stats(stats):
            return None

        return stats.displayed_pictures

    @only_initialized_player
    def set_audio_delay(self, delay_ms: int) -> None:
        self._tracks.set_audio_delay_ms(delay_ms)

    @only_initialized_player
    def set_subtitle_delay(self, delay_ms: int) -> None:
        self._tracks.set_subtitle_delay_ms(delay_ms)

    @only_initialized_player
    def set_subtitle_style(self, style: SubtitleStyle) -> None:
        put_style(self._input.video, style)

        self._show_subtitle_style()

    @only_initialized_player
    def set_audio_effects(self, effects: AudioEffects) -> None:
        self._input.video.audio_effects = effects

        self._effect_vars.apply(self._media_player, effects)

    def _styled(self) -> SubtitleStyle:
        return style_of(self._input.video)

    def _show_subtitle_style(self) -> None:
        """Told to the player; what shows only as an output opens, opened
        again at once, or once it plays, as a CPU filter is
        (_restart_video_output)."""

        player = self._vlc_player

        is_restart_due = self._subtitle_vars.apply(player, self._styled())
        if not is_restart_due or player.has_vout() <= 0:
            return

        if player.get_state() == vlc.State.Paused:
            self._is_output_restart_due = True
        else:
            self._restart_video_output()

    def _shown_video_track(self) -> VideoTrack | None:
        """The video track on show, None where there is none."""

        if self.media is None or self._tracks_manager is None:
            return None

        tracks = self.media.video_tracks or {}

        return tracks.get(self._tracks_manager.current_video_track_id)

    @property
    def frame_dimensions(self) -> tuple[int, int]:
        """The frame's size as the video output gets it.

        After the transform, which for the rotations is still the unrotated
        size with the turned picture squeezed into it; that is the size VLC
        crops in. calc_view_geometry is told the transform to shape it back.
        """
        if self._media_player is None or self.media is None:
            return 0, 0

        video_size = self._media_player.video_get_size()
        if all(video_size):
            self._last_video_size = video_size
        elif all(self._last_video_size):
            # Live stop/play recreates the vout; cb_vout can fire before
            # video_get_size() is populated again. Reuse the last decoded size
            # so Fill/Stretch crop geometry is not computed as letterbox.
            video_size = self._last_video_size

        return video_size

    @only_initialized_player
    def adjust_view(self, size: tuple[int, int], view: ViewParams) -> None:
        # Keep the pane size current on every call so the post-vout re-apply
        # (cb_vout) and _adjust_view_initial use the real laid-out size, not a
        # stale pre-layout value captured at load. Live streams stop/play on
        # pause, which recreates the vout and re-applies from media_input —
        # the view must be persisted here too (the widget copy of
        # Video is a different object after the multiprocess pickle).
        # The list's shapes are kept out: they are the media input's, and
        # on a single process the video is the cell's own, saved with it.
        if self.media_input is not None:
            picked = view.picked()
            self.media_input.size = size
            self.media_input.video.cell_view_mode = view.cell_view_mode
            self.media_input.video.scale = view.scale
            # a shape's margins go by the frame: on a single process the
            # video is the cell's, saved with the shape only
            if picked.crop_ratio:
                self.media_input.video.crop = VideoCrop(0, 0, 0, 0)
            else:
                self.media_input.video.crop = picked.crop
            self.media_input.video.anchor = view.anchor
            self.media_input.video.shift = view.shift
            self.media_input.video.is_shift_past_edges = view.is_shift_past_edges
            self.media_input.video.aspect_ratio = picked.aspect_ratio
            self.media_input.video.crop_ratio = picked.crop_ratio
            self.media_input.fill_limit = view.fill_limit

            # nothing picked and nothing the list's: the list says none now,
            # its video gone off it
            if not picked.aspect_ratio and not view.is_aspect_ratio_listed:
                self.media_input.list_aspect_ratio = ""
            is_crop_unset = is_crop_unpicked(picked.crop_ratio, picked.crop)
            if is_crop_unset and not view.is_crop_ratio_listed:
                self.media_input.list_crop_ratio = ""

        if self.media is None:
            # video not loaded yet, video frame resized on init
            return

        if self._fill_missing_track_dimensions():
            width, height = self._vlc_player.video_get_size()
            track = self._shown_video_track()
            self.notify_video_dimensions(
                width, height, track.sar if track is not None else None
            )

        # until VLC says how big the frame is and how wide its pixels are,
        # as a stream does only once decoded, the view is worked out without:
        # keep trying. Here rather than in _apply_view, which the software
        # drivers leave to the widget
        self._is_view_unsized = (
            not all(self.frame_dimensions) or self._is_pixel_shape_pending()
        )

        self._apply_view(size, view)

    def _apply_view(self, size: tuple[int, int], view: ViewParams) -> None:
        transform = self.media_input.video.transform if self.media_input else None

        frame_size = self.frame_dimensions
        track = self._shown_video_track()

        # the frame here is the one VLC has, as it is stored. A Fraction, which
        # counts like any float
        pixel_aspect = (
            cast("float", track.stored_pixel_aspect) if track is not None else 1
        )

        # an aspect ratio picked is the shape shown: worked out on the
        # frame turned as the file says to show it, and back again
        is_turned = track is not None and track.is_turned
        shown_frame = frame_size[::-1] if is_turned else frame_size
        shown_pixel = calc_shown_pixel_aspect(
            shown_frame,
            transform,
            view.aspect_ratio,
            1 / pixel_aspect if is_turned else pixel_aspect,
        )
        pixel_aspect = 1 / shown_pixel if is_turned else shown_pixel

        # a shape's margins go by the frame, cut here as the widget cuts it:
        # the first pictures are shown before the widget sends a view, and
        # its margins can be for the frame before a turn or a reload
        if view.crop_ratio:
            view = view._replace(
                crop=calc_ratio_crop(
                    shown_frame, transform, view.crop_ratio, shown_pixel
                )
            )

        geometry = None

        # VLC crops a picture it turns or flips wrong: have it draw all of
        # it instead, into a window the frame puts over all of it
        if track is not None and track.is_reoriented:
            geometry = calc_whole_geometry(
                frame_size,
                size,
                view,
                transform,
                track.is_turned,
                pixel_aspect=pixel_aspect,
            )

        if geometry is None:
            geometry = calc_view_geometry(
                frame_size, size, view, transform, pixel_aspect=pixel_aspect
            )

        aspect_override, crop_geometry_fmt = geometry

        self._log.debug(
            f"size: {size}"
            f", view: {view}"
            f", aspect_override: {aspect_override}"
            f", crop_geo_fmt: {crop_geometry_fmt}"
        )

        self._vlc_player.video_set_aspect_ratio(aspect_override)
        # https://github.com/videolan/vlc/blob/e9eceaed4d838dbd84638bfb2e4bdd08294163b1/src/video_output/display.c#L887
        self._vlc_player.video_set_crop_geometry(crop_geometry_fmt)
        # The zoom is in the crop: VLC's own always zooms about the middle,
        # and its snapshot would not see it. Leave it filling the window.
        self._vlc_player.video_set_scale(0)

    def _try_set_initial_state(self) -> bool:
        try:
            self._set_initial_state()
        except TimeoutError:
            self.error(translate("Video Error", "Timed out setting initial state"))
            return False
        except NotPausedError:
            self.error(translate("Video Error", "Video failed to initialize paused"))
            return False

        return True

    def _set_initial_state(self) -> None:
        self._log.debug("Ensuring initial state")

        self._adjust_view_initial()

        # Play first (no :start-paused). That option shows frame 0 but
        # leaves set_time-while-paused broken until the file has actually
        # played. Seek while playing, then pause

        self._set_time_initial(self._input.initial_time)

        self._set_pause_initial(self._input.video.is_paused)

        # If paused seek again to ensure actual position
        # in case time drifted while _set_pause_initial
        if self._input.video.is_paused:
            self._set_time_initial(self._input.initial_time)

    def _adjust_view_initial(self) -> None:
        if self._loaded.is_audio_only:
            return

        # wait for video output init
        # otherwise adjust_view won't work
        # doesn't work on MacOS for some reason — cb_vout re-applies there
        if not env.IS_MACOS:
            self._event_waiter.wait_for("vout", self.init_time_left)

        self._apply_media_input_view()

    def _detach_output(self) -> None:  # noqa: B027
        """Let go of the window VLC draws in, where a driver has to before
        VLC is released."""

    def _schedule_view_reapply(self) -> None:
        # Default: apply directly. Threaded subclasses override this to marshal
        # the call off the libvlc event thread onto their event loop, since
        # cb_vout runs inside a libvlc event callback and must not re-enter libvlc.
        self._reapply_to_output()

    def _schedule_tracks_reapply(self) -> None:
        # Deferred for the same reason as the view: cb_playing runs inside a
        # libvlc event callback and must not re-enter libvlc.
        self._reapply_tracks()

    def _schedule_chapters_refresh(self) -> None:
        # Deferred for the same reason as the view; see cb_title_changed.
        self._refresh_chapters()

    def _schedule_time_checks(self) -> None:
        # Deferred for the same reason as the view; see cb_time_changed.
        self._run_time_checks()

    def _run_time_checks(self) -> None:
        self._check_playback_started()
        self._check_audio_device()

    @property
    def _is_playback_pending(self) -> bool:
        return (
            not self._is_playback_reported
            and self.media is not None
            and not self.media.is_audio_only
        )

    def _check_playback_started(self) -> None:
        """Say so once VLC is putting pictures on screen as it plays.

        VLC shows a stream's first picture the moment it is decoded, then
        keeps it up, frozen, until playback proper starts: most of a second
        later with the default network caching, 650-850ms on 4 HLS streams
        opened at once. Drawn before the frame size was known, that picture
        is in the wrong shape all that time. A second picture on screen is
        playback under way. VLC counts them along with the time it reports,
        every quarter of a second.
        """
        if not self._is_playback_pending:
            return

        shown = self._displayed_pictures()
        if shown is None or shown < 2:
            return

        self._is_playback_reported = True

        # VLC can set up a turned picture's output only after the view was
        # last applied, and leave out the shape it was told: a 16:9 picked
        # for a video turned on its side came up 9:16 until the view changed
        self._apply_media_input_view()

        self.notify_playback_started()

    def _refresh_chapters(self) -> None:
        """Send on chapters that turned up or changed after the load.

        Before the load is done there is nobody to tell yet, and the load
        reads them itself as it finishes.
        """

        if not self.is_video_initialized or self.media is None:
            return

        chapters = self._read_chapters()

        if chapters == self.media.chapters:
            return

        self._log.debug(f"Chapters changed, {len(chapters)} now")

        self.media = dataclasses.replace(self.media, chapters=chapters)

        self.notify_chapters_changed(chapters)

    def _read_chapters(self) -> tuple[Chapter, ...]:
        """The chapters of the title that is playing, as libVLC lists them.

        Not through MediaPlayer.get_full_chapter_descriptions: it never
        hands the list back to libVLC to free, and it raises where there is
        no list at all, which is every video without chapters. Its argument
        types are a pointer short of the C side's, so the casts here follow
        its own.
        """

        if self._media_player is None:
            return ()

        descriptions = ctypes.POINTER(vlc.ChapterDescription)()

        count = vlc.libvlc_media_player_get_full_chapter_descriptions(
            self._media_player, -1, ctypes.byref(descriptions)
        )

        if count <= 0:
            return ()

        pointers = ctypes.cast(
            descriptions,
            ctypes.POINTER(ctypes.POINTER(vlc.ChapterDescription) * count),
        )

        try:
            return tuple(
                Chapter(
                    start_ms=int(pointer.contents.time_offset),
                    name=_decode_chapter_name(pointer.contents.name),
                )
                for pointer in pointers.contents
            )
        finally:
            vlc.libvlc_chapter_descriptions_release(
                ctypes.cast(
                    descriptions,
                    ctypes.POINTER(ctypes.POINTER(vlc.ChapterDescription)),
                ),
                count,
            )

    def _arm_tracks_reapply(self) -> None:
        """Put the chosen tracks back over the events that follow."""

        if not self.is_video_initialized:
            return

        self._restart_reapply_tries = RESTART_REAPPLY_TRIES

    def _arm_tracks_reapply_if_renumbered(self) -> None:
        """The same, for streams restarted where the media never ended.

        Only the adaptive demuxer does that, and only it renumbers the
        streams it restarts. Everything else comes back on the tracks it
        left on, and asking again would flush the sound for nothing.
        """

        if self.media_input is None or not self.media_input.is_adaptive:
            return

        self._arm_tracks_reapply()

    def _reapply_tracks_after_restart(self) -> None:
        """Put the tracks back after a loop, once the new pass will take it.

        The events that say a restart is under way all arrive before the
        new input has its streams, so this runs on each of them in turn
        until the player agrees, rather than chasing a media that is
        never going to answer.
        """

        if self._restart_reapply_tries <= 0:
            return

        self._restart_reapply_tries -= 1

        self._schedule_tracks_reapply()

    def _reapply_tracks(self) -> None:
        if self._tracks_manager is None or self._is_released:
            self._restart_reapply_tries = 0
            return

        if self._tracks_manager.reapply():
            self._log.debug("Media restarted, tracks re-applied")
            self._restart_reapply_tries = 0

    def _apply_media_input_view(self) -> None:
        self.adjust_view(size=self._input.size, view=self._input.view)

    def _set_pause_initial(self, is_paused: bool) -> None:
        if not self._input.is_live and is_paused:
            if self._vlc_player.get_state() != vlc.State.Paused:
                with self._event_waiter.waiting_for("paused", self.init_time_left):
                    self.set_pause(True)

            if self._vlc_player.get_state() != vlc.State.Paused:
                raise NotPausedError

        if self._input.is_live and is_paused:
            self.snapshot()
            with self._event_waiter.waiting_for("stopped", self.init_time_left):
                self.stop()

        self._is_paused = is_paused

    def _set_time_initial(self, seek_ms: int) -> None:
        if self._input.is_live:
            return

        if self._is_paused or seek_ms > 0:
            # Event waiting hangs on init in MacOS; and paused at the end,
            # where VLC never says it has buffered (FILE_CACHING_MS)
            if env.IS_MACOS or self._is_paused_at_the_end(seek_ms):
                self._vlc_player.set_time(seek_ms)
            else:
                with self._event_waiter.waiting_for("buffering", self.init_time_left):
                    self._vlc_player.set_time(seek_ms)

                if not self._loaded.is_audio_only:
                    self._event_waiter.wait_for("vout", self.init_time_left)

    def _is_paused_at_the_end(self, seek_ms: int) -> bool:
        length = self._loaded.length
        return self._is_paused and 0 < length - seek_ms < FILE_CACHING_MS

    def _init_media_tracks(self) -> None:
        if self.media is not None:
            return

        self.media = self._get_loaded_media()

        if self.media is None:
            return

        if self._loaded.length == -1 and not self._input.is_live:
            self._log.debug("Media length is not known, probably live stream")
            self._input.is_live = True

        self._input.length = self._loaded.length

    def _get_loaded_media(self) -> Media | None:
        media_tracks = self._vlc_media.tracks_get()

        if not media_tracks:
            self._log.debug("No media tracks found")
            return None

        self._tracks_manager = TracksManager(
            media_player=self._vlc_player,
            media_tracks=list(media_tracks),
            is_audio_only=self._input.is_audio_only,
            media_uri=self._input.uri,
        )

        if not self._tracks_manager.is_video_size_initialized:
            self._log.debug("Video size is not initialized yet")
            if self.is_video_size_required:
                return None

        length = self._get_duration()

        if not self._input.is_live and length == -1:
            if self._get_time_retries < LENGTH_WAIT_S / MEDIA_EXTRACT_RETRY_TIME:
                self._get_time_retries += 1
                self._log.debug(
                    f"Video time not initialized yet,"
                    f" attempt {self._get_time_retries}..."
                )
                return None

            self._log.debug("Failed to initialize video time, probably live")

        if self._own_audio_count is None and self._input.selected_audio_slave is None:
            # nothing was attached, so everything it has it has of its own,
            # and anything added later can be told apart from it
            self._own_audio_count = len(self._tracks_manager.audio_tracks)

        if (
            self._own_subtitle_count is None
            and not self._input.selected_subtitle_slaves
        ):
            self._own_subtitle_count = len(self._tracks_manager.subtitle_tracks)

        # what libVLC opened on before anything was asked of it, which is
        # the track the file itself puts forward
        default_audio_track_id = self._tracks_manager.current_audio_track_id

        # the same for subtitles. VLC turns one on by itself wherever the
        # container marks it default or forced, so this has to be read
        # before anything is asked of it -- and then, for most videos,
        # promptly switched off again just below.
        default_subtitle_track_id = self._tracks_manager.current_subtitle_track_id

        self._tracks.set_video_track_id(self._input.video.video_track_id)
        self._tracks_manager.set_audio_track_id(self._wanted_audio_track_id())
        self._tracks.set_audio_delay_ms(self._input.video.audio_delay_ms)

        # read once, since the choice is settled against the same list the
        # window is about to be handed
        audio_devices = self._audio_devices

        self._apply_wanted_audio_device(audio_devices)

        self._apply_wanted_subtitle_track()

        if self._input.video.subtitle_delay_ms:
            self._tracks_manager.set_subtitle_delay_ms(
                self._input.video.subtitle_delay_ms
            )

        return Media(
            length=length,
            video_tracks=self._tracks_manager.video_tracks,
            audio_tracks=self._tracks_manager.audio_tracks,
            cur_video_track_id=self._tracks_manager.current_video_track_id,
            cur_audio_track_id=self._tracks_manager.current_audio_track_id,
            external_audio_ids=self._external_audio_ids(),
            default_audio_track_id=default_audio_track_id,
            subtitle_tracks=self._tracks_manager.subtitle_tracks,
            cur_subtitle_track_id=self._tracks_manager.current_subtitle_track_id,
            external_subtitle_ids=self._external_subtitle_ids(),
            default_subtitle_track_id=default_subtitle_track_id,
            audio_devices=audio_devices,
            # shown for good, a picture's length: see _get_duration
            is_still=length == 0,
        )

    def _fill_missing_track_dimensions(self) -> bool:
        """Copy what the tracks were read without onto them, once known.

        Live streams often report 0x0 in the container; video_get_size() is
        known after vout. An MPEG-TS stream says how wide its pixels are
        only once decoded too, in the track list read again. Returns True
        if any track was updated.
        """
        if self.media is None or self._media_player is None:
            return False

        tracks = getattr(self.media, "video_tracks", None)
        if not isinstance(tracks, dict):
            return False

        is_sized = self._fill_missing_track_sizes(tracks)
        is_shaped = self._fill_missing_track_sars(tracks)

        return is_sized or is_shaped

    def _fill_missing_track_sizes(self, tracks: dict[int, VideoTrack]) -> bool:
        width, height = self._vlc_player.video_get_size()
        if not width or not height:
            return False

        updated = False
        for track in tracks.values():
            if not all(track.video_dimensions):
                track.video_dimensions = (width, height)
                updated = True

        return updated

    def _fill_missing_track_sars(self, tracks: dict[int, VideoTrack]) -> bool:
        if not self._is_pixel_shape_pending():
            return False

        # read as the load is done and then as its time comes in, not for
        # each view sent: the views sent as the grid lays out would use up
        # the reads before a stream has been decoded enough to say
        if not self._is_sar_read_due:
            return False

        self._is_sar_read_due = False

        # each read is a copy of the list libVLC keeps, which python-vlc
        # never gives back, so a video that never says is read only so often
        self._sar_reads_left -= 1

        media_tracks = self._read_media_tracks()
        if media_tracks is None:
            return False

        sars = {
            t.id: track_sar(t.u.video.contents)
            for t in media_tracks
            if t.type == vlc.TrackType.video
        }

        updated = False
        for track_id, track in tracks.items():
            sar = sars.get(track_id)
            if track.sar is None and sar is not None:
                track.sar = sar
                updated = True

        return updated

    def _is_pixel_shape_pending(self) -> bool:
        """The video on show has not said how wide its pixels are, and may
        yet: see _fill_missing_track_sars."""

        if self._sar_reads_left <= 0:
            return False

        track = self._shown_video_track()

        return track is not None and track.sar is None

    def _get_duration(self) -> int:
        if self._input.is_live:
            return -1

        duration = self._vlc_media.get_duration()

        # shown for good, a picture has none: see :image-duration
        if duration == 0 and is_picture_name(name_of(self._input.uri)):
            return 0

        return duration or -1


def _listed_chain(told: PictureTold) -> str:
    """The chain as VLC lists it, adjust at its end."""

    chain, is_adjusted = told

    return ":".join((*chain, ADJUST) if is_adjusted else chain)


def _decode_device_field(value: bytes | None) -> str:
    """What libVLC wrote there, as text.

    The description is whatever the sound card's driver put in it, and a
    name that will not decode is no reason to lose the device it belongs
    to -- it is still a way out of the machine, and still pickable.
    """

    if value is None:
        return ""

    return value.decode(errors="replace")


def _decode_chapter_name(value: bytes | None) -> str | None:
    """A chapter's name as text, None where the file gave it none.

    Most containers keep UTF-8 there; one that does not still leaves a
    chapter to jump to, with a character or two to spare.
    """

    if value is None:
        return None

    return value.decode(errors="replace")


def _http_header_options(headers: dict[str, str]) -> list[str]:
    """Input options to fetch a link with these headers, the ones VLC knows.

    Options set on an input outrank the user agent the whole instance was
    given, so a channel list's own goes to that channel alone.
    """

    options = []

    for name, value in headers.items():
        option = HTTP_HEADER_OPTIONS.get(name.lower())

        if option is not None and value:
            options.append(f":{option}={value}")

    return options
