"""Showing a video off a site with the site's subtitles."""

import logging
from pathlib import Path

import pytest
from PyQt6.QtCore import QObject, QSettings, pyqtSignal

from gridplayer.models.site_subtitle import SiteSubtitle, SiteSubtitleKind
from gridplayer.models.subtitle_selection import (
    SubtitleDisabled,
    SubtitlePreferred,
    SubtitleSite,
)
from gridplayer.models.video import Video
from gridplayer.settings import Settings
from gridplayer.utils.media_libs import MediaLib
from gridplayer.utils.site_subtitles import SubtitleRequest
from gridplayer.vlc_player.static import (
    DISABLED_TRACK,
    SubtitleTrack,
    wanted_subtitle_track_id,
)
from gridplayer.widgets import video_block_subtitles as subtitles_module
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_subtitles import (
    SubtitleControl,
    preferred_site_subtitle,
)
from gridplayer.widgets.video_frame_vlc_base import VideoFrameVLC

OWN = SiteSubtitleKind.OWN
AUTO = SiteSubtitleKind.AUTO
TRANSLATED = SiteSubtitleKind.TRANSLATED

PAGE = "https://www.youtube.com/watch?v=1"


def _offer(language, kind=OWN):
    return SiteSubtitle(language, kind, f"https://site/{language}-{kind}.srt", "srt")


OFFERS = (_offer("en"), _offer("fr"), _offer("en", AUTO), _offer("de", TRANSLATED))


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    settings = Settings()
    real_settings = settings.settings

    settings.settings = QSettings(
        str(tmp_path / "test.ini"), QSettings.Format.IniFormat
    )

    yield

    settings.settings = real_settings


class _Fetcher(QObject):
    """Fetches nothing: a file is there once a test says so."""

    fetched = pyqtSignal(str, object)

    def __init__(self, folder: Path):
        super().__init__()
        self.folder = folder
        self.files = {}
        self.asked = []

    def path_of(self, request):
        return self.files.get(request.key)

    def fetch(self, request):
        self.asked.append(request.subtitle)
        return self.path_of(request)

    def arrive(self, request_key, language="en"):
        path = self.folder / f"{len(self.files)}.{language}.srt"
        path.write_text("1\n00:00:01,000 --> 00:00:02,000\nHi\n", encoding="utf-8")
        self.files[request_key] = path
        self.fetched.emit(request_key, path)
        return path

    def fail(self, request_key):
        self.fetched.emit(request_key, None)


@pytest.fixture
def fetcher(tmp_path, monkeypatch):
    fetcher = _Fetcher(tmp_path)
    monkeypatch.setattr(subtitles_module, "site_subtitle_fetcher", lambda: fetcher)
    return fetcher


def _track(language=None):
    return SubtitleTrack(
        codec="Text subtitles with various tags",
        bitrate=0,
        language=language,
        description=None,
        encoding="UTF-8",
    )


class _Driver:
    media_lib = MediaLib.VLC

    def __init__(self):
        self.slaves = []
        self.tracks_set = []
        self.subtitle_tracks = {}
        self.cur_subtitle_track_id = DISABLED_TRACK
        self.external_subtitle_ids = ()
        self.default_subtitle_track_id = None
        self.times_set = []

    def add_subtitle_slave(self, uri):
        self.slaves.append(uri)

    def set_subtitle_track(self, track_id):
        self.tracks_set.append(track_id)
        self.cur_subtitle_track_id = track_id

    def set_time(self, seek_ms, aim=None):
        self.times_set.append(seek_ms)

    # sent again once it plays
    def set_subtitle_delay(self, delay_ms):
        pass

    def set_subtitle_style(self, style):
        pass

    def bring(self, track_id, path: Path):
        """The track a file handed over brought, as libVLC names it."""

        self.subtitle_tracks = {
            **self.subtitle_tracks,
            track_id: _track(str(path.with_suffix(""))),
        }
        self.external_subtitle_ids = (*self.external_subtitle_ids, track_id)


