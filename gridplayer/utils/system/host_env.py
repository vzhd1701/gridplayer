"""The system's own environment, for a program of the system the app starts.

The AppImage's AppRun puts its libraries first on LD_LIBRARY_PATH, and sets
other variables of its own. A program of the system started with them,
xdg-open and what it starts in turn, can fail to load: Ubuntu's Rust
coreutils, for one, take the AppImage's older libsystemd and stop there.
AppRun names the variables it changed in GRIDPLAYER_HOST_VARS, and keeps the
system's value of each it had as GRIDPLAYER_HOST_<name>.

Changing them back in os.environ leaves this process as it is: the loader
read LD_LIBRARY_PATH once, as the process started.
"""

import os
from collections.abc import Generator, MutableMapping
from contextlib import contextmanager

from PyQt6.QtCore import QObject, QUrl, pyqtSlot
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QApplication

HOST_VARS = "GRIDPLAYER_HOST_VARS"
HOST_VALUE = "GRIDPLAYER_HOST_{}"

# what Qt hands to xdg-open
_SCHEMES = ("http", "https", "file")


def host_values() -> dict[str, str | None]:
    """Each variable AppRun changed, with the system's value: None where the
    system had none. Empty outside the AppImage."""

    names = os.environ.get(HOST_VARS, "")

    return {
        name: os.environ.get(HOST_VALUE.format(name))
        for name in names.split(":")
        if name
    }


def yt_dlp_programs_in_host_environment() -> None:
    """Every program yt-dlp starts (a JavaScript engine, KWallet's
    kwallet-query and dbus-send) started with the system's values of what
    AppRun changed.

    yt-dlp passes each one's environment, its own or the one it was given,
    through Popen._fix_pyinstaller_issues, which undoes what PyInstaller
    changed: ours goes after it.
    """

    if not host_values():
        return

    from yt_dlp.utils import Popen

    from gridplayer.utils.net.percent_re import untangle_percent_re

    # yt-dlp patches urllib3 as it is imported; see utils/net/percent_re.py
    untangle_percent_re()

    fix = Popen._fix_pyinstaller_issues

    if getattr(fix, "is_for_host", False):
        return

    def fix_for_host(environ: MutableMapping[str, str]) -> None:
        fix(environ)
        _set(host_values(), environ)

    # marked as ours, and put in the place of yt-dlp's own
    fix_for_host.is_for_host = True  # ty: ignore[missing-attribute]
    ours = staticmethod(fix_for_host)
    Popen._fix_pyinstaller_issues = ours  # ty: ignore[invalid-assignment]


@contextmanager
def host_environment() -> Generator[None]:
    """The system's values of what AppRun changed, while inside."""

    host = host_values()
    ours = {name: os.environ.get(name) for name in host}

    _set(host)
    try:
        yield
    finally:
        _set(ours)


def _set(
    values: dict[str, str | None], environ: MutableMapping[str, str] = os.environ
) -> None:
    for name, value in values.items():
        if value is None:
            environ.pop(name, None)
        else:
            environ[name] = value


class _HostOpener(QObject):
    """Opens a URL as QDesktopServices would, in the system's environment."""

    @pyqtSlot(QUrl)
    def open(self, url: QUrl) -> None:
        # not handed back to itself
        _unset_handlers()
        try:
            with host_environment():
                QDesktopServices.openUrl(url)
        finally:
            _set_handlers(self)


def _set_handlers(opener: QObject) -> None:
    for scheme in _SCHEMES:
        QDesktopServices.setUrlHandler(scheme, opener, "open")


def _unset_handlers() -> None:
    for scheme in _SCHEMES:
        QDesktopServices.unsetUrlHandler(scheme)


def open_urls_in_host_environment(app: QApplication) -> None:
    """Every URL the app opens (links, Open URL, a folder) opened with the
    system's environment, where AppRun changed it."""

    if not host_values():
        return

    # kept by the app, its parent
    _set_handlers(_HostOpener(app))
