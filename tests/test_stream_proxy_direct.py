"""A plain file behind a login, relayed by the proxy.

libVLC has no option for a cookie -- its http access offers a referrer and
a user agent and nothing else -- so a URL that needs one cannot be handed
over. It is still a file once the proxy is in the way, so the byte ranges
a seek asks for have to survive the trip.
"""

from http import HTTPStatus
from http.server import ThreadingHTTPServer

import pytest
import requests

from gridplayer.utils.stream_proxy.server import ProxyRequestHandler, StreamProxyServer
from gridplayer.utils.url_resolve.resolver_base import DirectResolver
from tests.support.net import LOGIN, QuietHandler, url_of, wanted_range

BODY = bytes(range(256)) * 64


class VaultHandler(QuietHandler):
    """Stands in for a host that serves nobody who is not logged in."""

    def do_GET(self):
        self.server.seen.append(dict(self.headers))

        if self.headers.get("Cookie") != LOGIN:
            self.send(HTTPStatus.FORBIDDEN)
            return

        wanted = wanted_range(self.headers.get("Range"), len(BODY))

        if wanted is None:
            self.send(
                HTTPStatus.OK, BODY, Content_Type="video/mp4", Accept_Ranges="bytes"
            )
            return

        start, end = wanted

        self.send(
            HTTPStatus.PARTIAL_CONTENT,
            BODY[start : end + 1],
            Content_Type="video/mp4",
            Accept_Ranges="bytes",
            Content_Range=f"bytes {start}-{end}/{len(BODY)}",
        )


@pytest.fixture
def upstream(serving):
    server = ThreadingHTTPServer(("127.0.0.1", 0), VaultHandler)
    server.seen = []

    return serving(server)


@pytest.fixture
def proxy(serving):
    return serving(StreamProxyServer(("127.0.0.1", 0), ProxyRequestHandler))


def _relayed(upstream, proxy):
    """The URL VLC would be given for a file on the upstream host."""

    video = url_of(upstream, "/vault/video.mp4")
    stream = DirectResolver(video).streams["generic"]

    assert stream.protocol == "http"

    return proxy.add_stream(stream)


class TestTheRelay:
    def test_the_login_is_attached_on_the_way_out(self, local_login, upstream, proxy):
        """Without it the host answers 403, which is the whole problem."""

        response = requests.get(_relayed(upstream, proxy), timeout=5)

        assert response.status_code == 200
        assert response.content == BODY

    def test_a_seek_gets_the_bytes_it_asked_for(self, local_login, upstream, proxy):
        """VLC seeks with a Range, and gets nowhere if the relay eats it."""

        response = requests.get(
            _relayed(upstream, proxy), headers={"Range": "bytes=100-199"}, timeout=5
        )

        assert response.status_code == 206
        assert response.content == BODY[100:200]
        assert response.headers["Content-Range"] == f"bytes 100-199/{len(BODY)}"

    def test_what_vlc_sends_is_not_overwritten_by_the_login(
        self, local_login, upstream, proxy
    ):
        """One request, carrying both the cookie and what was asked for."""

        requests.get(
            _relayed(upstream, proxy), headers={"Range": "bytes=0-9"}, timeout=5
        )

        sent = upstream.seen[-1]

        assert sent["Cookie"] == LOGIN
        assert sent["Range"] == "bytes=0-9"
