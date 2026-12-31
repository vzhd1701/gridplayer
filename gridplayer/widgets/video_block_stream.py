"""What a video block plays of a link with several streams: which rung of
the quality ladder, fitted to the pane or picked by hand, in which of the
languages it is dubbed into, and handed to the stream proxy with what it
needs to fetch it again; and reloading a live one every so often.

The tracks of whatever was loaded are the audio part's (see AudioControl);
a dub served as a ladder of its own is here, as it takes a reload.
"""

import dataclasses
import time
from typing import TYPE_CHECKING

from PyQt6.QtCore import QTimer

from gridplayer.models.audio_selection import (
    AudioDefault,
    AudioLanguage,
    AudioPreferred,
)
from gridplayer.models.media import MediaInput, StreamAudio
from gridplayer.models.stream import (
    STANDING_QUALITIES,
    STREAM_QUALITY_AUTO,
    HashableDict,
    Stream,
    StreamOrigin,
    Streams,
    short_quality_name,
)
from gridplayer.utils.errors.video_errors import ProxyFailure
from gridplayer.utils.qt import translate
from gridplayer.widgets.cell_phase import CellPhase
from gridplayer.widgets.video_block_guards import (
    VideoBlockPart,
    only_initialized,
    only_live,
    only_streamable,
    while_loading,
)
from gridplayer.widgets.video_block_load import OpenedStream

if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock


# a pane that has to sit still for an hour before following its size is
# as good as one that never follows it at all
MAX_QUALITY_ADAPT_DELAY_S = 3600

# what a live manifest's picture is picked for in a pane not shown yet
HIDDEN_PANE_HEIGHT_PX = 720


