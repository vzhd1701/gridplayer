"""How a key, a click, a drag or a turn of the wheel is written in the keymap.
What each action is set to is in params/keymap.py."""

from __future__ import annotations

from enum import Enum, auto
from typing import Self

from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QKeyEvent, QKeySequence, QMouseEvent, QWheelEvent


class WheelDirection(Enum):
    UP = auto()
    DOWN = auto()
    LEFT = auto()
    RIGHT = auto()


# One notch of a plain mouse wheel, in the eighths of a degree Qt counts a
# turn in.
WHEEL_NOTCH = 120

# Left that long, what a wheel turned short of a notch is let go, so that a
# brush of a touchpad does not finish a notch begun minutes before.
WHEEL_PAUSE_MS = 500


class WheelNotches:
    """Whole notches out of a wheel's turns, however finely it reports them.

    A plain mouse wheel reports each notch as it clicks. A touchpad or a
    smooth scrolling wheel reports a notch in many small turns, and a
    shortcut fired on every one of them would seek or zoom many times over
    for one stroke. Turns are added up here and a shortcut fired once for
    each whole notch they come to. Turned the other way, on the other axis
    or with other keys held, it starts over.
    """

    def __init__(self) -> None:
        self._rest = 0
        self._turned = None
        self._last_ms = None

    def notches(self, event: QWheelEvent) -> int:
        """How many notches the wheel has come to with this turn."""

        delta = event.angleDelta()
        is_vertical = delta.y() != 0
        turn = delta.y() if is_vertical else delta.x()
        turned = (is_vertical, turn > 0, event.modifiers())

        ms = event.timestamp()
        is_paused = self._last_ms is not None and ms - self._last_ms > WHEEL_PAUSE_MS

        if turned != self._turned or is_paused:
            self._rest = 0

        self._turned = turned
        self._last_ms = ms

        self._rest += abs(turn)
        notches, self._rest = divmod(self._rest, WHEEL_NOTCH)

        return notches


# The key held while a video is dropped, to drop it the other way, as the
# keymap stores it. Meta is not one: the desktop has it, and on macOS it is
# the Control key, with which a click is a right click.
HOLD_KEYS = {
    "Hold Shift": Qt.KeyboardModifier.ShiftModifier,
    "Hold Ctrl": Qt.KeyboardModifier.ControlModifier,
    "Hold Alt": Qt.KeyboardModifier.AltModifier,
}


class DragProblem(Enum):
    """Why a mouse drag cannot be one to set."""

    NOT_A_DRAG = auto()
    # with the left button and no key, it moves the video to another cell
    MOVES_VIDEO = auto()
    # the menu opens on the press on X11 and macOS, before it is a drag
    RIGHT_BUTTON = auto()
    # the desktop's, and on macOS the Control key, which makes a right click
    META = auto()


