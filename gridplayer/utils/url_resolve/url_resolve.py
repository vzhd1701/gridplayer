import logging
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import QObject, QThread, pyqtSignal

from gridplayer.models.media_list import is_strm_file_name
from gridplayer.models.resolver_patterns import ResolverPatterns
from gridplayer.models.video import is_http_url
from gridplayer.settings import Settings
from gridplayer.utils.errors.list_errors import host_of
from gridplayer.utils.errors.network_errors import log_failure
from gridplayer.utils.errors.strm_errors import UnplayableLinkError
from gridplayer.utils.errors.video_errors import (
    ShownError,
    empty_link_list_error,
    resolve_error,
    stream_offline_error,
    strm_error,
    unresolved_error,
)
from gridplayer.utils.media_lists.list_progress import (
    ReadingStopped,
    Throttled,
    reading_txt,
)
from gridplayer.utils.media_lists.strm import read_strm
from gridplayer.utils.misc import is_url
from gridplayer.utils.off_thread import interface_first
from gridplayer.utils.url_resolve import resolvers
from gridplayer.utils.url_resolve.static import (
    BadURLException,
    NoResolverPlugin,
    PlaylistURLError,
    ResolvedList,
    ResolvedVideo,
    ResolverFailed,
    StreamOfflineError,
)

if TYPE_CHECKING:
    from gridplayer.utils.url_resolve.resolver_base import ResolverBase

_log = logging.getLogger(__name__)


def resolve_url(
    url: str,
    headers: dict[str, str] | None = None,
    progress: Callable[..., None] | None = None,
    on_resolver: Callable[[str], object] | None = None,
) -> ResolvedVideo | None:
    """Resolve a page URL into playable streams, fetched with these headers
    on top of the settings. progress is told how many videos are read of a
    list the URL turns out to be, as they are; see ResolverBase. on_resolver
    is told the name of each resolver as it is tried, nothing for a link
    played as it is.

    Plain function on purpose: the proxy calls it from its own threads to
    renew URLs that have expired, where there is no Qt object to report to.

    Where a resolver took the link for its own and none could read it,
    raises what that one ran into.

    A .strm file is resolved as the link in it, read again: the library
    may have put another in it since.
    """

    if is_strm_path(url):
        link = read_strm(Path(url))

        if not is_http_url(link):
            return None

        url = link

    failure = None

    for resolver_id, resolver in _pick_resolvers(url):
        if on_resolver is not None:
            on_resolver(_name_of(resolver_id))

        _log.debug(f"Trying to resolve URL with {resolver.__name__}")
        try:
            return resolver(url, headers=headers, progress=progress).resolve()
        except ResolverFailed as e:
            # the first to take it for its own knows best why it failed
            failure = failure or e.__cause__
        except NoResolverPlugin:
            pass

    if failure is not None:
        raise failure

    return None


def is_strm_path(uri: str) -> bool:
    return not is_url(uri) and is_strm_file_name(uri)


