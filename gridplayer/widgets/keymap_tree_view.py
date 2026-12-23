"""Shortcut / keymap editor widgets for Settings.

Builds a non-editable tree of actions from ``params.menu`` / ``params.actions``,
with filtering, non-default highlighting, and dialogs to add keyboard / mouse
bindings.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from PyQt6.QtCore import QModelIndex, QSortFilterProxyModel, Qt, pyqtSignal
from PyQt6.QtGui import (
    QIcon,
    QStandardItem,
    QStandardItemModel,
)
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QProxyStyle,
    QPushButton,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QToolButton,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from gridplayer.dialogs.messagebox import QCustomMessageBox
from gridplayer.params import env
from gridplayer.params.action_ids import old_name_of
from gridplayer.params.actions import ACTIONS
from gridplayer.params.gestures import (
    GESTURE_DROP_SWITCH,
    GESTURES,
    GestureKind,
    gesture_title,
)
from gridplayer.params.menu import SECTIONS, SUBMENUS
from gridplayer.utils import later
from gridplayer.utils.keymap import (
    HOLD_KEYS,
    DragProblem,
    KeymapOverrides,
    MouseButtonSequence,
    default_keymap,
    default_shortcuts,
    drag_problem,
    key_sequence_from_event,
    merge_keymap,
    normalize_shortcut,
    normalize_shortcuts,
    shares_keys,
    sparse_overrides,
)
from gridplayer.utils.qt import translate
from gridplayer.utils.text_search import Query
from gridplayer.widgets.custom_menu import ICON_SIZE, CustomMenu, checked_icon
from gridplayer.widgets.settings_controls import RoundedBox, Switch, ToggleLabel

# a filter of words alone, which may be in any order
_WORDS = re.compile(r"[\w\s]+")

# ---------------------------------------------------------------------------
# Model roles
# ---------------------------------------------------------------------------

DATA_ACTION_ID = Qt.ItemDataRole.UserRole + 10
DATA_SHORTCUTS = Qt.ItemDataRole.UserRole + 11  # list[str]
DATA_DEFAULT_SHORTCUTS = Qt.ItemDataRole.UserRole + 12  # list[str]
DATA_IS_MODIFIED = Qt.ItemDataRole.UserRole + 13
DATA_IS_ACTION = Qt.ItemDataRole.UserRole + 14
DATA_PATH = Qt.ItemDataRole.UserRole + 15  # list[str] breadcrumb titles
DATA_EXPANDED = Qt.ItemDataRole.UserRole + 16
DATA_SEARCH_TEXT = Qt.ItemDataRole.UserRole + 17
DATA_HAS_MODIFIED_CHILD = Qt.ItemDataRole.UserRole + 18
# what a row is set to: an action's shortcuts, a gesture's drags, or the key
# held through a drop, see GestureKind; None for an action
DATA_KIND = Qt.ItemDataRole.UserRole + 19

SECTION_TITLES = {
    "video_active": translate("Keymap", "Single video"),
    "video_all": translate("Keymap", "All videos"),
    "playlist": translate("Keymap", "Playlist"),
    "program": translate("Keymap", "Program"),
}

GESTURES_TITLE = translate("Keymap", "Mouse drag")
GESTURES_ICON = "mouse-drag"

# Same theme icons as menu "Video", "[ALL]", "Playlist Settings", and "Settings"
SECTION_ICONS = {
    "video_active": "video",
    "video_all": "all",
    "playlist": "playlist-settings",
    "program": "settings",
}

# Filter scope for the search field (combo values)
FILTER_SCOPE_ALL = "all"
FILTER_SCOPE_NAME = "name"
FILTER_SCOPE_SHORTCUT = "shortcut"

# Keys hard to capture via QKeySequenceEdit (consumed by the dialog / line edit)
SPECIAL_KEYS = (
    "Enter",
    "Esc",
    "Tab",
    "Ctrl+Tab",
    "Ctrl+Shift+Tab",
    "Shift+Tab",
)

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


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _action_title(action: dict) -> str:
    # a title the menu fills in as it opens has a fixed one to go by here
    if "keymap_title" in action:
        return later.shown(action["keymap_title"])

    title = action["title"]
    if action.get("toggle") and isinstance(title, tuple):
        return "{} / {}".format(*map(later.shown, title))
    if isinstance(title, tuple):
        return later.shown(title[0])
    return later.shown(title)


def _action_icon(action: dict) -> str | None:
    icon = action.get("icon")
    if action.get("toggle") and isinstance(icon, tuple):
        return icon[0]
    if isinstance(icon, tuple):
        return icon[0]
    return icon


def _default_shortcuts(action: dict) -> list[str]:
    return default_shortcuts(action)


def _format_shortcuts(shortcuts: list[str] | None) -> str:
    if not shortcuts:
        return ""
    return ", ".join(shortcuts)


def _path_label(path: list[str], action_title: str) -> str:
    """e.g. «Play / Pause» in Single video > Audio"""
    if path:
        location = " > ".join(path)
        #: action is an action's name; path is the menu it is in, as "Single video >
        #: Audio"
        return translate("Keymap", "«{action}» in {path}").format(
            action=action_title, path=location
        )
    return translate("Keymap", "«{action}»").format(action=action_title)


# ---------------------------------------------------------------------------
# Small UI pieces
# ---------------------------------------------------------------------------


class KeySequenceCapture(QLineEdit):
    """Single-chord shortcut capture without QKeySequenceEdit's multi-key ``, …`` UI."""

    sequence_text_changed = pyqtSignal(str)

    def __init__(self, parent=None):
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

    def set_sequence_text(self, text: str):
        self._sequence = text or ""
        self.setText(self._sequence)
        self.sequence_text_changed.emit(self._sequence)

    def clear_sequence(self):
        self.set_sequence_text("")

    def keyPressEvent(self, event):
        # Allow dialog Escape / default buttons only when field is empty? Still
        # capture Esc as a bindable key (also available via the + menu).
        text = key_sequence_from_event(event)
        if text is None:
            # Incomplete (modifier-only) — ignore without clearing
            event.accept()
            return

        self.set_sequence_text(text)
        event.accept()

    def keyReleaseEvent(self, event):
        event.accept()


