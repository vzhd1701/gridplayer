"""The subtitles of a video block: its own tracks and files beside it.

The same shape as the sound (see the block's audio), with two differences
that run all the way through it: a video starts with none showing, and a
file picked for one goes on where it stands, since libVLC names every
subtitle track after whatever brought it and none of them ever has to be
told apart by counting.

A video off a site can have the site's subtitles too. They are fetched into
files once picked (utils/video/site_subtitles.py) and handed over like any other
file, though not kept among the viewer's: they last a run.
"""

import contextlib
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtWidgets import QWidget

from gridplayer.drivers.wanted_tracks import wanted_subtitle_track_id
from gridplayer.models.media import DISABLED_TRACK, SubtitleTrack
from gridplayer.models.site_subtitle import SiteSubtitle, SiteSubtitleKind
from gridplayer.models.subtitle_selection import (
    SubtitleDefault,
    SubtitleDisabled,
    SubtitleExternal,
    SubtitleLanguage,
    SubtitlePreferred,
    SubtitleSelection,
    SubtitleSite,
    SubtitleTrackId,
)
from gridplayer.models.subtitle_selection import track_of_file as subtitle_track_of_file
from gridplayer.models.subtitle_style import SubtitleStyle, put_style, style_of
from gridplayer.models.track_language import (
    language_name,
    normalize,
    parse_preferences,
    pick_by_language,
    pick_track,
)
from gridplayer.models.video import default_subtitle_selection
from gridplayer.mpv_player import abilities
from gridplayer.params.extensions import SUPPORTED_SUBTITLE_EXT
from gridplayer.params.static import (
    MAX_SUBTITLE_DELAY_MS,
    MIN_SUBTITLE_DELAY_MS,
    SUBTITLE_DELAY_STEP_MS,
)
from gridplayer.settings import Settings
from gridplayer.utils.players.media_libs import MediaLib
from gridplayer.utils.qt import translate
from gridplayer.utils.time_txt import subtitle_delay_txt
from gridplayer.utils.video.external_subtitles import (
    discover_subtitle_files,
    subtitle_file_label,
)
from gridplayer.utils.video.site_subtitles import SubtitleRequest, site_subtitle_fetcher
from gridplayer.widgets.video_block_guards import (
    VideoBlockPart,
    only_initialized,
    only_local_file,
    while_loading,
)

if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock
    from gridplayer.widgets.video_block_load import VideoLoad


def _files_filter(is_readable: Callable[[Path], bool]) -> str:
    """The formats the player reads, and everything for whatever's left."""

    extensions = " ".join(
        f"*.{ext}"
        for ext in sorted(SUPPORTED_SUBTITLE_EXT)
        if is_readable(Path(f"file.{ext}"))
    )

    subtitles = translate(
        "Dialog - Add external subtitles", "Subtitles", "File formats"
    )
    every = translate("Dialog - Add external subtitles", "All", "File formats")

    return f"{subtitles} ({extensions});;{every} (*)"


# what FFmpeg, so MPV, has no reader for at all, which the site can give
# subtitles in where it has nothing else
MPV_UNREADABLE_SITE_FORMATS = frozenset({"ttml", "dfxp"})


def site_language_name(offer: SiteSubtitle) -> str:
    """What the site calls the language, else its name, else its tag."""

    return offer.name or language_name(offer.language) or offer.language


def site_choice(offer: SiteSubtitle) -> SubtitleSite:
    """The pick of this one, as it is remembered."""

    return SubtitleSite(language=offer.language, source=offer.kind)


def preferred_site_subtitle(
    languages: str, offers: tuple[SiteSubtitle, ...]
) -> SiteSubtitle | None:
    """The site's subtitle the languages asked for call for, if any.

    The site's own or the speech written out, in the first language asked
    for that has either, the site's own first; only where none has, one
    machine translated, in the first language it can be had in.
    """

    preferences = parse_preferences(languages)

    by_kind = {
        kind: [(offer, offer.language) for offer in offers if offer.kind == kind]
        for kind in SiteSubtitleKind
    }

    for preference in preferences:
        for kind in (SiteSubtitleKind.OWN, SiteSubtitleKind.AUTO):
            picked = pick_by_language((preference,), by_kind[kind])

            if picked is not None:
                return picked

    return pick_by_language(preferences, by_kind[SiteSubtitleKind.TRANSLATED])


def _track_file_stem(track: SubtitleTrack | None) -> str | None:
    """The file a subtitle track came from, as libVLC named it.

    libVLC puts the title it made for an attached file where an embedded
    track's language goes, and that title is the file's own path without
    its extension. Nothing but a file ever ends up there, so what reads as
    a path is the one sign of where a track came from.
    """

    if track is None or not track.language:
        return None

    return track.language.replace("\\", "/").rsplit("/", 1)[-1].casefold()


