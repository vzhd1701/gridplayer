import dataclasses
import logging
import re
import threading
import time
from collections.abc import Iterator
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from functools import partial
from itertools import chain
from types import TracebackType
from typing import TYPE_CHECKING, Any, Protocol
from urllib.parse import urljoin, urlparse
from xml.etree import ElementTree as ET

from requests import Response
from streamlink import StreamError, Streamlink
from streamlink.stream.hls import M3U8, HLSStream, Key, parse_m3u8
from streamlink.stream.http import HTTPStream
from streamlink.stream.wrappers import StreamIOIterWrapper, StreamIOThreadWrapper

from gridplayer.models.stream import Stream, StreamFragment, StreamSessionOpts
from gridplayer.models.track_language import parse_preferences
from gridplayer.utils.errors.network_errors import failure_txt
from gridplayer.utils.net.http_in_playlists import allow_http_in_playlists
from gridplayer.utils.stream_proxy.dash_live import VIDEO, LiveManifest
from gridplayer.utils.stream_proxy.fragments import FRAGMENT_INIT, FRAGMENT_SELF
from gridplayer.utils.stream_proxy.m3u8 import (
    LiveEntry,
    build_live_media_playlist,
    build_master_playlist,
    build_media_playlist,
    build_rendition_master_playlist,
    m3u8_to_str,
)
from gridplayer.utils.stream_proxy.mpd import rewrite_manifest
from gridplayer.utils.url_resolve.mp4 import (
    INDEX_PROBE_SIZE,
    INDEX_PROBE_SIZE_MAX,
    SegmentIndex,
    parse_segment_index,
)

if TYPE_CHECKING:
    from gridplayer.utils.stream_proxy.server import StreamProxyServer


CHUNK_SIZE = 8192

# "bytes=N-": from N to the end, what's asked for in pieces (Stream.piece_size)
_OPEN_RANGE = re.compile(r"bytes=(\d+)-")
# "bytes N-M/W": a piece, and how big the whole is
_CONTENT_RANGE = re.compile(r"bytes (\d+)-(\d+)/(\d+)")

# last resort when neither an index nor a known duration is available
SINGLE_SEGMENT_DURATION = 86400.0

M3U8_CONTENT_TYPE = "application/vnd.apple.mpegurl"
MPD_CONTENT_TYPE = "application/dash+xml"

# A live manifest read for the picture's playlist is kept this long for the
# sound's, which the player asks for at the same moment.
LIVE_MANIFEST_KEPT_S = 1.0
MAX_LIVE_MANIFESTS = 32
_live_manifests_lock = threading.Lock()
_live_manifests: dict = {}

# the proxy reads playlists itself, and may be the first thing that does
allow_http_in_playlists()


class StreamBody(Protocol):
    def read(self, size: int = -1, /) -> bytes: ...
    def close(self) -> None: ...


class ServedStream(Protocol):
    """What the proxy answers a request with."""

    @property
    def response(self) -> Response: ...

    def set_request_headers(self, headers: dict[str, str]) -> None: ...

    def open(self) -> StreamBody | None:
        """Gives what the body is read from, None where the response has it."""
        ...


