import pytest
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QKeyEvent

from gridplayer.utils.own_keys import claims_own_key, is_plain


def _key(key, modifiers=Qt.KeyboardModifier.NoModifier, kind=None):
    return QKeyEvent(kind or QEvent.Type.ShortcutOverride, key, modifiers)


@pytest.mark.parametrize(
    ("modifiers", "plain"),
    [
        (Qt.KeyboardModifier.NoModifier, True),
        (Qt.KeyboardModifier.KeypadModifier, True),
        (Qt.KeyboardModifier.ShiftModifier, False),
        (
            Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.KeypadModifier,
            False,
        ),
    ],
)
def test_plain_is_no_modifier_but_the_keypad(modifiers, plain):
    assert is_plain(_key(Qt.Key.Key_Up, modifiers)) is plain


def test_its_own_key_is_claimed():
    event = _key(Qt.Key.Key_Space)
    event.ignore()

    assert claims_own_key(event, lambda key: key.key() == Qt.Key.Key_Space)
    assert event.isAccepted()


def test_another_key_is_left_to_the_player():
    event = _key(Qt.Key.Key_Tab)
    event.ignore()

    assert not claims_own_key(event, lambda key: key.key() == Qt.Key.Key_Space)
    assert not event.isAccepted()


def test_only_a_shortcut_override_is_claimed():
    event = _key(Qt.Key.Key_Space, kind=QEvent.Type.KeyPress)

    assert not claims_own_key(event, lambda _key: True)
