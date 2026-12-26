"""The fields a shortcut is pressed into: of keys, of the mouse, and of a drag."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QKeyEvent, QMouseEvent, QWheelEvent
from PyQt6.QtWidgets import QFrame, QLabel, QLineEdit, QVBoxLayout, QWidget

from gridplayer.utils.keymap import MouseButtonSequence, key_sequence_from_event
from gridplayer.utils.qt import translate

MOUSE_PLACEHOLDER = translate(
    "Keymap",
    "Enter shortcut here: single or double-click, scroll the wheel,"
    " modify with Ctrl, Alt and Shift",
)

DRAG_PLACEHOLDER = translate(
    "Keymap",
    "Press a mouse button here, holding Ctrl, Alt or Shift if the drag"
    " is to be made with them",
)


class KeySequenceCapture(QLineEdit):
    """Single-chord shortcut capture without QKeySequenceEdit's multi-key ``, …`` UI."""

    sequence_text_changed = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._sequence = ""

        self.setReadOnly(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.setClearButtonEnabled(False)
        #: placeholder of the box that records a shortcut as it is pressed
        self.setPlaceholderText(translate("Keymap", "Press a shortcut…"))
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

    def sequence_text(self) -> str:
        return self._sequence

    def set_sequence_text(self, text: str) -> None:
        self._sequence = text or ""
        self.setText(self._sequence)
        self.sequence_text_changed.emit(self._sequence)

    def clear_sequence(self) -> None:
        self.set_sequence_text("")

    def keyPressEvent(self, event: QKeyEvent) -> None:
        # Allow dialog Escape / default buttons only when field is empty? Still
        # capture Esc as a bindable key (also available via the + menu).
        text = key_sequence_from_event(event)
        if text is None:
            # Incomplete (modifier-only) — ignore without clearing
            event.accept()
            return

        self.set_sequence_text(text)
        event.accept()

    def keyReleaseEvent(self, event: QKeyEvent) -> None:
        event.accept()


class MouseShortcutField(QFrame):
    """Gray rounded capture area for mouse shortcuts."""

    sequence_changed = pyqtSignal(str)

    placeholder = MOUSE_PLACEHOLDER

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._sequence = ""

        self.setObjectName("MouseShortcutField")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumHeight(72)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(self.placeholder)

        self.setStyleSheet(
            """
            QFrame#MouseShortcutField {
                background-color: #6a6a6a;
                border-radius: 10px;
                border: 1px solid #555;
            }
            QFrame#MouseShortcutField:focus {
                border: 1px solid #bbb;
            }
            QLabel {
                color: #eee;
                background: transparent;
                border: none;
            }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)

        self._label = QLabel(self.placeholder, self)
        self._label.setWordWrap(True)
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._label.setStyleSheet("color: #ccc; font-style: italic;")
        layout.addWidget(self._label)

    def sequence(self) -> str:
        return self._sequence

    def set_sequence(self, sequence: str) -> None:
        self._sequence = sequence or ""
        if self._sequence:
            self._label.setText(self._sequence)
            self._label.setStyleSheet(
                "color: #fff; font-style: normal; font-weight: bold;"
            )
        else:
            self._label.setText(self.placeholder)
            self._label.setStyleSheet("color: #ccc; font-style: italic;")
        self.sequence_changed.emit(self._sequence)

    def clear(self) -> None:
        self.set_sequence("")

    def mousePressEvent(self, event: QMouseEvent) -> None:
        try:
            seq = MouseButtonSequence.from_event(event)
        except ValueError:
            event.accept()
            return
        self.set_sequence(str(seq))
        event.accept()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        try:
            seq = MouseButtonSequence.from_event(event)
        except ValueError:
            event.accept()
            return
        self.set_sequence(str(seq))
        event.accept()

    def wheelEvent(self, event: QWheelEvent) -> None:
        try:
            seq = MouseButtonSequence.from_event(event)
        except ValueError:
            event.accept()
            return
        self.set_sequence(str(seq))
        event.accept()


class MouseDragField(MouseShortcutField):
    """The same capture area for a drag: the button pressed, the keys held.

    A press is all it takes; a double-click or the wheel is no drag.
    """

    placeholder = DRAG_PLACEHOLDER

    def mousePressEvent(self, event: QMouseEvent) -> None:
        try:
            seq = MouseButtonSequence.from_drag_press(event.button(), event.modifiers())
        except ValueError:
            event.accept()
            return
        self.set_sequence(str(seq))
        event.accept()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        event.accept()

    def wheelEvent(self, event: QWheelEvent) -> None:
        event.accept()