class HTTPStreamProxy(HTTPStream):
    def __init__(
        self,
        server: "StreamProxyServer",
        session_opts: StreamSessionOpts,
        session_: Streamlink,
        url: str,
        buffered: bool = True,
        piece_size: int | None = None,
        **args: Any,
    ) -> None:
        super().__init__(session_, url, buffered, **args)

        self._log = logging.getLogger(self.__class__.__name__)

        self._res: Response | None = None

        self.server = server
        self.session_opts = session_opts

        # see Stream.piece_size
        self._piece_size = piece_size

    @property
    def response(self) -> Response:
        if self._res is None:
            raise RuntimeError("Not opened yet")

        return self._res

    def set_request_headers(self, headers: dict[str, str]) -> None:
        self.args["headers"] = headers

    # (streamlink always gives a body; of these some have it all in the response)
    def open(  # ty: ignore[incompatible-method-override]
        self,
    ) -> StreamBody | None:
        body = self._open_in_pieces()

        if body is None:
            self._res = self._fetch(stream=True)
            body = self._res.iter_content(CHUNK_SIZE)

        fd = StreamIOIterWrapper(body)
        if self.buffered:
            fd = StreamIOThreadWrapper(self.session, fd, timeout=self._timeout)

        return fd

    def _open_in_pieces(self) -> Iterator[bytes] | None:
        """The file to its end, as asked for, asked of the host a piece at a
        time and answered as one: None where it's asked for as it is.

        YouTube gave an AV1 file asked for to its end at 266 KB/s, about its bit
        rate, and the same file in pieces of 10 MB at 8 MB/s: mpv, which asks
        for a file to its end, stopped every few seconds to wait for it.
        """

        if not self._piece_size:
            return None

        asked = _header(self.args.get("headers"), "Range")

        if asked is None:
            start = 0
        else:
            match = _OPEN_RANGE.fullmatch(asked.strip())
            # a piece of its own, as a seek's probe or a playlist's segment
            if match is None:
                return None
            start = int(match[1])

        self._res = self._fetch_piece(start, self._piece_size)

        whole = _whole_size(self._res)

        # not a piece of a file of known size: as it came
        if whole is None:
            return self._res.iter_content(CHUNK_SIZE)

        _answer_to_the_end(self._res, start, whole, is_ranged=asked is not None)

        return self._read_pieces(self._res, start, whole, self._piece_size)

    def _read_pieces(
        self, response: Response, start: int, whole: int, piece_size: int
    ) -> Iterator[bytes]:
        at = start

        while True:
            for data in response.iter_content(CHUNK_SIZE):
                at += len(data)
                yield data

            response.close()

            if at >= whole:
                return

            # read on a thread of its own, which stops on an OSError only
            try:
                response = self._fetch_piece(at, piece_size)
            except StreamError as err:
                raise OSError(f"Next piece at {at}: {failure_txt(err)}") from err

            if _piece_start(response) != at:
                response.close()
                raise OSError(f"Asked for a piece at {at}, given another")

    def _fetch_piece(self, start: int, size: int) -> Response:
        headers = {
            name: value
            for name, value in (self.args.get("headers") or {}).items()
            if name.lower() != "range"
        }
        headers["Range"] = f"bytes={start}-{start + size - 1}"

        return self._fetch(stream=True, headers=headers)

    def _fetch(
        self, stream: bool = False, headers: dict[str, str] | None = None
    ) -> Response:
        """Ask the host for this URL, with the session's cookies and headers."""

        args = self.args if headers is None else {**self.args, "headers": headers}

        reqargs = self.session.http.valid_request_args(**args)
        reqargs.setdefault("method", "GET")

        return self.session.http.request(
            stream=stream,
            exception=StreamError,
            timeout=self._timeout,
            **reqargs,
        )

    def _proxify_url(self, url: str) -> str:
        """One of ours for a URL the host gave, fetched as this was."""

        return self.server.add_stream(
            Stream(url=url, protocol="http", session=self.session_opts)
        )

    def _replace_body(self, body: str, content_type: str) -> None:
        """Hand over what was written here rather than what was fetched.

        The response that came back is answered with, headers and all, so
        what it says about its own body has to go with the body.
        """

        self.response._content = body.encode("utf-8")

        self.response.status_code = 200
        self.response.reason = "OK"

        self.response.headers.clear()
        self.response.headers["Content-Type"] = content_type
        self.response.headers["Content-Length"] = str(len(self.response._content))

    @property
    def _fetched_from(self) -> str:
        """Where the document came from in the end, redirects and all.

        What is inside it is written relative to wherever it was served,
        which is not always where it was asked for: a playlist handed to
        another host takes its segments with it.
        """

        return self.response.url

    @property
    def _timeout(self) -> float:
        return self.session.options.get("stream-timeout")