class StreamControl(VideoBlockPart):
    def __init__(self, block: "VideoBlock") -> None:
        super().__init__(block)

        self._adapt_timer = QTimer(block)
        self._adapt_timer.setSingleShot(True)
        self._adapt_timer.timeout.connect(self._adapt)

        self._reload_timer = QTimer(block)
        self._reload_timer.timeout.connect(block.reload)

    def phase_entered(self, phase: CellPhase) -> None:
        """Loaded afresh, or let go of, the stream is fitted to the pane as it
        loads. A pane resized since then is seen to once it is up.

        The auto reload counts on: one that failed is opened again by it."""

        if phase is not CellPhase.READY:
            self._adapt_timer.stop()

    @property
    def is_adaptive(self) -> bool:
        """Whether what plays is opened by VLC's adaptive demuxer; a file never
        is."""

        return self._block.load.stream.is_adaptive

    def stop_auto_reload(self) -> None:
        """Not opened again by itself any more, until a live stream loads: see
        set_reload_timer. Its time stays set."""

        self._reload_timer.stop()

    def proxy_failure(self) -> ProxyFailure | None:
        stream = self._block.load.stream

        failures = [
            failure
            for failure in map(
                self._block.ctx.commands.stream_failure, stream.proxied_urls
            )
            # what it was told fetching it this time, not before
            if isinstance(failure, ProxyFailure) and failure.at >= stream.opened_at
        ]

        return max(failures, key=lambda failure: failure.at, default=None)

    def sound_failure(self) -> ProxyFailure | None:
        """What the proxy was told fetching the sound opened apart, since it
        loaded, once asking again with the link renewed was no better either.

        The player says nothing of it: MPV plays the picture on, silent.
        """

        stream = self._block.load.stream

        if stream.sound_url is None:
            return None

        failure = self._block.ctx.commands.stream_failure(stream.sound_url)

        if isinstance(failure, ProxyFailure) and failure.at >= stream.opened_at:
            return failure

        return None

    def quality_detail(self) -> str:
        """The stream picked, of a link with several.

        A link with one stream has nothing to pick, and what its one
        stream is called ("generic", "[0]", "9300k") is no news to anyone.
        The Quality menu is left out for it on the same grounds.
        """

        if len(self._block.streams) > 1 and self.quality_playing:
            return short_quality_name(self.quality_playing)

        return ""

    @only_streamable
    def adapt_delay_dialog(self) -> None:
        delay_sec = self._block.ask(
            lambda: self._block.ctx.dialogs.ask_number(
                self._block.parent(),
                translate(
                    "Dialog - Set quality adapt delay",
                    "Set quality adapt delay",
                    "Header",
                ),
                self._block.video_params.quality_adapt_delay_sec,
                at_least=1,
                at_most=MAX_QUALITY_ADAPT_DELAY_S,
            ),
            is_of_cell=True,
        )

        if delay_sec is not None:
            self.set_adapt_delay(delay_sec)

    @only_streamable
    def set_adapt_delay(self, delay_sec: int) -> None:
        self._block.video_params.quality_adapt_delay_sec = delay_sec

        # a pane already waiting was counting to the old delay
        if self._adapt_timer.isActive():
            self._adapt_timer.start(self._adapt_delay_ms)

    @only_streamable
    def get_adapt_delay(self) -> str:
        return "{} {}".format(
            self._block.video_params.quality_adapt_delay_sec,
            #: word it so it fits any number: the app has no plural forms
            translate("Quality Adapt Delay", "second(s)"),
        )

    @only_initialized
    @only_live
    def reload_timer_dialog(self) -> None:
        time_min = self._block.ask(
            lambda: self._block.ctx.dialogs.ask_auto_reload(
                self._block.parent(), self._block.video_params.auto_reload_timer_min
            ),
            is_of_cell=True,
        )

        if time_min is not None:
            self.set_reload_timer(time_min)

    @only_initialized
    @only_live
    def set_reload_timer(self, time_min: int) -> None:
        self._block.video_params.auto_reload_timer_min = time_min

        time_ms = time_min * 60 * 1000

        if time_ms == 0:
            self._reload_timer.stop()
            self._reload_timer.setInterval(0)
            return

        self._reload_timer.setInterval(time_ms)
        self._reload_timer.start()

    @only_initialized
    @only_live
    def get_reload_timer(self) -> str:
        if self._block.video_params.auto_reload_timer_min == 0:
            return translate("Auto Reload Timer", "Disabled")

        return "{} {}".format(
            self._block.video_params.auto_reload_timer_min,
            #: word it so it fits any number: the app has no plural forms
            translate("Auto Reload Timer", "minute(s)"),
        )

    @property
    def audio_language_playing(self) -> str | None:
        """Which of the languages on offer the rung on screen was loaded for."""

        return self._block.load.stream.audio_language

    @property
    def _language_variants(self) -> Streams:
        """Where this video's languages live, out of the two places they can.

        A site either dubs a video by handing back the whole ladder once
        per language, or by offering one ladder and several audio tracks
        to pair with it. Either way it is a set of streams that differ in
        nothing but the language of their sound.
        """

        if not self._block.streams:
            return Streams()

        if self._block.streams.is_multilingual:
            return self._block.streams

        audio_tracks = next(
            (
                stream.audio_tracks
                for _, stream in self._block.streams.items()
                if stream.audio_tracks
            ),
            None,
        )

        return audio_tracks or Streams()

    @property
    def audio_language_options(self) -> tuple[str, ...]:
        """The languages this video is dubbed into, as the site offered them."""

        return self._language_variants.languages

    @property
    def audio_language(self) -> str | None:
        """Which language this video plays, out of the several it is dubbed into.

        Nothing to choose between leaves this empty, and so does a video
        whose sound names no language at all.
        """

        return self._language_among(self._language_variants)

    def _language_among(self, variants: Streams) -> str | None:
        """Which of these languages the sound asked for comes to."""

        if not variants.is_multilingual:
            return None

        selection = self._block.video_params.audio_selection

        if isinstance(selection, AudioLanguage) and selection.tag in variants.languages:
            return selection.tag

        if isinstance(selection, AudioDefault):
            # the languages asked for do not apply to the video's own sound,
            # which is the language it was made in
            return variants.language_for("")

        return variants.language_for(self._block.video_params.audio_languages)

    @property
    def preferred_audio_language(self) -> str | None:
        """Which language the preference alone would settle on.

        What is playing may be a pick made by hand instead, so this is the
        only way to say what going back to the preference would give.
        """

        return self._language_variants.language_for(
            self._block.video_params.audio_languages
        )

    @property
    def ladder(self) -> Streams:
        """The rungs this video may switch between, all in the one language."""

        return self._block.streams.for_language(self.audio_language)

    @while_loading
    @only_streamable
    def set_audio_language(self, language: str | None) -> None:
        """Play the same video in another one of the languages it is dubbed into.

        The ladder is a different one per language, so the rung has to be
        found again; asking for the one playing now finds the same size.
        """

        self._block.video_params.audio_selection = (
            AudioPreferred() if language is None else AudioLanguage(tag=language)
        )

        self._block.log.debug(
            f"Set audio language {language},"
            f" resolved to {self.audio_language},"
            f" playing {self.audio_language_playing}"
        )

        self.follow_audio_language()

    def follow_audio_language(self) -> None:
        """Put the sound asked for into effect, in whichever dub it calls for.

        A dubbed stream is served one language at a time, so another one
        means fetching the ladder again rather than reaching for a track
        that was never handed over. Stopped, it is for when it plays.
        """

        if self._block.is_stopped:
            return

        if (
            not self._block.streams
            or self.audio_language == self.audio_language_playing
        ):
            # the rung on screen already carries it, so there is nothing to
            # reload -- but the sound may have been switched off since it
            # was loaded, and asking for a language means wanting it
            self._block.audio.apply_wanted_track()
            return

        self._open_again(self._block.video_params.stream_quality)

    @while_loading
    @only_streamable
    def switch_quality(self, quality: str) -> None:
        if quality == self._block.video_params.stream_quality:
            return

        # picking a rung by hand calls off whatever the pane was about to do
        self._adapt_timer.stop()

        if self._block.is_stopped:
            # for when it plays
            self._block.video_params.stream_quality = quality
            return

        self._open_again(quality)

    def _open_again(self, quality: str) -> None:
        """The stream of the link already resolved, in a player started
        afresh."""

        self._block.take_pause_sent()
        self._block.reset(is_link_kept=True)
        self.load_quality(quality)

        # one that failed is loading again
        self._block.is_meant_to_play_change.emit()

    @property
    def quality_playing(self) -> str | None:
        """Which rung of the ladder is on screen, as opposed to what was asked."""

        return self._block.load.stream.quality

    def load_quality(self, wanted_quality: str) -> None:
        is_auto = wanted_quality == STREAM_QUALITY_AUTO

        ladder = self.ladder

        audio_language = self.audio_language

        if is_auto:
            quality, stream = ladder.fit_to_height(self._pane_height_px)
        else:
            quality, stream = ladder.by_quality(wanted_quality)

        # a standing instruction outlives the rung it picked, where a rung
        # chosen by name is kept as the name it was chosen by
        self._block.video_params.stream_quality = (
            wanted_quality if wanted_quality in STANDING_QUALITIES else quality
        )

        # switching quality resets the block, which leaves it without a driver
        self._block.opening.ensure_driver()

        stream = self._block.driver_class.stream_to_play(
            stream,
            max_height=self._live_height_cap(is_auto),
            languages=self._languages_asked(),
        )

        stream_audio = None

        if stream.protocol == "direct":
            url = stream.url
            proxied_urls = ()
        else:
            stream = self._with_audio_language(stream)
            url, stream_audio = self._add_to_proxy(self._with_origin(stream, quality))
            proxied_urls = tuple(
                proxied
                for proxied in (url, stream_audio and stream_audio.uri)
                if isinstance(proxied, str)
            )

        self._block.load.stream = OpenedStream(
            quality=quality,
            audio_language=audio_language,
            proxied_urls=proxied_urls,
            sound_url=stream_audio.uri if stream_audio else None,
            opened_at=time.monotonic(),
            is_adaptive=(
                stream.is_adaptive and self._block.driver_class.has_adaptive_demuxer
            ),
        )

        self._block.status.show_opening()

        # a new player: the site's subtitle picked goes in with the video
        self._block.subtitles.take_files_for_load()

        self._block.opening.send(
            MediaInput(
                uri=url,
                is_live=self._block.is_live,
                is_audio_only=stream.is_audio_only,
                video_codec=stream.video_codec,
                is_adaptive=self.is_adaptive,
                size=self._block.size_tuple,
                video=self._block.video_params,
                # the proxy fetches the rest with them already
                http_headers=(
                    self._block.item_headers if stream.protocol == "direct" else {}
                ),
                stream_audio=stream_audio,
                selected_subtitle_slaves=self._block.subtitles.selected_slave_uris,
                has_fragmented_file=stream.has_fragmented_file,
                is_proxied=stream.protocol != "direct",
                list_aspect_ratio=self._block.list_aspect_ratio,
                list_crop_ratio=self._block.list_crop_ratio,
                fill_limit=self._block.view.fill_limit,
                is_held=bool(self._block.holds),
            )
        )

    def _live_height_cap(self, is_auto: bool) -> int:
        """How tall a picture to pick of a live manifest, which offers one rung
        for all its sizes: on Auto, the pane's, taken once as it loads; a pane not
        shown yet, which is 0 tall, a middling size rather than the tallest."""

        if not is_auto:
            return 0

        return self._pane_height_px or HIDDEN_PANE_HEIGHT_PX

    def _languages_asked(self) -> str:
        """The languages to pick the sound of a live manifest by, as typed in the
        settings: the one chosen for this video, none for its own sound."""

        selection = self._block.video_params.audio_selection

        if isinstance(selection, AudioLanguage):
            return selection.tag

        if isinstance(selection, AudioDefault):
            return ""

        return self._block.video_params.audio_languages

    def _add_to_proxy(self, stream: Stream) -> tuple[str, StreamAudio | None]:
        """The link to play, and the sound's where the driver opens it apart."""

        add_stream = self._block.ctx.commands.add_stream
        video, sound = self._block.driver_class.streams_to_open(stream)

        url = add_stream(video)

        if sound is None:
            return url, None

        name, audio = sound

        return url, StreamAudio(
            uri=add_stream(audio), title=name, language=audio.language
        )

    @property
    def _adapt_delay_ms(self) -> int:
        """How long a pane has to keep its new size before the stream follows.

        Dragging a window edge resizes every pane dozens of times on the way,
        and every switch costs a reload, so the size has to settle down first.
        """

        return max(self._block.video_params.quality_adapt_delay_sec, 1) * 1000

    @property
    def _pane_height_px(self) -> int:
        """How tall this pane is in the pixels a screen actually has.

        The widget measures itself in the logical pixels Qt scales, so on a
        200% display a pane reports half the detail it can really show.
        """

        return int(self._block.height() * self._block.devicePixelRatioF())

    def schedule_adapt(self) -> None:
        if not self._block.has_video or not self._block.streams:
            return

        if self._block.video_params.stream_quality != STREAM_QUALITY_AUTO:
            return

        self._adapt_timer.start(self._adapt_delay_ms)

    def _adapt(self) -> None:
        """Fit the stream to the size the pane has settled on."""

        if (
            self._block.is_closing
            or not self._block.has_video
            or not self._block.streams
        ):
            return

        if self._block.video_params.stream_quality != STREAM_QUALITY_AUTO:
            return

        # not over a load still under way
        if (
            self._block.phase is CellPhase.LOADING
            or self._block.is_state_change_in_progress
        ):
            self._adapt_timer.start(self._adapt_delay_ms)
            return

        # any other is fitted to the pane as it loads: one stopped, or one that
        # failed, which the count to its reload looks after
        if self._block.phase is not CellPhase.READY:
            return

        quality, _ = self.ladder.fit_to_height(self._pane_height_px)

        if quality == self.quality_playing:
            return

        self._block.log.debug(
            f"Pane now fits {quality}, switching from {self.quality_playing}"
        )

        self._open_again(STREAM_QUALITY_AUTO)

    def _with_audio_language(self, stream: Stream) -> Stream:
        """Hand the proxy only the audio tracks in the language being played.

        VLC is served a playlist with one audio rendition in it, so which
        of them it is has to be settled here; the proxy is left to pick
        the best of whatever it is given.
        """

        if not stream.audio_tracks:
            return stream

        language = self._language_among(stream.audio_tracks)

        if language is None:
            return stream

        return dataclasses.replace(
            stream, audio_tracks=stream.audio_tracks.for_language(language)
        )

    def _with_origin(self, stream: Stream, quality: str) -> Stream:
        """Tell the proxy where this stream came from.

        Services sign the URLs they hand out and stop honouring them after a
        while, so the proxy has to be able to ask for them again rather than
        serve a video that dies partway through.
        """

        origin = StreamOrigin(
            url=str(self._block.video_params.uri),
            quality=quality,
            headers=HashableDict(self._block.item_headers) or None,
        )

        return dataclasses.replace(stream, origin=origin)