class _Info:
    def __init__(self):
        self.said = []

    def emit(self, text):
        self.said.append(text)


class _Block:
    is_local_file = VideoBlock.is_local_file
    driver_class = VideoFrameVLC

    def __init__(self, is_initialized=True, selection=None):
        self._log = logging.getLogger("test-block")

        self.video_params = Video(uri=PAGE)
        if selection is not None:
            self.video_params.subtitle_selection = selection

        self.is_video_initialized = is_initialized
        self.video_driver = _Driver()
        self.is_live = False
        self.time = 4200
        self.info_change = _Info()
        self._item_headers = {}

        self.subtitles = SubtitleControl(self)


def _key(language, kind=OWN):
    return SubtitleRequest(PAGE, _offer(language, kind)).key


class TestPicking:
    def test_one_fetched_once_picked_and_on_once_its_track_comes(self, fetcher):
        block = _Block()
        block.subtitles.set_site_offers(OFFERS)

        assert fetcher.asked == []

        block.subtitles.show_site("fr", "own")

        assert block.video_params.subtitle_selection == SubtitleSite(language="fr")
        assert fetcher.asked == [_offer("fr")]

        path = fetcher.arrive(_key("fr"), "fr")

        assert block.video_driver.slaves == [path.as_uri()]

        block.video_driver.bring(3, path)
        block.subtitles.tracks_changed()

        assert block.video_driver.tracks_set[-1] == 3
        assert block.subtitles.site_showing == SubtitleSite(language="fr")

    def test_one_handed_over_already_is_switched_to(self, fetcher):
        block = _Block()
        block.subtitles.set_site_offers(OFFERS)
        block.subtitles.show_site("en", "own")
        path = fetcher.arrive(_key("en"))
        block.video_driver.bring(3, path)
        block.subtitles.tracks_changed()

        block.subtitles.disable()
        block.subtitles.show_site("en", "own")

        assert block.video_driver.tracks_set[-1] == 3
        assert block.video_driver.slaves == [path.as_uri()]

    def test_its_track_picked_by_hand_is_remembered_as_the_sites(self, fetcher):
        block = _Block()
        block.subtitles.set_site_offers(OFFERS)
        block.subtitles.show_site("en", "auto")
        path = fetcher.arrive(_key("en", AUTO))
        block.video_driver.bring(3, path)

        block.subtitles.disable()
        block.subtitles.set_track(3)

        assert block.video_params.subtitle_selection == SubtitleSite(
            language="en", source=AUTO
        )

    def test_one_that_cant_be_had_is_said(self, fetcher):
        block = _Block()
        block.subtitles.set_site_offers(OFFERS)

        block.subtitles.show_site("de", "translated")
        fetcher.fail(_key("de", TRANSLATED))

        assert block.info_change.said == ["Couldn't get the subtitles"]
        assert block.video_driver.slaves == []

    def test_another_videos_is_none_of_its_business(self, fetcher):
        block = _Block()
        block.subtitles.set_site_offers(OFFERS)
        block.subtitles.show_site("fr", "own")

        fetcher.arrive("https://other\nfr\nown", "fr")

        assert block.video_driver.slaves == []

    def test_once_closed_it_hears_no_more(self, fetcher):
        block = _Block()
        block.subtitles.set_site_offers(OFFERS)
        block.subtitles.show_site("fr", "own")
        block.subtitles.stop_listening()

        fetcher.arrive(_key("fr"), "fr")

        assert block.video_driver.slaves == []

    def test_tried_again_after_it_failed_it_hears_again(self, fetcher):
        """A failed load lets go of the fetcher (cleanup); the cell is still
        the one Try Again, a reload or the next of a list loads into."""

        block = _Block()
        block.subtitles.stop_listening()
        block.subtitles.listen()
        block.subtitles.set_site_offers(OFFERS)
        block.subtitles.show_site("fr", "own")

        path = fetcher.arrive(_key("fr"), "fr")

        assert block.video_driver.slaves == [path.as_uri()]

    def test_listening_twice_hears_once(self, fetcher):
        block = _Block()
        block.subtitles.listen()
        block.subtitles.set_site_offers(OFFERS)
        block.subtitles.show_site("fr", "own")

        path = fetcher.arrive(_key("fr"), "fr")

        assert block.video_driver.slaves == [path.as_uri()]

    def test_a_pick_by_hand_is_put_in_view(self, fetcher):
        block = _Block()
        block.subtitles.set_site_offers(OFFERS)
        block.subtitles.show_site("fr", "own")
        path = fetcher.arrive(_key("fr"), "fr")

        block.video_driver.bring(3, path)
        block.subtitles.tracks_changed()

        # VLC shows a line only from the next one on, unless sought back to
        assert block.video_driver.times_set == [block.time]