class HLSProxy(HTTPStreamProxy):
    """Serves a playlist the host wrote, with its URLs pointed at the proxy.

    A finished playlist that knows where it came from has its segments
    pointed at by their place in it rather than by their URL. VLC asks for
    them one by one, the last long after the playlist was fetched, and a
    host may stop honouring a URL it signed, or refuse the ones it signed
    this time round from the start. A place in the playlist can be looked
    up again in the playlist of the source resolved anew; a URL cannot.
    """

    def __init__(self, *args: Any, stream: Stream, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)

        self.stream = stream

    def open(self) -> None:
        hls_playlist = self._fetch_playlist()

        self._replace_body(self._proxify_hls_playlist(hls_playlist), M3U8_CONTENT_TYPE)

    def fetch_segments(
        self,
    ) -> tuple[StreamFragment | None, tuple[StreamFragment, ...]]:
        """What the playlist lists, as fragments to be served by position."""

        return _playlist_segments(self._fetch_playlist())

    def _fetch_playlist(self) -> M3U8:
        self._res = self._fetch()

        return parse_m3u8(self._res.text, self._playlist_base_url)

    @property
    def _playlist_base_url(self) -> str:
        """What the playlist's own relative segment URIs are relative to.

        A URL is not a path: Path() eats one of the slashes after the
        scheme, and on Windows turns what is left into a backslash, so
        every relative segment came out unopenable.
        """

        return urljoin(self._fetched_from, ".")

    def _proxify_hls_playlist(self, hls_playlist: M3U8) -> str:
        if self._is_served_by_position(hls_playlist):
            self._point_at_positions(hls_playlist)
        else:
            self._point_at_urls(hls_playlist)

        return m3u8_to_str(hls_playlist)

    def _is_served_by_position(self, hls_playlist: M3U8) -> bool:
        """Whether the segments can be pointed at by their place.

        Only in a finished playlist does a place stay put: a live one is a
        window sliding along the stream, and VLC fetches it again every
        few seconds anyway, each fetch renewed on its own. One init segment
        at most, because a renewed playlist can only be told apart from the
        old one by position, and there is no position for a second one.
        """

        if not self.stream.is_refreshable:
            return False

        is_finished = hls_playlist.is_endlist or hls_playlist.playlist_type == "VOD"

        maps = {segment.map.uri for segment in hls_playlist.segments if segment.map}

        return is_finished and bool(hls_playlist.segments) and len(maps) <= 1

    def _point_at_positions(self, hls_playlist: M3U8) -> None:
        init_fragment, fragments = _playlist_segments(hls_playlist)

        stream = dataclasses.replace(
            self.stream, fragments=fragments, init_fragment=init_fragment
        )

        positions = [str(fragment_idx) for fragment_idx in range(len(fragments))]

        urls = self.server.add_fragments(stream, [*positions, FRAGMENT_INIT])

        init_url = urls.pop()

        for segment, url in zip(hls_playlist.segments, urls, strict=True):
            segment.uri = url
            segment.key = self._proxify_key(segment.key)
            if segment.map:
                segment.map = dataclasses.replace(
                    segment.map,
                    uri=init_url,
                    key=self._proxify_key(segment.map.key),
                )

    def _point_at_urls(self, hls_playlist: M3U8) -> None:
        for segment in hls_playlist.segments:  # type: HLSSegment
            segment.uri = self._proxify_url(segment.uri)
            segment.key = self._proxify_key(segment.key)
            if segment.map:
                segment.map = dataclasses.replace(
                    segment.map,
                    uri=self._proxify_url(segment.map.uri),
                    key=self._proxify_key(segment.map.key),
                )

    def _proxify_key(self, key: Key | None) -> Key | None:
        """Point the key at the proxy, as the segments it decrypts are.

        A host that wants cookies for its segments wants them for its
        key too. Only a key that is fetched over HTTP goes through here:
        one written into the playlist as data, or held by a DRM system,
        is not something the proxy could fetch.
        """

        if key is None or not key.uri:
            return key

        if urlparse(key.uri).scheme not in {"http", "https"}:
            return key

        return dataclasses.replace(key, uri=self._proxify_url(key.uri))


def _playlist_segments(
    hls_playlist: M3U8,
) -> tuple[StreamFragment | None, tuple[StreamFragment, ...]]:
    """A host's playlist as the init segment and segments it lists.

    Byte ranges stay in the playlist VLC is given, and VLC asks for them
    itself, so a fragment here is only ever the URL to ask.
    """

    fragments = tuple(
        StreamFragment(url=segment.uri, duration=segment.duration)
        for segment in hls_playlist.segments
    )

    map_uris = {segment.map.uri for segment in hls_playlist.segments if segment.map}

    init_fragment = StreamFragment(url=map_uris.pop()) if len(map_uris) == 1 else None

    return init_fragment, fragments


