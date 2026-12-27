"""Fetching the subtitles a site has for a video, as files the players read.

Only once one is asked for: a video lists dozens, and YouTube answers too
many asks at once with "too many requests". So every video asks through the
one fetcher, which fetches one at a time, on a thread of its own, and tells
whoever asked when the file is there.

The files go in a folder of this run under the cache, named the same for
every cell playing the same video, so a reload, a switch of quality or a
duplicate of the cell takes the file already there. Nothing is kept from
one run to the next: a fetch takes a fraction of a second. The app ends
without tidying up, so a run's folder goes a day later, at the start of
another's.
"""

import contextlib
import hashlib
import itertools
import logging
import queue
import re
import shutil
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from gridplayer.models.site_subtitle import SiteSubtitle, SiteSubtitleKind
from gridplayer.utils import cache
from gridplayer.utils.errors.network_errors import failure_txt
from gridplayer.utils.held_file import HeldFile
from gridplayer.utils.net.network import HTTPStatusError
from gridplayer.utils.time_txt import parse_time_txt

_log = logging.getLogger(__name__)

# under the cache, though the cache neither counts nor clears it. Written
# whatever it is set to, as the players read files: memory-only included
SUBTITLES_DIR = cache.SITE_SUBTITLES_DIR

# one that could not be had is not asked for again before this: a reload,
# and every cell of the video, would ask again, and YouTube answers too many
# asks with "too many requests"
FAILED_AGAIN_AFTER_SEC = 600

# a run's folder left behind by one that ended without tidying up
STALE_AFTER_SEC = 24 * 3600

# no subtitle file comes near it: a page a site answered with instead might
MAX_SUBTITLE_BYTES = 5 * 1024 * 1024

# what a link that has run out is answered with: the video is looked up
# again for a new one, once
EXPIRED_STATUSES = frozenset({403, 404, 410})

# Two lines of the speech written out are shown together, and stay until the
# next two take their place. Lines further apart than this are a pause in
# the speech: the one before it is shown alone, and goes when it did.
PAUSE_SEC = 1.0

WRITTEN_OUT = frozenset({SiteSubtitleKind.AUTO, SiteSubtitleKind.TRANSLATED})

_SAFE = re.compile(r"[^A-Za-z0-9-]")


@dataclass(frozen=True)
class SubtitleRequest:
    """A subtitle of a video, to fetch: the link it is at, and the video's,
    to look the video up again by where that link has run out."""

    # the video's link, which names the file whatever the subtitle's link is
    page_url: str
    subtitle: SiteSubtitle
    # what the video's link is fetched with, for looking it up again
    headers: dict | None = field(default=None, compare=False, hash=False)

    @property
    def key(self) -> str:
        return f"{self.page_url}\n{self.subtitle.language}\n{self.subtitle.kind}"


class SubtitleFetchError(Exception):
    """The subtitle could not be had: what the site said, or what went wrong."""


class SiteSubtitleFetcher(QObject):
    """The one every video asks through: see the module's docstring."""

    # the request's key, and the file; None where it could not be had
    fetched = pyqtSignal(str, object)

    # from the fetching thread back to this one
    _done = pyqtSignal(str, object)

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._queue: queue.Queue[SubtitleRequest] = queue.Queue()
        self._in_flight: set[str] = set()

        # when each that could not be had failed, by key
        self._failed: dict[str, float] = {}
        self._thread: threading.Thread | None = None

        self._done.connect(self._on_done)

    def path_of(self, request: SubtitleRequest) -> Path | None:
        """The file, where it was fetched already and is still there."""

        # nothing fetched yet this run: no folder to look in, nor to make here
        if _run_dir is None:
            return None

        path = _path_of(request)

        return path if path.is_file() else None

    def fetch(self, request: SubtitleRequest) -> Path | None:
        """The file at once where it is there, None where it is on its way:
        fetched told when it is."""

        path = self.path_of(request)

        if path is not None:
            return path

        failed_at = self._failed.get(request.key)

        if failed_at is not None:
            if time.monotonic() - failed_at < FAILED_AGAIN_AFTER_SEC:
                # answered as if it had been asked, once the asker is waiting
                QTimer.singleShot(0, lambda: self.fetched.emit(request.key, None))
                return None

            del self._failed[request.key]

        if request.key not in self._in_flight:
            self._in_flight.add(request.key)
            self._queue.put(request)
            self._start()

        return None

    def _start(self) -> None:
        if self._thread is not None:
            return

        self._thread = threading.Thread(
            target=self._work, name="site-subtitles", daemon=True
        )
        self._thread.start()

    def _work(self) -> None:
        while True:
            request = self._queue.get()

            try:
                path = fetch_subtitle(request)
            except Exception as e:
                _log.warning(
                    f"Could not get the {request.subtitle.language} subtitles"
                    f" of {request.page_url}: {failure_txt(e)}"
                )
                path = None

            self._done.emit(request.key, path)

    def _on_done(self, key: str, path: Path | None) -> None:
        self._in_flight.discard(key)

        if path is None:
            self._failed[key] = time.monotonic()

        self.fetched.emit(key, path)