class MouseButtonSequence:
    modifier_map = {
        Qt.KeyboardModifier.ControlModifier: "Ctrl",
        Qt.KeyboardModifier.AltModifier: "Alt",
        Qt.KeyboardModifier.ShiftModifier: "Shift",
        Qt.KeyboardModifier.MetaModifier: "Meta",
    }

    click_map = {
        Qt.MouseButton.LeftButton: "Click",
        Qt.MouseButton.RightButton: "Right-Click",
        Qt.MouseButton.MiddleButton: "Middle-Click",
        Qt.MouseButton.BackButton: "Back-Click",
        Qt.MouseButton.ForwardButton: "Forward-Click",
        Qt.MouseButton.TaskButton: "Task-Click",
        Qt.MouseButton.ExtraButton4: "Click-4",
        Qt.MouseButton.ExtraButton5: "Click-5",
        Qt.MouseButton.ExtraButton6: "Click-6",
        Qt.MouseButton.ExtraButton7: "Click-7",
        Qt.MouseButton.ExtraButton8: "Click-8",
        Qt.MouseButton.ExtraButton9: "Click-9",
        Qt.MouseButton.ExtraButton10: "Click-10",
        Qt.MouseButton.ExtraButton11: "Click-11",
        Qt.MouseButton.ExtraButton12: "Click-12",
        Qt.MouseButton.ExtraButton13: "Click-13",
        Qt.MouseButton.ExtraButton14: "Click-14",
        Qt.MouseButton.ExtraButton15: "Click-15",
        Qt.MouseButton.ExtraButton16: "Click-16",
        Qt.MouseButton.ExtraButton17: "Click-17",
        Qt.MouseButton.ExtraButton18: "Click-18",
        Qt.MouseButton.ExtraButton19: "Click-19",
        Qt.MouseButton.ExtraButton20: "Click-20",
        Qt.MouseButton.ExtraButton21: "Click-21",
        Qt.MouseButton.ExtraButton22: "Click-22",
        Qt.MouseButton.ExtraButton23: "Click-23",
        Qt.MouseButton.ExtraButton24: "Click-24",
    }

    wheel_direction_map = {
        WheelDirection.UP: "Wheel-Up",
        WheelDirection.DOWN: "Wheel-Down",
        WheelDirection.LEFT: "Wheel-Left",
        WheelDirection.RIGHT: "Wheel-Right",
    }

    # the same buttons pressed and moved: "Middle-Drag", "Drag-4"
    drag_map = {
        button: name.replace("Click", "Drag") for button, name in click_map.items()
    }

    def __init__(self, sequence: str) -> None:
        *modifiers, button = sequence.split("+")
        if set(modifiers) - set(self.modifier_map.values()):
            raise ValueError("Bad mouse sequence")

        if button not in self.allowed_buttons:
            raise ValueError("Bad mouse sequence")

        self.modifiers = [m for m in self.modifier_map.values() if m in modifiers]
        self.button_name = button
        # the keys always in the same order, the one a press writes them in
        self.sequence = "+".join([*self.modifiers, button])

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, MouseButtonSequence):
            return NotImplemented
        return self.sequence == other.sequence

    def __hash__(self) -> int:
        return hash(self.sequence)

    def __str__(self) -> str:
        return self.sequence

    @property
    def allowed_buttons(self) -> set:
        double = {f"Double {button}" for button in self.click_map.values()}
        return {
            *self.click_map.values(),
            *self.wheel_direction_map.values(),
            *double,
            *self.drag_map.values(),
        }

    @property
    def is_wheel(self) -> bool:
        return self.button_name in self.wheel_direction_map.values()

    @property
    def is_drag(self) -> bool:
        return self.button_name in self.drag_map.values()

    @property
    def is_click(self) -> bool:
        return not self.is_wheel and not self.is_drag

    @property
    def drag_button(self) -> Qt.MouseButton | None:
        """The button a drag is made with, None if it is not a drag."""

        for button, name in self.drag_map.items():
            if name == self.button_name:
                return button

        return None

    @classmethod
    def is_mouse_sequence(cls, text: str) -> bool:
        try:
            cls(text)
        except ValueError:
            return False
        return True

    @classmethod
    def from_event(cls, event: QEvent) -> Self:
        # Press (capture UI) and Release (video actions) both map to Click
        if isinstance(event, QMouseEvent) and event.type() in (
            QEvent.Type.MouseButtonPress,
            QEvent.Type.MouseButtonRelease,
        ):
            return cls._convert_button(
                button=event.button(),
                is_double=False,
                wheel_direction=None,
                modifiers=event.modifiers(),
            )

        if (
            isinstance(event, QMouseEvent)
            and event.type() == QEvent.Type.MouseButtonDblClick
        ):
            return cls._convert_button(
                button=event.button(),
                is_double=True,
                wheel_direction=None,
                modifiers=event.modifiers(),
            )

        if isinstance(event, QWheelEvent):
            delta = event.angleDelta()
            if delta.y() > 0:
                wheel_direction = WheelDirection.UP
            elif delta.y() < 0:
                wheel_direction = WheelDirection.DOWN
            elif delta.x() > 0:
                wheel_direction = WheelDirection.LEFT
            elif delta.x() < 0:
                wheel_direction = WheelDirection.RIGHT
            else:
                raise ValueError("Empty wheel event")

            return cls._convert_button(
                button=None,
                is_double=False,
                wheel_direction=wheel_direction,
                modifiers=event.modifiers(),
            )

        raise ValueError("Unsupported event")

    @classmethod
    def from_drag_press(
        cls, button: Qt.MouseButton, modifiers: Qt.KeyboardModifier
    ) -> Self:
        """The drag a press starts, with the keys held as it went down."""

        return cls._convert_button(
            button=button,
            is_double=False,
            wheel_direction=None,
            modifiers=modifiers,
            is_drag=True,
        )

    @classmethod
    def _convert_button(
        cls,
        button: Qt.MouseButton | None,
        is_double: bool,
        wheel_direction: WheelDirection | None,
        modifiers: Qt.KeyboardModifier,
        is_drag: bool = False,
    ) -> Self:
        if button is not None and is_drag:
            key_name = cls.drag_map.get(button)
        elif button is not None:
            key_name = cls.click_map.get(button)
        elif wheel_direction is not None:
            key_name = cls.wheel_direction_map[wheel_direction]
        else:
            key_name = None

        if not key_name:
            raise ValueError("Bad mouse sequence")

        if is_double:
            key_name = f"Double {key_name}"

        sequence = [key for mod, key in cls.modifier_map.items() if modifiers & mod]
        sequence.append(key_name)
        return cls("+".join(sequence))