class NoFrameFocus(QProxyStyle):
    def drawPrimitive(self, element, option, painter, widget=None):
        if element == QStyle.PrimitiveElement.PE_FrameFocusRect:
            return
        super().drawPrimitive(element, option, painter, widget)

    def pixelMetric(self, metric, option=None, widget=None):
        if metric == QStyle.PixelMetric.PM_SmallIconSize:
            return ICON_SIZE
        return super().pixelMetric(metric, option, widget)


class HotkeysWidget(QWidget):
    """Right-aligned shortcut chips for a tree row."""

    style_base = """
        background-color: #777;
        color: #fff;
        border-radius: 6px;
        padding-left: 4px;
        padding-right: 4px;
        """

    style_selected = """
        padding-left: 3px;
        padding-right: 3px;
        border: 1px solid #fff;
        """

    style_modified = """
        color: #000;
        background-color: #fff;
        border: 1px solid #000;
        """

    def __init__(self, parent=None):
        super().__init__(parent)

        self.is_selected = False
        self.is_modified = False
        self._labels: list[QLabel] = []

        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 10, 0)
        self._layout.setSpacing(4)
        self._layout.addStretch()

    def set_selected(self, selected: bool):
        if self.is_selected == selected:
            return
        self.is_selected = selected
        self._apply_styles()

    def set_modified(self, modified: bool):
        if self.is_modified == modified:
            return
        self.is_modified = modified
        self._apply_styles()

    def set_keys(self, keys: list[str] | str | None):
        if isinstance(keys, str):
            keys = [k.strip() for k in keys.split(",") if k.strip()] if keys else []
        keys = keys or []

        while self._labels:
            label = self._labels.pop()
            self._layout.removeWidget(label)
            label.deleteLater()

        for key in keys:
            label = QLabel(key, self)
            label.setMaximumHeight(20)
            self._layout.addWidget(label)
            self._labels.append(label)

        self._apply_styles()
        self.setVisible(bool(keys))

    def _apply_styles(self):
        style = self.style_base
        if self.is_modified:
            style += self.style_modified
        if self.is_selected and not self.is_modified:
            style += self.style_selected
        for label in self._labels:
            label.setStyleSheet(style)

    @property
    def is_deleted(self) -> bool:
        try:
            self.objectName()
        except RuntimeError as e:
            if "has been deleted" in str(e):
                return True
            raise
        return False


class TreeItemDelegate(QStyledItemDelegate):
    def createEditor(self, parent, option, index):
        return HotkeysWidget(parent=parent)

    def setEditorData(self, editor: HotkeysWidget, index):
        shortcuts = index.data(DATA_SHORTCUTS) or []
        editor.set_keys(shortcuts)
        editor.set_modified(bool(index.data(DATA_IS_MODIFIED)))

    def paint(self, painter, option, index):
        is_action = bool(index.data(DATA_IS_ACTION))
        view = self.parent()

        if is_action and not view.isPersistentEditorOpen(index):
            view.openPersistentEditor(index)

        is_selected = bool(option.state & QStyle.StateFlag.State_Selected)

        edit_widget = view.indexWidget(index)
        if edit_widget and isinstance(edit_widget, HotkeysWidget):
            if not edit_widget.is_deleted:
                edit_widget.set_selected(is_selected)
                edit_widget.set_modified(bool(index.data(DATA_IS_MODIFIED)))
                # Keep chips in sync when model data changes
                shortcuts = index.data(DATA_SHORTCUTS) or []
                current = [lab.text() for lab in edit_widget._labels]
                if current != list(shortcuts):
                    edit_widget.set_keys(shortcuts)

        return super().paint(painter, option, index)


def _matcher(text: str) -> Callable[[str], bool] | None:
    """What a row's casefolded text is matched by: the text as typed, and,
    for words alone, every word in any order whatever the case and the
    accents, as the settings search finds them. None for no text."""

    needle = (text or "").strip().casefold()
    if not needle:
        return None
    if not _WORDS.fullmatch(needle):
        return lambda haystack: needle in haystack

    query = Query(needle)
    return lambda haystack: needle in haystack or query.is_in((haystack,))