_fetcher: SiteSubtitleFetcher | None = None


def site_subtitle_fetcher() -> SiteSubtitleFetcher:
    """The one every video asks through, made on first use."""

    global _fetcher

    if _fetcher is None:
        _fetcher = SiteSubtitleFetcher()

    return _fetcher


def fetch_subtitle(request: SubtitleRequest) -> Path:
    """Fetch it into its file, looking the video up again once where the
    link has run out. Run off the GUI thread."""

    subtitle = request.subtitle

    try:
        data = _download(subtitle.url, _headers(request, subtitle))
    except HTTPStatusError as e:
        if e.status not in EXPIRED_STATUSES:
            raise

        _log.debug(f"Subtitle link of {request.page_url} ran out, looking it up again")

        subtitle = _renewed(request)
        data = _download(subtitle.url, _headers(request, subtitle))

    # the speech written out, and its translations, overlap line by line
    if subtitle.kind in WRITTEN_OUT and subtitle.ext == "srt":
        data = in_two_line_blocks(data)

    path = _path_of(request)

    # gone where another run's tidying took it for one left behind
    path.parent.mkdir(parents=True, exist_ok=True)
    cache.write_whole(path, data)

    return path


def _headers(request: SubtitleRequest, subtitle: SiteSubtitle) -> dict:
    """The video's own, as a list gave them, and what the site asks for."""

    return {**(request.headers or {}), **subtitle.headers}


def _download(url: str, headers: dict) -> bytes:
    from gridplayer.utils.net.network import fetch_capped, thread_session

    status, data = fetch_capped(
        thread_session(), url, MAX_SUBTITLE_BYTES + 1, headers=headers
    )

    if status >= 400:
        raise HTTPStatusError(status)

    if len(data) > MAX_SUBTITLE_BYTES:
        raise SubtitleFetchError("too large for subtitles")

    return data


def _renewed(request: SubtitleRequest) -> SiteSubtitle:
    """The same subtitle off the video looked up again, in the same format:
    its file is named by it, and a cell looks for it by that name."""

    old = request.subtitle

    for subtitle in _looked_up_again(request.page_url, request.headers):
        if (subtitle.language, subtitle.kind, subtitle.ext) == (
            old.language,
            old.kind,
            old.ext,
        ):
            return subtitle

    raise SubtitleFetchError("the site has them no longer")


def _looked_up_again(
    page_url: str, headers: dict[str, str] | None
) -> tuple[SiteSubtitle, ...]:
    """The subtitles the video has, as yt-dlp finds them now: the only
    resolver that lists any, whichever is asked first for the video."""

    from gridplayer.utils.media_lists.strm import read_strm
    from gridplayer.utils.url_resolve.resolver_yt_dlp import YoutubeDLResolver
    from gridplayer.utils.url_resolve.url_resolve import is_strm_path

    # a .strm file's link, read again: the library may have put another in it
    url = read_strm(Path(page_url)) if is_strm_path(page_url) else page_url

    return YoutubeDLResolver(str(url), headers=headers).subtitles


