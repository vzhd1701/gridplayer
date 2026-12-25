"""A file moved to the Recycle Bin on Windows, to the Trash elsewhere.

Qt's own Trash, in a Flatpak or a Snap, is the sandbox's: out of the
desktop's sight, or none at all. There the desktop's Trash portal moves the
file into the desktop's own.
"""

import logging
import os
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QFile

from gridplayer.params import env

if TYPE_CHECKING:
    from PyQt6.QtDBus import QDBusPendingCallWatcher


_PORTAL_SERVICE = "org.freedesktop.portal.Desktop"
_PORTAL_PATH = "/org/freedesktop/portal/desktop"
_PORTAL_IFACE = "org.freedesktop.portal.Trash"

# it says at once, or not at all
_PORTAL_TIMEOUT_MS = 10_000

logger = logging.getLogger(__name__)

# the portal's answers waited for, kept until they come
_waiting: set = set()


def move_to_trash(path: Path, done: Callable[[bool], None]) -> None:
    """The file moved to the Trash, and done told whether it was. Where it
    could not be, on a drive with none, as a network share, or with the
    file open elsewhere, it is still where it was. The portal answers
    later, the player going on meanwhile."""

    if env.IS_FLATPAK or env.IS_SNAP:
        _trash_by_portal(path, done)
        return

    is_moved, _ = QFile.moveToTrash(str(path))

    done(is_moved)


def _trash_by_portal(path: Path, done: Callable[[bool], None]) -> None:
    # Linux's alone
    from PyQt6.QtDBus import (
        QDBusConnection,
        QDBusMessage,
        QDBusPendingCallWatcher,
        QDBusUnixFileDescriptor,
    )

    bus = QDBusConnection.sessionBus()

    if not bus.isConnected():
        done(False)
        return

    # as GLib opens it for the portal: for writing, which the portal
    # asks for, and by its path alone where that is refused, for the
    # portal to see for itself whether it may move it
    try:
        fd = os.open(path, os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW)
    except OSError:
        try:
            fd = os.open(path, os.O_PATH | os.O_CLOEXEC | os.O_NOFOLLOW)
        except OSError as e:
            logger.warning(f"Can't open {path} for the Trash: {e}")
            done(False)
            return

    message = QDBusMessage.createMethodCall(
        _PORTAL_SERVICE, _PORTAL_PATH, _PORTAL_IFACE, "TrashFile"
    )

    try:
        # the message has a copy of its own
        message.setArguments([QDBusUnixFileDescriptor(fd)])
        call = bus.asyncCall(message, _PORTAL_TIMEOUT_MS)
    finally:
        os.close(fd)

    watcher = QDBusPendingCallWatcher(call)
    _waiting.add(watcher)
    watcher.finished.connect(lambda answered: _portal_answered(answered, done))


def _portal_answered(
    watcher: "QDBusPendingCallWatcher", done: Callable[[bool], None]
) -> None:
    from PyQt6.QtDBus import QDBusPendingReply

    _waiting.discard(watcher)
    watcher.deleteLater()

    # PyQt's watcher has no isError() of its own to ask
    reply = QDBusPendingReply(watcher)

    if reply.isError():
        logger.warning(f"Trash portal: {reply.error().message()}")
        done(False)
        return

    # 1 for moved, 0 for not
    args = reply.reply().arguments()

    done(bool(args) and args[0] == 1)
