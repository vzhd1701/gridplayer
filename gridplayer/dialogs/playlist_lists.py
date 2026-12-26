"""Every list the playlist keeps: to see what is there and which cells play
what, to open a list in a cell, edit it, copy it, save it for other players,
and to clear away the lists no cell plays. A page of the Playlist window.

Removals and copies are made as they go, and Cancel takes them back. What is
done in a list's own window is that window's, and stays.
"""

import contextlib
from collections.abc import Callable, Sequence
from enum import IntEnum
from typing import TYPE_CHECKING, Protocol
from uuid import UUID

from PyQt6.QtCore import QPoint, Qt, QTimer
from PyQt6.QtGui import (
    QContextMenuEvent,
    QKeyEvent,
    QPainter,
    QPaintEvent,
    QStandardItem,
    QStandardItemModel,
)
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from gridplayer.dialogs.list_common import (
    ROW_HEIGHT,
    STATUS_MS,
    dialog_button,
    paint_empty_txt,
)
from gridplayer.dialogs.media_list_export import export_m3u
from gridplayer.models.media_list import MediaList
from gridplayer.params.static import ListSourceKind
from gridplayer.params.theme import secondary_text_color
from gridplayer.utils.qt import count_txt, translate
from gridplayer.widgets.custom_menu import CustomMenu
from gridplayer.widgets.settings_controls import (
    ICON_BUTTON_SIZE,
    RoundedBox,
    icon_button,
)

LIST_ID_ROLE = Qt.ItemDataRole.UserRole


if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock


class Column(IntEnum):
    NAME = 0
    ITEMS = 1
    SOURCE = 2
    CELLS = 3


class _ListRows(QTreeView):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.setRootIsDecorated(False)
        self.setUniformRowHeights(True)
        self.setAllColumnsShowFocus(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)

        self.setStyleSheet(
            f"""
            QTreeView::item {{
                height: {ROW_HEIGHT}px;
                padding-left: 4px;
                padding-right: 8px;
            }}
            """
        )

        self.empty_txt = ("", "")
        self.menu_handler: Callable[[QPoint], object] | None = None
        self.delete_handler: Callable[[], object] | None = None

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Delete and self.delete_handler is not None:
            self.delete_handler()
            event.accept()
            return

        super().keyPressEvent(event)

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        if event.reason() == QContextMenuEvent.Reason.Keyboard:
            index = self.currentIndex()
            pos = self.visualRect(index).bottomLeft() if index.isValid() else QPoint()
        else:
            index = self.indexAt(event.pos())
            pos = event.pos()
            if index.isValid():
                self.setCurrentIndex(index)

        if index.isValid() and self.menu_handler is not None:
            self.menu_handler(self.viewport().mapToGlobal(pos))

        event.accept()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)

        model = self.model()
        if model is None or model.rowCount():
            return

        painter = QPainter(self.viewport())
        paint_empty_txt(self, painter, *self.empty_txt)
        painter.end()


class ListsRegistry(Protocol):
    """What the page needs of the playlist's lists."""

    def lists(self) -> list[MediaList]: ...

    def get(self, list_id: UUID | None) -> MediaList | None: ...

    def add(self, media_list: MediaList) -> MediaList: ...

    def put(self, media_list: MediaList) -> None: ...

    def remove(self, list_id: UUID) -> None: ...

    def take_up(self, list_id: UUID) -> None: ...

    def is_taken_up(self, list_id: UUID) -> bool: ...


