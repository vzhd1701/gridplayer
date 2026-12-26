"""The windows adding a shortcut to an action: keys, the mouse, or a drag."""

from __future__ import annotations

from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QShowEvent
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from gridplayer.params import env
from gridplayer.params.keymap import shares_keys
from gridplayer.utils.keymap import (
    HOLD_KEYS,
    DragProblem,
    MouseButtonSequence,
    drag_problem,
    normalize_shortcut,
)
from gridplayer.utils.qt import translate
from gridplayer.utils.there import there
from gridplayer.widgets.keymap_fields import (
    KeySequenceCapture,
    MouseDragField,
    MouseShortcutField,
)
from gridplayer.widgets.keymap_model import format_shortcuts, path_txt
from gridplayer.widgets.messagebox import QCustomMessageBox

# Keys hard to capture via QKeySequenceEdit (consumed by the dialog / line edit)
SPECIAL_KEYS = (
    "Enter",
    "Esc",
    "Tab",
    "Ctrl+Tab",
    "Ctrl+Shift+Tab",
    "Shift+Tab",
)


def _drag_problem_text(problem: DragProblem) -> str:
    if problem is DragProblem.MOVES_VIDEO:
        return translate(
            "Keymap",
            "A plain drag with the left button moves the video to another"
            " cell. Hold a key with it, or press another button.",
        )

    if problem is DragProblem.RIGHT_BUTTON:
        return translate(
            "Keymap", "The right button opens the menu, it cannot be dragged with."
        )

    if problem is DragProblem.META:
        return translate(
            "Keymap",
            "Meta cannot be held for a drag: the system keeps it for itself.",
        )

    return translate("Keymap", "This is not a mouse drag.")


def _mouse_keys_note(sequence: str) -> str | None:
    """Why a mouse shortcut with these keys might not reach the player."""

    if not env.IS_LINUX or not MouseButtonSequence.is_mouse_sequence(sequence):
        return None

    modifiers = MouseButtonSequence(sequence).modifiers

    if "Alt" not in modifiers and "Meta" not in modifiers:
        return None

    return translate(
        "Keymap",
        "Many Linux desktops use Alt or Super with the mouse to move and"
        " resize windows, so it may never reach the player.",
    )


