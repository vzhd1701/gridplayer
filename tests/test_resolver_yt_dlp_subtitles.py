"""The subtitles a site has for a video, as they come out of yt-dlp."""

import pytest

from gridplayer.models.site_subtitle import SiteSubtitle, SiteSubtitleKind
from gridplayer.utils.url_resolve.resolver_base import DirectResolver
from gridplayer.utils.url_resolve.resolver_yt_dlp import YoutubeDLResolver

OWN = SiteSubtitleKind.OWN
AUTO = SiteSubtitleKind.AUTO
TRANSLATED = SiteSubtitleKind.TRANSLATED

TIMEDTEXT = "https://www.youtube.com/api/timedtext?v=1&lang=en"


def _resolver(**video_info):
    resolver = YoutubeDLResolver("https://www.youtube.com/watch?v=1")
    resolver.__dict__["_video_info"] = {
        "extractor": "youtube",
        "title": "test",
        "is_live": False,
        **video_info,
    }
    return resolver


def _formats(url=TIMEDTEXT, name=None, exts=("json3", "srv1", "ttml", "srt", "vtt")):
    return [
        {"ext": ext, "url": f"{url}&fmt={ext}", **({"name": name} if name else {})}
        for ext in exts
    ]


def _subtitles(**video_info):
    return _resolver(**video_info).subtitles


class TestTheSitesOwn:
    def test_each_language_in_srt_under_its_name(self):
        subtitles = _subtitles(
            subtitles={
                "en": _formats(name="English"),
                "pt-BR": _formats(name="Portuguese (Brazil)"),
            }
        )

        assert subtitles == (
            SiteSubtitle("en", OWN, f"{TIMEDTEXT}&fmt=srt", "srt", "English"),
            SiteSubtitle(
                "pt-BR", OWN, f"{TIMEDTEXT}&fmt=srt", "srt", "Portuguese (Brazil)"
            ),
        )

    def test_vtt_where_there_is_no_srt(self):
        (subtitle,) = _subtitles(subtitles={"de": _formats(exts=("json3", "vtt"))})

        assert subtitle.ext == "vtt"
        assert subtitle.name is None

    @pytest.mark.parametrize("exts", [("json3", "srv3"), ("json",), ()])
    def test_none_in_a_format_the_players_read_is_left_out(self, exts):
        assert _subtitles(subtitles={"live_chat": _formats(exts=exts)}) == ()

    def test_one_served_in_pieces_is_left_out(self):
        formats = [
            {"ext": "vtt", "url": "https://cdn/subs.m3u8", "protocol": "m3u8_native"}
        ]

        assert _subtitles(subtitles={"en": formats}) == ()

    def test_the_whole_file_of_it_is_taken_beside_the_pieces(self):
        formats = [
            {"ext": "vtt", "url": "https://cdn/subs.m3u8", "protocol": "m3u8_native"},
            {"ext": "vtt", "url": "https://cdn/subs.vtt", "protocol": "https"},
        ]

        (subtitle,) = _subtitles(subtitles={"en": formats})

        assert subtitle.url == "https://cdn/subs.vtt"


class TestAutomatic:
    def test_youtubes_original_is_the_language_once(self):
        subtitles = _subtitles(
            automatic_captions={
                "en-orig": _formats(name="English (Original)"),
                "en": _formats(name="English"),
            }
        )

        assert subtitles == (
            SiteSubtitle("en", AUTO, f"{TIMEDTEXT}&fmt=srt", "srt", "English"),
        )

    def test_one_asking_for_a_translation_is_translated(self):
        subtitles = _subtitles(
            automatic_captions={
                "en-orig": _formats(),
                "en": _formats(),
                "de": _formats(url=f"{TIMEDTEXT}&tlang=de"),
            }
        )

        assert [(s.language, s.kind) for s in subtitles] == [
            ("en", AUTO),
            ("de", TRANSLATED),
        ]

    def test_another_sites_are_automatic(self):
        subtitles = _subtitles(
            automatic_captions={"fr": _formats(url="https://cdn/fr.vtt?x=1")}
        )

        assert [(s.language, s.kind) for s in subtitles] == [("fr", AUTO)]

    def test_after_the_sites_own(self):
        subtitles = _subtitles(
            automatic_captions={"en-orig": _formats()},
            subtitles={"en": _formats()},
        )

        assert [s.kind for s in subtitles] == [OWN, AUTO]


@pytest.mark.parametrize("video_info", [{}, {"subtitles": None}, {"subtitles": {}}])
def test_a_video_with_none_has_none(video_info):
    assert _subtitles(**video_info) == ()


def test_a_live_one_has_none():
    assert _subtitles(is_live=True, subtitles={"en": _formats()}) == ()


def test_a_link_played_as_it_is_has_none():
    assert DirectResolver("https://cdn/video.mp4").subtitles == ()


def test_with_what_the_site_wants_them_fetched_with():
    formats = [
        {
            "ext": "vtt",
            "url": "https://cdn/en.vtt",
            "http_headers": {"Referer": "https://site/"},
        }
    ]

    (subtitle,) = _subtitles(subtitles={"en": formats})

    assert subtitle.headers == {"Referer": "https://site/"}
