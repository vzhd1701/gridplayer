"""How long files are, for a list to show, read with whichever library there is."""

import logging
import threading
import time
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from typing import Any

from gridplayer.utils.players.libvlc import set_embed_vlc_env
from gridplayer.utils.players.media_libs import MediaLib, lib_problem

_log = logging.getLogger(__name__)

# how long a file is looked at for its length at most, in ms
FILE_PARSE_TIMEOUT_MS = 5000

# VLC's MediaParsedStatus: skipped, failed, timeout, done; 0 while parsing
_PARSE_DONE = 4
_PARSE_ENDED = frozenset((1, 2, 3, _PARSE_DONE))

_vlc_instance = None
_mpv_reader = None


class FileLengths:
    """How long files are, as VLC reads them, or libmpv with no VLC: in a process
    of its own, for a file that chokes it to take that down rather than the player.
    Started when first asked, and let go of once there is nothing more to ask."""

    def __init__(self) -> None:
        self._pool: ProcessPoolExecutor | None = None
        self._lock = threading.Lock()

    def lengths(self, paths: list[Path]) -> list[int | None]:
        """Each file's length in ms, None for one that could not be read."""

        if lib_problem(MediaLib.VLC) is None:
            read_in_process = lengths_in_process
        elif lib_problem(MediaLib.MPV) is None:
            read_in_process = lengths_by_mpv_in_process
        else:
            return [None] * len(paths)

        with self._lock:
            if self._pool is None:
                self._pool = ProcessPoolExecutor(
                    max_workers=1, mp_context=get_context("spawn")
                )
            pool = self._pool

        try:
            return pool.submit(read_in_process, [str(p) for p in paths]).result()
        except Exception as e:
            # the process gone: these not read, and a new one next time
            _log.warning(f"File lengths not read: {e}")
            self.release()
            return [None] * len(paths)

    def release(self) -> None:
        with self._lock:
            pool, self._pool = self._pool, None

        if pool is not None:
            pool.shutdown(wait=False, cancel_futures=True)


def lengths_in_process(paths: list[str]) -> list[int | None]:
    """Run in the process FileLengths keeps: each file read by VLC, as far
    as to tell how long it is, nothing of it played."""

    global _vlc_instance

    # on MPV, nothing has done this for the process this one came from
    set_embed_vlc_env()

    try:
        from gridplayer.vlc_player.libvlc import vlc
    except SystemExit as e:
        # python-vlc exits by itself if the library it was pointed at won't load,
        # and through the pool that would get past whoever asked
        raise RuntimeError("VLC won't load") from e

    if _vlc_instance is None:
        _vlc_instance = vlc.Instance(
            [
                "--intf=dummy",
                "--quiet",
                "--no-video",
                "--no-audio",
                "--no-lua",
                "--no-interact",
                "--no-sub-autodetect-file",
            ]
        )

    return [_length_of(vlc, _vlc_instance, path) for path in paths]


def _length_of(vlc: Any, instance: Any, path: str) -> int | None:
    media = instance.media_new_path(path)

    try:
        media.parse_with_options(vlc.MediaParseFlag.local, FILE_PARSE_TIMEOUT_MS)

        deadline = time.monotonic() + FILE_PARSE_TIMEOUT_MS / 1000 + 1

        while _parse_status(media) not in _PARSE_ENDED and time.monotonic() < deadline:
            time.sleep(0.005)

        if _parse_status(media) != _PARSE_DONE:
            return None

        length = media.get_duration()

        return length if length and length > 0 else None
    finally:
        media.release()


def lengths_by_mpv_in_process(paths: list[str]) -> list[int | None]:
    """The same with libmpv, for a player with no VLC."""

    global _mpv_reader

    if _mpv_reader is None:
        _mpv_reader = _MpvLengthReader()

    return [_mpv_reader.length_of(path) for path in paths]


class _MpvLengthReader:
    """An mpv that opens a file as far as to tell how long it is, and goes no further."""

    def __init__(self) -> None:
        from gridplayer.mpv_player.libmpv import load_mpv

        self._mpv_module = load_mpv()
        self._is_over = threading.Event()
        # mpv numbers each file it's asked to load from 1, and a file given up on can
        # still say it has loaded, which is not the next one saying so. Not by counting
        # the ones it starts: one let go of before it has doesn't.
        self._asked = 0
        self._started = 0

        self._mpv = self._mpv_module.MPV(
            vo="null",
            ao="null",
            # with no track to play mpv closes the file before it can be asked
            sid="no",
            pause=True,
            ytdl=False,
            load_scripts=False,
            audio_file_auto="no",
            sub_auto="no",
            cover_art_auto="no",
        )
        self._mpv.register_event_callback(self._on_event)

    def _on_event(self, event: Any) -> None:
        ids = self._mpv_module.MpvEventID
        event_id = event.event_id.value

        if event_id == ids.START_FILE:
            self._started = event.data.playlist_entry_id
        elif event_id == ids.FILE_LOADED:
            if self._started == self._asked:
                self._is_over.set()
        # the file before being let go of ends it too, with no error
        elif (
            event_id == ids.END_FILE
            and event.data.playlist_entry_id == self._asked
            and event.data.reason == self._mpv_module.MpvEventEndFile.ERROR
        ):
            self._is_over.set()

    def length_of(self, path: str) -> int | None:
        self._is_over.clear()
        self._asked += 1

        self._mpv.command("loadfile", path)

        if not self._is_over.wait(FILE_PARSE_TIMEOUT_MS / 1000):
            self._mpv.command("stop")
            return None

        length = self._mpv.duration

        self._mpv.command("stop")

        return round(length * 1000) if length and length > 0 else None


def _parse_status(media: Any) -> int:
    status = media.get_parsed_status()

    return getattr(status, "value", status)
