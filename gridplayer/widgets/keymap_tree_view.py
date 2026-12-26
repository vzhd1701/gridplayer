"""The tree of actions and their shortcuts, filtered, those changed standing out."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from typing import cast

from PyQt6.QtCore import (
    QAbstractItemModel,
    QModelIndex,
    QPoint,
    QSortFilterProxyModel,
    Qt,
    pyqtSignal,
)
from PyQt6.QtGui import QMouseEvent, QPainter, QStandardItem, QStandardItemModel
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QLabel,
    QProxyStyle,
    QStyle,
    QStyledItemDelegate,
    QStyleOption,
    QStyleOptionViewItem,
    QTreeView,
    QWidget,
)

from gridplayer.params.keymap import shares_keys
from gridplayer.utils.keymap import normalize_shortcuts
from gridplayer.utils.text_search import Query
from gridplayer.utils.there import there
from gridplayer.widgets.custom_menu import ICON_SIZE
from gridplayer.widgets.keymap_model import (
    DATA_ACTION_ID,
    DATA_DEFAULT_SHORTCUTS,
    DATA_EXPANDED,
    DATA_HAS_MODIFIED_CHILD,
    DATA_IS_ACTION,
    DATA_IS_MODIFIED,
    DATA_PATH,
    DATA_SEARCH_TEXT,
    DATA_SHORTCUTS,
    action_tooltip,
    apply_modified_font,
    fill_keymap_model,
    find_action_items,
    format_shortcuts,
    iter_action_items,
    iter_bound_items,
    path_txt,
    refresh_modified_ancestors,
    search_blob,
    search_name,
)

# a filter of words alone, which may be in any order
_WORDS = re.compile(r"[\w\s]+")

# Filter scope for the search field (combo values)
FILTER_SCOPE_ALL = "all"
FILTER_SCOPE_NAME = "name"
FILTER_SCOPE_SHORTCUT = "shortcut"


class NoFrameFocus(QProxyStyle):
    def drawPrimitive(
        self,
        element: QStyle.PrimitiveElement,
        option: QStyleOption,
        painter: QPainter,
        widget: QWidget | None = None,
    ) -> None:
        if element == QStyle.PrimitiveElement.PE_FrameFocusRect:
            return
        super().drawPrimitive(element, option, painter, widget)

    def pixelMetric(
        self,
        metric: QStyle.PixelMetric,
        option: QStyleOption | None = None,
        widget: QWidget | None = None,
    ) -> int:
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

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.is_selected = False
        self.is_modified = False
        self._labels: list[QLabel] = []

        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 10, 0)
        self._layout.setSpacing(4)
        self._layout.addStretch()

    def set_selected(self, selected: bool) -> None:
        if self.is_selected == selected:
            return
        self.is_selected = selected
        self._apply_styles()

    def set_modified(self, modified: bool) -> None:
        if self.is_modified == modified:
            return
        self.is_modified = modified
        self._apply_styles()

    def set_keys(self, keys: list[str] | str | None) -> None:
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

    def _apply_styles(self) -> None:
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
    def createEditor(
        self, parent: QWidget | None, option: QStyleOptionViewItem, index: QModelIndex
    ) -> HotkeysWidget:
        return HotkeysWidget(parent=parent)

    @property
    def _view(self) -> QTreeView:
        # what it is made with: it draws for that one only
        return cast("QTreeView", self.parent())

    def setEditorData(self, editor: QWidget | None, index: QModelIndex) -> None:
        # the one it made, see createEditor
        if not isinstance(editor, HotkeysWidget):
            return

        shortcuts = index.data(DATA_SHORTCUTS) or []
        editor.set_keys(shortcuts)
        editor.set_modified(bool(index.data(DATA_IS_MODIFIED)))

    def paint(
        self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex
    ) -> None:
        is_action = bool(index.data(DATA_IS_ACTION))
        view = self._view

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

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._modified_only = False
        self._matches: Callable[[str], bool] | None = None
        self._scope = FILTER_SCOPE_ALL
        self.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)

    def set_filter_text(self, text: str) -> None:
        self._matches = _matcher(text)
        self.invalidateFilter()

    def set_filter_scope(self, scope: str) -> None:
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

    def set_modified_only(self, enabled: bool) -> None:
        self._modified_only = enabled
        self.invalidateFilter()

    @property
    def _source(self) -> QAbstractItemModel:
        return there(self.sourceModel(), "The filter has no actions")

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        model = self._source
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

    def _is_match(
        self, idx: QModelIndex, matches: Callable[[str], bool] | None
    ) -> bool:
        return matches is None or matches(self._search_haystack(idx))

    def count_matching(self, text: str) -> int:
        """How many actions this filter would show for the text."""

        matches = _matcher(text)
        model = self._source

        def count(parent: QModelIndex) -> int:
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
            name = search_name(idx.data(DATA_ACTION_ID) or "")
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


class KeymapTreeView(QTreeView):
    """Tree of actions with shortcut chips; not rearrangeable."""

    action_menu_requested = pyqtSignal(str, object)  # action_id, global QPoint
    bindings_changed = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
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
            for item in iter_bound_items(self._source_model)
        }

    def set_bindings(self, bindings: dict[str, list[str]]) -> None:
        fill_keymap_model(self._source_model, bindings)
        self._close_stale_editors()
        self.bindings_changed.emit()

    def reset_all_to_defaults(self) -> None:
        fill_keymap_model(self._source_model)
        self._close_stale_editors()
        self.bindings_changed.emit()

    def modified_count(self) -> int:
        seen: set[str] = set()
        for item in iter_action_items(self._source_model):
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
        for item in iter_bound_items(self._source_model):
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
            display = path_txt(path, title)
            for sc in normalize_shortcuts(item.data(DATA_SHORTCUTS) or []):
                key = (sc, action_id)
                if key in seen:
                    continue
                seen.add(key)
                result.setdefault(sc, []).append((action_id, display))
        return result

    def set_action_shortcuts(self, action_id: str, shortcuts: list[str]) -> None:
        items = find_action_items(self._source_model, action_id)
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
                search_blob(
                    path,
                    item.text(),
                    search_name(action_id),
                    format_shortcuts(current),
                    format_shortcuts(defaults),
                ),
                DATA_SEARCH_TEXT,
            )
            item.setToolTip(
                action_tooltip(item.text(), path, current, defaults, action_id)
            )
            apply_modified_font(item, is_modified)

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

        refresh_modified_ancestors(self._source_model)
        self.bindings_changed.emit()

    def filter_items(self, text: str) -> None:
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

    def set_filter_scope(self, scope: str) -> None:
        self.proxy_model.set_filter_scope(scope)
        if self._filter_text:
            self.expandAll()

    def set_modified_only(self, enabled: bool) -> None:
        if enabled and not self._is_filter_set and not self._filter_text:
            self._is_filter_set = True
            self.save_expanded_state()
            self.expandAll()
        self.proxy_model.set_modified_only(enabled)
        if enabled:
            self.expandAll()
        elif not self._filter_text:
            self.reset_filter()

    def reset_filter(self) -> None:
        self.proxy_model.set_filter_text("")
        if self._is_filter_set and not self.proxy_model._modified_only:
            self._is_filter_set = False
            self.collapseAll()
            self.restore_expanded_state()
        self._filter_text = ""

    def expand_all_items(self) -> None:
        self.expandAll()

    def collapse_all_items(self) -> None:
        self.collapseAll()

    # -- expand state -------------------------------------------------------

    def save_expanded_state(self, index: QModelIndex | None = None) -> None:
        if index is None:
            for row in range(self.proxy_model.rowCount()):
                self.save_expanded_state(self.proxy_model.index(row, 0))
            return

        source = self.proxy_model.mapToSource(index)
        if self.isExpanded(index):
            self._source_model.setData(source, True, DATA_EXPANDED)
            for row in range(self.proxy_model.rowCount(index)):
                self.save_expanded_state(self.proxy_model.index(row, 0, index))

    def restore_expanded_state(self, index: QModelIndex | None = None) -> None:
        if index is None:
            for row in range(self.proxy_model.rowCount()):
                self.restore_expanded_state(self.proxy_model.index(row, 0))
            return

        source = self.proxy_model.mapToSource(index)
        if self._source_model.data(source, DATA_EXPANDED):
            self._source_model.setData(source, None, DATA_EXPANDED)
            self.expand(index)
            for row in range(self.proxy_model.rowCount(index)):
                self.restore_expanded_state(self.proxy_model.index(row, 0, index))

    # -- events / menus -----------------------------------------------------

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            index = self.indexAt(event.pos())
            if index.isValid() and index.data(DATA_IS_ACTION):
                self._emit_menu_for_index(index, event.globalPosition().toPoint())
                event.accept()
                return
            # Folders: toggle expand/collapse (ExpandsOnDoubleClick is off so
            # action rows can open the context menu instead)
            if index.isValid() and self.proxy_model.hasChildren(index):
                self.setExpanded(index, not self.isExpanded(index))
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def _on_context_menu(self, pos: QPoint) -> None:
        index = self.indexAt(pos)
        if not index.isValid() or not index.data(DATA_IS_ACTION):
            return
        self._emit_menu_for_index(index, self.viewport().mapToGlobal(pos))

    def _emit_menu_for_index(
        self, proxy_index: QModelIndex, global_pos: QPoint
    ) -> None:
        action_id = proxy_index.data(DATA_ACTION_ID)
        if action_id:
            self.action_menu_requested.emit(action_id, global_pos)

    def _proxy_index_for_item(self, item: QStandardItem) -> QModelIndex:
        source_index = self._source_model.indexFromItem(item)
        return self.proxy_model.mapFromSource(source_index)

    def _close_stale_editors(self) -> None:
        # Persistent editors are recreated on paint for action rows
        for index in self._all_proxy_indexes():
            if self.isPersistentEditorOpen(index):
                self.closePersistentEditor(index)

    def _all_proxy_indexes(
        self, parent: QModelIndex | None = None
    ) -> Iterator[QModelIndex]:
        if parent is None:
            parent = QModelIndex()
        model = self.proxy_model
        for row in range(model.rowCount(parent)):
            idx = model.index(row, 0, parent)
            yield idx
            if model.hasChildren(idx):
                yield from self._all_proxy_indexes(idx)