class FilterProxyModel(QSortFilterProxyModel):
    """Filter by title / path / shortcuts; keep ancestors of matches.

    Uses plain substring match (not regex) so shortcut characters like ``+``
    work as typed; words alone match in any order too. Scope limits which
    fields are searched.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._modified_only = False
        self._matches: Callable[[str], bool] | None = None
        self._scope = FILTER_SCOPE_ALL
        self.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)

    def set_filter_text(self, text: str):
        self._matches = _matcher(text)
        self.invalidateFilter()

    def set_filter_scope(self, scope: str):
        if scope not in (
            FILTER_SCOPE_ALL,
            FILTER_SCOPE_NAME,
            FILTER_SCOPE_SHORTCUT,
        ):
            scope = FILTER_SCOPE_ALL
        if self._scope == scope:
            return
        self._scope = scope
        self.invalidateFilter()

    def set_modified_only(self, enabled: bool):
        self._modified_only = enabled
        self.invalidateFilter()

    def filterAcceptsRow(self, source_row, source_parent):
        model = self.sourceModel()
        idx = model.index(source_row, 0, source_parent)

        if model.hasChildren(idx):
            child_match = any(
                self.filterAcceptsRow(i, idx) for i in range(model.rowCount(idx))
            )
            if child_match:
                return True
            # Section / submenu name itself matches the text filter
            return self._row_matches_filter(idx) and not self._modified_only

        return self._row_matches_filter(idx) and self._row_matches_modified(idx)

    def _row_matches_filter(self, idx: QModelIndex) -> bool:
        return self._is_match(idx, self._matches)

    def _is_match(self, idx: QModelIndex, matches) -> bool:
        return matches is None or matches(self._search_haystack(idx))

    def count_matching(self, text: str) -> int:
        """How many actions this filter would show for the text."""

        matches = _matcher(text)
        model = self.sourceModel()

        def count(parent):
            found = 0
            for row in range(model.rowCount(parent)):
                idx = model.index(row, 0, parent)
                if model.hasChildren(idx):
                    found += count(idx)
                elif (
                    idx.data(DATA_IS_ACTION)
                    and self._is_match(idx, matches)
                    and self._row_matches_modified(idx)
                ):
                    found += 1
            return found

        return count(QModelIndex())

    def _search_haystack(self, idx: QModelIndex) -> str:
        """Build casefolded search text according to the active scope."""
        if self._scope == FILTER_SCOPE_SHORTCUT:
            parts = []
            for role in (DATA_SHORTCUTS, DATA_DEFAULT_SHORTCUTS):
                keys = idx.data(role) or []
                if isinstance(keys, (list, tuple)):
                    parts.extend(str(k) for k in keys)
                elif keys:
                    parts.append(str(keys))
            return " ".join(parts).casefold()

        if self._scope == FILTER_SCOPE_NAME:
            title = idx.data(Qt.ItemDataRole.DisplayRole) or ""
            path = idx.data(DATA_PATH) or []
            name = _search_name(idx.data(DATA_ACTION_ID) or "")
            parts = [str(title), name, *([str(p) for p in path] if path else [])]
            return " ".join(parts).casefold()

        # All: full search blob (title, path, English name, shortcuts, defaults)
        search = (
            idx.data(DATA_SEARCH_TEXT) or idx.data(Qt.ItemDataRole.DisplayRole) or ""
        )
        return str(search).casefold()

    def _row_matches_modified(self, idx: QModelIndex) -> bool:
        if not self._modified_only:
            return True
        return bool(idx.data(DATA_IS_MODIFIED) or idx.data(DATA_HAS_MODIFIED_CHILD))


# ---------------------------------------------------------------------------
# Mouse capture field (used in add-mouse dialog)
# ---------------------------------------------------------------------------


class MouseShortcutField(QFrame):
    """Gray rounded capture area for mouse shortcuts."""

    sequence_changed = pyqtSignal(str)

    placeholder = MOUSE_PLACEHOLDER

    def __init__(self, parent=None):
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

    def set_sequence(self, sequence: str):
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

    def clear(self):
        self.set_sequence("")

    def mousePressEvent(self, event):
        try:
            seq = MouseButtonSequence.from_event(event)
        except ValueError:
            event.accept()
            return
        self.set_sequence(str(seq))
        event.accept()

    def mouseDoubleClickEvent(self, event):
        try:
            seq = MouseButtonSequence.from_event(event)
        except ValueError:
            event.accept()
            return
        self.set_sequence(str(seq))
        event.accept()

    def wheelEvent(self, event):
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

    def mousePressEvent(self, event):
        try:
            seq = MouseButtonSequence.from_drag_press(event.button(), event.modifiers())
        except ValueError:
            event.accept()
            return
        self.set_sequence(str(seq))
        event.accept()

    def mouseDoubleClickEvent(self, event):
        event.accept()

    def wheelEvent(self, event):
        event.accept()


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


# ---------------------------------------------------------------------------
# Add shortcut dialogs
# ---------------------------------------------------------------------------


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
        parent=None,
    ):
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

        path_label = QLabel(_path_label(path, action_title), self)
        path_label.setWordWrap(True)
        font = path_label.font()
        font.setBold(True)
        path_label.setFont(font)
        layout.addWidget(path_label)

        if existing_shortcuts:
            existing_lbl = QLabel(
                #: keys is as "Ctrl+P, F5"
                translate("Keymap", "Current shortcuts: {keys}").format(
                    keys=_format_shortcuts(existing_shortcuts)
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

        self._ok_button = self._buttons.button(QDialogButtonBox.StandardButton.Ok)
        self._ok_button.setEnabled(False)
        layout.addWidget(self._buttons)

        self._compact_height: int | None = None

    def _dialog_min_width(self) -> int:
        return 480

    def showEvent(self, event):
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

    def _clear_sequence(self):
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

    def _on_sequence_changed(self, _text: str = ""):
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

    def _update_note(self, note: str | None):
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

    def _set_warning_expanded(self, expanded: bool):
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

    def _update_conflicts(self, seq: str):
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

    def _relayout_dialog(self, *, expanding: bool):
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

    def _on_accept(self):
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

    def _set_special(self, key: str):
        self._key_edit.set_sequence_text(key)

    def _current_sequence(self) -> str:
        return self._key_edit.sequence_text()

    def _clear_sequence(self):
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

    def _clear_sequence(self):
        self._mouse_field.clear()

    def _note_for(self, seq: str) -> str | None:
        return _mouse_keys_note(seq)


class AddDragShortcutDialog(AddMouseShortcutDialog):
    """A drag for a gesture: a button pressed with keys held, then moved."""

    def __init__(self, *, hold_key: str | None = None, **kwargs):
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
        hold_key = HOLD_KEYS.get(self._hold_key)
        drag = MouseButtonSequence(seq)

        is_hold_key_drag = (
            hold_key is not None
            and drag.drag_button == Qt.MouseButton.LeftButton
            and drag.modifiers == [self._hold_key.removeprefix("Hold ")]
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


# ---------------------------------------------------------------------------
# Tree model fill
# ---------------------------------------------------------------------------


def _search_blob(path: list[str], title: str, *extra: str) -> str:
    parts = [*path, title, *extra]
    return " ".join(p for p in parts if p)


def _search_name(action_id: str) -> str:
    """The English name an action is found by too, whatever the language: a
    step's "+5s", which its title doesn't say. Never its id, whose domain
    would be found in all of a domain's."""

    if action_id in GESTURES:
        return action_id

    return old_name_of(action_id) or ""


def _set_folder_item(
    item: QStandardItem, title: str, path: list[str], icon: str | None
):
    item.setText(title)
    item.setIcon(QIcon.fromTheme(icon or "empty"))
    item.setEditable(False)
    item.setData(False, DATA_IS_ACTION)
    item.setData(path, DATA_PATH)
    item.setData(_search_blob(path, title), DATA_SEARCH_TEXT)
    item.setData(False, DATA_IS_MODIFIED)
    item.setData(False, DATA_HAS_MODIFIED_CHILD)


