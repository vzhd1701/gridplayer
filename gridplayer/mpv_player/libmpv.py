"""Importing python-mpv against the libmpv that was found.

python-mpv loads the library as it is imported, asking ctypes.util.find_library
where it is, and has no setting to say otherwise. So the import is made with
that answered for it, which leaves the vendored file as it is.
"""

import ctypes.util
import locale
import logging
import os
from collections.abc import Generator
from contextlib import contextmanager
from functools import cache
from pathlib import Path
from types import ModuleType

from gridplayer.params import env
from gridplayer.utils.players.media_libs import find_libmpv

_log = logging.getLogger(__name__)

# mpv 0.37, Ubuntu 24.04's. 0.35 (Debian 12) has no video-scale-x, which
# Direct places the picture by, and no `fast` profile.
MIN_CLIENT_API = (2, 2)

# The Windows package's libmpv takes the Vulkan loader to load at all, which
# only a GPU driver or the Vulkan runtime puts in System32: a VM may have none
# (#343). The package has one in a folder of its own beside libmpv, where
# Windows doesn't look, loaded only where the system has none, so a system's
# own, likely newer, goes first. Loaded by its full path, it is the one
# libmpv's import is given. Any other libmpv is left to find its own.
VULKAN_LOADER = "vulkan-1.dll"
VULKAN_LOADER_DIR = "vulkan"


class LibmpvTooOldError(OSError):
    """Something that goes by the name, without what is asked of it."""


@contextmanager
def _answering_find_library(path: str) -> Generator[None]:
    find_library = ctypes.util.find_library
    # answered here for as long as python-mpv looks for it, which it does no other way
    ctypes.util.find_library = lambda _name: path  # ty: ignore[invalid-assignment]

    try:
        yield
    finally:
        ctypes.util.find_library = find_library


def _load_vulkan_loader(libmpv_path: str) -> None:
    """The system's Vulkan loader, or the one beside libmpv if it has none.

    Only for the package's libmpv, the one with a loader of its own: any
    other is left to find its loader itself, in its own folder first.
    """

    ours = Path(libmpv_path).parent / VULKAN_LOADER_DIR / VULKAN_LOADER

    if not ours.is_file():
        return

    try:
        # where libmpv would look for it too: the package's libmpv folder
        # has none of its own
        ctypes.WinDLL(VULKAN_LOADER)
    except OSError:
        pass
    else:
        return

    _log.info(f"No Vulkan loader in the system, taking {ours}")

    try:
        ctypes.WinDLL(str(ours))
    except OSError:
        # libmpv won't load either, which says so
        _log.exception("Failed to load the Vulkan loader")


def check_client_api(version: tuple[int, int]) -> None:
    if version < MIN_CLIENT_API:
        raise LibmpvTooOldError(f"Client API {version}, need {MIN_CLIENT_API}")


@cache
def load_mpv() -> ModuleType:
    """The python-mpv module, with libmpv loaded on the first call.

    Raises OSError if there is no libmpv or it won't load, and LibmpvTooOldError,
    which is one too, if it won't do.
    """

    path = find_libmpv()

    if path is None:
        raise OSError("libmpv not found")

    _log.debug(f"Loading libmpv: {path}")

    # On Windows 10 and up mpv asks for 1 ms timers for each wait and lets the
    # request go after it, which a process has one of: the 1 ms Qt's timers
    # asked for too. With two videos open the app's timers came every 15.6 ms,
    # and of 9 videos at 120 fps each showed 97 frames a second, 110 with
    # this. Asked once and kept, read by mpv as its first player starts.
    if env.IS_WINDOWS:
        os.environ.setdefault("MPV_HRT", "always")
        _load_vulkan_loader(path)

    try:
        with _answering_find_library(path):
            from gridplayer.mpv_player import mpv
    # python-mpv's own version check, and a function it asks for not being there
    except (RuntimeError, AttributeError) as e:
        raise LibmpvTooOldError(str(e)) from e

    check_client_api(mpv.MPV_VERSION)

    env.MPV_PYTHON_VERSION = mpv.__version__

    # Qt sets the locale when it starts, and mpv refuses to run without this
    locale.setlocale(locale.LC_NUMERIC, "C")

    return mpv
