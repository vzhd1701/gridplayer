"""A note on the desktop through the notification portal, in a Flatpak.

Qt's QSystemTrayIcon.showMessage talks to org.freedesktop.Notifications
itself, which Flathub refuses to let a Flatpak do. The portal shows the
note under the app's own name and icon, and says when it is clicked.
"""

import logging
from collections.abc import Callable

from PyQt6.QtCore import QObject, pyqtSlot
from PyQt6.QtDBus import (
    QDBusConnection,
    QDBusMessage,
    QDBusPendingCallWatcher,
    QDBusPendingReply,
)

_PORTAL_SERVICE = "org.freedesktop.portal.Desktop"
_PORTAL_PATH = "/org/freedesktop/portal/desktop"
_PORTAL_IFACE = "org.freedesktop.portal.Notification"

# what a click on the note does; the portal hands it back to an app it
# can't start through D-Bus, as ours
CLICKED_ACTION = "show"

# it says at once, or not at all
_PORTAL_TIMEOUT_MS = 10_000

logger = logging.getLogger(__name__)


def show_note(
    note_id: str, title: str, body: str, on_clicked: Callable[[], None]
) -> bool:
    """The note put up, and on_clicked called should it be clicked. False
    where there is no session bus to ask the portal on."""

    bus = QDBusConnection.sessionBus()

    if not bus.isConnected():
        return False

    _listener().wait_for(bus, note_id, on_clicked)

    message = QDBusMessage.createMethodCall(
        _PORTAL_SERVICE, _PORTAL_PATH, _PORTAL_IFACE, "AddNotification"
    )
    # a dict goes as a{sv}, as the portal wants it
    message.setArguments(
        [
            note_id,
            {"title": title, "body": body, "default-action": CLICKED_ACTION},
        ]
    )

    watcher = QDBusPendingCallWatcher(bus.asyncCall(message, _PORTAL_TIMEOUT_MS))
    _waiting.add(watcher)
    watcher.finished.connect(_portal_answered)

    return True


# the portal's answers waited for, kept until they come
_waiting: set = set()


def _portal_answered(watcher: QDBusPendingCallWatcher) -> None:
    _waiting.discard(watcher)
    watcher.deleteLater()

    # PyQt's watcher has no isError() of its own to ask
    reply = QDBusPendingReply(watcher)

    if reply.isError():
        logger.warning(f"Notification portal: {reply.error().message()}")


class _ClickListener(QObject):
    """Hears the portal say a note was clicked."""

    def __init__(self) -> None:
        super().__init__()

        self._is_connected = False
        self._on_clicked: dict[str, Callable[[], None]] = {}

    def wait_for(
        self, bus: QDBusConnection, note_id: str, on_clicked: Callable[[], None]
    ) -> None:
        self._on_clicked[note_id] = on_clicked

        if not self._is_connected:
            self._is_connected = bus.connect(
                _PORTAL_SERVICE,
                _PORTAL_PATH,
                _PORTAL_IFACE,
                "ActionInvoked",
                self.invoked,
            )

    # typed, for PyQt to hand it the message
    @pyqtSlot(QDBusMessage)
    def invoked(self, message: QDBusMessage) -> None:
        # the note's id, the action and its parameters
        args = message.arguments()

        if len(args) < 2 or args[1] != CLICKED_ACTION:
            return

        on_clicked = self._on_clicked.get(args[0])
        if on_clicked is not None:
            on_clicked()


_click_listener: _ClickListener | None = None


def _listener() -> _ClickListener:
    global _click_listener

    if _click_listener is None:
        _click_listener = _ClickListener()

    return _click_listener