class VideoURLResolverWorker(QObject):
    url_resolved = pyqtSignal(ResolvedVideo)
    list_resolved = pyqtSignal(ResolvedList)
    error = pyqtSignal()

    # the link in a .strm file, read: resolved on where it is of the web,
    # else played as it is; and a .strm file that has nothing to play,
    # after what is wrong with it is said
    link_read = pyqtSignal(object)
    unplayable = pyqtSignal()

    # the resolver tried, by name; a list the link turns out to be, as far as
    # it is read; and what went wrong, before the error itself
    resolving = pyqtSignal(str)
    reading = pyqtSignal(str)
    failed = pyqtSignal(object)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._log = logging.getLogger(self.__class__.__name__)

        # set once the video is let go of: a list the link turns out to be,
        # still being read, is read no further than its next video
        self.stop = threading.Event()

    def resolve(self, url: str, headers: dict[str, str] | None = None) -> None:
        strm = None

        if is_strm_path(url):
            strm = Path(url)

            try:
                link = read_strm(strm)
            except Exception as e:
                error = strm_error(e, strm)

                if error.is_retryable:
                    return self._error(error)

                return self._unplayable(error)

            self.link_read.emit(link)

            if not is_http_url(link):
                return None

            url = link

        progress = Throttled(self._tell_reading, stop=self.stop)

        try:
            with interface_first():
                resolved = resolve_url(
                    url,
                    headers=headers,
                    progress=progress,
                    on_resolver=self.resolving.emit,
                )
        except ReadingStopped:
            self._log.debug(f"Stopped reading the list behind {url}")
            return None
        except StreamOfflineError:
            self._log.debug("Stream is offline")
            return self._error(stream_offline_error(url))
        except PlaylistURLError as e:
            # a list of a .strm file is not played, as a list file in one isn't
            if strm is not None:
                error = UnplayableLinkError(f"{strm} links to a list: {url}")
                return self._unplayable(strm_error(error, strm))

            return self._list(url, e.info)
        except BadURLException as e:
            self._log.error(e)
            return self._error(resolve_error(e, url))
        except Exception as e:
            log_failure(self._log, f"Could not resolve a link to {host_of(url)}", e)
            return self._error(resolve_error(e, url))

        # no resolver claimed the URL. Emitting this would raise on the way
        # out of the worker thread and leave the video stuck on "loading"
        if resolved is None:
            self._log.error(f"No resolver was able to handle {url}")
            return self._error(unresolved_error(url))

        self.url_resolved.emit(resolved)

    def _tell_reading(self, what: str, count: int, of: int | None = None) -> None:
        self.reading.emit(reading_txt(what, count, of)[0])

    def _error(self, error: ShownError) -> None:
        self.failed.emit(error)
        self.error.emit()

    def _unplayable(self, error: ShownError) -> None:
        self._log.warning(f"Nothing to play: {error.raw}")
        self.failed.emit(error)
        self.unplayable.emit()

    def _list(self, url: str, info: dict) -> None:
        from gridplayer.utils.media_lists.web_lists import web_list_items

        items = web_list_items(info)

        if not items:
            self._log.error(f"Link to a playlist with nothing to play on it: {url}")
            return self._error(empty_link_list_error(url))

        self._log.debug(f"Link to a playlist of {len(items)}: {url}")

        self.list_resolved.emit(
            ResolvedList(title=info.get("title") or url, items=items)
        )


