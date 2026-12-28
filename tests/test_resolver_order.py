"""The resolvers tried on a link in turn, each asked whether it takes the
link only once those before it could not read it; the one the settings say
to try first at the head; and the registry they come from."""

import pytest

from gridplayer.models.resolver_patterns import (
    ResolverPattern,
    ResolverPatterns,
    ResolverPatternType,
)
from gridplayer.params.static import URLResolver
from gridplayer.utils.url_resolve import resolvers as registry
from gridplayer.utils.url_resolve import url_resolve
from gridplayer.utils.url_resolve.static import NoResolverPlugin
from tests.support.fake_settings import FakeSettings

URL = "http://cdn.example/live/master.m3u8"


def _resolver(asked, name, takes=True, result=None, alone=False):
    class _Resolver:
        def __init__(self, url, headers=None, progress=None): ...

        @staticmethod
        def is_only_one_for(url):
            return alone

        @staticmethod
        def is_able_to_handle(url):
            asked.append(name)
            return takes

        def resolve(self):
            if result is None:
                raise NoResolverPlugin
            return result

    return _Resolver


@pytest.fixture
def resolvers(mocker):
    def given(*made):
        mocker.patch.object(
            url_resolve,
            "_get_resolvers",
            return_value=dict(zip((URLResolver.STREAMLINK, URLResolver.YT_DLP), made)),
        )

    return given


def test_one_after_the_first_reads_the_link_is_not_asked(resolvers):
    asked = []
    resolvers(
        _resolver(asked, "first", result="resolved"),
        _resolver(asked, "second", result="other"),
    )

    assert url_resolve.resolve_url(URL) == "resolved"
    assert asked == ["first"]


def test_the_next_is_asked_once_the_first_cannot_read_it(resolvers):
    asked = []
    resolvers(
        _resolver(asked, "first"),
        _resolver(asked, "second", result="resolved"),
    )

    assert url_resolve.resolve_url(URL) == "resolved"
    assert asked == ["first", "second"]


def test_one_that_does_not_take_the_link_is_passed_over(resolvers):
    asked = []
    tried = []
    first = _resolver(asked, "first", takes=False, result="never")
    first.resolve = lambda self: tried.append("first")
    resolvers(first, _resolver(asked, "second", result="resolved"))

    assert url_resolve.resolve_url(URL) == "resolved"
    assert asked == ["first", "second"]
    assert tried == []


def test_one_with_the_link_for_its_own_alone_is_the_only_one_tried(resolvers):
    asked = []
    resolvers(
        _resolver(asked, "first", result="other"),
        _resolver(asked, "second", alone=True, result="resolved"),
    )

    assert url_resolve.resolve_url(URL) == "resolved"
    assert asked == []


def test_youtube_links_are_yt_dlp_s_alone():
    youtube = "https://www.youtube.com/watch?v=qIP9kb_RPd4"

    picked = list(url_resolve._pick_resolvers(youtube))

    assert [resolver_id for resolver_id, _ in picked] == [URLResolver.YT_DLP]


@pytest.fixture
def values(monkeypatch):
    values = {
        "streaming/resolver_priority": URLResolver.STREAMLINK,
        "streaming/resolver_patterns": ResolverPatterns([]),
    }
    monkeypatch.setattr(url_resolve, "Settings", lambda: FakeSettings(values))
    return values


def _pattern(resolver):
    return ResolverPattern(
        pattern="cdn.example",
        pattern_type=ResolverPatternType.WILDCARD_HOST,
        resolver=resolver,
    )


def _order(url=URL):
    return list(url_resolve._get_resolvers(url))


def test_the_priority_one_first_then_the_registry_order(values):
    assert _order() == [URLResolver.STREAMLINK, URLResolver.YT_DLP, URLResolver.DIRECT]

    values["streaming/resolver_priority"] = URLResolver.DIRECT

    assert _order() == [URLResolver.DIRECT, URLResolver.STREAMLINK, URLResolver.YT_DLP]


def test_a_pattern_matching_the_link_comes_before_the_priority(values):
    values["streaming/resolver_patterns"] = ResolverPatterns(
        [_pattern(URLResolver.YT_DLP)]
    )

    assert _order()[0] == URLResolver.YT_DLP
    assert _order("http://other.example/")[0] == URLResolver.STREAMLINK


def test_one_not_registered_is_passed_over(values):
    values["streaming/resolver_patterns"] = ResolverPatterns([_pattern("gone")])
    assert _order()[0] == URLResolver.STREAMLINK

    values["streaming/resolver_priority"] = "gone"
    assert _order() == [URLResolver.STREAMLINK, URLResolver.YT_DLP, URLResolver.DIRECT]


def test_the_ids_are_the_strings_the_settings_have_always_stored():
    assert [resolver.id for resolver in registry.registered()] == [
        "streamlink",
        "yt_dlp",
        "direct",
    ]


def test_the_titles_and_which_are_named_while_tried():
    assert registry.titles() == {
        "streamlink": "Streamlink",
        "yt_dlp": "yt-dlp",
        "direct": "Direct",
    }
    assert url_resolve._name_of(URLResolver.YT_DLP) == "yt-dlp"
    # a link played as it is
    assert url_resolve._name_of(URLResolver.DIRECT) == ""
    assert url_resolve._name_of("gone") == ""


def test_an_id_is_registered_once():
    with pytest.raises(ValueError, match="registered already"):
        registry.register(
            URLResolver.DIRECT, lambda: NotImplemented, order=1, title=str
        )


def test_one_registered_is_tried_in_its_place(values, monkeypatch):
    monkeypatch.setattr(registry, "_registry", dict(registry._registry))
    registry.register(
        "extra", url_resolve.resolvers.get("direct").load, order=15, title=str
    )

    assert _order() == [
        URLResolver.STREAMLINK,
        "extra",
        URLResolver.YT_DLP,
        URLResolver.DIRECT,
    ]