class TestWhatThePlayerReads:
    def test_mpv_is_offered_none_it_cant_read(self, fetcher):
        block = _Block()
        block.video_driver.media_lib = MediaLib.MPV
        ttml = SiteSubtitle("ja", OWN, "https://site/ja.ttml", "ttml")

        block.subtitles.set_site_offers((*OFFERS, ttml))

        assert ttml not in block.subtitles.site_offers
        assert _offer("fr") in block.subtitles.site_offers

    def test_vlc_is_offered_them_all(self, fetcher):
        block = _Block()
        ttml = SiteSubtitle("ja", OWN, "https://site/ja.ttml", "ttml")

        block.subtitles.set_site_offers((*OFFERS, ttml))

        assert ttml in block.subtitles.site_offers


class TestLoading:
    def test_a_pick_is_fetched_as_the_link_resolves(self, fetcher):
        block = _Block(is_initialized=False, selection=SubtitleSite(language="fr"))

        block.subtitles.set_site_offers(OFFERS)

        assert fetcher.asked == [_offer("fr")]

    def test_one_fetched_already_goes_in_with_the_video(self, fetcher):
        block = _Block(is_initialized=False, selection=SubtitleSite(language="fr"))
        block.subtitles.set_site_offers(OFFERS)
        path = fetcher.arrive(_key("fr"), "fr")

        block.subtitles.take_files_for_load()

        assert block.subtitles.selected_slave_uris == (path.as_uri(),)
        assert block.video_driver.slaves == []

    def test_then_put_on_once_it_plays(self, fetcher):
        block = _Block(is_initialized=False, selection=SubtitleSite(language="fr"))
        block.subtitles.set_site_offers(OFFERS)
        path = fetcher.arrive(_key("fr"), "fr")
        block.subtitles.take_files_for_load()

        block.is_video_initialized = True
        block.video_driver.bring(2, path)
        block.subtitles.load_finished()

        assert block.video_driver.tracks_set == [2]

    def test_one_that_arrives_after_the_video_is_handed_over(self, fetcher):
        block = _Block(is_initialized=False, selection=SubtitleSite(language="fr"))
        block.subtitles.set_site_offers(OFFERS)
        block.subtitles.take_files_for_load()

        block.is_video_initialized = True
        block.subtitles.load_finished()
        path = fetcher.arrive(_key("fr"), "fr")

        assert block.video_driver.slaves == [path.as_uri()]

    def test_a_new_video_starts_without_them(self, fetcher):
        block = _Block(is_initialized=False, selection=SubtitleSite(language="fr"))
        block.subtitles.set_site_offers(OFFERS)
        fetcher.arrive(_key("fr"), "fr")

        block.subtitles.set_site_offers(())
        block.subtitles.take_files_for_load()

        assert block.subtitles.selected_slave_uris == ()

    def test_off_fetches_nothing(self, fetcher):
        block = _Block(is_initialized=False, selection=SubtitleDisabled())

        block.subtitles.set_site_offers(OFFERS)

        assert fetcher.asked == []


