"""Fetching a site's subtitles into files the players read."""

import os
import shutil
import threading
import time

import pytest
from PyQt6.QtWidgets import QApplication

from gridplayer.models.site_subtitle import SiteSubtitle, SiteSubtitleKind
from gridplayer.models.stream import HashableDict
from gridplayer.utils.held_file import HeldFile
from gridplayer.utils.net.network import HTTPStatusError
from gridplayer.utils.video import site_subtitles
from gridplayer.utils.video.site_subtitles import (
    SiteSubtitleFetcher,
    SubtitleFetchError,
    SubtitleRequest,
    fetch_subtitle,
    in_two_line_blocks,
)

PAGE = "https://www.youtube.com/watch?v=1"

OWN = SiteSubtitle("en", SiteSubtitleKind.OWN, "https://site/en.srt", "srt")
AUTO = SiteSubtitle("en", SiteSubtitleKind.AUTO, "https://site/asr.srt", "srt")

SRT = b"1\n00:00:01,000 --> 00:00:02,000\nHello\n\n"


def _srt(*cues):
    return "".join(
        f"{n}\n{start} --> {end}\n{text}\n\n"
        for n, (start, end, text) in enumerate(cues, start=1)
    ).encode()


@pytest.fixture(autouse=True)
def _own_run_folder(monkeypatch):
    # each test's cache is a folder of its own, see conftest
    monkeypatch.setattr(site_subtitles, "_run_dir", None)
    monkeypatch.setattr(site_subtitles, "_run_lock", None)


@pytest.fixture
def answers(monkeypatch):
    """What each link answers with: data, or what it raises."""

    class _Answers(dict):
        # what the last link was fetched with
        headers = None

    answers = _Answers()

    def download(url, headers):
        answers.headers = headers

        answer = answers[url]

        if isinstance(answer, Exception):
            raise answer

        return answer

    monkeypatch.setattr(site_subtitles, "_download", download)

    return answers


class TestFetch:
    def test_into_a_file_named_after_the_language(self, answers):
        answers[OWN.url] = SRT

        path = fetch_subtitle(SubtitleRequest(PAGE, OWN))

        assert path.read_bytes() == SRT
        assert path.name.endswith(".en.srt")

    def test_the_same_video_and_language_is_the_same_file(self, answers):
        answers[OWN.url] = SRT
        answers["https://site/en-renewed.srt"] = SRT

        renewed = SiteSubtitle(
            "en", SiteSubtitleKind.OWN, "https://site/en-renewed.srt", "srt"
        )

        first = fetch_subtitle(SubtitleRequest(PAGE, OWN))
        again = fetch_subtitle(SubtitleRequest(PAGE, renewed))

        assert first == again

    def test_another_kind_or_video_is_another_file(self, answers):
        answers[OWN.url] = SRT
        answers[AUTO.url] = SRT

        paths = {
            fetch_subtitle(SubtitleRequest(PAGE, OWN)),
            fetch_subtitle(SubtitleRequest(PAGE, AUTO)),
            fetch_subtitle(SubtitleRequest("https://www.youtube.com/watch?v=2", OWN)),
        }

        assert len(paths) == 3

    def test_a_link_run_out_is_looked_up_again_once(self, answers, monkeypatch):
        fresh = SiteSubtitle(
            "en", SiteSubtitleKind.OWN, "https://site/fresh.srt", "srt"
        )
        answers[OWN.url] = HTTPStatusError(403)
        answers[fresh.url] = SRT

        looked_up = []

        def looked_up_again(url, headers):
            looked_up.append((url, headers))
            return (AUTO, fresh)

        monkeypatch.setattr(site_subtitles, "_looked_up_again", looked_up_again)

        path = fetch_subtitle(SubtitleRequest(PAGE, OWN, headers={"Referer": "x"}))

        assert path.read_bytes() == SRT
        assert looked_up == [(PAGE, {"Referer": "x"})]

    def test_gone_from_the_video_looked_up_again_is_an_error(
        self, answers, monkeypatch
    ):
        answers[OWN.url] = HTTPStatusError(403)

        monkeypatch.setattr(site_subtitles, "_looked_up_again", lambda url, headers: ())

        with pytest.raises(SubtitleFetchError):
            fetch_subtitle(SubtitleRequest(PAGE, OWN))

    def test_one_looked_up_again_in_another_format_is_an_error(
        self, answers, monkeypatch
    ):
        """Its file is named by its format, which the cell looks for it by."""

        answers[OWN.url] = HTTPStatusError(403)
        as_vtt = SiteSubtitle("en", SiteSubtitleKind.OWN, "https://site/en.vtt", "vtt")
        answers[as_vtt.url] = b"WEBVTT\n"

        monkeypatch.setattr(
            site_subtitles, "_looked_up_again", lambda url, headers: (as_vtt,)
        )

        with pytest.raises(SubtitleFetchError):
            fetch_subtitle(SubtitleRequest(PAGE, OWN))

    def test_with_the_videos_headers_and_what_the_site_asks_for(self, answers):
        asks = SiteSubtitle(
            "en",
            SiteSubtitleKind.OWN,
            OWN.url,
            "srt",
            headers=HashableDict({"Referer": "https://site/", "X-Site": "1"}),
        )
        answers[OWN.url] = SRT

        fetch_subtitle(
            SubtitleRequest(PAGE, asks, headers={"Referer": "list", "Cookie": "c"})
        )

        assert answers.headers == {
            "Referer": "https://site/",
            "X-Site": "1",
            "Cookie": "c",
        }

    def test_a_folder_gone_is_made_again(self, answers):
        answers[OWN.url] = SRT
        first = fetch_subtitle(SubtitleRequest(PAGE, OWN))

        # taken away as a cleaner could on Linux; Windows keeps a folder
        # whose lock is held
        site_subtitles._run_lock.let_go()
        shutil.rmtree(first.parent)

        assert fetch_subtitle(SubtitleRequest(PAGE, OWN)).read_bytes() == SRT

    @pytest.mark.parametrize(
        "kind", [SiteSubtitleKind.AUTO, SiteSubtitleKind.TRANSLATED]
    )
    def test_automatic_captions_come_in_two_line_blocks(self, answers, kind):
        auto = SiteSubtitle("en", kind, AUTO.url, "srt")
        answers[AUTO.url] = _srt(
            ("00:00:01,000", "00:00:04,000", "one"),
            ("00:00:02,000", "00:00:05,000", "two"),
            ("00:00:04,000", "00:00:07,000", "three"),
        )

        path = fetch_subtitle(SubtitleRequest(PAGE, auto))

        assert path.read_text(encoding="utf-8").count("-->") == 2

    def test_the_sites_own_are_left_as_they_are(self, answers):
        rolling = _srt(
            ("00:00:01,000", "00:00:04,000", "one"),
            ("00:00:02,000", "00:00:05,000", "two"),
        )
        answers[OWN.url] = rolling

        assert fetch_subtitle(SubtitleRequest(PAGE, OWN)).read_bytes() == rolling