def _set_action_item(
    item: QStandardItem,
    action_id: str,
    action: dict,
    path: list[str],
    shortcuts: list[str] | None = None,
):
    _set_binding_item(
        item,
        action_id,
        title=_action_title(action),
        icon=_action_icon(action),
        defaults=_default_shortcuts(action),
        path=path,
        shortcuts=shortcuts,
    )


def _set_gesture_item(
    item: QStandardItem,
    gesture_id: str,
    path: list[str],
    shortcuts: list[str] | None = None,
):
    gesture = GESTURES[gesture_id]

    _set_binding_item(
        item,
        gesture_id,
        title=gesture_title(gesture_id),
        icon=gesture.icon,
        defaults=list(gesture.keys),
        path=path,
        # shown for what it is, whatever the settings say
        shortcuts=None if gesture.kind is GestureKind.FIXED else shortcuts,
        kind=gesture.kind,
    )

    # greyed, to say there is nothing to set
    item.setEnabled(gesture.kind is not GestureKind.FIXED)


def _set_binding_item(
    item: QStandardItem,
    action_id: str,
    *,
    title: str,
    icon: str | None,
    defaults: list[str],
    path: list[str],
    shortcuts: list[str] | None,
    kind: GestureKind | None = None,
):
    current = list(defaults if shortcuts is None else shortcuts)
    is_modified = current != defaults

    item.setText(title)
    item.setIcon(QIcon.fromTheme(icon or "empty"))
    item.setEditable(False)
    item.setData(action_id, DATA_ACTION_ID)
    item.setData(kind, DATA_KIND)
    item.setData(current, DATA_SHORTCUTS)
    item.setData(defaults, DATA_DEFAULT_SHORTCUTS)
    item.setData(is_modified, DATA_IS_MODIFIED)
    item.setData(True, DATA_IS_ACTION)
    item.setData(path, DATA_PATH)
    item.setData(
        _search_blob(
            path,
            title,
            _search_name(action_id),
            _format_shortcuts(current),
            _format_shortcuts(defaults),
        ),
        DATA_SEARCH_TEXT,
    )
    item.setToolTip(_action_tooltip(title, path, current, defaults, action_id))
    _apply_modified_font(item, is_modified)


def _action_tooltip(
    title: str,
    path: list[str],
    current: list[str],
    defaults: list[str],
    action_id: str | None = None,
) -> str:
    lines = [_path_label(path, title)]
    lines.append(
        #: tooltip of an action: its shortcuts now; keys is as "Ctrl+P, F5"
        translate("Keymap", "Current: {keys}").format(
            #: no shortcut set
            keys=_format_shortcuts(current) or translate("Keymap", "(none)")
        )
    )
    lines.append(
        #: tooltip of an action: its shortcuts as they come; keys is as "Ctrl+P, F5"
        translate("Keymap", "Default: {keys}").format(
            #: no shortcut set
            keys=_format_shortcuts(defaults) or translate("Keymap", "(none)")
        )
    )

    note = _gesture_note(action_id)
    if note:
        lines.extend(("", note))

    return "\n".join(lines)


def _gesture_note(action_id: str | None) -> str | None:
    gesture = GESTURES.get(action_id)

    if gesture is None:
        return None

    if gesture.kind is GestureKind.FIXED:
        return translate(
            "Keymap",
            "Always a plain drag with the left button: hold the key set for"
            " switching the drop action to drop the other way.",
        )

    if gesture.kind is GestureKind.HOLD:
        note = translate(
            "Keymap",
            "Held while a video or a file is dropped, it drops the other way"
            " (see Drag-n-Drop in the settings).",
        )

        if env.IS_LINUX:
            gnome_note = translate(
                "Keymap",
                "On GNOME, dropping files from the file manager only honors"
                " Shift. Ctrl and Alt still work when dragging videos inside"
                " the player.",
            )
            note = f"{note}\n{gnome_note}"

        return note

    return translate(
        "Keymap",
        "Pressed with the keys held, then moved. A press that is not moved"
        " is still a click for the shortcuts.",
    )


def _apply_modified_font(item: QStandardItem, modified: bool):
    font = item.font()
    font.setBold(modified)
    item.setFont(font)
    item.setData(None, Qt.ItemDataRole.ForegroundRole)


def fill_keymap_model(
    model: QStandardItemModel,
    bindings: dict[str, list[str]] | None = None,
):
    """Populate model from SECTIONS / ACTIONS, and GESTURES after them.

    ``bindings`` maps action_id -> list of shortcut strings. When omitted,
    defaults from ACTIONS are used.
    """
    model.clear()
    bindings = bindings or {}

    for section_id, section_items in SECTIONS.items():
        section_title = SECTION_TITLES.get(section_id, section_id)
        section_root = QStandardItem()
        _set_folder_item(
            section_root,
            section_title,
            [section_title],
            SECTION_ICONS.get(section_id),
        )
        model.appendRow(section_root)
        _add_tree_items(section_root, section_items, [section_title], bindings)

    gestures_root = QStandardItem()
    _set_folder_item(gestures_root, GESTURES_TITLE, [GESTURES_TITLE], GESTURES_ICON)
    model.appendRow(gestures_root)

    for gesture_id in GESTURES:
        item = QStandardItem()
        _set_gesture_item(
            item, gesture_id, [GESTURES_TITLE], shortcuts=bindings.get(gesture_id)
        )
        gestures_root.appendRow(item)

    _refresh_modified_ancestors(model)


def _add_tree_items(
    root: QStandardItem,
    branch_items,
    path: list[str],
    bindings: dict[str, list[str]],
):
    for m_item in branch_items:
        if isinstance(m_item, tuple):
            _add_subtree(m_item, root, path, bindings)
        elif m_item == "---":
            continue  # separators are noise in a shortcut editor
        else:
            action = ACTIONS.get(m_item)
            if (
                not action
                or action.get("menu_generator")
                or not action.get("is_keymapped", True)
            ):
                continue
            item = QStandardItem()
            _set_action_item(
                item,
                m_item,
                action,
                path,
                shortcuts=bindings.get(m_item),
            )
            root.appendRow(item)