class PlaylistListsPage(QWidget):
    def __init__(
        self,
        registry: ListsRegistry,
        cells: Callable[[], list["VideoBlock"]],
        edit_list: Callable[[UUID], object],
        open_in_new_cell: Callable[[UUID, int], object],
        parent: QWidget | None = None,
    ) -> None:
        """The registry's lists. cells tells the cells open, first to last
        in the grid; edit_list(list_id) opens a list's own window, and
        open_in_new_cell(list_id, place) plays it in a new cell."""

        super().__init__(parent)

        self._registry = registry
        self._cells = cells
        self._edit_list = edit_list
        self._open_in_new_cell = open_in_new_cell

        # what was removed here, for Cancel to put back as it was, with
        # whether a cell had played from it; and what was added
        self._removed: dict[UUID, tuple[MediaList, bool]] = {}
        self._added: set[UUID] = set()

        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.setInterval(STATUS_MS)
        self._status_timer.timeout.connect(self._show_count)

        self._ui_setup()
        self._ui_connect()

        self._reload()
        self._show_count()

        self._list.setFocus()

    def _ui_setup(self) -> None:
        self._model = QStandardItemModel(self)
        self._model.setHorizontalHeaderLabels(
            [
                translate("Dialog - Playlist lists", "List"),
                translate("Dialog - Playlist lists", "Items"),
                translate("Dialog - Playlist lists", "From"),
                translate("Dialog - Playlist lists", "Cells"),
            ]
        )

        self._list = _ListRows()
        self._list.setModel(self._model)
        self._list.empty_txt = (
            translate("Dialog - Playlist lists", "No lists in this playlist"),
            translate(
                "Dialog - Playlist lists",
                "Folders and playlist files you add play as lists. To make one in any"
                " cell, use List… in its Playback menu.",
            ),
        )
        self._list.menu_handler = self._show_row_menu
        self._list.delete_handler = self._remove

        header = self._list.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(Column.NAME, QHeaderView.ResizeMode.Stretch)
        for column in (Column.ITEMS, Column.SOURCE, Column.CELLS):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)

        self._hint = QLabel()
        self._hint.setWordWrap(True)

        self._open_button = icon_button(
            "add", translate("Dialog - Playlist lists", "Open in a New Cell")
        )
        self._edit_button = icon_button(
            "list", translate("Dialog - Playlist lists", "Edit…")
        )
        self._duplicate_button = icon_button(
            "copy", translate("Dialog - Playlist lists", "Duplicate")
        )
        self._export_button = icon_button(
            "save-playlist", translate("Dialog - Playlist lists", "Export…")
        )
        self._remove_button = icon_button(
            "close", translate("Dialog - Playlist lists", "Remove")
        )
        # in words, as Clear all over the cookies: it takes them all at once
        self._remove_unused_button = dialog_button(
            "close-playlist",
            translate("Dialog - Playlist lists", "Remove Unused"),
            translate(
                "Dialog - Playlist lists", "Remove every list that no cell plays"
            ),
        )
        self._remove_unused_button.setFixedHeight(ICON_BUTTON_SIZE.height())

        tools = QHBoxLayout()
        tools.setSpacing(6)
        tools.addWidget(self._open_button)
        tools.addWidget(self._edit_button)
        tools.addWidget(self._duplicate_button)
        tools.addWidget(self._export_button)
        tools.addWidget(self._remove_button)
        tools.addWidget(self._remove_unused_button)
        tools.addStretch(1)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)
        root.addLayout(tools)
        root.addWidget(RoundedBox(self._list), 1)
        root.addWidget(self._hint)

    def _ui_connect(self) -> None:
        self._list.selectionModel().currentChanged.connect(self._update_buttons)
        self._list.doubleClicked.connect(lambda _index: self._edit())

        self._open_button.clicked.connect(self._open)
        self._edit_button.clicked.connect(self._edit)
        self._duplicate_button.clicked.connect(self._duplicate)
        self._export_button.clicked.connect(self._export)
        self._remove_button.clicked.connect(self._remove)
        self._remove_unused_button.clicked.connect(self._remove_unused)

    def cancel(self) -> None:
        """What was removed put back, and what was added taken away, for the
        window's Cancel."""

        # all but one opened in a new cell meanwhile, played there now
        in_use = self._in_use()

        for list_id in self._added - in_use:
            with contextlib.suppress(KeyError):
                self._registry.remove(list_id)

        for media_list, is_taken_up in self._removed.values():
            self._registry.put(media_list)

            if is_taken_up:
                self._registry.take_up(media_list.id)

    def close_down(self) -> None:
        """Nothing to stop: it does no work of its own."""

    # showing the lists

    def _cell_numbers(self) -> dict:
        numbers = {}

        for number, block in enumerate(self._cells(), 1):
            list_id = block.video_params.list_id if block.has_video else None

            if list_id is not None:
                numbers.setdefault(list_id, []).append(number)

        return numbers

    def _reload(self, current_id: UUID | None = None) -> None:
        if current_id is None:
            current_id = self._current_id()

        numbers = self._cell_numbers()

        self._model.removeRows(0, self._model.rowCount())

        dim = secondary_text_color()

        for media_list in self._registry.lists():
            cells = numbers.get(media_list.id)

            name_item = QStandardItem(
                #: name of a list that has none
                media_list.name or translate("Dialog - Playlist lists", "Untitled")
            )
            name_item.setData(media_list.id, LIST_ID_ROLE)

            count_item = QStandardItem(count_txt(len(media_list.items)))
            count_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )

            source_item = QStandardItem(_source_txt(media_list))
            if media_list.source is not None:
                source_item.setToolTip(str(media_list.source.location))

            if cells:
                cells_item = QStandardItem(", ".join(map(str, cells)))
            else:
                cells_item = QStandardItem(translate("Dialog - Playlist lists", "none"))
                cells_item.setForeground(dim)
                cells_item.setToolTip(
                    translate(
                        "Dialog - Playlist lists",
                        "No cell plays it. It will be removed when the playlist is"
                        " saved.",
                    )
                    if self._registry.is_taken_up(media_list.id)
                    else translate(
                        "Dialog - Playlist lists",
                        "Its cells didn't open. It stays in the playlist.",
                    )
                )
            cells_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )

            self._model.appendRow([name_item, count_item, source_item, cells_item])

        self._pick(current_id)
        self._update_buttons()

    def _pick(self, list_id: UUID | None) -> None:
        row = self._row_of(list_id)

        if row is None and self._model.rowCount():
            row = 0

        if row is not None:
            self._list.setCurrentIndex(self._model.index(row, 0))

    def _row_of(self, list_id: UUID | None) -> int | None:
        for row in range(self._model.rowCount()):
            if self._id_at(row) == list_id:
                return row

        return None

    def _current_id(self) -> UUID | None:
        index = self._list.currentIndex()

        if not index.isValid():
            return None

        return self._id_at(index.row())

    def _id_at(self, row: int) -> UUID:
        return self._model.index(row, 0).data(LIST_ID_ROLE)

    def _current(self) -> MediaList | None:
        return self._registry.get(self._current_id())

    def _in_use(self) -> set:
        return set(self._cell_numbers())

    def _show_count(self) -> None:
        lists = self._registry.lists()

        self._hint.setText(
            translate(
                "Dialog - Playlist lists", "Lists: {LISTS} · Items: {ITEMS}"
            ).format(
                LISTS=count_txt(len(lists)),
                ITEMS=count_txt(sum(len(media_list.items) for media_list in lists)),
            )
        )

    def _say(self, text: str) -> None:
        self._hint.setText(text)
        self._status_timer.start()

    def _update_buttons(self, *_: object) -> None:
        media_list = self._current()
        is_picked = media_list is not None
        is_in_use = is_picked and media_list.id in self._in_use()

        self._open_button.setEnabled(is_picked and bool(media_list.items))
        self._edit_button.setEnabled(is_picked)
        self._duplicate_button.setEnabled(is_picked)
        self._export_button.setEnabled(is_picked and bool(media_list.items))
        self._remove_button.setEnabled(is_picked and not is_in_use)
        self._remove_button.setToolTip(
            translate(
                "Dialog - Playlist lists",
                "A cell is playing it",
            )
            if is_in_use
            else translate("Dialog - Playlist lists", "Remove")
        )

        in_use = self._in_use()
        self._remove_unused_button.setEnabled(
            any(media_list.id not in in_use for media_list in self._registry.lists())
        )

    # what is done

    def _open(self) -> None:
        media_list = self._current()

        if media_list is None or not media_list.items:
            return

        self._open_in_new_cell(media_list.id, 0)

        self._reload()

    def _edit(self) -> None:
        media_list = self._current()

        if media_list is None:
            return

        self._edit_list(media_list.id)

        self._reload(media_list.id)
        self._show_count()

    def _duplicate(self) -> None:
        media_list = self._current()

        if media_list is None:
            return

        copy = self._registry.add(
            media_list.model_copy(
                update={
                    "id": MediaList().id,
                    #: name of a duplicated list; NAME is the list's name
                    "name": translate(
                        "Dialog - Playlist lists", "{NAME} (copy)"
                    ).format(
                        NAME=media_list.name
                        #: name of a list that has none
                        or translate("Dialog - Playlist lists", "Untitled")
                    ),
                }
            )
        )

        self._added.add(copy.id)

        self._reload(copy.id)
        #: status line: the list was duplicated
        self._say(translate("Dialog - Playlist lists", "Duplicated"))

    def _export(self) -> None:
        media_list = self._current()

        if media_list is None:
            return

        exported, error = export_m3u(self, media_list)

        if error is not None:
            self._say(
                #: status line; WHAT is the system's error
                translate("Dialog - List", "Could not be exported: {WHAT}").format(
                    WHAT=error
                )
            )
        elif exported is not None:
            self._say(
                #: status line; FILE is the file written
                translate("Dialog - List", "Exported: {FILE}").format(
                    FILE=exported.name
                )
            )

    def _remove(self) -> None:
        media_list = self._current()

        if media_list is None or media_list.id in self._in_use():
            return

        self._take_away([media_list])

    def _remove_unused(self) -> None:
        in_use = self._in_use()

        unused = [
            media_list
            for media_list in self._registry.lists()
            if media_list.id not in in_use
        ]

        if unused:
            self._take_away(unused)

    def _take_away(self, lists: Sequence[MediaList]) -> None:
        for media_list in lists:
            is_taken_up = self._registry.is_taken_up(media_list.id)

            self._registry.remove(media_list.id)

            if media_list.id in self._added:
                self._added.discard(media_list.id)
            else:
                self._removed[media_list.id] = (media_list, is_taken_up)

        self._reload()
        self._say(
            translate("Dialog - Playlist lists", "Lists removed: {COUNT}").format(
                COUNT=count_txt(len(lists))
            )
        )

    def _show_row_menu(self, global_pos: QPoint) -> None:
        menu = CustomMenu(parent=self)

        for button in (
            self._open_button,
            self._edit_button,
            self._duplicate_button,
            None,
            self._export_button,
            None,
            self._remove_button,
        ):
            if button is None:
                menu.addSeparator()
                continue

            # an icon alone on the page: its name is its accessible name
            action = menu.addAction(
                button.icon(), button.accessibleName(), button.click
            )
            action.setEnabled(button.isEnabled())

        menu.exec(global_pos)
        menu.deleteLater()


def _source_txt(media_list: MediaList) -> str:
    source = media_list.source

    if source is None:
        #: Source column, for a list with no source: made by adding things to it
        return translate("Dialog - Playlist lists", "Added")

    kind = {
        ListSourceKind.FOLDER: translate("Dialog - Playlist lists", "Folder"),
        ListSourceKind.FILE: translate("Dialog - Playlist lists", "File"),
        ListSourceKind.URL: translate("Dialog - Playlist lists", "Link"),
    }[source.kind]

    # read again from it each time the playlist opens
    if media_list.is_linked:
        return translate("Dialog - Playlist lists", "{SOURCE}, linked").format(
            SOURCE=kind
        )

    return kind