class TestTwoLineBlocks:
    def test_two_at_a_time_until_the_next_two(self):
        blocks = in_two_line_blocks(
            _srt(
                ("00:00:01,000", "00:00:04,000", "one"),
                ("00:00:02,000", "00:00:06,000", "two"),
                ("00:00:04,000", "00:00:08,000", "three"),
                ("00:00:06,000", "00:00:09,500", "four"),
            )
        )

        assert blocks == _srt(
            ("00:00:01,000", "00:00:04,000", "one\ntwo"),
            ("00:00:04,000", "00:00:09,500", "three\nfour"),
        )

    def test_a_line_before_a_pause_alone_and_gone_when_it_was(self):
        blocks = in_two_line_blocks(
            _srt(
                ("00:00:01,000", "00:00:04,000", "one"),
                ("00:00:02,000", "00:00:05,000", "two"),
                ("00:00:04,000", "00:00:06,000", "three"),
                ("00:00:20,000", "00:00:23,000", "four"),
                ("00:00:21,000", "00:00:24,000", "five"),
            )
        )

        assert blocks == _srt(
            ("00:00:01,000", "00:00:04,000", "one\ntwo"),
            ("00:00:04,000", "00:00:06,000", "three"),
            ("00:00:20,000", "00:00:24,000", "four\nfive"),
        )

    def test_lines_that_dont_overlap_are_left_as_they_are(self):
        plain = _srt(
            ("00:00:01,000", "00:00:02,000", "one"),
            ("00:00:02,500", "00:00:04,000", "two"),
            ("00:00:04,500", "00:00:06,000", "three"),
        )

        assert in_two_line_blocks(plain) == plain

    def test_not_srt_is_left_as_it_is(self):
        assert in_two_line_blocks(b"<html>no</html>") == b"<html>no</html>"