def _add_subtree(
    subtree,
    root: QStandardItem,
    path: list[str],
    bindings: dict[str, list[str]],
):
    sub = SUBMENUS[subtree[0]]
    sub_items = subtree[1:]
    sub_title = later.shown(sub["title"])
    sub_path = [*path, sub_title]

    sub_root = QStandardItem()
    _set_folder_item(sub_root, sub_title, sub_path, sub.get("icon"))
    root.appendRow(sub_root)
    _add_tree_items(sub_root, sub_items, sub_path, bindings)


def _refresh_modified_ancestors(model: QStandardItemModel):
    """Mark folders that contain modified actions; bold their labels."""

    def walk(item: QStandardItem) -> bool:
        if item.data(DATA_IS_ACTION):
            return bool(item.data(DATA_IS_MODIFIED))

        has_modified = False
        for row in range(item.rowCount()):
            child = item.child(row)
            if walk(child):
                has_modified = True

        item.setData(has_modified, DATA_HAS_MODIFIED_CHILD)
        _apply_modified_font(item, has_modified)
        return has_modified

    root = model.invisibleRootItem()
    for row in range(root.rowCount()):
        walk(root.child(row))


def _iter_action_items(model: QStandardItemModel):
    def walk(item: QStandardItem):
        if item.data(DATA_IS_ACTION):
            yield item
            return
        for row in range(item.rowCount()):
            yield from walk(item.child(row))

    root = model.invisibleRootItem()
    for row in range(root.rowCount()):
        yield from walk(root.child(row))


def _iter_bound_items(model: QStandardItemModel):
    """The rows that can be set, not one only shown for what it is."""

    for item in _iter_action_items(model):
        if item.data(DATA_KIND) is not GestureKind.FIXED:
            yield item


def _find_action_item(
    model: QStandardItemModel, action_id: str
) -> QStandardItem | None:
    for item in _iter_action_items(model):
        if item.data(DATA_ACTION_ID) == action_id:
            return item
    return None


def _find_action_items(
    model: QStandardItemModel, action_id: str
) -> list[QStandardItem]:
    return [
        item
        for item in _iter_action_items(model)
        if item.data(DATA_ACTION_ID) == action_id
    ]


# ---------------------------------------------------------------------------
# Tree view
# ---------------------------------------------------------------------------


