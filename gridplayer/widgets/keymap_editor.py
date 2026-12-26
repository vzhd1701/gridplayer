"""The shortcuts' editor, a page of Settings: the tree of actions, the box to
find with, and the buttons to add and reset."""

from __future__ import annotations

from PyQt6.QtCore import QPoint, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from gridplayer.models.keymap_overrides import KeymapOverrides
from gridplayer.params.action_ids import GESTURE_DROP_SWITCH
from gridplayer.params.gestures import GestureKind
from gridplayer.params.keymap import (
    default_keymap,
    merge_keymap,
    shares_keys,
    sparse_overrides,
)
from gridplayer.utils.keymap import HOLD_KEYS, normalize_shortcut, normalize_shortcuts
from gridplayer.utils.qt import translate
from gridplayer.widgets.custom_menu import CustomMenu, checked_icon
from gridplayer.widgets.keymap_add_dialogs import (
    AddDragShortcutDialog,
    AddKeyboardShortcutDialog,
    AddMouseShortcutDialog,
)
from gridplayer.widgets.keymap_model import (
    DATA_DEFAULT_SHORTCUTS,
    DATA_IS_MODIFIED,
    DATA_KIND,
    DATA_PATH,
    DATA_SHORTCUTS,
    find_action_item,
)
from gridplayer.widgets.keymap_tree_view import (
    FILTER_SCOPE_ALL,
    FILTER_SCOPE_NAME,
    FILTER_SCOPE_SHORTCUT,
    KeymapTreeView,
)
from gridplayer.widgets.messagebox import QCustomMessageBox
from gridplayer.widgets.settings_controls import RoundedBox, Switch, ToggleLabel


class KeymapEditor(QWidget):
    """Full shortcut editor panel as it would appear in Settings."""

    bindings_changed = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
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

    def _build_ui(self) -> None:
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

    def _update_filter_placeholder(self) -> None:
        scope = self.filter_scope.currentData()
        if scope == FILTER_SCOPE_NAME:
            text = translate("Keymap", "Filter by action name…")
        elif scope == FILTER_SCOPE_SHORTCUT:
            text = translate("Keymap", "Filter by shortcut…")
        else:
            text = translate("Keymap", "Filter by name or shortcut…")
        self.filter_edit.setPlaceholderText(text)

    def _connect_signals(self) -> None:
        self.filter_edit.textChanged.connect(self.tree.filter_items)
        self.filter_scope.currentIndexChanged.connect(self._on_filter_scope_changed)
        self.modified_only_switch.toggled.connect(self.tree.set_modified_only)
        self.expand_btn.clicked.connect(self.tree.expand_all_items)
        self.collapse_btn.clicked.connect(self.tree.collapse_all_items)
        self.reset_all_btn.clicked.connect(self._on_reset_all)
        self.tree.action_menu_requested.connect(self._show_action_menu)
        self.tree.bindings_changed.connect(self._on_bindings_changed)

    def _on_filter_scope_changed(self, _index: int = 0) -> None:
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

    def set_overrides(self, overrides: KeymapOverrides) -> None:
        """The table as ``player/keymap`` has it."""

        self._overrides = overrides
        self.set_bindings(merge_keymap(default_keymap(), overrides))

    def set_bindings(self, bindings: dict[str, list[str]]) -> None:
        self.tree.set_bindings(bindings)
        self._update_status()

    def is_modified(self) -> bool:
        return self._modified_count() > 0

    # -- context menu -------------------------------------------------------

    def _show_action_menu(self, action_id: str, global_pos: QPoint) -> None:
        item = find_action_item(self.tree.source_model(), action_id)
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
    ) -> None:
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
    ) -> None:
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
    ) -> None:
        hold_item = find_action_item(self.tree.source_model(), GESTURE_DROP_SWITCH)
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

    def _add_hold_choices(
        self, menu: CustomMenu, action_id: str, current: list[str]
    ) -> None:
        """One key or none, picked from the few there are."""

        choices: list[tuple[str | None, str]] = [
            (key, key.removeprefix("Hold ")) for key in HOLD_KEYS
        ]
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
    ) -> None:
        shortcut = normalize_shortcut(new_seq) if new_seq else None
        if not shortcut:
            return

        # One shortcut → one action: always clear the chord from others first
        for other_id, _display in conflicts:
            other_item = find_action_item(self.tree.source_model(), other_id)
            if other_item is None:
                continue
            other_shortcuts = [
                s
                for s in normalize_shortcuts(other_item.data(DATA_SHORTCUTS) or [])
                if s != shortcut
            ]
            self.tree.set_action_shortcuts(other_id, other_shortcuts)

        new_list = normalize_shortcuts(existing)
        if shortcut not in new_list:
            new_list.append(shortcut)

        self.tree.set_action_shortcuts(action_id, new_list)

    def _remove_shortcut(
        self, action_id: str, existing: list[str], shortcut: str
    ) -> None:
        new_list = [s for s in existing if s != shortcut]
        self.tree.set_action_shortcuts(action_id, new_list)

    def _reset_action(self, action_id: str, defaults: list[str]) -> None:
        self.tree.set_action_shortcuts(action_id, list(defaults))

    def _on_reset_all(self) -> None:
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

    def reset_all(self) -> None:
        """Every shortcut, those of actions not shown too."""

        self._overrides = KeymapOverrides({})
        self.tree.reset_all_to_defaults()

    def _on_bindings_changed(self) -> None:
        self._update_status()
        self.bindings_changed.emit()

    def count_matching(self, text: str) -> int:
        """How many actions the filter would show for this text."""

        return self.tree.proxy_model.count_matching(text)

    def search(self, text: str | None) -> None:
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

    def _update_status(self) -> None:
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
