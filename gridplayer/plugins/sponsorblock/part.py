"""What SponsorBlock's users marked in a video block's YouTube video.

Its segments are no chapters: they overlap the chapters, leave gaps
between one another, and are nowhere to jump to. They are marked on the
bar in a look of their own, and some are skipped.
"""

import contextlib

from gridplayer.models.seek_mark import SeekMark
from gridplayer.plugins.sponsorblock.categories import (
    SPONSORBLOCK_SETTINGS,
    SponsorBlockMode,
    category_name,
)
from gridplayer.plugins.sponsorblock.lookup import (
    SKIP_END_MARGIN_MS,
    SKIP_MIN_MS,
    SkipSpan,
    category_modes,
    is_sponsorblock_enabled,
    segment_mark,
    skip_span_at,
    skip_spans,
    sponsorblock_fetcher,
)
from gridplayer.plugins.sponsorblock.segment import SponsorSegment
from gridplayer.utils.chapters import is_site_length_playing
from gridplayer.utils.qt import translate
from gridplayer.widgets.video_block_guards import VideoBlockPart


class SponsorBlockControl(VideoBlockPart):
    on_settings = ((SPONSORBLOCK_SETTINGS, "apply_settings"),)

    def __init__(self, block):
        super().__init__(block)

        # every segment SponsorBlock's users marked in the video, the one
        # the block's youtube_id is; see update
        self._segments: tuple[SponsorSegment, ...] = ()

        # the ones the settings mark on the seek bar, and the stretches they
        # skip, each as far as the video playing is the one they were for
        self._shown_segments: tuple[SponsorSegment, ...] = ()
        self._skip_spans: tuple[SkipSpan, ...] = ()

        # a stretch to be skipped that the viewer went into, or the one just
        # skipped, left to play until the time is out of it
        self._span_left_alone: SkipSpan | None = None

        self._is_listening = False
        self.listen()

    @property
    def shown_segments(self) -> tuple[SponsorSegment, ...]:
        """The segments the seek bar marks."""

        return self._shown_segments

    def seek_marks(self) -> tuple[SeekMark, ...]:
        return tuple(segment_mark(segment) for segment in self._shown_segments)

    def listen(self):
        """Hear what the lookup finds: again on every load, after a failed
        one let go of it, and a cell is tried again."""

        if not self._is_listening:
            self._is_listening = True
            sponsorblock_fetcher().fetched.connect(self._fetched)

    def load_started(self) -> None:
        """Asked about it again, if it is one to ask about: the video may
        not be the one these were found for."""

        self.listen()
        self._segments = ()
        self.forget_shown()

    def link_read(self) -> None:
        self.look_up()

    def loaded(self) -> None:
        self.update()

    def player_gone(self) -> None:
        """What was found is only marked again once something is playing."""

        self.forget_shown()

    def cleaning_up(self) -> None:
        """The lookup outlives the video, it answers every one of them."""

        self._is_listening = False

        with contextlib.suppress(TypeError):
            sponsorblock_fetcher().fetched.disconnect(self._fetched)

    def apply_settings(self):
        """Mark and skip as the settings now say.

        Switched on, the video looks itself up; switched off, it drops what it
        marked. What was found is kept either way.
        """

        self.look_up()
        self.update()

    def look_up(self):
        """Ask SponsorBlock about the video, if it is one to ask about."""

        youtube_id = self._block.youtube_id
        site_length_ms = self._block.site_length_ms

        if youtube_id is None or site_length_ms <= 0:
            return

        if not is_sponsorblock_enabled():
            return

        segments = sponsorblock_fetcher().fetch(youtube_id, site_length_ms)

        # on their way otherwise, see _fetched
        if segments is not None:
            self._set(segments)

    def _fetched(self, video_id: str, segments):
        # another video's, or the one before this video was switched
        if video_id != self._block.youtube_id:
            return

        self._set(segments)

    def _set(self, segments: tuple[SponsorSegment, ...]):
        self._segments = segments

        self.update()

    def forget_shown(self):
        """Mark and skip nothing until update says to again."""

        self._shown_segments = ()
        self._skip_spans = ()
        self._span_left_alone = None

    def update(self):
        """Work out which of the segments to mark, and what to skip."""

        segments = self._playing()

        modes = category_modes()

        self._shown_segments = tuple(
            segment
            for segment in segments
            if modes[segment.category] is not SponsorBlockMode.OFF
        )
        self._skip_spans = skip_spans(segments, modes)

        self._block.update_seek_marks()

    def _playing(self) -> tuple[SponsorSegment, ...]:
        """The segments, if what plays is the video they were marked on."""

        block = self._block

        if not self._segments or not is_sponsorblock_enabled():
            return ()

        if not block.is_video_initialized or block.is_live:
            return ()

        length = block.video_driver.length
        site_length_ms = block.site_length_ms

        if not is_site_length_playing(length, site_length_ms):
            block.log.debug(
                f"SponsorBlock segments left out, the site says"
                f" {site_length_ms}ms but {length}ms is playing"
            )
            return ()

        return self._segments

    def seeking(self, seek_ms: int, is_viewers: bool) -> None:
        """A seek of the viewer's into a stretch to be skipped is them choosing
        to watch it: it is left alone until the time is out of it."""

        self._span_left_alone = (
            skip_span_at(self._skip_spans, seek_ms) if is_viewers else None
        )

    def due_after(self, after_ms: int) -> int | None:
        """Where the next stretch to be skipped starts."""

        starts = [
            span.start_ms
            for span in self._skip_spans
            if span.start_ms > after_ms and span != self._span_left_alone
        ]

        return min(starts, default=None)

    def played_to(self) -> bool:
        """Pass over a stretch set to be skipped, if the video played into one.

        Played into it, not put there: a seek into one is the viewer choosing
        to watch it, and it is left alone until the time is out of it. Never
        from a seek still landing either, which time_changed has already seen
        to: that is seconds short of where it is going on a stream, and could
        be inside a stretch the seek was made to get past.
        """

        block = self._block

        span = skip_span_at(self._skip_spans, block.time)

        if span is None:
            self._span_left_alone = None
            return False

        if span == self._span_left_alone or block.video_params.is_paused:
            return False

        if span.end_ms - block.time < SKIP_MIN_MS:
            return False

        is_to_end = span.end_ms >= block.loop_end - SKIP_END_MARGIN_MS

        # one that takes up the whole of what is played would only take the
        # video round to the start of it again, which is back inside it
        if is_to_end and span.start_ms <= block.loop_start:
            return False

        block.log.debug(f"Skipping {span.category} from {block.time} to {span.end_ms}")

        block.info_change.emit(
            #: shown on the video; CATEGORY is the kind of segment skipped, as "Sponsor"
            translate("SponsorBlock", "Skipped: {CATEGORY}").format(
                CATEGORY=category_name(span.category)
            )
        )

        # One that runs to the end of the pass ends it, whatever that means
        # for this video: another pass, the next file, a stop. A seek right
        # into the end is also where a seek on a stream is least reliable.
        if is_to_end:
            block.loop_end_action()
            return True

        block.seek(span.end_ms, is_viewers=False)

        # VLC reports where a seek landed a hair short, inside it still
        self._span_left_alone = span
        return True