def in_two_line_blocks(data: bytes) -> bytes:
    """Automatic captions as YouTube sends them made readable.

    Each line overlaps the next by a couple of seconds, for YouTube to
    scroll them up. A player draws two lines that overlap one over the
    other, the later on top, so they read bottom to top. Here they go two
    at a time, and each two stay until the next take their place. Lines
    that don't overlap are left as they are.
    """

    cues = _read_srt(data.decode("utf-8", errors="replace"))

    if not _is_rolling(cues):
        return data

    blocks = []
    i = 0

    while i < len(cues):
        start, end, text = cues[i]
        lines = [text]

        is_paired = i + 1 < len(cues) and cues[i + 1][0] - end <= PAUSE_SEC
        if is_paired:
            end = cues[i + 1][1]
            lines.append(cues[i + 1][2])

        i += len(lines)

        # until the next block takes its place, or the speech pauses
        if i < len(cues):
            end = min(end, cues[i][0])

        blocks.append((start, end, "\n".join(lines)))

    return _write_srt(blocks).encode("utf-8")


def _is_rolling(cues: list[tuple[float, float, str]]) -> bool:
    overlaps = sum(1 for a, b in itertools.pairwise(cues) if a[1] > b[0])

    return len(cues) > 1 and overlaps * 2 >= len(cues) - 1


def _read_srt(text: str) -> list[tuple[float, float, str]]:
    cues = []

    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip()):
        lines = block.split("\n")
        timing = next((n for n, line in enumerate(lines) if "-->" in line), None)

        if timing is None:
            continue

        start_txt, _, end_txt = lines[timing].partition("-->")
        start, end = parse_time_txt(start_txt), parse_time_txt(end_txt)
        cue_text = "\n".join(lines[timing + 1 :]).strip()

        if start is None or end is None or not cue_text:
            continue

        cues.append((start / 1000, end / 1000, cue_text))

    return sorted(cues, key=lambda cue: cue[0])


def _write_srt(cues: list[tuple[float, float, str]]) -> str:
    return "".join(
        f"{n}\n{_srt_time(start)} --> {_srt_time(end)}\n{text}\n\n"
        for n, (start, end, text) in enumerate(cues, start=1)
    )


def _srt_time(sec: float) -> str:
    ms = round(sec * 1000)
    hours, ms = divmod(ms, 3600_000)
    minutes, ms = divmod(ms, 60_000)
    seconds, ms = divmod(ms, 1000)

    return f"{hours:02}:{minutes:02}:{seconds:02},{ms:03}"


# the folder of this run, made on first use
_run_dir: Path | None = None
_run_dir_lock = threading.Lock()
# held while the run goes on, so that another one leaves its folder alone
_run_lock: HeldFile | None = None
RUN_LOCK = "run.lock"


def _path_of(request: SubtitleRequest) -> Path:
    """Its file: the same for every cell of the same video. The players name
    the track after it, so the language is in the name too."""

    digest = hashlib.sha1(request.key.encode(), usedforsecurity=False).hexdigest()
    language = _SAFE.sub("_", request.subtitle.language)
    ext = request.subtitle.ext

    return _folder() / f"{digest[:12]}.{language}.{ext}"


def _folder() -> Path:
    global _run_dir, _run_lock

    with _run_dir_lock:
        if _run_dir is None:
            root = cache.cache_root() / SUBTITLES_DIR
            root.mkdir(parents=True, exist_ok=True)

            _remove_stale(root)

            _run_dir = Path(tempfile.mkdtemp(dir=root))
            _run_lock = HeldFile(_run_dir / RUN_LOCK)
            _run_lock.try_hold()

        return _run_dir


def _remove_stale(root: Path) -> None:
    """The folders of runs that ended without tidying up after themselves.
    A run going on holds its lock, however long ago it last wrote there."""

    for folder in root.iterdir():
        with contextlib.suppress(OSError):
            if time.time() - folder.stat().st_mtime <= STALE_AFTER_SEC:
                continue

            lock = HeldFile(folder / RUN_LOCK)
            if not lock.try_hold():
                continue
            lock.let_go()

            shutil.rmtree(folder, ignore_errors=True)