class DASHManifestProxy(HTTPStreamProxy):
    """Serves a live DASH manifest with its URLs pointed back at the proxy.

    VLC has to follow a live manifest itself, because the segment list
    moves and only the player knows when to ask for more. So the
    manifest is fetched here, where the cookies are, and handed over
    with every URL in it replaced by one of ours. VLC refetches it as
    the manifest tells it to, and each refetch is rewritten again.
    """

    def open(self) -> None:
        self._res = self._fetch()

        manifest = rewrite_manifest(
            self._res.text,
            manifest_url=self._fetched_from,
            proxify=self._proxify_base,
        )

        self._replace_body(manifest, MPD_CONTENT_TYPE)

    def _proxify_base(self, url: str) -> str:
        return self.server.add_base(url, self.session_opts)


class DASHLiveHLS(HTTPStreamProxy):
    """Serves a live DASH manifest as live HLS: see dash_live.

    Asked for as the manifest, it's a master playlist of the video and the
    sound picked; asked for as one of those, that one's media playlist, made
    of the manifest as it is now each time the player asks again.
    """

    def __init__(self, *args: Any, stream: Stream, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)

        self.stream = stream

    def open(self) -> None:
        text, url, now = self._manifest()

        # what a host sends that isn't a manifest, or one this can't read
        try:
            manifest = LiveManifest(text, url=url, now=now)

            if self.stream.rendition is None:
                playlist = self._master_playlist(manifest)
            else:
                playlist = self._media_playlist(manifest, self.stream.rendition)
        except (
            ET.ParseError,
            LookupError,
            ValueError,
            TypeError,
            ArithmeticError,
        ) as e:
            raise StreamError(f"Can't read the live manifest: {e}") from e

        self._replace_body(playlist, M3U8_CONTENT_TYPE)

    def _manifest(self) -> tuple[str, str, datetime]:
        """The manifest, where it came from and the server's time: fetched once
        for the picture's playlist and the sound's, asked for again together."""

        key = (self.stream.url, self.session_opts)

        with _live_manifests_lock:
            fetched = _live_manifests.get(key)

        if fetched is not None and time.monotonic() - fetched[0] < LIVE_MANIFEST_KEPT_S:
            at, text, url, now = fetched
            self._res = Response()
            return text, url, now + timedelta(seconds=time.monotonic() - at)

        self._res = self._fetch()
        text, url, now = self._res.text, self._fetched_from, _server_time(self._res)

        with _live_manifests_lock:
            fetched_at = time.monotonic()

            # of no more use once a second old
            for old in [
                old
                for old, (at, *_) in _live_manifests.items()
                if fetched_at - at >= LIVE_MANIFEST_KEPT_S
            ]:
                del _live_manifests[old]

            _live_manifests[key] = (fetched_at, text, url, now)

            while len(_live_manifests) > MAX_LIVE_MANIFESTS:
                _live_manifests.pop(next(iter(_live_manifests)))

        return text, url, now

    def _master_playlist(self, manifest: LiveManifest) -> str:
        video = (
            None
            if self.stream.is_audio_only
            else manifest.pick("video", max_height=self.stream.max_height)
        )
        chosen = manifest.pick(
            "audio", languages=parse_preferences(self.stream.languages_asked)
        )

        if video is None and chosen is None:
            raise StreamError("The manifest has neither video nor sound")

        return build_rendition_master_playlist(
            video_url=self._playlist_of(VIDEO) if video is not None else None,
            sounds=[
                (
                    self._playlist_of(sound.rendition),
                    sound.language,
                    chosen is not None and sound.language == chosen.language,
                )
                for sound in manifest.sounds()
            ],
        )

    def _playlist_of(self, rendition: str) -> str:
        return self.server.add_stream(
            dataclasses.replace(self.stream, rendition=rendition)
        )

    def _media_playlist(self, manifest: LiveManifest, rendition: str) -> str:
        window = manifest.window(rendition, max_height=self.stream.max_height)

        return build_live_media_playlist(
            entries=[
                LiveEntry(
                    url=self._proxify_url(segment.url),
                    duration=segment.duration,
                    byterange=segment.byterange,
                    init_url=(
                        self._proxify_url(segment.init_url)
                        if segment.init_url
                        else None
                    ),
                    init_byterange=segment.init_byterange,
                    is_discontinuity=segment.is_new_part,
                )
                for segment in window.segments
            ],
            first_sequence=window.segments[0].sequence if window.segments else 0,
            is_over=window.is_over,
        )


