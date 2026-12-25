"""Keys a tool window of the player, or a control in one, keeps for itself.

The player's shortcuts work in its tool windows too (Qt matches a window's
shortcut in a Qt.Tool window of it): Space would play or pause, Tab go to
the next video. A key the window or a control uses itself is claimed first,
on its ShortcutOverride, in its event():

    def event(self, event):
        if claims_own_key(event, self._is_own_key):
            return True
        return super().event(event)
"""

from collections.abc import Callable

from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QKeyEvent


def is_plain(event: QKeyEvent) -> bool:
    """No modifier held, the keypad's aside."""

    return not event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier


def claims_own_key(event: QEvent, is_own: Callable[[QKeyEvent], bool]) -> bool:
    """Whether the event asks for a key that is its own, now claimed: the
    player's shortcut on it doesn't fire, the key comes as a key press."""

    if (
        isinstance(event, QKeyEvent)
        and event.type() == QEvent.Type.ShortcutOverride
        and is_own(event)
    ):
        event.accept()
        return True
    return False
