import contextlib
import itertools
import re
from collections.abc import Iterable

from streamlink import Streamlink
from streamlink.stream.http import HTTPStream

from gridplayer.utils.net.network import configure_session
from gridplayer.utils.stream_proxy.mp4 import is_fragmented
from gridplayer.utils.url_resolve.static import BadURLException

MANIFEST_HEAD = 4096
FILE_HEAD = 64 * 1024


def _session_for(
    session: Streamlink | None,
    session_headers: dict[str, str] | None,
) -> Streamlink:
    """A session to probe with, made here when the caller brought none.

    One the caller brought comes from a resolver and carries its
    cookies already; one made here has to be given them.
    """

    if session is not None:
        return session

    session = Streamlink()

    configure_session(session)

    # last, because a format's own headers are the last word: a site
    # signs an address for the user agent that asked it for one, and a
    # shared default is only ever a default
    if session_headers:
        session.http.headers.update(session_headers)

    return session


def is_hls_live_stream(
    url: str,
    session: Streamlink | None = None,
    session_headers: dict[str, str] | None = None,
) -> bool:
    session = _session_for(session, session_headers)

    http_stream = HTTPStream(session, url, buffered=False)
    with contextlib.closing(http_stream.open()) as stream:
        lines = (line.decode("utf-8") for line in stream)

        first_lines = 20
        playlist_header = "".join(itertools.islice(lines, first_lines))

        if "#EXT-X-TWITCH-LIVE-SEQUENCE" in playlist_header:
            return True

        if "#EXT-X-PLAYLIST-TYPE:VOD" in playlist_header:
            return False

        if re.search("#EXT-X-MEDIA-SEQUENCE:0$", playlist_header, re.M):
            return False

        if not re.search(r"#EXT-X-MEDIA-SEQUENCE:[\d.]+$", playlist_header, re.M):
            return False

        # A window that has moved past its first segment is what a live
        # playlist looks like, but some hosts number a finished video from
        # one. Only the end of the playlist tells them apart, since a
        # finished one says so in its last line.
        return not _has_endlist(itertools.chain(playlist_header.splitlines(), lines))


def _has_endlist(lines: Iterable[str]) -> bool:
    return any(line.strip() == "#EXT-X-ENDLIST" for line in lines)


def is_dash_live_stream(
    url: str,
    session: Streamlink | None = None,
    session_headers: dict[str, str] | None = None,
) -> bool:
    """A DASH manifest is live when it declares itself dynamic."""

    session = _session_for(session, session_headers)

    manifest = session.http.get(url).text

    return bool(re.search(r'\btype\s*=\s*"dynamic"', manifest[:MANIFEST_HEAD]))


def is_fragmented_stream(
    url: str,
    session: Streamlink | None = None,
    session_headers: dict[str, str] | None = None,
) -> bool:
    """Whether a plain file is fragmented, and so can be cut into segments."""

    session = _session_for(session, session_headers)

    with session.http.get(
        url, headers={"Range": f"bytes=0-{FILE_HEAD - 1}"}, stream=True
    ) as response:
        return is_fragmented(next(response.iter_content(FILE_HEAD), b""))


def is_http_live_stream(
    url: str,
    session: Streamlink | None = None,
    session_headers: dict[str, str] | None = None,
) -> bool:
    """if there is a content-length header, it not a stream"""

    session = _session_for(session, session_headers)

    # not using HEAD because some servers will return bad code
    with session.http.request("GET", url, stream=True) as response:
        if "text/html" in response.headers.get("Content-Type", ""):
            raise BadURLException(f"URL returned html page {url}")
        size = int(response.headers.get("Content-Length", 0))

    return size == 0
