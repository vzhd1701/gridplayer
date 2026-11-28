"""A file moved to the Recycle Bin on Windows, to the Trash elsewhere.

Qt's own Trash, in a Flatpak or a Snap, is the sandbox's: out of the
desktop's sight, or none at all. There the desktop's Trash portal moves the
file into the desktop's own.
"""

import logging
import os
from pathlib import Path

from PyQt6.QtCore import QFile

from gridplayer.params import env

_PORTAL_SERVICE = "org.freedesktop.portal.Desktop"
_PORTAL_PATH = "/org/freedesktop/portal/desktop"
_PORTAL_IFACE = "org.freedesktop.portal.Trash"

# it says at once, or not at all
_PORTAL_TIMEOUT_MS = 10_000

logger = logging.getLogger(__name__)


def move_to_trash(path: Path) -> bool:
    """Whether the file was moved to the Trash. Where it could not be, on a
    drive with none, as a network share, or with the file open elsewhere,
    it is still where it was."""

    if env.IS_FLATPAK or env.IS_SNAP:
        return _trash_by_portal(path)

    is_moved, _ = QFile.moveToTrash(str(path))

    return is_moved


def _trash_by_portal(path: Path) -> bool:
    # Linux's alone
    from PyQt6.QtDBus import (
        QDBus,
        QDBusConnection,
        QDBusMessage,
        QDBusUnixFileDescriptor,
    )

    bus = QDBusConnection.sessionBus()

    if not bus.isConnected():
        return False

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
            return False

    message = QDBusMessage.createMethodCall(
        _PORTAL_SERVICE, _PORTAL_PATH, _PORTAL_IFACE, "TrashFile"
    )

    try:
        message.setArguments([QDBusUnixFileDescriptor(fd)])
        reply = bus.call(message, QDBus.CallMode.Block, _PORTAL_TIMEOUT_MS)
    finally:
        os.close(fd)

    if reply.type() == QDBusMessage.MessageType.ErrorMessage:
        logger.warning(f"Trash portal: {reply.errorMessage()}")
        return False

    # 1 for moved, 0 for not
    args = reply.arguments()

    return bool(args) and args[0] == 1
