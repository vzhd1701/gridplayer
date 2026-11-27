"""Which links a resolver pattern picks, and the examples shown for them."""

import pytest

from gridplayer.models.resolver_patterns import (
    ResolverPattern,
    ResolverPatterns,
    ResolverPatternType,
    anchored_regex,
    regex_error,
)
from gridplayer.params.static import URLResolver
from gridplayer.widgets.resolver_patterns_list import (
    pattern_examples,
    pattern_examples_html,
)

HOST = ResolverPatternType.WILDCARD_HOST
URL = ResolverPatternType.WILDCARD_URL
REGEX = ResolverPatternType.REGEX

YOUTUBE = "https://youtube.com/watch?v=1"
YOUTUBE_WWW = "https://www.youtube.com/watch?v=1"
YOUTUBE_LIVE = "https://www.youtube.com/live/abc"
YOUTUBE_SHORT = "https://youtube.com/shorts/abc"
TWITCH_VOD = "https://www.twitch.tv/videos/123"
TWITCH_CHANNEL = "https://twitch.tv/someone"
M3U8 = "https://cdn.example.com/live/index.m3u8?token=1"
OTHER = "https://example.com/youtube.com/live/"

# what each example in the box is said to match, and links it must not
EXAMPLE_LINKS = {
    "youtube.com": ([YOUTUBE], [YOUTUBE_WWW, OTHER]),
    "*.youtube.com": ([YOUTUBE, YOUTUBE_WWW, YOUTUBE_LIVE], [OTHER]),
    "**.youtube.com": ([YOUTUBE_WWW], [YOUTUBE, OTHER]),
    "*youtube.com/live/*": ([YOUTUBE_LIVE], [YOUTUBE_WWW, YOUTUBE_SHORT]),
    "*.m3u8*": ([M3U8], [YOUTUBE]),
    r"youtube\.com/(live|shorts)/": (
        [YOUTUBE_LIVE, YOUTUBE_SHORT],
        [YOUTUBE_WWW],
    ),
    r"^https?://(www\.)?twitch\.tv/videos/\d+": ([TWITCH_VOD], [TWITCH_CHANNEL]),
}


def _matches(pattern_type, pattern, url):
    return ResolverPattern(
        pattern=pattern, pattern_type=pattern_type, resolver=URLResolver.YT_DLP
    ).is_match(url)


def _examples():
    return [
        (pattern_type, pattern)
        for pattern_type, _, examples in pattern_examples()
        for pattern, _ in examples
    ]


@pytest.mark.parametrize(("pattern_type", "pattern"), _examples())
def test_an_example_matches_what_it_says(pattern_type, pattern):
    matched, missed = EXAMPLE_LINKS[pattern]

    assert [url for url in matched if not _matches(pattern_type, pattern, url)] == []
    assert [url for url in missed if _matches(pattern_type, pattern, url)] == []


def test_every_example_is_tried():
    assert {pattern for _, pattern in _examples()} == set(EXAMPLE_LINKS)


def test_the_examples_link_to_regex101():
    assert '<a href="https://regex101.com/">' in pattern_examples_html()


def test_the_examples_keep_their_patterns_as_written():
    html = pattern_examples_html()

    assert r"<code>^https?://(www\.)?twitch\.tv/videos/\d+</code>" in html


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
        # flags in groups of their own: all of them before the ^
        ("(?i)(?s)youtube", "(?i)(?s)^youtube"),
        # verbose: the group closed past the comment the pattern ends with
        ("(?x)a|b  # c", "(?x)^(?:a|b  # c\n)"),
        ("", ""),
    ],
)
def test_a_regex_saved_before_is_anchored(saved, now):
    assert anchored_regex(saved) == now


@pytest.mark.parametrize(
    "saved", ["(?i)(?s)youtube", "(?x)a|b  # c", "(?x) you tube  # c", "(?im)a|b"]
)
def test_an_anchored_regex_still_works(saved):
    assert regex_error(anchored_regex(saved)) is None


def test_a_regex_the_caret_would_break_is_kept(monkeypatch):
    """Should there be a pattern the ^ breaks that isn't thought of."""

    from gridplayer.models import resolver_patterns

    monkeypatch.setattr(
        resolver_patterns, "regex_error", lambda p: "broken" if "^" in p else None
    )

    assert anchored_regex("youtube") == "youtube"


@pytest.mark.parametrize(
    ("saved", "url"),
    [
        ("youtube", "https://youtube.com"),
        ("https|youtube", "https://youtube.com"),
        ("youtube|https", "https://youtube.com"),
        ("(?i)HTTPS", "https://youtube.com"),
        (r"https://(www\.)?youtube", "https://youtube.com"),
        ("(?i)(?s)YOUTUBE", "youtube.com"),
        ("(?i)(?s)YOUTUBE", "https://youtube.com"),
        ("(?x)x|htt  # c", "https://youtube.com"),
        ("(?x)x|you  # c", "https://youtube.com"),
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


@pytest.mark.parametrize("pattern", ["a{4294967296}", "(" * 2000 + ")" * 2000])
def test_a_regex_too_big_to_compile_is_broken_not_a_crash(pattern):
    assert regex_error(pattern)
    assert not _matches(REGEX, pattern, YOUTUBE_WWW)
    assert anchored_regex(pattern)