class TestPreferred:
    def test_the_languages_asked_for_call_for_the_sites_once_it_plays(self, fetcher):
        block = _Block(is_initialized=False, selection=SubtitlePreferred())
        block.video_params.subtitle_languages = "fr"

        block.subtitles.set_site_offers(OFFERS)
        block.subtitles.take_files_for_load()

        # the video's own may answer them: nothing fetched before it plays
        assert fetcher.asked == []

        block.is_video_initialized = True
        block.subtitles.load_finished()
        path = fetcher.arrive(_key("fr"), "fr")

        assert block.video_driver.slaves == [path.as_uri()]

        block.video_driver.bring(2, path)
        block.subtitles.tracks_changed()

        assert block.video_driver.tracks_set == [2]
        # put on as it starts, with no seek
        assert block.video_driver.times_set == []
        # still the preference that is followed
        assert block.video_params.subtitle_selection == SubtitlePreferred()

    def test_the_videos_own_track_in_them_comes_first(self, fetcher):
        block = _Block(selection=SubtitlePreferred())
        block.video_params.subtitle_languages = "fr"
        block.video_driver.subtitle_tracks = {0: _track("fre")}

        block.subtitles.set_site_offers(OFFERS)

        assert fetcher.asked == []

    def test_none_in_them_fetches_nothing(self, fetcher):
        block = _Block(selection=SubtitlePreferred())
        block.video_params.subtitle_languages = "ja"

        block.subtitles.set_site_offers(OFFERS)
        block.subtitles.load_finished()

        assert fetcher.asked == []


class TestWhichOfTheSitesThePreferenceCallsFor:
    def test_the_first_language_that_has_any(self):
        assert preferred_site_subtitle("ja, fr, en", OFFERS) == _offer("fr")

    def test_the_sites_own_before_the_speech_written_out(self):
        assert preferred_site_subtitle("en", OFFERS) == _offer("en")

    def test_the_speech_written_out_where_there_is_no_own(self):
        offers = (_offer("en", AUTO), _offer("fr"))

        assert preferred_site_subtitle("en, fr", offers) == _offer("en", AUTO)

    def test_a_translation_only_where_nothing_else_will_do(self):
        offers = (_offer("de", TRANSLATED), _offer("fr"))

        assert preferred_site_subtitle("de, fr", offers) == _offer("fr")
        assert preferred_site_subtitle("de", offers) == _offer("de", TRANSLATED)

    def test_by_language_whatever_the_region(self):
        offers = (_offer("pt-BR"),)

        assert preferred_site_subtitle("pt", offers) == _offer("pt-BR")

    def test_nothing_asked_for_is_none(self):
        assert preferred_site_subtitle("", OFFERS) is None