def _server_time(response: Response) -> datetime:
    """The time by the server that sent this, near enough: a live manifest says
    what's out by the server's clock, and a few seconds out on this one's has a
    player ask for segments not out yet. By its Date, to the second, behind
    rather than ahead."""

    date = response.headers.get("Date")

    if date:
        with suppress(TypeError, ValueError):
            moment = parsedate_to_datetime(date)

            # "-0000" says no zone: UTC, as HTTP has it
            if moment.tzinfo is None:
                moment = moment.replace(tzinfo=UTC)

            return moment

    return datetime.now(UTC)


class HLSProxyLive(HLSStream):
    @property
    def response(self) -> Response:
        res = Response()
        res.status_code = 200
        res.reason = "OK"
        res.headers["Content-Type"] = "video/unknown"

        return res

    def set_request_headers(self, headers: dict[str, str]) -> None: ...


class GeneratedPlaylistStream:
    """Serves an HLS playlist that GridPlayer builds itself.

    Everything VLC cannot open on its own (DASH representations, bare
    fMP4 files, video paired with a separate audio track) is expressed as
    an HLS playlist whose entries point back at this proxy.
    """

    def __init__(self, server: "StreamProxyServer", stream: Stream) -> None:
        self._log = logging.getLogger(self.__class__.__name__)

        self.server = server
        self.stream = stream

        self._playlist: str | None = None

    def open(self) -> None:
        self._playlist = self._generate_playlist()

    @property
    def response(self) -> Response:
        if self._playlist is None:
            raise RuntimeError("Not opened yet")

        res = Response()

        res.status_code = 200
        res.reason = "OK"

        res._content = self._playlist.encode("utf-8")

        res.headers["Content-Type"] = M3U8_CONTENT_TYPE
        res.headers["Content-Length"] = str(len(res._content))

        return res

    def set_request_headers(self, headers: dict[str, str]) -> None: ...

    def _generate_playlist(self) -> str:
        raise NotImplementedError

    def _proxify(self, stream: Stream) -> str:
        return self.server.add_stream(stream)

    def _proxify_fragment_url(self, fragment: str) -> str:
        """Link back to one fragment of this stream, by position."""

        return self.server.add_stream(self.stream, fragment=fragment)


class HLSMuxedStream(GeneratedPlaylistStream):
    """Pairs a video-only stream with a separate audio track."""

    def _generate_playlist(self) -> str:
        # takes too long to load all tracks, picking the best one; which
        # language they are in was settled before we were handed them
        solo_stream, name, audio_track = self.stream.apart()

        return build_master_playlist(
            video_url=self._proxify(solo_stream),
            audio_url=self._proxify(audio_track),
            audio_name=name,
            audio_language=audio_track.language,
        )


class DASHPlaylistStream(GeneratedPlaylistStream):
    """Turns a single DASH representation into an HLS media playlist.

    VLC's own DASH support picks its representation by itself, so handing
    it the manifest makes the quality menu meaningless. Segments come from
    the resolver, which already expanded the manifest for us.
    """

    def _generate_playlist(self) -> str:
        if not self.stream.fragments:
            raise StreamError("DASH stream has no segments")

        init_fragment = self.stream.init_fragment

        return build_media_playlist(
            segments=[
                self._proxify_fragment(fragment, str(fragment_idx))
                for fragment_idx, fragment in enumerate(self.stream.fragments)
            ],
            init_segment=(
                self._proxify_fragment(init_fragment, FRAGMENT_INIT)
                if init_fragment is not None
                else None
            ),
        )

    def _proxify_fragment(
        self, fragment: StreamFragment, fragment_id: str
    ) -> StreamFragment:
        return dataclasses.replace(
            fragment, url=self._proxify_fragment_url(fragment_id)
        )