class KeymapTreeView(QTreeView):
    """Tree of actions with shortcut chips; not rearrangeable."""

    action_menu_requested = pyqtSignal(str, object)  # action_id, global QPoint
    bindings_changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)

        self._source_model = QStandardItemModel(self)

        # A widget never owns its style. Left to its Python wrapper, the style
        # can be freed first when the view is deleteLater()'d, and the
        # stylesheet's wrapper style below then reads freed memory on the
        # way out. Parented, it goes with the view.
        style = NoFrameFocus("Fusion")
        style.setParent(self)
        self.setStyle(style)
        self.setUniformRowHeights(True)
        self.setHeaderHidden(True)
        self.setIndentation(24)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setExpandsOnDoubleClick(False)
        self.setDragDropMode(QAbstractItemView.DragDropMode.NoDragDrop)
        self.setAnimated(False)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)

        self.setStyleSheet(
            """
            QTreeView::item {
                height: 24px;
                padding-top: 1px;
                padding-bottom: 1px;
            }
            """
        )

        self.setItemDelegate(TreeItemDelegate(self))

        self.proxy_model = FilterProxyModel(self)
        self.proxy_model.setRecursiveFilteringEnabled(True)
        self.proxy_model.setSourceModel(self._source_model)
        self.setModel(self.proxy_model)

        self._is_filter_set = False
        self._filter_text = ""

        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_context_menu)

        fill_keymap_model(self._source_model)

    # -- public API ---------------------------------------------------------

    def source_model(self) -> QStandardItemModel:
        return self._source_model

    def get_bindings(self) -> dict[str, list[str]]:
        return {
            item.data(DATA_ACTION_ID): list(item.data(DATA_SHORTCUTS) or [])
            for item in _iter_bound_items(self._source_model)
        }

    def set_bindings(self, bindings: dict[str, list[str]]):
        fill_keymap_model(self._source_model, bindings)
        self._close_stale_editors()
        self.bindings_changed.emit()

    def reset_all_to_defaults(self):
        fill_keymap_model(self._source_model)
        self._close_stale_editors()
        self.bindings_changed.emit()

    def modified_count(self) -> int:
        seen: set[str] = set()
        for item in _iter_action_items(self._source_model):
            if item.data(DATA_IS_MODIFIED):
                seen.add(item.data(DATA_ACTION_ID))
        return len(seen)

    def build_conflict_map(
        self, exclude_action_id: str | None = None
    ) -> dict[str, list[tuple[str, str]]]:
        """shortcut -> [(action_id, display label), ...], of the actions a
        shortcut of this one would take from: not those it would share it
        with (see shares_keys)."""
        return self._owner_map(exclude_action_id, is_shared=False)

    def build_shared_map(self, action_id: str) -> dict[str, list[tuple[str, str]]]:
        """The same, of the actions it would share a shortcut with."""
        return self._owner_map(action_id, is_shared=True)

    def _owner_map(
        self, exclude_action_id: str | None, *, is_shared: bool
    ) -> dict[str, list[tuple[str, str]]]:
        result: dict[str, list[tuple[str, str]]] = {}
        seen: set[tuple[str, str]] = set()
        for item in _iter_bound_items(self._source_model):
            action_id = item.data(DATA_ACTION_ID)
            if action_id == exclude_action_id:
                continue
            if exclude_action_id is not None:
                # one that shares its keys and one that does not share them
                is_shared_with = shares_keys(action_id) != shares_keys(
                    exclude_action_id
                )
                if is_shared_with != is_shared:
                    continue
            path = item.data(DATA_PATH) or []
            title = item.text()
            display = _path_label(path, title)
            for sc in normalize_shortcuts(item.data(DATA_SHORTCUTS) or []):
                key = (sc, action_id)
                if key in seen:
                    continue
                seen.add(key)
                result.setdefault(sc, []).append((action_id, display))
        return result

    def set_action_shortcuts(self, action_id: str, shortcuts: list[str]):
        items = _find_action_items(self._source_model, action_id)
        if not items:
            return

        current = normalize_shortcuts(shortcuts)

        for item in items:
            defaults = item.data(DATA_DEFAULT_SHORTCUTS) or []
            is_modified = current != list(defaults)

            item.setData(current, DATA_SHORTCUTS)
            item.setData(is_modified, DATA_IS_MODIFIED)
            path = item.data(DATA_PATH) or []
            item.setData(
                _search_blob(
                    path,
                    item.text(),
                    _search_name(action_id),
                    _format_shortcuts(current),
                    _format_shortcuts(defaults),
                ),
                DATA_SEARCH_TEXT,
            )
            item.setToolTip(
                _action_tooltip(item.text(), path, current, defaults, action_id)
            )
            _apply_modified_font(item, is_modified)

            # Refresh persistent editor chips
            proxy_index = self._proxy_index_for_item(item)
            if proxy_index.isValid():
                editor = self.indexWidget(proxy_index)
                if (
                    editor
                    and isinstance(editor, HotkeysWidget)
                    and not editor.is_deleted
                ):
                    editor.set_keys(current)
                    editor.set_modified(is_modified)
                self.update(proxy_index)

        _refresh_modified_ancestors(self._source_model)
        self.bindings_changed.emit()

    def filter_items(self, text: str):
        text = text or ""
        self._filter_text = text

        if text:
            if not self._is_filter_set:
                self._is_filter_set = True
                self.save_expanded_state()
            self.proxy_model.set_filter_text(text)
            self.expandAll()
        else:
            self.proxy_model.set_filter_text("")
            if not self.proxy_model._modified_only:
                self.reset_filter()
            else:
                self._filter_text = ""
                self.expandAll()

    def set_filter_scope(self, scope: str):
        self.proxy_model.set_filter_scope(scope)
        if self._filter_text:
            self.expandAll()

    def set_modified_only(self, enabled: bool):
        if enabled and not self._is_filter_set and not self._filter_text:
            self._is_filter_set = True
            self.save_expanded_state()
            self.expandAll()
        self.proxy_model.set_modified_only(enabled)
        if enabled:
            self.expandAll()
        elif not self._filter_text:
            self.reset_filter()

    def reset_filter(self):
        self.proxy_model.set_filter_text("")
        if self._is_filter_set and not self.proxy_model._modified_only:
            self._is_filter_set = False
            self.collapseAll()
            self.restore_expanded_state()
        self._filter_text = ""

    def expand_all_items(self):
        self.expandAll()

    def collapse_all_items(self):
        self.collapseAll()

    # -- expand state -------------------------------------------------------

    def save_expanded_state(self, index: QModelIndex | None = None):
        if index is None:
            for row in range(self.model().rowCount()):
                self.save_expanded_state(self.model().index(row, 0))
            return

        source = self.proxy_model.mapToSource(index)
        if self.isExpanded(index):
            self._source_model.setData(source, True, DATA_EXPANDED)
            for row in range(self.model().rowCount(index)):
                self.save_expanded_state(self.model().index(row, 0, index))

    def restore_expanded_state(self, index: QModelIndex | None = None):
        if index is None:
            for row in range(self.model().rowCount()):
                self.restore_expanded_state(self.model().index(row, 0))
            return

        source = self.proxy_model.mapToSource(index)
        if self._source_model.data(source, DATA_EXPANDED):
            self._source_model.setData(source, None, DATA_EXPANDED)
            self.expand(index)
            for row in range(self.model().rowCount(index)):
                self.restore_expanded_state(self.model().index(row, 0, index))

    # -- events / menus -----------------------------------------------------

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            index = self.indexAt(event.pos())
            if index.isValid() and index.data(DATA_IS_ACTION):
                self._emit_menu_for_index(index, event.globalPosition().toPoint())
                event.accept()
                return
            # Folders: toggle expand/collapse (ExpandsOnDoubleClick is off so
            # action rows can open the context menu instead)
            if index.isValid() and self.model().hasChildren(index):
                self.setExpanded(index, not self.isExpanded(index))
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def _on_context_menu(self, pos):
        index = self.indexAt(pos)
        if not index.isValid() or not index.data(DATA_IS_ACTION):
            return
        self._emit_menu_for_index(index, self.viewport().mapToGlobal(pos))

    def _emit_menu_for_index(self, proxy_index: QModelIndex, global_pos):
        action_id = proxy_index.data(DATA_ACTION_ID)
        if action_id:
            self.action_menu_requested.emit(action_id, global_pos)

    def _proxy_index_for_item(self, item: QStandardItem) -> QModelIndex:
        source_index = self._source_model.indexFromItem(item)
        return self.proxy_model.mapFromSource(source_index)

    def _close_stale_editors(self):
        # Persistent editors are recreated on paint for action rows
        for index in self._all_proxy_indexes():
            if self.isPersistentEditorOpen(index):
                self.closePersistentEditor(index)

    def _all_proxy_indexes(self, parent=None):
        if parent is None:
            parent = QModelIndex()
        model = self.model()
        for row in range(model.rowCount(parent)):
            idx = model.index(row, 0, parent)
            yield idx
            if model.hasChildren(idx):
                yield from self._all_proxy_indexes(idx)


# ---------------------------------------------------------------------------
# Composite editor (settings page body)
# ---------------------------------------------------------------------------