def normalize_shortcut(shortcut: str) -> str | None:
    """Canonical form for conflict checks and QAction binding.

    Keyboard chords are round-tripped through ``QKeySequence.PortableText`` so
    ``u`` and ``U`` (etc.) compare equal. Mouse sequences are validated as-is.
    Returns None if the shortcut is empty or not a valid keyboard/mouse chord.

    Main-keyboard Return and keypad Enter are stored as the single logical name
    ``Enter`` (see ``qkeysequences_for_shortcut`` for applying both physical keys).
    """
    if not shortcut or not str(shortcut).strip():
        return None

    text = str(shortcut).strip()
    if text in HOLD_KEYS:
        return text

    if MouseButtonSequence.is_mouse_sequence(text):
        return str(MouseButtonSequence(text))

    seq = QKeySequence(text, QKeySequence.SequenceFormat.PortableText)
    portable = seq.toString(QKeySequence.SequenceFormat.PortableText)
    if not portable:
        # e.g. unknown key names → count may be >0 but string is empty
        return None
    # PortableText uses "Return" for the main Enter key and "Enter" for numpad.
    # Users expect one "Enter" binding for both.
    return portable.replace("Return", "Enter")


def qkeysequences_for_shortcut(shortcut: str) -> list[QKeySequence]:
    """Build QKeySequence list for a normalized keyboard shortcut string.

    Logical ``Enter`` (with optional modifiers) is expanded to both main-keyboard
    Return and keypad Enter so either key triggers the action.
    """
    if MouseButtonSequence.is_mouse_sequence(shortcut):
        return []

    variants = [shortcut]
    parts = shortcut.split("+")
    if parts and parts[-1] == "Enter":
        variants.append(
            "+".join([*parts[:-1], "Return"]) if len(parts) > 1 else "Return"
        )
    elif parts and parts[-1] == "Return":
        variants.append("+".join([*parts[:-1], "Enter"]) if len(parts) > 1 else "Enter")

    result: list[QKeySequence] = []
    seen_codes: set[int] = set()
    for variant in variants:
        seq = QKeySequence(variant, QKeySequence.SequenceFormat.PortableText)
        if not seq.count():
            continue
        code = seq[0].toCombined()
        if code in seen_codes:
            continue
        if not seq.toString(QKeySequence.SequenceFormat.PortableText):
            continue
        seen_codes.add(code)
        result.append(seq)
    return result


