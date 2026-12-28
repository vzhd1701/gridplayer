"""What Streamlink says of a link, as the streams the app plays."""

from types import SimpleNamespace

import pytest
from streamlink import NoPluginError, PluginError, Streamlink
from streamlink.stream.hls import HLSStream, MuxedHLSStream
from streamlink.stream.http import HTTPStream

from gridplayer.utils.url_resolve import resolver_streamlink
from gridplayer.utils.url_resolve.resolver_streamlink import StreamlinkResolver
from gridplayer.utils.url_resolve.static import NoResolverPlugin, ResolverFailed

URL = "https://site.example/watch"


class _Plugin:
    """A site's, giving what a test says."""

    module = "asite"

    def __init__(self, streams=None, title=None):
        self._streams = streams
        self._title = title
        self.asked_for = None

    def get_title(self):
        return self._title

    def streams(self, stream_types):
        self.asked_for = stream_types
        if isinstance(self._streams, Exception):
            raise self._streams
        return self._streams


@pytest.fixture
def session():
    return Streamlink()


@pytest.fixture
def live(monkeypatch):
    """What is asked whether it is live, and the answer to give."""

    live = SimpleNamespace(asked=[], says=False)

    for kind in ("hls", "http"):

        def is_live(url, _session, kind=kind):
            live.asked.append((kind, url))
            return live.says

        monkeypatch.setattr(resolver_streamlink, f"is_{kind}_live_stream", is_live)

    return live


def _resolver(plugin, headers=None):
    resolver = StreamlinkResolver(URL, headers=headers)
    resolver._plugin = plugin
    return resolver


def _hls(session, name, multivariant=None):
    stream = HLSStream(session, f"https://cdn.example/{name}.m3u8")
    stream.multivariant = multivariant
    return stream


def _http(session, name):
    return HTTPStream(session, f"https://cdn.example/{name}.mp4")


def _muxed(session, video, *audio):
    urls = [f"https://cdn.example/{name}.m3u8" for name in (video, *audio)]
    return MuxedHLSStream(session, urls[0], urls[1:])


def test_each_size_is_a_stream_and_best_and_worst_none(session, live):
    low, high = _http(session, "low"), _http(session, "high")
    plugin = _Plugin({"360p": low, "720p": high, "worst": low, "best": high})

    streams = _resolver(plugin).streams

    assert [
        (name, stream.url, stream.protocol) for name, stream in streams.items()
    ] == [
        ("360p", low.url, "http"),
        ("720p", high.url, "http"),
    ]
    assert streams["720p"].session.service == "streamlink-asite"


def test_the_headers_a_list_gives_go_with_each(session, live):
    plugin = _Plugin({"720p": _http(session, "a")})

    stream = _resolver(plugin, headers={"Referer": "https://portal.example/"}).streams[
        "720p"
    ]

    assert stream.session.session_headers["Referer"] == "https://portal.example/"


def test_sound_alone_is_told_from_a_video(session, live):
    plugin = _Plugin({"audio_only": _hls(session, "a"), "720p": _hls(session, "v")})

    streams = _resolver(plugin).streams

    assert {name: stream.is_audio_only for name, stream in streams.items()} == {
        "720p": False,
        "audio_only": True,
    }


def test_the_sound_apart_of_every_size_is_offered_once(session, live):
    plugin = _Plugin(
        {
            "360p": _muxed(session, "v360", "en", "de"),
            "720p": _muxed(session, "v720", "en", "de"),
        }
    )

    streams = _resolver(plugin).streams

    assert list(streams) == ["360p", "720p", "Audio Only 0", "Audio Only 1"]
    assert streams["720p"].url == "https://cdn.example/v720.m3u8"
    assert [track.url for _, track in streams["720p"].audio_tracks.items()] == [
        "https://cdn.example/en.m3u8",
        "https://cdn.example/de.m3u8",
    ]
    assert streams["Audio Only 1"].is_audio_only


def test_the_language_is_the_one_the_playlist_says(session, live):
    said = SimpleNamespace(
        media=[
            SimpleNamespace(uri=None, language="fr", default=True),
            SimpleNamespace(
                uri="https://cdn.example/a.m3u8", language="es", default=True
            ),
        ]
    )
    plugin = _Plugin(
        {"audio_es": _hls(session, "a", said), "audio_xx": _hls(session, "b", said)}
    )

    streams = _resolver(plugin).streams

    assert (streams["audio_es"].language, streams["audio_es"].is_original_language) == (
        "es",
        True,
    )
    assert (streams["audio_xx"].language, streams["audio_xx"].is_original_language) == (
        None,
        False,
    )


@pytest.mark.parametrize(
    ("is_live", "is_via_streamlink", "protocol"),
    [
        (True, True, "hls"),
        (True, False, "hls_proxy"),
        (False, True, "hls_proxy"),
    ],
)
def test_only_a_live_one_goes_through_streamlink_when_set_so(
    session, live, settings, is_live, is_via_streamlink, protocol
):
    settings.set("streaming/hls_via_streamlink", is_via_streamlink)
    live.says = is_live

    streams = _resolver(_Plugin({"720p": _hls(session, "v")})).streams

    assert streams["720p"].protocol == protocol


@pytest.mark.parametrize(
    ("make", "asked"),
    [
        (lambda session: _hls(session, "v"), ("hls", "https://cdn.example/v.m3u8")),
        (
            lambda session: _muxed(session, "v", "en"),
            ("hls", "https://cdn.example/v.m3u8"),
        ),
        (lambda session: _http(session, "v"), ("http", "https://cdn.example/v.mp4")),
    ],
)
def test_whether_it_is_live_is_asked_of_its_best_once(session, live, make, asked):
    live.says = True
    resolver = _resolver(
        _Plugin({"360p": _http(session, "low"), "720p": make(session)})
    )

    assert resolver.is_live
    assert resolver.is_live
    assert live.asked == [asked]


def test_vimeo_is_not_asked_for_its_muxed_streams(session, live):
    plugin = _Plugin({"720p": _http(session, "v")})

    assert _resolver(plugin).streams
    assert "hls-multi" in plugin.asked_for

    plugin.module = "vimeo"

    assert _resolver(plugin).streams
    assert "hls-multi" not in plugin.asked_for


@pytest.mark.parametrize(("title", "shown"), [("A video", "A video"), (None, URL)])
def test_the_title_or_the_link_with_none(title, shown):
    assert _resolver(_Plugin(title=title)).title == shown


@pytest.mark.parametrize("nothing", [{}, None])
def test_nothing_found_leaves_it_to_another(nothing):
    with pytest.raises(NoResolverPlugin):
        _ = _resolver(_Plugin(nothing)).streams


def test_a_plugin_that_fails_fails_the_link():
    with pytest.raises(ResolverFailed):
        _ = _resolver(_Plugin(PluginError("gone"))).streams


def test_a_site_it_does_not_know_is_left_to_another(mocker):
    mocker.patch.object(Streamlink, "resolve_url", side_effect=NoPluginError)

    assert not StreamlinkResolver.is_able_to_handle(URL)
    with pytest.raises(NoResolverPlugin):
        _ = StreamlinkResolver(URL).title


def test_a_site_it_knows_is_its_own(mocker):
    plugin = mocker.Mock()
    mocker.patch.object(
        Streamlink, "resolve_url", return_value=("asite", plugin, f"{URL}/real")
    )
    resolver = StreamlinkResolver(URL)

    assert StreamlinkResolver.is_able_to_handle(URL)
    assert resolver._plugin is plugin.return_value
    plugin.assert_called_once_with(resolver._session, f"{URL}/real")
