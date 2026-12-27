"""The desktop's folder chooser, asked through the file chooser portal (see
utils/system/portal_folder)."""

import logging
from itertools import count
from urllib.parse import unquote, urlparse

from PyQt6.QtCore import QEventLoop, QObject, pyqtSlot
from PyQt6.QtDBus import (
    QDBus,
    QDBusConnection,
    QDBusMessage,
    QDBusObjectPath,
    QDBusServiceWatcher,
)
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QWidget

_PORTAL_SERVICE = "org.freedesktop.portal.Desktop"
_PORTAL_PATH = "/org/freedesktop/portal/desktop"
_CHOOSER_IFACE = "org.freedesktop.portal.FileChooser"
_REQUEST_IFACE = "org.freedesktop.portal.Request"
_RESPONSE = "Response"

# the user picked one; 1 is cancelled, 2 anything else
_PICKED = 0

# it says at once whether it shows the chooser
_CALL_TIMEOUT_MS = 10_000

_tokens = count(1)

logger = logging.getLogger(__name__)


def choose_by_portal(parent: QWidget | None, title: str) -> str | None:
    """The folder picked, "" when cancelled, None where there's no portal to
    ask."""

    bus = QDBusConnection.sessionBus()

    if not bus.isConnected():
        return None

    # where the portal answers: named by the caller, to listen there first
    token = f"gridplayer{next(_tokens)}"
    sender = bus.baseService().lstrip(":").replace(".", "_")
    request = f"{_PORTAL_PATH}/request/{sender}/{token}"

    answer = _Answer()
    bus.connect(_PORTAL_SERVICE, request, _REQUEST_IFACE, _RESPONSE, answer.respond)

    try:
        message = QDBusMessage.createMethodCall(
            _PORTAL_SERVICE, _PORTAL_PATH, _CHOOSER_IFACE, "OpenFile"
        )
        message.setArguments(
            [
                _parent_window(parent),
                title,
                {"handle_token": token, "directory": True, "modal": True},
            ]
        )
        reply = bus.call(message, QDBus.CallMode.Block, _CALL_TIMEOUT_MS)

        if reply.type() == QDBusMessage.MessageType.ErrorMessage:
            logger.warning(f"Folder chooser portal: {reply.errorMessage()}")
            return None

        # an older portal answers where it likes, and says where
        handle = _handle_of(reply)
        if handle and handle != request:
            bus.disconnect(
                _PORTAL_SERVICE, request, _REQUEST_IFACE, _RESPONSE, answer.respond
            )
            request = handle
            bus.connect(
                _PORTAL_SERVICE, request, _REQUEST_IFACE, _RESPONSE, answer.respond
            )

        # no answer comes from a portal gone
        watcher = QDBusServiceWatcher(
            _PORTAL_SERVICE,
            bus,
            QDBusServiceWatcher.WatchModeFlag.WatchForUnregistration,
        )
        watcher.serviceUnregistered.connect(answer.give_up)

        # waited for as Qt's own dialog is, the window under it out of reach
        if parent is not None:
            parent.setEnabled(False)
        try:
            answer.wait()
        finally:
            if parent is not None:
                parent.setEnabled(True)
    finally:
        bus.disconnect(
            _PORTAL_SERVICE, request, _REQUEST_IFACE, _RESPONSE, answer.respond
        )

    return answer.folder


def _handle_of(reply: QDBusMessage) -> str:
    arguments = reply.arguments()

    if not arguments:
        return ""

    handle = arguments[0]

    return handle.path() if isinstance(handle, QDBusObjectPath) else str(handle)


def _parent_window(parent: QWidget | None) -> str:
    # the portal's own way to name a window; Wayland's needs it exported
    # first, and the chooser does without
    if parent is None or QGuiApplication.platformName() != "xcb":
        return ""

    return f"x11:{int(parent.window().winId()):x}"


class _Answer(QObject):
    """What the portal answered, waited for."""

    def __init__(self) -> None:
        super().__init__()

        self.folder = ""
        self._is_answered = False
        self._loop = QEventLoop()

    @pyqtSlot(QDBusMessage)
    def respond(self, message: QDBusMessage) -> None:
        response, results = message.arguments()

        if response == _PICKED:
            uris = results.get("uris") or []
            self.folder = _path_of(uris[0]) if uris else ""

        self._is_answered = True
        self._loop.quit()

    @pyqtSlot(str)
    def give_up(self, _service: str) -> None:
        logger.warning("The folder chooser portal went away")

        self._is_answered = True
        self._loop.quit()

    def wait(self) -> None:
        if not self._is_answered:
            self._loop.exec()


def _path_of(uri: str) -> str:
    parsed = urlparse(uri)

    if parsed.scheme != "file":
        return ""

    return unquote(parsed.path)