class _AddShortcutDialogBase(QDialog):
    """Shared shell for keyboard / mouse add dialogs.

    If another action already uses the chord, a compact warning is shown live;
    on accept the user can reassign (steal) it or cancel.
    """

    def __init__(
        self,
        *,
        action_title: str,
        path: list[str],
        existing_shortcuts: list[str],
        conflict_map: dict[str, list[tuple[str, str]]],
        shared_map: dict[str, list[tuple[str, str]]] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self._existing = list(existing_shortcuts)
        self._conflict_map = conflict_map  # shortcut -> [(action_id, display_path)]
        # the same, of those it would share it with (see shares_keys)
        self._shared_map = shared_map or {}
        self._action_title = action_title
        self._path = list(path)
        self._result_sequence = ""
        self._conflicts_for_result: list[tuple[str, str]] = []
        self._clear_button: QPushButton | None = None

        self.setWindowTitle(self._window_title())
        self.setMinimumWidth(self._dialog_min_width())

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        path_label = QLabel(path_txt(path, action_title), self)
        path_label.setWordWrap(True)
        font = path_label.font()
        font.setBold(True)
        path_label.setFont(font)
        layout.addWidget(path_label)

        if existing_shortcuts:
            existing_lbl = QLabel(
                #: keys is as "Ctrl+P, F5"
                translate("Keymap", "Current shortcuts: {keys}").format(
                    keys=format_shortcuts(existing_shortcuts)
                ),
                self,
            )
            existing_lbl.setWordWrap(True)
            existing_lbl.setStyleSheet("color: #888;")
            layout.addWidget(existing_lbl)

        layout.addWidget(self._create_input_row())

        # why the shortcut cannot be, or might not work where it is
        self._note_label = QLabel(self)
        self._note_label.setWordWrap(True)
        self._note_label.setStyleSheet("color: #888;")
        self._note_label.setVisible(False)
        layout.addWidget(self._note_label)

        self._warning_frame = QFrame(self)
        self._warning_frame.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed
        )
        warning_layout = QVBoxLayout(self._warning_frame)
        warning_layout.setContentsMargins(0, 4, 0, 0)
        warning_layout.setSpacing(2)

        self._warning_title = QLabel(
            translate("Keymap", "This shortcut is already used by:"),
            self._warning_frame,
        )
        self._warning_title.setStyleSheet("color: #c44; font-weight: bold;")
        warning_layout.addWidget(self._warning_title)

        self._conflict_label = QLabel(self._warning_frame)
        self._conflict_label.setWordWrap(True)
        self._conflict_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self._conflict_label.setStyleSheet("color: #c44;")
        warning_layout.addWidget(self._conflict_label)

        # Collapsed by default — height 0 so the dialog can shrink cleanly
        self._set_warning_expanded(False)
        layout.addWidget(self._warning_frame)

        layout.addStretch()

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            Qt.Orientation.Horizontal,
            self,
        )
        self._buttons.accepted.connect(self._on_accept)
        self._buttons.rejected.connect(self.reject)

        self._ok_button = there(
            self._buttons.button(QDialogButtonBox.StandardButton.Ok),
            "The window has no OK button",
        )
        self._ok_button.setEnabled(False)
        layout.addWidget(self._buttons)

        self._compact_height: int | None = None

    def _dialog_min_width(self) -> int:
        return 480

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        # Remember height without the conflict panel for reliable shrink-back
        if self._compact_height is None and not self._warning_frame.isVisibleTo(self):
            self._compact_height = self.sizeHint().height()
            self.resize(max(self.width(), self.minimumWidth()), self._compact_height)

    def _window_title(self) -> str:
        raise NotImplementedError

    def _create_input_row(self) -> QWidget:
        raise NotImplementedError

    def _current_sequence(self) -> str:
        raise NotImplementedError

    def _clear_sequence(self) -> None:
        raise NotImplementedError

    def _make_clear_button(self, parent: QWidget) -> QPushButton:
        btn = QPushButton(translate("Keymap", "Clear"), parent)
        btn.setToolTip(translate("Keymap", "Clear shortcut"))
        btn.setEnabled(False)
        btn.clicked.connect(self._clear_sequence)
        self._clear_button = btn
        return btn

    def _problem_for(self, seq: str) -> str | None:
        """Why a shortcut cannot be set here, None if it can."""
        return None

    def _note_for(self, seq: str) -> str | None:
        """What to know about a shortcut that can be set, if anything."""
        return None

    def _on_sequence_changed(self, _text: str = "") -> None:
        seq = self._current_sequence()
        has_seq = bool(seq)
        problem = self._problem_for(seq) if has_seq else None
        self._ok_button.setEnabled(has_seq and problem is None)
        if self._clear_button is not None:
            self._clear_button.setEnabled(has_seq)
        self._update_conflicts(seq)
        self._update_note(
            problem
            or (self._shared_note(seq) or self._note_for(seq) if has_seq else None)
        )

    def _shared_note(self, seq: str) -> str | None:
        """Who has the shortcut too, and where."""

        normalized = normalize_shortcut(seq) or seq
        shared = self._shared_map.get(normalized)
        if not shared:
            return None

        action_id, display = shared[0]
        if shares_keys(action_id):
            #: the strip is the row of small videos in the Fixed Strip mode; action is
            #: an action's name
            return translate(
                "Keymap", "On a video in the strip, {action} takes it."
            ).format(action=display)
        #: the strip is the row of small videos in the Fixed Strip mode; action is an
        #: action's name
        return translate("Keymap", "{action} keeps it outside the strip.").format(
            action=display
        )

    def _update_note(self, note: str | None) -> None:
        if (note or "") == self._note_label.text():
            return

        self._note_label.setText(note or "")
        self._note_label.setVisible(bool(note))
        self._relayout_dialog(expanding=self._warning_frame.isVisibleTo(self))

    def _conflicts_for(self, seq: str) -> list[tuple[str, str]]:
        if not seq:
            return []
        normalized = normalize_shortcut(seq) or seq
        return list(self._conflict_map.get(normalized, []))

    def _set_warning_expanded(self, expanded: bool) -> None:
        """Show/hide conflict panel and force zero height when collapsed."""
        if expanded:
            self._warning_frame.setMaximumHeight(16777215)
            self._warning_frame.setVisible(True)
        else:
            self._conflict_label.clear()
            self._warning_frame.setVisible(False)
            # Zero max height so layout sizeHint drops even if visibility lags
            self._warning_frame.setMaximumHeight(0)
            self._warning_frame.setMinimumHeight(0)

    def _update_conflicts(self, seq: str) -> None:
        conflicts = self._conflicts_for(seq)
        if not conflicts:
            if (
                self._warning_frame.maximumHeight() == 0
                and not self._warning_frame.isVisible()
            ):
                return
            self._set_warning_expanded(False)
            self._relayout_dialog(expanding=False)
            return

        # One shortcut → one action; show a single compact owner line
        _action_id, display = conflicts[0]
        self._conflict_label.setText(display)

        self._set_warning_expanded(True)
        self._relayout_dialog(expanding=True)

    def _relayout_dialog(self, *, expanding: bool) -> None:
        """Grow or shrink after the conflict panel toggles."""
        layout = self.layout()
        if layout is not None:
            layout.invalidate()
            layout.activate()
        self.updateGeometry()

        width = max(self.width(), self.minimumWidth(), self.sizeHint().width())

        if expanding or self._note_label.isVisibleTo(self):
            height = self.sizeHint().height()
            self.resize(width, height)
        else:
            # Prefer the measured compact height; fall back to sizeHint
            if self._compact_height is None:
                self._compact_height = self.sizeHint().height()
            height = self._compact_height
            self.resize(width, height)

    def _on_accept(self) -> None:
        seq = normalize_shortcut(self._current_sequence())
        if not seq or self._problem_for(seq):
            return

        conflicts = self._conflicts_for(seq)
        if conflicts and not self._confirm_reassign(seq, conflicts):
            return

        self._conflicts_for_result = conflicts
        self._result_sequence = seq
        self.accept()

    def _confirm_reassign(self, seq: str, conflicts: list[tuple[str, str]]) -> bool:
        """Ask whether to steal the shortcut from the other action. False = cancel."""
        _action_id, display = conflicts[0]
        return QCustomMessageBox.confirm(
            self,
            translate("Keymap", "Shortcut already in use"),
            translate("Keymap", "Reassign «{key}»?").format(key=seq),
            translate("Keymap", "Reassign"),
            info=translate(
                "Keymap", "It's used by “{action}”. It will be removed from there."
            ).format(action=display),
            icon=QMessageBox.Icon.Warning,
        )

    def result_sequence(self) -> str:
        return self._result_sequence

    def conflicts(self) -> list[tuple[str, str]]:
        return list(self._conflicts_for_result)