class VideoURLResolver(QObject):
    url_resolved = pyqtSignal(ResolvedVideo)
    # the link leads to a list of videos rather than to one
    list_resolved = pyqtSignal(ResolvedList)
    error = pyqtSignal()
    link_read = pyqtSignal(object)
    unplayable = pyqtSignal()
    resolving = pyqtSignal(str)
    reading = pyqtSignal(str)
    failed = pyqtSignal(object)

    _resolve_url = pyqtSignal(str, object)

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._is_busy = False
        self._is_closed = False

        self._thread = QThread()

        self.worker = VideoURLResolverWorker()
        self.worker.moveToThread(self._thread)

        self.worker.url_resolved.connect(self._on_resolved)
        self.worker.list_resolved.connect(self._on_list)
        self.worker.error.connect(self._on_error)
        self.worker.link_read.connect(self._on_link_read)
        self.worker.unplayable.connect(self._on_unplayable)
        self.worker.resolving.connect(self._on_resolving)
        self.worker.reading.connect(self._on_reading)
        self.worker.failed.connect(self._on_failed)

        self._resolve_url.connect(self.worker.resolve)

        self._thread.start()

    def cleanup(self) -> None:
        if self._is_closed:
            return

        self._is_closed = True
        self.worker.stop.set()

        self.worker.url_resolved.disconnect()
        self.worker.list_resolved.disconnect()
        self.worker.error.disconnect()
        self.worker.link_read.disconnect()
        self.worker.unplayable.disconnect()
        self.worker.resolving.disconnect()
        self.worker.reading.disconnect()
        self.worker.failed.disconnect()

        self._thread.quit()

        # a resolver can't be interrupted, and yt-dlp on a slow host can
        # take its time, so waiting for it here freezes whoever is closing
        if self._is_busy:
            _abandon(self._thread, self.worker)
        else:
            self._thread.wait()

    @property
    def is_busy(self) -> bool:
        return self._is_busy

    @property
    def is_closed(self) -> bool:
        """Let go of: it looks up nothing more."""

        return self._is_closed

    def resolve(self, url: str, headers: dict[str, str] | None = None) -> None:
        if self._is_closed:
            # no answer comes: whoever asked would wait for it for ever
            _log.error(f"Asked for a link once closed: {url}")
            return

        self._is_busy = True
        self._resolve_url.emit(url, headers)

    # results posted just before cleanup still arrive after it
    def _on_resolved(self, video: ResolvedVideo) -> None:
        self._is_busy = False
        if not self._is_closed:
            self.url_resolved.emit(video)

    def _on_list(self, resolved_list: ResolvedList) -> None:
        self._is_busy = False
        if not self._is_closed:
            self.list_resolved.emit(resolved_list)

    def _on_error(self) -> None:
        self._is_busy = False
        if not self._is_closed:
            self.error.emit()

    def _on_link_read(self, link: Path | str) -> None:
        # a file, or a stream the player opens itself: done here
        if not is_http_url(link):
            self._is_busy = False

        if not self._is_closed:
            self.link_read.emit(link)

    def _on_unplayable(self) -> None:
        self._is_busy = False
        if not self._is_closed:
            self.unplayable.emit()

    def _on_resolving(self, name: str) -> None:
        if not self._is_closed:
            self.resolving.emit(name)

    def _on_reading(self, said: str) -> None:
        if not self._is_closed:
            self.reading.emit(said)

    def _on_failed(self, error: ShownError) -> None:
        if not self._is_closed:
            self.failed.emit(error)


# resolver threads whose video went away mid-resolve, left to run out on
# their own. They are held here until they do: a QThread dropped while it
# is still running takes the whole app down with it.
_abandoned: set[tuple[QThread, QObject]] = set()


def _abandon(thread: QThread, worker: QObject) -> None:
    _log.debug("Leaving URL resolve to finish in the background")

    entry = (thread, worker)
    _abandoned.add(entry)

    def release() -> None:
        thread.wait()
        _abandoned.discard(entry)

    thread.finished.connect(release)

    # it may have stopped before there was anyone to tell
    if thread.isFinished():
        release()


def _pick_resolvers(url: str) -> Iterator[tuple[str, type["ResolverBase"]]]:
    """The resolvers that take the link, in the order to try them. Each is
    asked only once those before it could not read it: yt-dlp, asked first
    by many links at once, compiles all its sites' patterns for each of them
    together, seconds of work for links Streamlink plays.

    One that has the link for its own alone is the only one tried."""

    in_order = _get_resolvers(url)

    for resolver_id, resolver in in_order.items():
        if resolver.is_only_one_for(url):
            yield resolver_id, resolver
            return

    for resolver_id, resolver in in_order.items():
        if resolver.is_able_to_handle(url):
            yield resolver_id, resolver


def _get_resolvers(url: str) -> dict[str, type["ResolverBase"]]:
    """Every resolver, the one the settings say to try first for the link at
    the head. A setting naming one not registered is passed over."""

    patterns: ResolverPatterns = Settings().get("streaming/resolver_patterns")

    first = patterns.get_resolver(url)
    if resolvers.get(first) is None:
        first = Settings().get("streaming/resolver_priority")

    in_order = sorted(resolvers.registered(), key=lambda r: r.id != first)

    return {resolver.id: resolver.load() for resolver in in_order}


def _name_of(resolver_id: str) -> str:
    resolver = resolvers.get(resolver_id)

    if resolver is None or not resolver.is_named:
        return ""

    return resolver.title()
