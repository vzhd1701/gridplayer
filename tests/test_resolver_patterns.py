"""Which links a resolver pattern picks."""

import pytest

from gridplayer.models.resolver_patterns import (
    ResolverPattern,
    ResolverPatterns,
    ResolverPatternType,
    anchored_regex,
)
from gridplayer.params.static import URLResolver

HOST = ResolverPatternType.WILDCARD_HOST
URL = ResolverPatternType.WILDCARD_URL
REGEX = ResolverPatternType.REGEX

YOUTUBE = "https://youtube.com/watch?v=1"
YOUTUBE_WWW = "https://www.youtube.com/watch?v=1"


def _matches(pattern_type, pattern, url):
    return ResolverPattern(
        pattern=pattern, pattern_type=pattern_type, resolver=URLResolver.YT_DLP
    ).is_match(url)


class TestCase:
    """A wildcard doesn't mind it: fnmatch did on Windows only. A regex
    does, unless it says otherwise."""

    def test_host(self):
        assert _matches(HOST, "*.YouTube.com", YOUTUBE_WWW)

    def test_url(self):
        assert _matches(URL, "*YouTube.com/*", YOUTUBE_WWW)
        assert _matches(URL, "*youtube.com/*", "https://WWW.YOUTUBE.COM/watch")

    def test_regex(self):
        assert not _matches(REGEX, r"YouTube\.com", YOUTUBE_WWW)
        assert _matches(REGEX, r"(?i)YouTube\.com", YOUTUBE_WWW)


class TestRegex:
    def test_matches_anywhere_in_the_link(self):
        assert _matches(REGEX, "youtube", YOUTUBE_WWW)

    def test_a_caret_ties_it_to_the_start(self):
        assert not _matches(REGEX, "^youtube", YOUTUBE_WWW)

    def test_a_broken_one_matches_nothing(self):
        assert not _matches(REGEX, "(bad", YOUTUBE_WWW)

    def test_a_broken_one_lets_the_next_pattern_be_tried(self):
        patterns = ResolverPatterns(
            [
                ResolverPattern(
                    pattern="(bad", pattern_type=REGEX, resolver=URLResolver.DIRECT
                ),
                ResolverPattern(
                    pattern="*.youtube.com",
                    pattern_type=HOST,
                    resolver=URLResolver.YT_DLP,
                ),
            ]
        )

        assert patterns.get_resolver(YOUTUBE_WWW) is URLResolver.YT_DLP

    def test_a_broken_one_says_why(self):
        pattern = ResolverPattern(
            pattern="(bad", pattern_type=REGEX, resolver=URLResolver.DIRECT
        )

        assert "missing )" in pattern.error

    def test_a_broken_one_is_only_broken_as_a_regex(self):
        pattern = ResolverPattern(
            pattern="(bad", pattern_type=URL, resolver=URLResolver.DIRECT
        )

        assert pattern.error is None


@pytest.mark.parametrize("url", ["magnet:?xt=urn:btih:abc", "about:blank"])
def test_a_link_with_no_host_matches_no_host_wildcard(url):
    assert not _matches(HOST, "*.example.com", url)
    assert not _matches(HOST, "*", url)


@pytest.mark.parametrize(
    ("saved", "now"),
    [
        ("youtube", "^youtube"),
        ("^youtube", "^youtube"),
        ("a|b", "^(?:a|b)"),
        ("^a|b", "^(?:^a|b)"),
        ("(?i)youtube", "(?i)^youtube"),
        ("(?i)a|b", "(?i)^(?:a|b)"),
        ("", ""),
    ],
)
def test_a_regex_saved_before_is_anchored(saved, now):
    assert anchored_regex(saved) == now


@pytest.mark.parametrize(
    ("saved", "url"),
    [
        ("youtube", "https://youtube.com"),
        ("https|youtube", "https://youtube.com"),
        ("youtube|https", "https://youtube.com"),
        ("(?i)HTTPS", "https://youtube.com"),
        (r"https://(www\.)?youtube", "https://youtube.com"),
    ],
)
def test_an_anchored_regex_searched_matches_as_it_did(saved, url):
    import re

    was = re.match(saved, url) is not None

    assert (re.search(anchored_regex(saved), url) is not None) is was


def test_only_regexes_are_anchored():
    patterns = ResolverPatterns(
        [
            ResolverPattern(
                pattern="x", pattern_type=REGEX, resolver=URLResolver.DIRECT
            ),
            ResolverPattern(pattern="x", pattern_type=URL, resolver=URLResolver.DIRECT),
        ]
    )

    assert [p.pattern for p in patterns.anchored()] == ["^x", "x"]


def test_a_broken_link_matches_no_host_wildcard():
    assert not _matches(HOST, "*", "http://[foo/video.mp4")


def test_a_broken_regex_is_logged_once(caplog):
    for _ in range(3):
        _matches(REGEX, "(once", YOUTUBE_WWW)

    assert len([r for r in caplog.records if "(once" in r.getMessage()]) == 1
