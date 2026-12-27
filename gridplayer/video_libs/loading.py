"""Loading VLC and libmpv, and picking the driver to play with by what loads.
Where they are, and what came of loading them, is in utils/players/media_libs.py."""

import logging

from gridplayer.mpv_player import libmpv
from gridplayer.params import env
from gridplayer.params.static import VideoDriver
from gridplayer.utils.players.media_libs import (
    LibProblem,
    MediaLib,
    find_libmpv,
    find_libvlc,
    lib_of_driver,
    lib_problem,
    note_tried,
    was_tried,
)
from gridplayer.utils.players.video_driver import session_video_driver
from gridplayer.vlc_player.init_vlc import init_vlc

_log = logging.getLogger(__name__)


def load_lib(lib: MediaLib | None) -> bool:
    """Load a library if it hasn't been, False if it can't be used.

    None is for the driver that needs no library.
    """

    if lib is None:
        return True

    if not was_tried(lib):
        note_tried(lib, _load_vlc() if lib == MediaLib.VLC else _load_mpv())

    return lib_problem(lib) is None


def _load_vlc() -> LibProblem | None:
    try:
        env.VLC_VERSION, env.VLC_PYTHON_VERSION = init_vlc()
    except FileNotFoundError:
        # the reason is in the log, written by init_vlc
        return LibProblem.WONT_LOAD if find_libvlc() else LibProblem.MISSING

    return None


def _load_mpv() -> LibProblem | None:
    try:
        libmpv.load_mpv()
    except libmpv.LibmpvTooOldError:
        _log.exception("libmpv is too old")
        return LibProblem.TOO_OLD
    except OSError:
        _log.exception("Failed to load libmpv")
        return LibProblem.WONT_LOAD if find_libmpv() else LibProblem.MISSING

    return None


def load_session_driver(driver: VideoDriver) -> VideoDriver | None:
    """The driver to run with, its library loaded. None if nothing can play."""

    session_driver = session_video_driver(driver)

    while not load_lib(lib_of_driver(session_driver)):
        # now that it's known it won't load, this comes out different if it can
        stand_in = session_video_driver(driver)

        if stand_in == session_driver:
            return None

        session_driver = stand_in

    return session_driver


def prepare_video_libs(driver: VideoDriver) -> bool:
    """What starting the player takes, False if nothing can play.

    VLC loads here, since it is what's going to play and its version is on show.
    libmpv loads with the first video, so with mpv nothing is loaded at all. If
    VLC is there, this doesn't even look for it: loading it is the looking.
    """

    if lib_of_driver(driver) == MediaLib.VLC and load_lib(MediaLib.VLC):
        return True

    session_driver = session_video_driver(driver)
    lib = lib_of_driver(session_driver)

    if lib == MediaLib.VLC:
        return load_lib(lib)

    return lib is None or lib_problem(lib) is None
