"""What is on a list, as the rows of the List window's table."""

import html
from collections.abc import Iterable
from enum import IntEnum
from pathlib import Path
from typing import Any

from PyQt6.QtCore import (
    QAbstractTableModel,
    QMimeData,
    QModelIndex,
    QObject,
    Qt,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QFont, QIcon, QPalette

from gridplayer.dialogs.list_common import blank_icon, here_icon
from gridplayer.dialogs.media_list_txts import details_txt, thumbnail_of
from gridplayer.models.media_list import ListItem, uri_key
from gridplayer.params.static import ListView
from gridplayer.params.theme import secondary_text_color
from gridplayer.utils.media_lists.files import extract_mime_uris
from gridplayer.utils.media_lists.list_order import item_name
from gridplayer.utils.qt import translate
from gridplayer.utils.time_txt import get_time_txt

# items dragged about the list, by their keys
KEYS_MIME = "application/x-gridplayer-list-keys"

KEY_ROLE = Qt.ItemDataRole.UserRole
LOCATION_ROLE = Qt.ItemDataRole.UserRole + 1
THUMBNAIL_ROLE = Qt.ItemDataRole.UserRole + 2
DETAILS_ROLE = Qt.ItemDataRole.UserRole + 3


class Column(IntEnum):
    NUMBER = 0
    TITLE = 1
    LENGTH = 2


def _length_txt(item: ListItem) -> str:
    if item.duration_ms is None:
        return ""

    return get_time_txt(item.duration_ms // 1000, strip=True)


def _item_tooltip(name: str, where: str) -> str:
    """An item's name whole, a long one being cut short in its row, and under
    it where it is; that alone where it is all the name there is."""

    lines = [] if name == where else [f"<b>{html.escape(name)}</b>"]
    lines.append(html.escape(where))

    # on a line each; a long link, with no spaces to wrap at, wraps
    # anywhere in the tip (see widgets.tooltip)
    return f"<p>{'<br>'.join(lines)}</p>"


class ListItemsModel(QAbstractTableModel):
    """The items of the list, those the filter lets through."""

    # an item named in its row: its key, and the name
    renamed = pyqtSignal(int, str)

    # items dragged to another place: their keys, and the place on the whole
    # list they go before
    moved = pyqtSignal(tuple, int)

    # files or links dropped in: what, and the place they go before
    dropped = pyqtSignal(list, int)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)

        self._items: tuple[ListItem, ...] = ()
        self._shown: list[int] = []
        self._rows_by_key: dict[int, int] | None = None

        # the folder the list was read from, for files under it to be named
        # from there
        self._base: Path | None = None

        self._here_key: int | None = None
        self._missing: set[str] = set()

        self._filter_txt = ""
        self._group: str | None = None

        # what each item is shown by: its name, where it is, or both
        self._view = ListView.TITLES

        # while the list is read again or added to, it stays as it is
        self._is_locked = False

        # a linked list's: in the order of its source, or the one it was
        # sorted in, not the viewer's to give; and with what its source
        # has, nothing dropped in
        self._is_linked = False

        self._here_icon = QIcon()
        self._blank_icon = blank_icon()
        self._colors: dict[str, QColor] = {}
        self._here_font = QFont()
        self._missing_font = QFont()

    def set_look(self, palette: QPalette, font: QFont) -> None:
        self._colors = {
            "dim": secondary_text_color(),
        }

        self._here_icon = here_icon(palette.color(QPalette.ColorRole.Text))

        self._here_font = QFont(font)
        self._here_font.setBold(True)

        self._missing_font = QFont(font)
        self._missing_font.setItalic(True)

        self._refresh_all()

    def set_items(self, items: tuple[ListItem, ...], base: Path | None) -> None:
        self.beginResetModel()
        self._items = items
        self._base = base
        self._shown = self._filtered()
        self._rows_by_key = None
        self.endResetModel()

    def set_here(self, key: int | None) -> None:
        self._here_key = key
        self._refresh_all()

    def set_missing(self, key: str, is_missing: bool) -> None:
        if is_missing == (key in self._missing):
            return

        if is_missing:
            self._missing.add(key)
        else:
            self._missing.discard(key)

        self._refresh_all()

    def set_filter(self, text: str, group: str | None) -> None:
        self.beginResetModel()
        self._filter_txt = text.casefold().strip()
        self._group = group
        self._shown = self._filtered()
        self._rows_by_key = None
        self.endResetModel()

    @property
    def is_filtered(self) -> bool:
        return bool(self._filter_txt) or self._group is not None

    def set_view(self, view: ListView) -> None:
        """Found by what it is shown by as well, the next time it is
        looked through."""

        self._view = view
        self._refresh_all()

    def set_locked(self, is_locked: bool) -> None:
        """No renaming, dragging about or dropping in, while it is."""

        self._is_locked = is_locked

    def set_linked(self, is_linked: bool) -> None:
        """No dragging rows about, nor dropping in, while it is."""

        self._is_linked = is_linked

    @property
    def is_linked(self) -> bool:
        return self._is_linked

    @property
    def items(self) -> tuple[ListItem, ...]:
        return self._items

    @property
    def base(self) -> Path | None:
        return self._base

    @property
    def here_key(self) -> int | None:
        return self._here_key

    def item_at(self, row: int) -> ListItem:
        return self._items[self._shown[row]]

    def place_at(self, row: int) -> int:
        """Where the item of a row is on the whole list."""

        return self._shown[row]

    def place_before_row(self, row: int) -> int:
        """Where on the whole list something put before a row goes."""

        if row < 0 or row >= len(self._shown):
            return len(self._items)

        return self._shown[row]

    def row_of_key(self, key: int | None) -> int | None:
        if key is None:
            return None

        # found by key, of the rows shown: made once they change, a list
        # running to a few hundred thousand
        if self._rows_by_key is None:
            self._rows_by_key = {
                self._items[place].key: row for row, place in enumerate(self._shown)
            }

        return self._rows_by_key.get(key)

    def name_of(self, item: ListItem) -> str:
        return item_name(item, self._base)

    def is_missing(self, item: ListItem) -> bool:
        return isinstance(item.uri, Path) and uri_key(item.uri) in self._missing

    def _filtered(self) -> list[int]:
        if not self.is_filtered:
            return list(range(len(self._items)))

        return [place for place, item in enumerate(self._items) if self._is_shown(item)]

    def _is_shown(self, item: ListItem) -> bool:
        if self._group is not None and (item.group or "") != self._group:
            return False

        if not self._filter_txt:
            return True

        if self._filter_txt in self.name_of(item).casefold():
            return True

        # and by what is under it, where that is shown: the channel of a
        # video a site says it of, or else where it is
        if self._view == ListView.TITLES:
            return False

        if self._view == ListView.THUMBNAILS and item.details is not None:
            return self._filter_txt in (item.details.channel or "").casefold()

        return self._filter_txt in str(item.uri).casefold()

    def _refresh_all(self) -> None:
        if self.rowCount():
            self.dataChanged.emit(
                self.index(0, 0), self.index(self.rowCount() - 1, len(Column) - 1)
            )

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: B008
        if parent.isValid():
            return 0

        return len(self._shown)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: B008
        if parent.isValid():
            return 0

        return len(Column)

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable

        if self._is_locked:
            return flags if index.isValid() else Qt.ItemFlag.NoItemFlags

        if not index.isValid():
            return Qt.ItemFlag.ItemIsDropEnabled

        if index.column() == Column.TITLE:
            flags |= Qt.ItemFlag.ItemIsEditable

        if not self.is_filtered and not self._is_linked:
            flags |= Qt.ItemFlag.ItemIsDragEnabled

        return flags | Qt.ItemFlag.ItemIsDropEnabled

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None

        item = self.item_at(index.row())
        column = index.column()
        is_here = item.key == self._here_key
        is_missing = self.is_missing(item)

        if role == Qt.ItemDataRole.DisplayRole:
            if column == Column.NUMBER:
                return str(self.place_at(index.row()) + 1)
            if column == Column.TITLE:
                if self._view == ListView.LOCATIONS:
                    return str(item.uri)
                return self.name_of(item)
            if is_missing:
                return translate("Dialog - List", "missing")
            return _length_txt(item)

        if role == Qt.ItemDataRole.EditRole and column == Column.TITLE:
            return self.name_of(item)

        if role == Qt.ItemDataRole.DecorationRole and column == Column.NUMBER:
            return self._here_icon if is_here else self._blank_icon

        if role == Qt.ItemDataRole.ForegroundRole:
            if is_missing or (column == Column.NUMBER and not is_here):
                return self._colors.get("dim")
            return None

        if role == Qt.ItemDataRole.FontRole:
            if is_here:
                return self._here_font
            if is_missing:
                return self._missing_font
            return None

        if role == Qt.ItemDataRole.TextAlignmentRole and column != Column.TITLE:
            return (Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter).value

        if role == Qt.ItemDataRole.ToolTipRole and column == Column.TITLE:
            return _item_tooltip(self.name_of(item), str(item.uri))

        if role == KEY_ROLE:
            return item.key

        if role == LOCATION_ROLE:
            return str(item.uri)

        if role == THUMBNAIL_ROLE:
            return thumbnail_of(item)

        if role == DETAILS_ROLE:
            return None if item.details is None else details_txt(item.details) or None

        return None

    def setData(
        self, index: QModelIndex, value: Any, role: int = Qt.ItemDataRole.EditRole
    ) -> bool:
        if role != Qt.ItemDataRole.EditRole or index.column() != Column.TITLE:
            return False

        self.renamed.emit(self.item_at(index.row()).key, str(value))

        return False

    # dragging about, and dropping in

    def supportedDropActions(self) -> Qt.DropAction:
        return Qt.DropAction.MoveAction | Qt.DropAction.CopyAction

    def supportedDragActions(self) -> Qt.DropAction:
        return Qt.DropAction.MoveAction

    def mimeTypes(self) -> list[str]:
        return [KEYS_MIME, "text/uri-list", "text/plain"]

    def mimeData(self, indexes: Iterable[QModelIndex]) -> QMimeData:
        rows = sorted({index.row() for index in indexes})
        keys = ",".join(str(self.item_at(row).key) for row in rows)

        data = QMimeData()
        data.setData(KEYS_MIME, keys.encode())

        return data

    def canDropMimeData(
        self,
        data: QMimeData | None,
        action: Qt.DropAction,
        row: int,
        column: int,
        parent: QModelIndex,
    ) -> bool:
        if self._is_locked or self._is_linked or data is None:
            return False

        if data.hasFormat(KEYS_MIME):
            return not self.is_filtered

        return bool(extract_mime_uris(data))

    def dropMimeData(
        self,
        data: QMimeData | None,
        action: Qt.DropAction,
        row: int,
        column: int,
        parent: QModelIndex,
    ) -> bool:
        if data is None:
            return False

        if parent.isValid():
            row = parent.row()

        place = self.place_before_row(row)

        if data.hasFormat(KEYS_MIME):
            keys = tuple(
                int(key) for key in bytes(data.data(KEYS_MIME)).decode().split(",")
            )
            self.moved.emit(keys, place)
            return True

        uris = extract_mime_uris(data)

        if uris:
            self.dropped.emit(uris, place)
            return True

        return False