class SubtitleControl(VideoBlockPart):
    def __init__(self, block: "VideoBlock") -> None:
        super().__init__(block)

        # one of the site's picked by hand since the load before finished
        self._is_picked_by_hand = False

        self._is_listening = False
        self.listen()

    @property
    def _load(self) -> "VideoLoad":
        """What the site has, and the files handed over so far, are the
        load's: gone with it."""

        return self._block.load

    def listen(self) -> None:
        """Hear what the fetcher fetched: again on every load, after a failed
        one let go of it, and a cell is tried again."""

        if not self._is_listening:
            self._is_listening = True
            site_subtitle_fetcher().fetched.connect(self._site_fetched)

    def load_started(self) -> None:
        """A URL is resolved again, and brings the site's list with it."""

        self.listen()
        self.take_files_for_load()

    def cleaning_up(self) -> None:
        """The fetcher outlives the video, it answers every one of them."""

        self._is_listening = False

        with contextlib.suppress(TypeError):
            site_subtitle_fetcher().fetched.disconnect(self._site_fetched)

    def take_files_for_load(self) -> None:
        """The files the load about to start opens the video with: those
        picked that are still there, a pick of one gone let go of, and the
        site's subtitle picked, where it is fetched already."""

        self._forget_files_that_are_gone()

        self._load.subtitle_files = self._files_to_attach
        self._load.site_subtitle_files = {}
        self._load.is_subtitle_shown_quietly = False

        site = self._wanted_site_offer()
        if site is None:
            return

        path = site_subtitle_fetcher().path_of(self._request(site))
        if path is not None:
            self._load.subtitle_files.append(path)
            self._load.site_subtitle_files[path] = site_choice(site)

    @property
    def site_offers(self) -> tuple[SiteSubtitle, ...]:
        """The subtitles the site has for the video, fetched or not."""

        return self._load.site_subtitles

    def set_site_offers(self, offers: Iterable[SiteSubtitle]) -> None:
        """What the site has, as the link resolved: the one picked, or the
        one the languages asked for call for, is fetched as the video loads."""

        # only those the player can show
        self._load.site_subtitles = tuple(
            o for o in offers if self._is_site_readable(o)
        )

        self._ask_for_site_wanted()

    @while_loading
    def show_site(self, language: str, source: SiteSubtitleKind) -> None:
        """Show this one of the site's subtitles, fetching it first if need be."""

        choice = SubtitleSite(language=language, source=source)

        self._block.video_params.subtitle_selection = choice

        # picked by hand: put in view, part way through a line or not
        self._load.is_subtitle_shown_quietly = False
        self._is_picked_by_hand = True

        if not self._block.is_video_initialized:
            # part way through a load, which will open the video with it
            return

        # what shows stays until this one is fetched and its track is in
        shown = self._site_track_ids(choice)

        if shown:
            self._block.video_driver.set_subtitle_track(shown[0])
            self._nudge_into_view()
            return

        self._ask_for_site_wanted()

    @property
    def site_files(self) -> frozenset[Path]:
        """The attached files that are the site's, not the viewer's."""

        return frozenset(self._load.site_subtitle_files)

    @property
    def has_files_or_tracks_of_its_own(self) -> bool:
        """Whether there is a subtitle other than the site's: one the video
        carries, or a file the viewer picked."""

        return bool(self._own) or bool(self._block.video_params.external_subtitles)

    @property
    def is_site_only(self) -> bool:
        """Whether its only subtitles are the site's: UTF-8, which both
        players read as UTF-8 whatever is set, forced sets on MPV included
        (tried on both), so no encoding to set."""

        return bool(self.site_offers) and not self.has_files_or_tracks_of_its_own

    @property
    def can_translate(self) -> bool:
        """Whether the site translates its subtitles into other languages."""

        return any(
            offer.kind == SiteSubtitleKind.TRANSLATED for offer in self.site_offers
        )

    @property
    def site_showing(self) -> SubtitleSite | None:
        """Which of the site's subtitles is on screen, if one is."""

        return self._load.site_subtitle_files.get(
            self.external_tracks.get(self.track_showing)
        )

    @property
    def picked_translation(self) -> str | None:
        """The language of the auto-translated subtitles picked, if they are."""

        selection = self._block.video_params.subtitle_selection

        if (
            isinstance(selection, SubtitleSite)
            and selection.source == SiteSubtitleKind.TRANSLATED
        ):
            return selection.language

        return None

    @property
    def quick_translations(self) -> list[SiteSubtitle]:
        """The translations to offer in the menu, out of the many there are:
        into the languages asked for and into the app's own, where the site
        has no subtitles of its own in them, and the one picked."""

        translated = [
            (offer, offer.language)
            for offer in self.site_offers
            if offer.kind == SiteSubtitleKind.TRANSLATED
        ]

        if not translated:
            return []

        had = {
            normalize(offer.language)
            for offer in self.site_offers
            if offer.kind != SiteSubtitleKind.TRANSLATED
        }

        languages = (
            *parse_preferences(self._block.video_params.subtitle_languages or ""),
            Settings().get("player/language"),
        )

        quick = []

        for language in languages:
            if normalize(language) in had:
                continue

            picked = pick_by_language((language,), translated)

            if picked is not None and picked not in quick:
                quick.append(picked)

        selection = self._block.video_params.subtitle_selection
        if isinstance(selection, SubtitleSite) and self.picked_translation:
            picked = self._site_offer(selection)

            if picked is not None and picked not in quick:
                quick.append(picked)

        return quick

    @property
    def translation_choices(self) -> list[tuple[str, str]]:
        """Each language the site translates into, as (tag, name), by name.

        Two of one name, as "pt" and "pt-BR" where the site names neither,
        are told apart by their tags.
        """

        named = [
            (offer.language, site_language_name(offer))
            for offer in self.site_offers
            if offer.kind == SiteSubtitleKind.TRANSLATED
        ]

        names = Counter(name for _, name in named)

        choices = [
            (tag, name if names[name] == 1 else f"{name} ({tag})")
            for tag, name in named
        ]

        return sorted(choices, key=lambda choice: choice[1].casefold())

    @only_initialized
    def translations_dialog(self, parent: QWidget | None = None) -> None:
        """Pick the language to have the automatic captions translated into,
        in a dialog over the parent: the player's window, else."""

        language = self._block.ask(
            lambda: self._block.ctx.dialogs.ask_translation(
                parent or self._block.parent(),
                self.translation_choices,
                current=self.picked_translation,
            )
        )

        if language is not None:
            self.show_site(language, SiteSubtitleKind.TRANSLATED)

    def loaded(self) -> None:
        """The site's subtitle called for goes on, as far as it is fetched.

        Not nudged into view, here nor once its track is in: what it would
        seek back to is the start, or where a reload picked up, with nothing
        much missed of either. Unless it was picked by hand as it loaded.

        The delay and the style set while it loaded (pasted, undone) are sent
        again, as the sound's: the player took what it had as it started.
        """

        self._load.is_subtitle_shown_quietly = not self._is_picked_by_hand
        self._is_picked_by_hand = False

        self._ask_for_site_wanted()
        self._show_file_if_wanted()

        params = self._block.video_params
        self.set_delay(params.subtitle_delay_ms, is_silent=True)
        self._block.video_driver.set_subtitle_style(style_of(params))

    def tracks_changed(self) -> None:
        """A track turned up: the file or the site's subtitle asked for, perhaps."""

        self._show_file_if_wanted()

    def _show_file_if_wanted(self) -> None:
        """Put a file's subtitle on screen, where it is the one called for.

        Only the block knows which file is the site's. And the player was
        told the pick as it loaded: one in a process of its own has gone by
        that copy since, and took the track of a file picked later, or the
        site's, for one nobody asked for.
        """

        if not self._block.is_video_initialized:
            return

        wanted = self._wanted_track_id()

        if wanted is None or wanted == self.track_showing:
            return

        # the player opens on none for a pick of the site's: see static's
        # wanted_subtitle_track_id. What stands in for it is the block's to say
        is_site_pick = isinstance(
            self._block.video_params.subtitle_selection, SubtitleSite
        )

        if wanted not in self.external_tracks and not is_site_pick:
            return

        self._block.video_driver.set_subtitle_track(wanted)

        if not self._load.is_subtitle_shown_quietly:
            self._nudge_into_view()

        self._load.is_subtitle_shown_quietly = False

    def _wanted_site_offer(self) -> SiteSubtitle | None:
        """The site's subtitle called for: the one picked, or the one the
        languages asked for, where the video carries none in them."""

        selection = self._block.video_params.subtitle_selection

        if isinstance(selection, SubtitleSite):
            offer = self._site_offer(selection)

            # not on offer for this video: the languages asked for stand in
            if offer is not None:
                return offer

        elif not isinstance(selection, SubtitlePreferred):
            return None

        # the video's own come first, and are known only once it has loaded:
        # nothing is fetched for a wish the video may answer itself
        if not self._block.is_video_initialized or self.preferred_track_id is not None:
            return None

        return preferred_site_subtitle(
            self._block.video_params.subtitle_languages, self.site_offers
        )

    def _site_offer(self, choice: SubtitleSite) -> SiteSubtitle | None:
        return next(
            (offer for offer in self.site_offers if site_choice(offer) == choice),
            None,
        )

    def _request(self, site: SiteSubtitle) -> SubtitleRequest:
        return SubtitleRequest(
            page_url=str(self._block.video_params.uri),
            subtitle=site,
            headers=self._block.item_headers or None,
        )

    def _ask_for_site_wanted(self) -> None:
        """Fetch the site's subtitle called for, and hand it over once the
        video is playing, if it is not on already."""

        site = self._wanted_site_offer()

        if site is None:
            return

        path = site_subtitle_fetcher().fetch(self._request(site))

        # on its way, see _site_fetched
        if path is None:
            return

        if not self._block.is_video_initialized or path in self._load.subtitle_files:
            return

        self._block.log.debug(f"Adding the site's {site.language} subtitles")

        self._load.subtitle_files.append(path)
        self._load.site_subtitle_files[path] = site_choice(site)

        # the track it brings comes later, see tracks_changed
        self._block.video_driver.add_subtitle_slave(path.as_uri())

    def _site_fetched(self, key: str, path: Path | None) -> None:
        site = self._wanted_site_offer()

        # another video's, or one no longer called for
        if site is None or self._request(site).key != key:
            return

        if path is not None:
            self._ask_for_site_wanted()
            return

        # said only where it was picked: the languages asked for are a wish
        if site_choice(site) == self._block.video_params.subtitle_selection:
            self._block.info_change.emit(
                translate("Subtitle Track", "Couldn't get the subtitles")
            )

    def _site_track_ids(self, choice: SubtitleSite | None = None) -> list[int]:
        """The tracks the site's files brought: of this one, or of any."""

        return [
            track_id
            for track_id, file_path in self.external_tracks.items()
            if file_path in self._load.site_subtitle_files
            and (choice is None or self._load.site_subtitle_files[file_path] == choice)
        ]

    @property
    def tracks(self) -> dict[int, SubtitleTrack]:
        if not self._block.has_driver or not self._block.is_video_initialized:
            return {}

        return self._block.video_driver.subtitle_tracks

    @property
    def has_any(self) -> bool:
        """Whether there is a subtitle to show and a picture to show it on."""

        if not self._block.has_driver or not self._block.is_video_initialized:
            return False

        return self._block.video_driver.has_subtitles

    @property
    def track_showing(self) -> int | None:
        """Which subtitle is on screen, whatever was asked for.

        What was asked for can be a preference rather than a track, and
        then this is the only place the answer it came to is written down.
        """

        if not self._block.has_driver or not self._block.is_video_initialized:
            return None

        return self._block.video_driver.cur_subtitle_track_id

    @property
    def preferred_track_id(self) -> int | None:
        """The subtitle this video would show, were nothing picked by hand."""

        return pick_track(self._block.video_params.subtitle_languages, self._own)

    @property
    def _own(self) -> dict[int, SubtitleTrack]:
        """The subtitle tracks the video carried, without the attached files.

        libVLC writes an attached file's own name where an embedded track's
        language belongs, so a file left in here is a path pretending to be
        a language, and every question about languages gets a wrong answer.
        """

        from_file = set(self.external_track_ids)

        return {
            track_id: track
            for track_id, track in self.tracks.items()
            if track_id not in from_file
        }

    @while_loading
    def set_track(self, track_id: int) -> None:
        """Show this subtitle, or DISABLED_TRACK to show none at all."""

        self._block.log.debug(f"Set subtitle track {track_id}")

        # a subtitle chosen by hand outranks the languages asked for, and
        # has to outlive the reload that would otherwise resolve them again
        self._block.video_params.subtitle_selection = self._selection_for(track_id)

        # a video part way through a reload has no tracks to switch between
        # yet, and will settle on this one once it does
        if self._block.is_video_initialized:
            self._block.video_driver.set_subtitle_track(track_id)
            self._nudge_into_view()

    @while_loading
    def disable(self) -> None:
        self.set_track(DISABLED_TRACK)

    def _selection_for(self, track_id: int) -> SubtitleSelection:
        """How to remember this subtitle, by the steadiest name it answers to.

        A file of its own keeps its name whatever the tracks do, a language
        outlives a source that renumbers them, and an id is what is left
        where neither says anything.
        """

        if track_id == DISABLED_TRACK:
            return SubtitleDisabled()

        external_file = self.external_tracks.get(track_id)

        site = self._load.site_subtitle_files.get(external_file)

        if site is not None:
            return site

        if external_file is not None:
            return SubtitleExternal(
                file=external_file,
                track=self.number_in_file(track_id, external_file),
            )

        language = self.language_key(track_id)

        if language is not None:
            return SubtitleLanguage(tag=language)

        return SubtitleTrackId.of(track_id, self.tracks)

    def number_in_file(self, track_id: int, file_path: Path) -> int:
        """Which of the tracks that file brought this one is."""

        from_file = [
            other_id
            for other_id, other_file in self.external_tracks.items()
            if other_file == file_path
        ]

        return from_file.index(track_id) if track_id in from_file else 0

    def language_key(self, track_id: int) -> str | None:
        """The language to remember this subtitle by, where one will do.

        An id is only as good as the media it was read from, and a stream
        is demuxed afresh on every reload. A language outlives that, but
        only while it picks out one track rather than several, and only for
        a track the video carried: see _own.
        """

        own_subtitles = self._own

        track = own_subtitles.get(track_id)

        if track is None or not track.language:
            return None

        wanted = normalize(track.language)

        if wanted is None:
            # a track tagged with nothing anyone can name is one that only
            # its number picks out
            return None

        namesakes = [
            other
            for other in own_subtitles.values()
            if normalize(other.language) == wanted
        ]

        return track.language if len(namesakes) == 1 else None

    def restore_selection(self, selection: SubtitleSelection) -> None:
        """Put a remembered choice back in force, as a snapshot does."""

        self._block.video_params.subtitle_selection = selection

        self._apply_wanted_track()

    @while_loading
    def apply_default(self) -> None:
        """Show whichever subtitle the container marks, as VLC would alone."""

        self._block.video_params.subtitle_selection = SubtitleDefault()

        self._apply_wanted_track()

    @while_loading
    def apply_preference(self) -> None:
        """Follow the preferred languages again."""

        self._block.video_params.subtitle_selection = SubtitlePreferred()

        self._apply_wanted_track()

    def _apply_wanted_track(self) -> None:
        """Put the settings into effect on the video that is already playing."""

        if not self._block.has_driver or not self._block.is_video_initialized:
            # part way through a reload, which will settle this on its own
            return

        # one of the site's called for is fetched, and handed over, and put
        # in view once its track is in, as a pick by hand is
        self._load.is_subtitle_shown_quietly = False
        self._ask_for_site_wanted()

        track_id = self._wanted_track_id()

        if track_id is None:
            # "whatever the container marks", which is what it opened on
            track_id = self.default_track_id

        if track_id is None:
            return

        self._block.video_driver.set_subtitle_track(track_id)
        self._nudge_into_view()

    def _wanted_track_id(self) -> int | None:
        """Which subtitle this video's settings call for, its own files included.

        Only the block knows which track came out of which file, so a pick
        of one is answered here; everything else the video can answer for
        itself.
        """

        selection = self._block.video_params.subtitle_selection

        if isinstance(selection, SubtitleSite):
            if self._site_offer(selection) is None:
                # not on offer for this video: the languages asked for stand in
                return self._preferred_track()

            # none until it is fetched and its track has turned up
            shown = self._site_track_ids(selection)

            return shown[0] if shown else DISABLED_TRACK

        if isinstance(selection, SubtitleExternal):
            from_file = [
                track_id
                for track_id, file_path in self.external_tracks.items()
                if file_path == selection.file
            ]

            picked = subtitle_track_of_file(selection, from_file)

            if picked is not None:
                return picked

        wanted = wanted_subtitle_track_id(
            self._block.video_params,
            self.tracks,
            self.external_track_ids,
        )

        if isinstance(selection, SubtitlePreferred) and wanted == DISABLED_TRACK:
            return self._preferred_track()

        return wanted

    def _preferred_track(self) -> int:
        """What the languages asked for come to: a track the video carries,
        else the site's subtitle, once its track is in, else none."""

        own = self.preferred_track_id

        if own is not None:
            return own

        site = self._wanted_site_offer()
        if site is None:
            return DISABLED_TRACK

        shown = self._site_track_ids(site_choice(site))

        return shown[0] if shown else DISABLED_TRACK

    def _nudge_into_view(self) -> None:
        """Show the subtitle that was just picked, rather than the next one.

        A track switched to part way through a line shows nothing until the
        line after it: VLC draws a subtitle when the packet carrying it goes
        past, and for the line already on screen that packet went past while
        another track was selected. Playing or paused makes no difference --
        paused is only the worse case, since there nothing arrives to end
        the wait at all.

        Seeking to where the video already is puts that packet through
        again, and is the cheapest thing that does. It costs a visible
        hitch, which beats a menu that looks as though it did nothing:
        subtitles are sparse, and the next line can be a minute away.
        """

        if not self._block.driver_class.is_late_with_subtitles:
            return

        if self._block.is_live:
            # nothing to seek in, and nothing that stays on screen long
            # enough for the wait to matter
            return

        self._block.video_driver.set_time(self._block.time)

    @property
    def discovered_files(self) -> list[Path]:
        """Subtitle files named after this video that nobody has picked yet.

        Finding them is a directory listing and nothing else, the same as
        for the audio: a file here has not been opened and costs nothing
        until it is chosen.
        """

        if (
            not self._block.is_local_file
            or not self._block.video_params.is_external_subtitle_autodiscover
        ):
            return []

        attached = set(self._block.video_params.external_subtitles)

        return [
            found
            for found in discover_subtitle_files(Path(self._block.video_params.uri))
            if found not in attached
        ]

    @property
    def external_track_ids(self) -> tuple[int, ...]:
        """The tracks the attached files brought, as the player saw them arrive."""

        if not self._block.has_driver or not self._block.is_video_initialized:
            return ()

        return self._block.video_driver.external_subtitle_ids

    @property
    def default_track_id(self) -> int | None:
        """The subtitle the container marks default or forced, if any."""

        if not self._block.has_driver or not self._block.is_video_initialized:
            return None

        return self._block.video_driver.default_subtitle_track_id

    @property
    def attached_files(self) -> list[Path]:
        """The subtitle files libVLC was really handed, in that order.

        Not the same question as which subtitle was chosen: libVLC never
        takes a file back, so one handed over is still there after the
        viewer switches to a track of the video's own.
        """

        return list(self._load.subtitle_files)

    @property
    def external_tracks(self) -> dict[int, Path]:
        """Which file each external subtitle came out of.

        A player can say so outright. libVLC writes the file's own name into
        the track where a language belongs, and that is the one place it ever
        says where a stream came from, so that is what these are matched on.
        Where a name answers to none of the files, the order they were attached
        in stands in, which is right wherever each file brought one track --
        which is all but the rarest of them.
        """

        track_ids = self.external_track_ids
        files = self._load.subtitle_files

        if not track_ids or not files:
            return {}

        by_stem = {file_path.stem.casefold(): file_path for file_path in files}

        def file_of(track: SubtitleTrack | None) -> Path | None:
            if track is not None and track.file in files:
                return track.file

            stem = _track_file_stem(track)
            return None if stem is None else by_stem.get(stem)

        named = {
            track_id: file_path
            for track_id in track_ids
            if (file_path := file_of(self.tracks.get(track_id))) is not None
        }

        if len(named) == len(track_ids):
            return named

        return {
            track_id: files[min(position, len(files) - 1)]
            for position, track_id in enumerate(track_ids)
        }

    @property
    def offered_files(self) -> list[Path]:
        """Files this video can be shown with, other than the ones already on."""

        attached = set(self._load.subtitle_files)

        known = [
            file_path
            for file_path in self._block.video_params.external_subtitles
            # one that is not there cannot be shown, and a row that does
            # nothing is worse than no row
            if file_path not in attached and file_path.is_file()
        ]

        return known + self.discovered_files

    @property
    def selected_slave_uris(self) -> tuple[str, ...]:
        """The files the next load is to open this video with, as
        take_files_for_load left them."""

        return tuple(file_path.as_uri() for file_path in self._load.subtitle_files)

    @property
    def _files_to_attach(self) -> list[Path]:
        """The picked files that are still where the playlist left them.

        One that has been renamed, or is on a drive nobody plugged in, is
        no use to libVLC, though it keeps its place in the list in case
        whatever moved it moves it back.
        """

        return [
            file_path
            for file_path in self._block.video_params.external_subtitles
            if file_path.is_absolute() and file_path.is_file()
        ]

    def file_name(self, file_path: Path) -> str:
        """What to call a subtitle file in the menu."""

        uri = self._block.video_params.uri
        video_path = uri if isinstance(uri, Path) else None

        return subtitle_file_label(file_path, video_path)

    def external_track_name(self, track_id: int) -> str | None:
        """What tells one track of a file apart from the next, where anything does.

        A file holding several says which is which: a VobSub index carries
        a language per track, and so does a subtitle-only Matroska. A file
        holding one has nothing to say beyond its own name, and libVLC puts
        that name where the language belongs -- so a "language" that is the
        file over again is no language at all.
        """

        track = self.tracks.get(track_id)

        if track is None or not track.language:
            return None

        file_path = self.external_tracks.get(track_id)

        if file_path is not None and _track_file_stem(track) == (
            file_path.stem.casefold()
        ):
            return None

        return language_name(track.language) or track.language

    @while_loading
    @only_local_file
    def add_external_dialog(self, parent: QWidget | None = None) -> None:
        """Pick subtitle files to show over this video, in a dialog over the
        parent: the player's window, else."""

        parent = parent or self._block.parentWidget()
        picked = self._block.ask(
            lambda: self._block.ctx.dialogs.ask_files(
                parent,
                translate(
                    "Dialog - Add external subtitles",
                    "Add External Subtitles",
                    "Header",
                ),
                Path(self._block.video_params.uri).parent,
                _files_filter(self.is_readable),
            )
        )

        if picked is None:
            return

        unreadable = [path for path in picked if not self.is_readable(path)]

        if unreadable:
            self._tell_unreadable(unreadable, parent)

        self.add_external([path for path in picked if path not in unreadable])

    @property
    def _is_on_mpv(self) -> bool:
        block = self._block

        return block.has_driver and block.video_driver.media_lib == MediaLib.MPV

    def _is_site_readable(self, offer: SiteSubtitle) -> bool:
        if not self._is_on_mpv:
            return True

        if offer.ext in MPV_UNREADABLE_SITE_FORMATS:
            return False

        return self.is_readable(Path(f"subtitles.{offer.ext}"))

    def is_readable(self, file_path: Path) -> bool:
        """Whether the player can read this file's format: an MPV with a small
        FFmpeg can't read some (MPVKit's, on macOS). See mpv_player/abilities.py.
        Any may be one it reads while it has no player."""

        if not self._is_on_mpv:
            return True

        known = abilities.known()

        return known is None or known.reads_subtitle_file(file_path)

    def _tell_unreadable(
        self, file_paths: Iterable[Path], parent: QWidget | None
    ) -> None:
        names = "\n".join(path.name for path in file_paths)
        info = translate(
            "Dialog - Add external subtitles",
            "VLC can: pick it in Settings > Advanced > Video Decoder.",
        )

        self._block.ctx.dialogs.warn(
            parent,
            translate(
                "Dialog - Add external subtitles",
                "MPV can't read these subtitle files",
            ),
            info=f"{names}\n\n{info}",
        )

    def add_external(self, file_paths: Iterable[Path]) -> None:
        """Show these subtitle files with the video, starting on the first."""

        new_files = [
            file_path
            for file_path in file_paths
            if file_path.is_absolute()
            and file_path not in self._block.video_params.external_subtitles
        ]

        if not new_files:
            return

        self._block.video_params.external_subtitles = [
            *self._block.video_params.external_subtitles,
            *new_files,
        ]

        # subtitles asked for by name outrank the languages asked for, the
        # same way picking a track by hand does
        self._block.video_params.subtitle_selection = SubtitleExternal(
            file=new_files[0]
        )

        self._put_external_into_effect()

    @while_loading
    def show_external(self, file_name: str) -> None:
        """Show this file, whether it has been attached yet or not."""

        file_path = Path(file_name)

        if file_path in self._load.subtitle_files:
            # it is on already, and may only have been switched away from
            from_file = [
                track_id
                for track_id, attached in self.external_tracks.items()
                if attached == file_path
            ]

            if from_file:
                self.set_track(from_file[0])

            return

        if file_path not in self._block.video_params.external_subtitles:
            self.add_external([file_path])
            return

        self._block.video_params.subtitle_selection = SubtitleExternal(file=file_path)

        self._put_external_into_effect()

    def _put_external_into_effect(self) -> None:
        """Hand over whatever has been picked and is not on yet.

        No reload, ever, which is what sets this apart from external audio:
        libVLC takes a subtitle file at any time and names the track it
        brings after it, so however many go on they can still be told
        apart. Only taking one away costs a load.
        """

        if not self._block.is_video_initialized:
            # part way through a load, which will open them with the video
            return

        # picked by hand: put in view once its track is in, whatever the load
        # before left this at
        self._load.is_subtitle_shown_quietly = False

        for file_path in self._files_to_attach:
            if file_path in self._load.subtitle_files:
                continue

            self._block.log.debug(f"Adding subtitle file {file_path.name}")

            self._load.subtitle_files.append(file_path)

            self._block.video_driver.add_subtitle_slave(file_path.as_uri())

    @while_loading
    def remove_external(self) -> None:
        """Go back to the subtitles the video carries, if it carries any.

        libVLC has no way to take back a file it has been handed, so the
        video is loaded once more, this time without them.
        """

        if not self._block.video_params.external_subtitles:
            return

        self.drop_external()

        self._block.reload()

    def drop_external(self) -> None:
        """Let go of the files picked, and of the track one of them showed."""

        self._block.video_params.external_subtitles = []

        # the track that was showing leaves with the file it came from
        if isinstance(self._block.video_params.subtitle_selection, SubtitleExternal):
            self._block.video_params.subtitle_selection = default_subtitle_selection()

    @while_loading
    def set_external_autodiscover(self, is_on: bool) -> None:
        """Whether to offer the subtitle files kept beside this video."""

        self._block.video_params.is_external_subtitle_autodiscover = is_on

    def _forget_files_that_are_gone(self) -> None:
        """Let go of a pick whose file is not where the playlist left it.

        The file keeps its place in the list, in case whatever moved it
        moves it back; only the choice of it is dropped, so that the video
        opens on something the menu can show as taken.
        """

        selection = self._block.video_params.subtitle_selection

        if not isinstance(selection, SubtitleExternal):
            return

        if selection.file in self._files_to_attach:
            return

        self._block.log.debug(f"{selection.file.name} is not there any more")

        self._block.video_params.subtitle_selection = default_subtitle_selection()

    @while_loading
    @only_initialized
    def languages_dialog(self) -> None:
        """Edit the languages this video would rather be subtitled in."""

        languages = self._block.ask(
            lambda: self._block.ctx.dialogs.ask_text(
                self._block.parent(),
                translate(
                    "Dialog - Set preferred subtitle languages",
                    "Preferred subtitle languages",
                    "Header",
                ),
                self._block.video_params.subtitle_languages,
                #: example of what to type: language codes, keep them as they are
                placeholder=translate(
                    "Dialog - Set preferred subtitle languages", "en, ja"
                ),
            ),
            is_of_cell=True,
        )

        if languages is not None:
            self.set_languages(languages)

    def set_languages(self, languages: str) -> None:
        if languages == self._block.video_params.subtitle_languages:
            return

        self._block.video_params.subtitle_languages = languages

        if not isinstance(
            self._block.video_params.subtitle_selection, SubtitlePreferred
        ):
            return

        # the preference is what is being followed, so following it again
        # is the whole point of having changed it
        self.apply_preference()

    @while_loading
    def get_languages(self) -> str:
        return self._block.video_params.subtitle_languages or translate(
            "Subtitle Languages", "any"
        )

    @while_loading
    def set_encoding(self, encoding: str) -> None:
        """Read this video's subtitle files as a different character set.

        Which set a file is read as is settled when the input opens, so the
        video is handed back to itself and set_video reopens it.
        """

        if self._block.video_params.subtitle_encoding == encoding:
            return

        self._block.set_video(
            self._block.video_params.model_copy(update={"subtitle_encoding": encoding})
        )

    @while_loading
    @only_initialized
    def encoding_dialog(self) -> None:
        """Pick what this video's subtitle files are read as."""

        encoding = self._block.ask(
            lambda: self._block.ctx.dialogs.ask_subtitle_encoding(
                self._block.parent(), self._block.video_params.subtitle_encoding
            ),
            is_of_cell=True,
        )

        if encoding is None:
            return

        self.set_encoding(encoding)

    @while_loading
    def get_encoding(self) -> str:
        return self._block.video_params.subtitle_encoding or translate(
            "Subtitle Encoding", "Default"
        )

    @only_initialized
    def set_delay(self, delay_ms: int, is_silent: bool = False) -> None:
        if not self.tracks:
            return

        delay_ms = min(max(delay_ms, MIN_SUBTITLE_DELAY_MS), MAX_SUBTITLE_DELAY_MS)

        self._block.video_params.subtitle_delay_ms = delay_ms
        self._block.video_driver.set_subtitle_delay(delay_ms)

        if not is_silent:
            self._block.info_change.emit(
                f"Subtitle delay: {subtitle_delay_txt(delay_ms)}"
            )

    @property
    def style(self) -> SubtitleStyle:
        return style_of(self._block.video_params)

    def set_style(self, style: SubtitleStyle) -> None:
        """How its text subtitles look. Kept on a video not playing, for
        its load to set."""

        if style == self.style:
            return

        put_style(self._block.video_params, style)

        self.send_style()

    def send_style(self) -> None:
        """Its style to its player, one playing."""

        if self._block.is_video_initialized:
            self._block.video_driver.set_subtitle_style(self.style)

    @only_initialized
    def delay_increase(self) -> None:
        self.set_delay(
            self._block.video_params.subtitle_delay_ms + SUBTITLE_DELAY_STEP_MS
        )

    @only_initialized
    def delay_decrease(self) -> None:
        self.set_delay(
            self._block.video_params.subtitle_delay_ms - SUBTITLE_DELAY_STEP_MS
        )

    @only_initialized
    def delay_reset(self) -> None:
        self.set_delay(0)

    @only_initialized
    def delay_dialog(self) -> None:
        if not self.tracks:
            return

        self._block.ask(
            lambda: self._block.ctx.dialogs.set_subtitle_delay(
                self._block.parent(), self._block
            )
        )

    @only_initialized
    def get_delay(self) -> str:
        return subtitle_delay_txt(self._block.video_params.subtitle_delay_ms)