class HTTPPlaylistStream(GeneratedPlaylistStream):
    """Turns a single fragmented MP4 file into an HLS media playlist."""

    def __init__(
        self, server: "StreamProxyServer", session_: Streamlink, stream: Stream
    ) -> None:
        super().__init__(server=server, stream=stream)

        self.session = session_

    def _generate_playlist(self) -> str:
        proxy_url = self._proxify_fragment_url(FRAGMENT_SELF)

        index = self._read_segment_index()

        if index is None:
            self._log.debug("No segment index found, serving file as one segment")

            return build_media_playlist(
                segments=[StreamFragment(url=proxy_url, duration=self._stream_duration)]
            )

        self._log.debug(f"Segment index found, {len(index.segments)} segment(s)")

        return build_media_playlist(
            segments=index.as_fragments(proxy_url),
            init_segment=index.as_init_fragment(proxy_url),
        )

    @property
    def _stream_duration(self) -> float:
        # VLC takes the playlist duration as the media length, so a wrong
        # guess here would misplace the whole seek bar
        return self.stream.duration or SINGLE_SEGMENT_DURATION

    def _read_segment_index(self) -> SegmentIndex | None:
        for probe_size in (INDEX_PROBE_SIZE, INDEX_PROBE_SIZE_MAX):
            head = self._read_head(probe_size)

            if head is None:
                return None

            index = parse_segment_index(head)

            if index is not None:
                return index

            if len(head) < probe_size:
                return None

        return None

    def _read_head(self, size: int) -> bytes | None:
        """Read the start of the file without pulling in the whole thing.

        Servers are free to ignore the range request, so the response is
        streamed and cut short instead of being trusted to be small.
        """

        try:
            with self.session.http.get(
                self.stream.url,
                headers={"Range": f"bytes=0-{size - 1}"},
                stream=True,
                exception=StreamError,
            ) as response:
                return next(response.iter_content(size), b"")
        except (StreamError, OSError) as err:
            self._log.debug(f"Failed to probe stream head: {failure_txt(err)}")
            return None


class StreamReader:
    def __init__(self, stream: ServedStream, request_headers: dict[str, str]) -> None:
        self._log = logging.getLogger(self.__class__.__name__)

        self._stream_fd: StreamBody | None = None

        self.stream = stream
        self.stream.set_request_headers(request_headers)

    def __enter__(self) -> tuple[Response, Iterator[bytes] | None]:
        self._stream_fd = self.stream.open()

        if self._stream_fd is not None:
            return self.stream.response, self.iter_chunks(self._stream_fd)

        return self.stream.response, None

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        if self._stream_fd:
            self._stream_fd.close()

    def iter_chunks(self, body: StreamBody) -> Iterator[bytes]:
        # Read 8192 bytes before proceeding to check for errors.
        # This is to avoid opening the output unnecessarily.

        self._log.debug(f"Pre-buffering {CHUNK_SIZE} bytes")

        try:
            first = body.read(CHUNK_SIZE)
        except OSError as err:
            body.close()
            raise StreamError(f"Failed to read data from stream: {err}")

        if not first:
            body.close()
            raise StreamError("No data returned from stream")

        try:
            yield from chain(
                [first],
                iter(partial(body.read, CHUNK_SIZE), b""),
            )
        except OSError as err:
            self._log.error(
                f"Error when reading from stream: {failure_txt(err)}, exiting"
            )


def _header(headers: dict[str, str] | None, name: str) -> str | None:
    """A request header, whatever the case it's written in."""

    return next(
        (
            value
            for key, value in (headers or {}).items()
            if key.lower() == name.lower()
        ),
        None,
    )


def _content_range(response: Response) -> re.Match | None:
    if response.status_code != 206:
        return None

    return _CONTENT_RANGE.fullmatch(response.headers.get("Content-Range", "").strip())


def _whole_size(response: Response) -> int | None:
    """How big the file is that a piece is of, if it's a piece."""

    match = _content_range(response)

    return int(match[3]) if match else None


def _piece_start(response: Response) -> int | None:
    match = _content_range(response)

    return int(match[1]) if match else None


def _answer_to_the_end(
    response: Response, start: int, whole: int, is_ranged: bool
) -> None:
    """The first piece's answer, made the answer for the rest of the file from
    `start`: as asked for to its end, or for all of it where no range was."""

    headers = response.headers

    # what's read is relayed as it comes, its length known now
    headers.pop("Transfer-Encoding", None)
    headers["Content-Length"] = str(whole - start)

    if is_ranged:
        headers["Content-Range"] = f"bytes {start}-{whole - 1}/{whole}"
        return

    headers.pop("Content-Range", None)
    response.status_code = 200
    response.reason = "OK"