class AddKeyboardShortcutDialog(_AddShortcutDialogBase):
    def _window_title(self) -> str:
        return translate("Keymap", "Add keyboard shortcut")

    def _dialog_min_width(self) -> int:
        return 560

    def _create_input_row(self) -> QWidget:
        row = QWidget(self)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self._key_edit = KeySequenceCapture(row)
        self._key_edit.sequence_text_changed.connect(self._on_sequence_changed)
        layout.addWidget(self._key_edit, 1)

        layout.addWidget(self._make_clear_button(row))

        self._special_btn = QToolButton(row)
        self._special_btn.setText("+")
        self._special_btn.setToolTip(
            translate("Keymap", "Insert special key (Enter, Esc, Tab, …)")
        )
        self._special_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self._special_btn)
        for key in SPECIAL_KEYS:
            menu.addAction(key, lambda k=key: self._set_special(k))
        self._special_btn.setMenu(menu)
        layout.addWidget(self._special_btn)

        return row

    def _set_special(self, key: str) -> None:
        self._key_edit.set_sequence_text(key)

    def _current_sequence(self) -> str:
        return self._key_edit.sequence_text()

    def _clear_sequence(self) -> None:
        self._key_edit.clear_sequence()


class AddMouseShortcutDialog(_AddShortcutDialogBase):
    field_class = MouseShortcutField

    def _window_title(self) -> str:
        return translate("Keymap", "Add mouse shortcut")

    def _create_input_row(self) -> QWidget:
        row = QWidget(self)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self._mouse_field = self.field_class(row)
        self._mouse_field.sequence_changed.connect(self._on_sequence_changed)
        layout.addWidget(self._mouse_field, 1)

        layout.addWidget(self._make_clear_button(row))

        return row

    def _current_sequence(self) -> str:
        return self._mouse_field.sequence()

    def _clear_sequence(self) -> None:
        self._mouse_field.clear()

    def _note_for(self, seq: str) -> str | None:
        return _mouse_keys_note(seq)


class AddDragShortcutDialog(AddMouseShortcutDialog):
    """A drag for a gesture: a button pressed with keys held, then moved."""

    def __init__(self, *, hold_key: str | None = None, **kwargs: Any) -> None:
        # the key held to switch a drop, which a drag with it alone takes
        # before the drop has it
        self._hold_key = hold_key

        super().__init__(**kwargs)

    field_class = MouseDragField

    def _window_title(self) -> str:
        return translate("Keymap", "Add mouse drag")

    def _problem_for(self, seq: str) -> str | None:
        problem = drag_problem(seq)
        return None if problem is None else _drag_problem_text(problem)

    def _note_for(self, seq: str) -> str | None:
        hold_key = self._hold_key or ""
        drag = MouseButtonSequence(seq)

        is_hold_key_drag = (
            hold_key in HOLD_KEYS
            and drag.drag_button == Qt.MouseButton.LeftButton
            and drag.modifiers == [hold_key.removeprefix("Hold ")]
        )

        if not is_hold_key_drag:
            return super()._note_for(seq)

        #: key is a key, as "Ctrl"
        return translate(
            "Keymap",
            "{key} is also held to switch where a video is dropped. Held before"
            " the press, it will start this drag instead of moving the video;"
            " pressed once the video is moving, it still switches the drop.",
        ).format(key=drag.modifiers[0])