class TestTranslations:
    def test_every_language_by_name_two_of_one_name_by_tag(self, fetcher):
        block = _Block()
        block.subtitles.set_site_offers(
            (
                *OFFERS,
                _offer("ru", TRANSLATED),
                _offer("pt", TRANSLATED),
                _offer("pt-PT", TRANSLATED),
            )
        )

        assert block.subtitles.translation_choices == [
            ("de", "German"),
            ("pt", "Portuguese (pt)"),
            ("pt-PT", "Portuguese (pt-PT)"),
            ("ru", "Russian"),
        ]

    def test_the_one_picked(self, fetcher):
        block = _Block(selection=SubtitleSite(language="de", source=TRANSLATED))

        assert block.subtitles.picked_translation == "de"

    def test_none_picked_where_another_kind_is(self, fetcher):
        block = _Block(selection=SubtitleSite(language="en", source=AUTO))

        assert block.subtitles.picked_translation is None

    def test_picked_from_the_box_is_shown(self, fetcher, monkeypatch):
        block = _Block()
        block.parent = lambda: None
        block.subtitles.set_site_offers(OFFERS)

        asked = []

        def get_language(languages, current=None, parent=None):
            asked.append((languages, current))
            return "de"

        monkeypatch.setattr(
            subtitles_module.PickTranslationDialog, "get_language", get_language
        )

        block.subtitles.translations_dialog()

        assert asked == [([("de", "German")], None)]
        assert block.video_params.subtitle_selection == SubtitleSite(
            language="de", source=TRANSLATED
        )
        assert fetcher.asked == [_offer("de", TRANSLATED)]

    @pytest.fixture
    def app_language(self, monkeypatch):
        """The app's own language, as the settings have it."""

        language = {"tag": "en_US"}

        class _Settings:
            def get(self, key):
                return language["tag"] if key == "player/language" else None

        monkeypatch.setattr(subtitles_module, "Settings", _Settings)

        return language

    def test_put_out_in_front_in_the_languages_asked_for_and_the_apps(
        self, fetcher, app_language
    ):
        app_language["tag"] = "ru_RU"
        block = _Block()
        block.video_params.subtitle_languages = "de, en"
        block.subtitles.set_site_offers((*OFFERS, _offer("ru", TRANSLATED)))

        # English has the site's own: no translation into it
        assert block.subtitles.quick_translations == [
            _offer("de", TRANSLATED),
            _offer("ru", TRANSLATED),
        ]

    def test_and_the_one_picked(self, fetcher, app_language):
        block = _Block(is_initialized=False)
        block.subtitles.set_site_offers((*OFFERS, _offer("ru", TRANSLATED)))
        block.subtitles.show_site("ru", TRANSLATED)

        assert block.subtitles.quick_translations == [_offer("ru", TRANSLATED)]


class TestAPickThisVideoHasNot:
    """As a list's next video, or the site dropped it since it was saved."""

    def test_the_languages_asked_for_stand_in_with_the_sites(self, fetcher):
        block = _Block(selection=SubtitleSite(language="en", source=AUTO))
        block.video_params.subtitle_languages = "fr"
        block.subtitles.set_site_offers((_offer("fr"),))

        block.subtitles.load_finished()
        path = fetcher.arrive(_key("fr"), "fr")
        block.video_driver.bring(2, path)
        block.subtitles.tracks_changed()

        assert block.video_driver.tracks_set == [2]
        # the pick is kept, for a video that has it
        assert block.video_params.subtitle_selection == SubtitleSite(
            language="en", source=AUTO
        )

    def test_or_with_the_videos_own(self, fetcher):
        block = _Block(selection=SubtitleSite(language="en", source=AUTO))
        block.video_params.subtitle_languages = "fr"
        block.video_driver.subtitle_tracks = {0: _track("fre")}

        block.subtitles.set_site_offers((_offer("fr"),))
        block.subtitles.load_finished()

        assert block.video_driver.tracks_set == [0]
        assert fetcher.asked == []

    def test_nothing_said_where_what_stands_in_cant_be_had(self, fetcher):
        block = _Block(selection=SubtitleSite(language="en", source=AUTO))
        block.video_params.subtitle_languages = "fr"
        block.subtitles.set_site_offers((_offer("fr"),))

        block.subtitles.load_finished()
        fetcher.fail(_key("fr"))

        assert block.info_change.said == []


class TestPickedAsItLoads:
    def test_put_in_view_once_its_track_is_in(self, fetcher):
        block = _Block(is_initialized=False)
        block.subtitles.set_site_offers(OFFERS)
        block.subtitles.show_site("fr", OWN)

        block.is_video_initialized = True
        block.subtitles.load_finished()
        path = fetcher.arrive(_key("fr"), "fr")
        block.video_driver.bring(3, path)
        block.subtitles.tracks_changed()

        assert block.video_driver.tracks_set == [3]
        assert block.video_driver.times_set == [block.time]


def test_the_player_opens_on_none_for_a_pick_of_the_sites():
    """The block puts it on once its track is in; the player can't tell
    which file it is."""

    video = Video(uri=PAGE, subtitle_selection=SubtitleSite(language="fr"))
    video.subtitle_languages = "fr"

    assert (
        wanted_subtitle_track_id(video, {0: _track("fre")}, external_ids=())
        == DISABLED_TRACK
    )