def normalize_shortcuts(shortcuts: list[str] | None) -> list[str]:
    """Normalize a list, drop invalids, preserve order, unique."""
    if not shortcuts:
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in shortcuts:
        normalized = normalize_shortcut(item)
        if normalized is None or normalized in seen:
            continue
        seen.add(normalized)
        result.append(normalized)
    return result


def drag_problem(shortcut: str) -> DragProblem | None:
    """Why a drag cannot be set, None if it can."""

    try:
        sequence = MouseButtonSequence(shortcut)
    except ValueError:
        return DragProblem.NOT_A_DRAG

    if not sequence.is_drag:
        return DragProblem.NOT_A_DRAG

    if "Meta" in sequence.modifiers:
        return DragProblem.META

    if sequence.drag_button == Qt.MouseButton.RightButton:
        return DragProblem.RIGHT_BUTTON

    if sequence.drag_button == Qt.MouseButton.LeftButton and not sequence.modifiers:
        return DragProblem.MOVES_VIDEO

    return None


# the modifier each modifier key is
KEY_MODIFIERS = {
    Qt.Key.Key_Shift: Qt.KeyboardModifier.ShiftModifier,
    Qt.Key.Key_Control: Qt.KeyboardModifier.ControlModifier,
    Qt.Key.Key_Alt: Qt.KeyboardModifier.AltModifier,
    Qt.Key.Key_Meta: Qt.KeyboardModifier.MetaModifier,
}


def modifiers_after(event: QKeyEvent) -> Qt.KeyboardModifier:
    """The modifiers held once a key is pressed or let go of: the event of
    a modifier's own key may still have them as they were before it."""

    modifiers = event.modifiers()
    modifier = KEY_MODIFIERS.get(event.key())
    if modifier is None:
        return modifiers
    if event.type() == QEvent.Type.KeyRelease:
        return modifiers & ~modifier
    return modifiers | modifier


def normalize_key_sequence(seq: QKeySequence) -> str:
    """Portable single-chord string matching ACTIONS style."""
    text = seq.toString(QKeySequence.SequenceFormat.PortableText)
    if not text:
        return ""
    text = text.split(", ")[0]
    # Same logical Enter as normalize_shortcut
    return text.replace("Return", "Enter")


def key_sequence_from_event(event: QKeyEvent) -> str | None:
    """Build a single portable shortcut string from a key event, or None if incomplete."""
    key = event.key()
    if key in (
        Qt.Key.Key_Control,
        Qt.Key.Key_Shift,
        Qt.Key.Key_Alt,
        Qt.Key.Key_Meta,
        Qt.Key.Key_AltGr,
        Qt.Key.Key_unknown,
    ):
        return None

    modifiers = event.modifiers()
    modifiers &= ~(
        Qt.KeyboardModifier.KeypadModifier | Qt.KeyboardModifier.GroupSwitchModifier
    )

    if key == Qt.Key.Key_Backtab:
        key = Qt.Key.Key_Tab
        modifiers |= Qt.KeyboardModifier.ShiftModifier

    return normalize_key_sequence(QKeySequence(modifiers.value | key))


def split_shortcuts(shortcuts: list[str]) -> tuple[list[str], list[str]]:
    """Split into (keyboard_shortcuts, mouse_shortcuts). Inputs should be normalized."""
    keyboard: list[str] = []
    mouse: list[str] = []
    for sc in normalize_shortcuts(shortcuts):
        if MouseButtonSequence.is_mouse_sequence(sc):
            mouse.append(sc)
        else:
            keyboard.append(sc)
    return keyboard, mouse