class KeymapEditor(QWidget):
    """Full shortcut editor panel as it would appear in Settings."""

    bindings_changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)

        # what was typed in the filter before the settings search took it,
        # and what the search put there
        self._filter_before_search: str | None = None
        self._filter_by_search = ""

        # as given, for what it sets of actions the table hasn't got: a
        # plugin's that is off, a newer version's, one in no menu
        self._overrides = KeymapOverrides({})

        self._build_ui()
        self._connect_signals()
        self._update_status()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        # Row 1: filter field + scope dropdown + changed-only switch
        filter_row = QHBoxLayout()
        filter_row.setSpacing(6)

        self.filter_edit = QLineEdit(self)
        self.filter_edit.setClearButtonEnabled(True)
        filter_row.addWidget(self.filter_edit, 1)

        self.filter_scope = QComboBox(self)
        self.filter_scope.addItem(translate("Keymap", "All"), FILTER_SCOPE_ALL)
        self.filter_scope.addItem(translate("Keymap", "Action name"), FILTER_SCOPE_NAME)
        self.filter_scope.addItem(
            translate("Keymap", "Shortcut"), FILTER_SCOPE_SHORTCUT
        )
        self.filter_scope.setToolTip(
            translate("Keymap", "Limit search to action names or shortcuts")
        )
        filter_row.addWidget(self.filter_scope)

        # a switch, as in the settings rows: a button pressed in looked
        # much the same as one not
        self.modified_only_switch = Switch(self)
        modified_only_label = ToggleLabel(
            translate("Keymap", "Only changed"), self.modified_only_switch
        )
        tooltip = translate("Keymap", "Show only actions with non-default shortcuts")
        self.modified_only_switch.setToolTip(tooltip)
        modified_only_label.setToolTip(tooltip)
        filter_row.addSpacing(4)
        filter_row.addWidget(modified_only_label)
        filter_row.addWidget(self.modified_only_switch)

        root.addLayout(filter_row)

        # Row 2: expand / collapse / reset
        actions_row = QHBoxLayout()
        actions_row.setSpacing(6)

        self.expand_btn = QPushButton(QIcon.fromTheme("expand-all"), "", self)
        self.expand_btn.setToolTip(translate("Keymap", "Expand all"))
        self.collapse_btn = QPushButton(QIcon.fromTheme("collapse-all"), "", self)
        self.collapse_btn.setToolTip(translate("Keymap", "Collapse all"))
        actions_row.addWidget(self.expand_btn)
        actions_row.addWidget(self.collapse_btn)

        actions_row.addStretch(1)

        self.reset_all_btn = QPushButton(
            QIcon.fromTheme("reset"), translate("Keymap", "Reset all"), self
        )
        self.reset_all_btn.setToolTip(
            translate("Keymap", "Restore every shortcut to its default")
        )
        actions_row.addWidget(self.reset_all_btn)

        root.addLayout(actions_row)

        self._update_filter_placeholder()

        self.tree = KeymapTreeView(self)
        root.addWidget(RoundedBox(self.tree), 1)

        self.status_label = QLabel(self)
        self.status_label.setStyleSheet("color: #888;")
        root.addWidget(self.status_label)

    def _update_filter_placeholder(self):
        scope = self.filter_scope.currentData()
        if scope == FILTER_SCOPE_NAME:
            text = translate("Keymap", "Filter by action name…")
        elif scope == FILTER_SCOPE_SHORTCUT:
            text = translate("Keymap", "Filter by shortcut…")
        else:
            text = translate("Keymap", "Filter by name or shortcut…")
        self.filter_edit.setPlaceholderText(text)

    def _connect_signals(self):
        self.filter_edit.textChanged.connect(self.tree.filter_items)
        self.filter_scope.currentIndexChanged.connect(self._on_filter_scope_changed)
        self.modified_only_switch.toggled.connect(self.tree.set_modified_only)
        self.expand_btn.clicked.connect(self.tree.expand_all_items)
        self.collapse_btn.clicked.connect(self.tree.collapse_all_items)
        self.reset_all_btn.clicked.connect(self._on_reset_all)
        self.tree.action_menu_requested.connect(self._show_action_menu)
        self.tree.bindings_changed.connect(self._on_bindings_changed)

    def _on_filter_scope_changed(self, _index: int = 0):
        self._update_filter_placeholder()
        self.tree.set_filter_scope(self.filter_scope.currentData())

    # -- public API for later Settings integration --------------------------

    def get_bindings(self) -> dict[str, list[str]]:
        return self.tree.get_bindings()

    def get_sparse_bindings(self) -> KeymapOverrides:
        """Deduped overrides only — ready to persist as ``player/keymap``,
        with those of actions not shown."""

        return KeymapOverrides(
            {**self._not_shown(), **sparse_overrides(self.get_bindings()).root}
        )

    def _not_shown(self) -> dict[str, list[str]]:
        """What is set for actions the table hasn't got, but for a shortcut
        one shown has now: seen here, it is that one's."""

        bindings = self.get_bindings()
        # one that shares its keys takes none (see shares_keys)
        taken = {
            (shares_keys(action_id), key)
            for action_id, keys in bindings.items()
            for key in keys
        }

        return {
            action_id: [
                key
                for key in normalize_shortcuts(keys)
                if (shares_keys(action_id), key) not in taken
            ]
            for action_id, keys in self._overrides.items()
            if action_id not in bindings
        }

    def _modified_count(self) -> int:
        """How many actions are not at their defaults, those not shown too:
        Reset All is for them as well."""

        return self.tree.modified_count() + len(self._not_shown())

    def set_overrides(self, overrides: KeymapOverrides):
        """The table as ``player/keymap`` has it."""

        self._overrides = overrides
        self.set_bindings(merge_keymap(default_keymap(), overrides))

    def set_bindings(self, bindings: dict[str, list[str]]):
        self.tree.set_bindings(bindings)
        self._update_status()

    def is_modified(self) -> bool:
        return self._modified_count() > 0

    # -- context menu -------------------------------------------------------

    def _show_action_menu(self, action_id: str, global_pos):
        item = _find_action_item(self.tree.source_model(), action_id)
        if item is None:
            return

        shortcuts = list(item.data(DATA_SHORTCUTS) or [])
        defaults = list(item.data(DATA_DEFAULT_SHORTCUTS) or [])
        is_modified = bool(item.data(DATA_IS_MODIFIED))
        path = item.data(DATA_PATH) or []
        title = item.text()
        kind = item.data(DATA_KIND)

        if kind is GestureKind.FIXED:
            return

        menu = CustomMenu(parent=self)

        if kind is GestureKind.HOLD:
            self._add_hold_choices(menu, action_id, shortcuts)
        elif kind is GestureKind.DRAG:
            menu.addAction(
                translate("Keymap", "Add mouse drag"),
                lambda: self._add_drag(action_id, title, path, shortcuts),
            )
        else:
            menu.addAction(
                translate("Keymap", "Add keyboard shortcut"),
                lambda: self._add_keyboard(action_id, title, path, shortcuts),
            )
            menu.addAction(
                translate("Keymap", "Add mouse shortcut"),
                lambda: self._add_mouse(action_id, title, path, shortcuts),
            )

        if shortcuts and kind is not GestureKind.HOLD:
            menu.addSeparator()
            for sc in shortcuts:
                menu.addAction(
                    translate("Keymap", "Remove «{key}»").format(key=sc),
                    lambda s=sc: self._remove_shortcut(action_id, shortcuts, s),
                )

        if is_modified:
            menu.addSeparator()
            reset = menu.addAction(
                translate("Keymap", "Reset shortcut"),
                lambda: self._reset_action(action_id, defaults),
            )

            # beside the choices' marks: an item with no icon is measured
            # without one but drawn after it, its end cut off
            if kind is GestureKind.HOLD:
                reset.setIcon(QIcon.fromTheme("empty"))

        menu.exec(global_pos)

    def _add_keyboard(
        self, action_id: str, title: str, path: list[str], existing: list[str]
    ):
        dialog = AddKeyboardShortcutDialog(
            action_title=title,
            path=path,
            existing_shortcuts=existing,
            conflict_map=self.tree.build_conflict_map(exclude_action_id=action_id),
            shared_map=self.tree.build_shared_map(action_id),
            parent=self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._apply_new_shortcut(
            action_id,
            existing,
            dialog.result_sequence(),
            dialog.conflicts(),
        )

    def _add_mouse(
        self, action_id: str, title: str, path: list[str], existing: list[str]
    ):
        dialog = AddMouseShortcutDialog(
            action_title=title,
            path=path,
            existing_shortcuts=existing,
            conflict_map=self.tree.build_conflict_map(exclude_action_id=action_id),
            shared_map=self.tree.build_shared_map(action_id),
            parent=self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._apply_new_shortcut(
            action_id,
            existing,
            dialog.result_sequence(),
            dialog.conflicts(),
        )

    def _add_drag(
        self, action_id: str, title: str, path: list[str], existing: list[str]
    ):
        hold_item = _find_action_item(self.tree.source_model(), GESTURE_DROP_SWITCH)
        hold_keys = list(hold_item.data(DATA_SHORTCUTS) or []) if hold_item else []

        dialog = AddDragShortcutDialog(
            action_title=title,
            path=path,
            existing_shortcuts=existing,
            conflict_map=self.tree.build_conflict_map(exclude_action_id=action_id),
            shared_map=self.tree.build_shared_map(action_id),
            hold_key=hold_keys[0] if hold_keys else None,
            parent=self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._apply_new_shortcut(
            action_id,
            existing,
            dialog.result_sequence(),
            dialog.conflicts(),
        )

    def _add_hold_choices(self, menu, action_id: str, current: list[str]):
        """One key or none, picked from the few there are."""

        choices = [(key, key.removeprefix("Hold ")) for key in HOLD_KEYS]
        choices.append((None, translate("Keymap", "None")))

        for key, label in choices:
            is_current = current == ([key] if key else [])
            action = menu.addAction(
                label,
                lambda k=key: self.tree.set_action_shortcuts(
                    action_id, [k] if k else []
                ),
            )
            action.setCheckable(True)
            action.setChecked(is_current)
            action.setIcon(checked_icon(QIcon.fromTheme("empty"), is_choice=True))

    def _apply_new_shortcut(
        self,
        action_id: str,
        existing: list[str],
        new_seq: str,
        conflicts: list[tuple[str, str]],
    ):
        new_seq = normalize_shortcut(new_seq) if new_seq else None
        if not new_seq:
            return

        # One shortcut → one action: always clear the chord from others first
        for other_id, _display in conflicts:
            other_item = _find_action_item(self.tree.source_model(), other_id)
            if other_item is None:
                continue
            other_shortcuts = [
                s
                for s in normalize_shortcuts(other_item.data(DATA_SHORTCUTS) or [])
                if s != new_seq
            ]
            self.tree.set_action_shortcuts(other_id, other_shortcuts)

        new_list = normalize_shortcuts(existing)
        if new_seq not in new_list:
            new_list.append(new_seq)

        self.tree.set_action_shortcuts(action_id, new_list)

    def _remove_shortcut(self, action_id: str, existing: list[str], shortcut: str):
        new_list = [s for s in existing if s != shortcut]
        self.tree.set_action_shortcuts(action_id, new_list)

    def _reset_action(self, action_id: str, defaults: list[str]):
        self.tree.set_action_shortcuts(action_id, list(defaults))

    def _on_reset_all(self):
        if not self.is_modified():
            return

        is_reset = QCustomMessageBox.confirm(
            self,
            translate("Keymap", "Reset all shortcuts"),
            translate("Keymap", "Reset all shortcuts?"),
            translate("Keymap", "Reset"),
            info=translate("Keymap", "Every shortcut goes back to its default."),
            is_destructive=True,
        )
        if is_reset:
            self.reset_all()

    def reset_all(self):
        """Every shortcut, those of actions not shown too."""

        self._overrides = KeymapOverrides({})
        self.tree.reset_all_to_defaults()

    def _on_bindings_changed(self):
        self._update_status()
        self.bindings_changed.emit()

    def count_matching(self, text: str) -> int:
        """How many actions the filter would show for this text."""

        return self.tree.proxy_model.count_matching(text)

    def search(self, text: str | None):
        """The filter set to what the settings search found, or back to
        what was typed in it before, for None: unless typed over since."""

        if text is None:
            if self._filter_before_search is not None:
                if self.filter_edit.text() == self._filter_by_search:
                    self.filter_edit.setText(self._filter_before_search)
                self._filter_before_search = None
            return

        if self._filter_before_search is None:
            self._filter_before_search = self.filter_edit.text()
        self._filter_by_search = text
        self.filter_edit.setText(text)

    def _update_status(self):
        count = self._modified_count()
        if count:
            self.status_label.setText(
                #: word it so it fits any number: the app has no plural forms
                translate("Keymap", "{n} action(s) with non-default shortcuts").format(
                    n=count
                )
            )
            self.reset_all_btn.setEnabled(True)
        else:
            self.status_label.setText(
                translate("Keymap", "All shortcuts are at their defaults")
            )
            self.reset_all_btn.setEnabled(False)