def _wait_for(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        QApplication.processEvents()
        if predicate():
            return True
        time.sleep(0.005)
    return False


class TestFetcher:
    @pytest.fixture
    def gated(self, monkeypatch):
        """Fetches that wait to be let through, counted."""

        gate = threading.Event()
        fetches = []

        def fetch(request):
            fetches.append(request.key)
            gate.wait(5)

            if request.subtitle.url.endswith("broken"):
                raise SubtitleFetchError("HTTP 429")

            path = site_subtitles._path_of(request)
            path.write_bytes(SRT)
            return path

        monkeypatch.setattr(site_subtitles, "fetch_subtitle", fetch)

        gate.fetches = fetches
        return gate

    @pytest.fixture
    def fetcher(self):
        fetcher = SiteSubtitleFetcher()
        fetcher.answers = []
        fetcher.fetched.connect(lambda key, path: fetcher.answers.append((key, path)))
        return fetcher

    def test_the_file_comes_later(self, fetcher, gated):
        request = SubtitleRequest(PAGE, OWN)

        assert fetcher.fetch(request) is None

        gated.set()
        assert _wait_for(lambda: fetcher.answers)

        ((key, path),) = fetcher.answers
        assert key == request.key
        assert path.read_bytes() == SRT

    def test_then_it_is_there_at_once(self, fetcher, gated):
        request = SubtitleRequest(PAGE, OWN)
        gated.set()
        fetcher.fetch(request)
        _wait_for(lambda: fetcher.answers)

        assert fetcher.fetch(request) == fetcher.answers[0][1]
        assert fetcher.path_of(request) == fetcher.answers[0][1]

    def test_one_on_its_way_is_not_fetched_twice(self, fetcher, gated):
        request = SubtitleRequest(PAGE, OWN)

        fetcher.fetch(request)
        fetcher.fetch(SubtitleRequest(PAGE, OWN))

        gated.set()
        _wait_for(lambda: fetcher.answers)
        QApplication.processEvents()

        assert gated.fetches == [request.key]

    def test_one_at_a_time(self, fetcher, gated):
        fetcher.fetch(SubtitleRequest(PAGE, OWN))
        fetcher.fetch(SubtitleRequest(PAGE, AUTO))

        _wait_for(lambda: gated.fetches, timeout=1)
        time.sleep(0.05)

        assert len(gated.fetches) == 1

        gated.set()
        assert _wait_for(lambda: len(fetcher.answers) == 2)

    def test_one_that_fails_is_none_and_not_asked_again_for_a_while(
        self, fetcher, gated
    ):
        broken = SiteSubtitle(
            "de", SiteSubtitleKind.TRANSLATED, "https://broken", "srt"
        )
        request = SubtitleRequest(PAGE, broken)
        gated.set()

        fetcher.fetch(request)
        _wait_for(lambda: fetcher.answers)

        assert fetcher.answers == [(request.key, None)]

        # answered as it was, without asking the site
        assert fetcher.fetch(request) is None
        assert _wait_for(lambda: len(fetcher.answers) == 2)
        assert fetcher.answers[1] == (request.key, None)
        assert len(gated.fetches) == 1

    def test_then_asked_again(self, fetcher, gated, monkeypatch):
        broken = SiteSubtitle(
            "de", SiteSubtitleKind.TRANSLATED, "https://broken", "srt"
        )
        request = SubtitleRequest(PAGE, broken)
        gated.set()

        fetcher.fetch(request)
        _wait_for(lambda: fetcher.answers)

        monkeypatch.setattr(site_subtitles, "FAILED_AGAIN_AFTER_SEC", 0)

        fetcher.fetch(request)
        assert _wait_for(lambda: len(fetcher.answers) == 2)
        assert len(gated.fetches) == 2


def test_a_folder_a_run_left_a_day_ago_goes(tmp_path, monkeypatch):
    root = tmp_path / "cache" / site_subtitles.SUBTITLES_DIR
    old = root / "old-run"
    recent = root / "other-run"
    old.mkdir(parents=True)
    recent.mkdir()
    day_ago = time.time() - site_subtitles.STALE_AFTER_SEC - 60
    os.utime(old, (day_ago, day_ago))

    folder = site_subtitles._folder()

    assert folder.parent == root
    assert not old.exists()
    assert recent.exists()


def test_a_folder_of_a_run_still_going_stays_however_old(tmp_path):
    root = tmp_path / "cache" / site_subtitles.SUBTITLES_DIR
    going = root / "going-run"
    going.mkdir(parents=True)
    # another copy of the app, open for over a day with nothing fetched
    held = HeldFile(going / site_subtitles.RUN_LOCK)
    assert held.try_hold()
    day_ago = time.time() - site_subtitles.STALE_AFTER_SEC - 60
    os.utime(going, (day_ago, day_ago))

    try:
        site_subtitles._folder()

        assert going.exists()
    finally:
        held.let_go()


def test_a_run_holds_its_folder_from_the_start(tmp_path):
    folder = site_subtitles._folder()

    other = HeldFile(folder / site_subtitles.RUN_LOCK)

    assert not other.try_hold()


def test_the_cache_neither_counts_nor_clears_them(tmp_path):
    from gridplayer.utils import cache

    folder = site_subtitles._folder()
    kept = folder / "abc.en.srt"
    kept.write_bytes(SRT)

    assert cache.kept_bytes() == 0

    cache.clear()

    assert kept.read_bytes() == SRT
