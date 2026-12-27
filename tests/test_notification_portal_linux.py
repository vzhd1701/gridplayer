"""The tray's note through the notification portal, as in the Flatpak."""

import pytest

pytest.importorskip("PyQt6.QtDBus")

from PyQt6.QtDBus import QDBusMessage

from gridplayer.utils.system import notification_portal_linux as portal


def _signal(*args):
    message = QDBusMessage.createSignal(
        "/org/freedesktop/portal/desktop",
        "org.freedesktop.portal.Notification",
        "ActionInvoked",
    )
    message.setArguments(list(args))
    return message


class FakeBus:
    def __init__(self):
        self.connected = 0

    def connect(self, *args):
        self.connected += 1
        return True


def test_a_click_on_the_note_reaches_its_own():
    listener = portal._ClickListener()
    bus = FakeBus()
    clicked = []

    listener.wait_for(bus, "tray-note", lambda: clicked.append("tray"))
    listener.wait_for(bus, "other", lambda: clicked.append("other"))

    listener.invoked(_signal("tray-note", portal.CLICKED_ACTION, []))

    assert clicked == ["tray"]
    assert bus.connected == 1


def test_other_actions_and_notes_left_alone():
    listener = portal._ClickListener()
    clicked = []
    listener.wait_for(FakeBus(), "tray-note", lambda: clicked.append("tray"))

    listener.invoked(_signal("tray-note", "app.other", []))
    listener.invoked(_signal("someone-else", portal.CLICKED_ACTION, []))
    listener.invoked(_signal("tray-note"))

    assert clicked == []


def test_no_session_bus_says_so():
    # the tests' session bus points at nothing
    assert portal.show_note("tray-note", "title", "text", lambda: None) is False
