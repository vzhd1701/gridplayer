"""Which yt-dlp a session imports: the one downloaded, or the one bundled.

Nothing imports yt-dlp at startup: a dozen places import it the first time
they need it (the resolvers, the Checkup, cookies from a browser, lists,
SponsorBlock, About...). So rather than each of them asking first, a finder
put first on sys.meta_path at startup waits for the first import of yt_dlp
or yt_dlp_ejs, puts the folder downloaded (utils/ytdlp/ytdlp_update.py) first on
sys.path if there is one to use, and steps aside: the import goes on as
ever, and finds it there.

Once imported, it stays: a yt-dlp downloaded later is used from the next
start. Swapping it under resolvers that are running is not safe.
"""

import importlib.abc
import logging
import sys
import threading
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from gridplayer.utils.held_file import HeldFile


# what the first import of decides; yt_dlp imports yt_dlp_ejs itself
WATCHED = frozenset({"yt_dlp", "yt_dlp_ejs"})


_log = logging.getLogger(__name__)

_lock = threading.Lock()
_is_decided = False
_inserted: Path | None = None
# says the folder is in use, to another GridPlayer updating
_in_use = None


class _FirstImport(importlib.abc.MetaPathFinder):
    def find_spec(
        self,
        fullname: str,
        path: Sequence[str] | None = None,
        target: ModuleType | None = None,
    ) -> None:
        if fullname in WATCHED and not _is_decided:
            choose()

        return None


def install_hook() -> None:
    """At startup: which yt-dlp is decided on its first import."""

    if not any(isinstance(finder, _FirstImport) for finder in sys.meta_path):
        sys.meta_path.insert(0, _FirstImport())


def choose() -> Path | None:
    """Put the yt-dlp downloaded first on sys.path, once a session, if there
    is one to use. Returns its folder."""

    global _is_decided, _inserted, _in_use

    with _lock:
        if _is_decided:
            return _inserted

        _is_decided = True

        if "yt_dlp" in sys.modules:
            return None

        try:
            folder = _folder_to_use()
        except Exception:
            _log.exception("Could not tell which yt-dlp to use")
            folder = None

        if folder is not None:
            sys.path.insert(0, str(folder))
            _inserted = folder

            try:
                _in_use = _hold_in_use(folder)
            except Exception:
                _log.exception("Could not mark the yt-dlp folder as in use")

        return folder


def imported_from() -> Path | None:
    """The folder of the downloaded yt-dlp this session uses, if it does."""

    return _inserted


def is_loaded() -> bool:
    return "yt_dlp" in sys.modules


def loaded_version() -> str | None:
    """The yt-dlp imported this session, as PyPI names it (as the folders
    downloaded are named: yt-dlp calls a nightly by its numbers alone, PyPI
    with ".dev0"); None before it is imported."""

    if not is_loaded():
        return None

    if _inserted is not None and is_from_download():
        return _inserted.name

    from gridplayer.utils.ytdlp.ytdlp_update import bundled_version

    version = sys.modules.get("yt_dlp.version")

    return bundled_version() or getattr(version, "__version__", "")


def _folder_to_use() -> Path | None:
    from gridplayer.utils.ytdlp.ytdlp_update import (
        State,
        bundled_version,
        folder_to_use,
        is_bundled_forced,
        is_update_possible,
        root_dir,
    )

    root = root_dir()
    state = State.load(root)
    folder = folder_to_use(root, state)

    if folder is not None:
        _log.info(f"yt-dlp {folder.name} (downloaded, from {folder})")
        return folder

    if not is_update_possible():
        how = "bundled; updated with its environment"
    elif is_bundled_forced():
        how = "bundled, as asked"
    else:
        how = "bundled"

    _log.info(f"yt-dlp {bundled_version()} ({how})")

    return None


def _hold_in_use(folder: Path) -> "HeldFile":
    from gridplayer.utils.ytdlp.ytdlp_update import hold_in_use

    return hold_in_use(folder)


def is_from_download() -> bool:
    """Whether the yt-dlp imported this session is one downloaded."""

    module = sys.modules.get("yt_dlp")

    if module is None or _inserted is None:
        return False

    origin = getattr(module, "__file__", None)

    return bool(origin) and Path(origin).resolve().is_relative_to(_inserted.resolve())


def _reset_for_tests() -> None:
    global _is_decided, _inserted, _in_use

    with _lock:
        if _inserted is not None and str(_inserted) in sys.path:
            sys.path.remove(str(_inserted))

        if _in_use is not None:
            _in_use.let_go(remove=True)

        _is_decided = False
        _inserted = None
        _in_use = None
