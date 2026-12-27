"""Every bookmark the playlist keeps, by the file it is in: to see what is
there, to open a file and have its bookmarks back, and to clear away those
nothing can reach any more -- of files gone, and of cells closed. A page of
the Playlist window.

Removals are made as they go, as they are in the bookmarks manager, and
Cancel puts back what was removed.
"""

import html
from collections.abc import Callable, Iterable
from enum import Enum, IntEnum, auto
from pathlib import Path
from typing import TYPE_CHECKING, Protocol
from uuid import UUID

from pydantic import ValidationError
from PyQt6.QtCore import (
    QEvent,
    QModelIndex,
    QObject,
    QPoint,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    pyqtBoundSignal,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QColor,
    QContextMenuEvent,
    QFont,
    QIcon,
    QKeyEvent,
    QKeySequence,
    QPainter,
    QPaintEvent,
    QPalette,
    QPixmap,
    QStandardItem,
    QStandardItemModel,
)
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from gridplayer.dialogs.bookmarks import LOOP_EDGE_COLOR_DARK, LOOP_EDGE_COLOR_LIGHT
from gridplayer.dialogs.list_common import (
    ROW_HEIGHT,
    STATUS_MS,
    TIME_FADE,
    dialog_button,
    paint_empty_txt,
    with_key_txt,
)
from gridplayer.models.file_bookmarks import FileBookmarks
from gridplayer.models.media_list import file_key
from gridplayer.models.video import Video
from gridplayer.params.theme import (
    secondary_text_color,
    set_html_with_links,
    set_secondary,
)
from gridplayer.utils.media_lists.file_checks import FileChecks
from gridplayer.utils.qt import translate
from gridplayer.utils.time_txt import ms_time_txt
from gridplayer.utils.video.bookmarks import bookmarks_txt, default_bookmark_name
from gridplayer.widgets.bookmark_colors import LIST_ICON_SHARE, bookmark_icon
from gridplayer.widgets.custom_menu import CustomMenu
from gridplayer.widgets.settings_controls import (
    ICON_BUTTON_SIZE,
    RoundedBox,
    icon_button,
)
from gridplayer.widgets.video_overlay_base import mixed_color

# what nothing can reach any more, in the orange of a warning, darker where
# the list is light for the words to read
WARNING_COLOR_LIGHT = "#b45309"
WARNING_COLOR_DARK = "#f0a43a"

MIN_LENGTH_MS = 60_000

STATUS_COLUMN_PX = 170
ICON_PX = 16
SWATCH_PX = 12

# a bookmark's marker between its time and its name, as the manager has it
MARKER_PX = 12
MARKER_GAP_PX = 6

# every row carries its file's entry; a bookmark's row the bookmark, as it
# is shown, and its time
ENTRY_ROLE = Qt.ItemDataRole.UserRole
BOOKMARK_ROLE = Qt.ItemDataRole.UserRole + 1
TIME_ROLE = Qt.ItemDataRole.UserRole + 2


if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock

    # a file and the cell its bookmarks are of, or None
    EntryKey = tuple[str, UUID | None]
    # a row: its entry, and its bookmark's time, None for the file's own
    RowKey = tuple[EntryKey, int | None]
    # the bookmarks picked of each entry, None for all of them
    PickedTimes = dict[EntryKey, set[int] | None]


class Column(IntEnum):
    FILE = 0
    CELL = 1
    COUNT = 2
    STATUS = 3


class Status(Enum):
    OPEN = auto()
    PLAYING = auto()
    NOT_PLAYING = auto()
    NOT_OPEN = auto()
    STREAM = auto()
    MISSING = auto()
    NO_FOLDER = auto()
    CLOSED_CELL = auto()


# those nothing can reach any more
UNREACHABLE = frozenset({Status.MISSING, Status.NO_FOLDER, Status.CLOSED_CELL})

# those a file opened again brings back
OPENABLE = frozenset({Status.NOT_OPEN, Status.STREAM, Status.CLOSED_CELL})


class Found(Enum):
    """What looking for a file found."""

    FILE = auto()
    # its folder, but not the file
    NO_FILE = auto()
    # not even its folder: gone, or on a drive not connected
    NO_FOLDER = auto()


def _entry_key(entry: FileBookmarks) -> "EntryKey":
    return file_key(entry.uri), entry.cell


def _file_txt(uri: Path | str) -> str:
    if isinstance(uri, Path):
        return uri.name

    return uri.split("://", 1)[-1]


def _swatch(color: str, rim: QColor) -> QIcon:
    """A cell's colour, rimmed: white, the colour a cell has unless it is
    given one, is no colour at all on a light list."""

    pixmap = QPixmap(SWATCH_PX, SWATCH_PX)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(rim)
    painter.setBrush(QColor(color))
    painter.drawRoundedRect(QRectF(1.5, 1.5, SWATCH_PX - 3, SWATCH_PX - 3), 3, 3)
    painter.end()

    return QIcon(pixmap)


def _look_for(path: Path) -> Found:
    try:
        if path.exists():
            return Found.FILE

        if path.parent.exists():
            return Found.NO_FILE
    except (OSError, ValueError):
        pass

    # nothing to tell a folder gone from one out of reach for now
    return Found.NO_FOLDER


class _BookmarkRowDelegate(QStyledItemDelegate):
    """A bookmark under its file, as the manager lists it: the time stepped
    back, then its marker in its colour, then the name, or the number it goes
    by without one."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)

        self.time_color = QColor()

        # a bookmark's marker in its colour, by the colour
        self._marker_icons: dict[tuple[str | None, int], QIcon] = {}

    def _marker_icon(self, color: str | None, rim: QColor) -> QIcon:
        key = (color, rim.rgba())

        if key not in self._marker_icons:
            self._marker_icons[key] = bookmark_icon([color], rim, LIST_ICON_SHARE)

        return self._marker_icons[key]

    def paint(
        self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex
    ) -> None:
        bookmark = index.data(BOOKMARK_ROLE)

        if bookmark is None:
            super().paint(painter, option, index)
            return

        self.initStyleOption(option, index)
        option.text = ""

        style = option.widget.style()
        style.drawControl(
            QStyle.ControlElement.CE_ItemViewItem, option, painter, option.widget
        )

        palette = option.palette
        is_selected = bool(option.state & QStyle.StateFlag.State_Selected)
        selected_color = palette.color(QPalette.ColorRole.HighlightedText)

        time_txt, name, is_named, color = bookmark

        rect = option.rect.adjusted(4, 0, -8, 0)
        time_rect = QRect(rect)
        time_rect.setWidth(option.fontMetrics.horizontalAdvance(time_txt) + 16)

        marker_rect = QRect(
            time_rect.right(),
            rect.top() + (rect.height() - MARKER_PX) // 2,
            MARKER_PX,
            MARKER_PX,
        )

        name_rect = QRect(rect)
        name_rect.setLeft(marker_rect.right() + MARKER_GAP_PX)

        painter.save()

        painter.setPen(selected_color if is_selected else self.time_color)
        painter.drawText(time_rect, Qt.AlignmentFlag.AlignVCenter, time_txt)

        self._marker_icon(color, palette.color(QPalette.ColorRole.Text)).paint(
            painter, marker_rect
        )

        font = QFont(option.font)
        font.setItalic(not is_named)
        painter.setFont(font)

        if is_selected:
            painter.setPen(selected_color)
        elif is_named:
            painter.setPen(palette.color(QPalette.ColorRole.Text))
        else:
            painter.setPen(palette.color(QPalette.ColorRole.PlaceholderText))

        painter.drawText(
            name_rect,
            Qt.AlignmentFlag.AlignVCenter,
            option.fontMetrics.elidedText(
                name, Qt.TextElideMode.ElideRight, name_rect.width()
            ),
        )

        painter.restore()


class EntryList(QTreeView):
    """The files, a row each, each opening on its bookmarks."""

    copy_requested = pyqtSignal()
    remove_requested = pyqtSignal()

    # for the picked rows, and for the list itself, from the space under them
    menu_requested = pyqtSignal(QPoint)
    list_menu_requested = pyqtSignal(QPoint)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.setUniformRowHeights(True)
        self.setAllColumnsShowFocus(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setIconSize(QSize(ICON_PX, ICON_PX))
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)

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

    def keyPressEvent(self, event: QKeyEvent) -> None:
        # (the view's own copies the current cell's text)
        if event.matches(QKeySequence.StandardKey.Copy):
            self.copy_requested.emit()
            event.accept()
            return

        if event.key() == Qt.Key.Key_Delete:
            self.remove_requested.emit()
            event.accept()
            return

        super().keyPressEvent(event)

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        # from the keyboard, for the current row, under it
        if event.reason() == QContextMenuEvent.Reason.Keyboard:
            index = self.currentIndex()
            pos = self.visualRect(index).bottomLeft() if index.isValid() else QPoint()
        else:
            index = self.indexAt(event.pos())
            pos = event.pos()

        global_pos = self.viewport().mapToGlobal(pos)

        if index.isValid():
            self.menu_requested.emit(global_pos)
        else:
            self.list_menu_requested.emit(global_pos)

        event.accept()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)

        model = self.model()
        if model is None or model.rowCount():
            return

        painter = QPainter(self.viewport())
        paint_empty_txt(self, painter, *self.empty_txt)
        painter.end()


class PlaylistBookmarks(Protocol):
    """What the page needs of the playlist's bookmarks."""

    @property
    def changed(self) -> pyqtBoundSignal: ...

    @property
    def replaced(self) -> pyqtBoundSignal: ...

    @property
    def is_shared(self) -> bool: ...

    def entries(self) -> list[FileBookmarks]: ...

    def cell_look(self, cell: UUID) -> tuple[str, str] | None: ...

    def put_entries(self, entries: Iterable[FileBookmarks]) -> None: ...

    def remove_entries(self, entries: Iterable[FileBookmarks]) -> None: ...


class PlaylistBookmarksPage(QWidget):
    # the link in what it says of the sharing, to the switch for it
    sharing_asked = pyqtSignal()

    def __init__(
        self,
        registry: PlaylistBookmarks,
        cells: "Callable[[], list[VideoBlock]]",
        open_files: Callable[[list[Video]], list[Video]],
        parent: QWidget | None = None,
    ) -> None:
        """The registry's bookmarks; the cells open, first to last in the
        grid, as a function to ask; and how to open files in new cells, which
        says which of them it did."""

        self._is_set_up = False

        super().__init__(parent)

        self._registry = registry
        self._cells = cells
        self._open_files = open_files

        # the sharing the window is to put them in on OK, while not theirs
        self._sharing_to_come: bool | None = None

        # what was there before a removal, by file and cell, for Cancel
        self._originals: dict[EntryKey, FileBookmarks] = {}

        # what was found of each file not open, by its key, once known
        self._found: dict[str, Found] = {}
        self._checks = FileChecks(_look_for, self)
        self._checks.checked.connect(self._on_checked)

        self._statuses: dict[EntryKey, Status] = {}
        self._cell_numbers: dict[UUID, int] = {}
        self._entries: dict[EntryKey, FileBookmarks] = {}

        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.setInterval(STATUS_MS)
        self._status_timer.timeout.connect(self._show_hint)

        # several changes at once are shown once
        self._reload_timer = QTimer(self)
        self._reload_timer.setSingleShot(True)
        self._reload_timer.setInterval(0)
        self._reload_timer.timeout.connect(self._reload)

        self._ui_setup()
        self._ui_connect()

        self._update_look()
        self._reload()

        self._list.setFocus()

        self._is_set_up = True

    def _ui_setup(self) -> None:
        self._mode_icon = QLabel()
        self._mode_icon.setAlignment(Qt.AlignmentFlag.AlignTop)

        self._mode = QLabel()
        self._mode.setWordWrap(True)
        self._mode.setTextFormat(Qt.TextFormat.RichText)
        set_secondary(self._mode)

        mode = QHBoxLayout()
        mode.setSpacing(8)
        mode.addWidget(self._mode_icon)
        mode.addWidget(self._mode, 1)

        self._model = QStandardItemModel(self)

        self._list = EntryList()
        self._list.setModel(self._model)
        self._delegate = _BookmarkRowDelegate(self._list)
        self._list.setItemDelegate(self._delegate)
        self._list.empty_txt = (
            translate("Dialog - Playlist bookmarks", "No bookmarks in this playlist"),
            translate(
                "Dialog - Playlist bookmarks",
                "Bookmarks added to the videos are kept here, by the file they are in.",
            ),
        )

        # the counts, or what was just done, wrapped onto a line more if long
        self._hint = QLabel()
        self._hint.setWordWrap(True)

        self._open_button = icon_button(
            "add-files",
            translate(
                "Dialog - Playlist bookmarks",
                "Open the file in a new cell, with its bookmarks",
            ),
        )
        self._copy_button = icon_button(
            "copy",
            translate(
                "Dialog - Playlist bookmarks",
                "Copy the selected bookmarks as timestamps, one to a line,"
                " like 1:23 Intro; those of several files under each file's name",
            ),
        )
        self._remove_button = icon_button(
            "bookmark-remove", translate("Dialog - Playlist bookmarks", "Remove")
        )
        # in words, as Clear all over the cookies: it takes them all at once
        self._unreachable_button = dialog_button(
            "bookmark-remove-all",
            translate("Dialog - Playlist bookmarks", "Remove Unreachable"),
            translate(
                "Dialog - Playlist bookmarks",
                "Remove the bookmarks of files that are gone, and of cells"
                " that are closed",
            ),
        )
        self._unreachable_button.setFixedHeight(ICON_BUTTON_SIZE.height())

        tools = QHBoxLayout()
        tools.setSpacing(6)
        tools.addWidget(self._open_button)
        tools.addWidget(self._copy_button)
        tools.addWidget(self._remove_button)
        tools.addWidget(self._unreachable_button)
        tools.addStretch(1)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)
        root.addLayout(mode)
        root.addSpacing(4)
        root.addLayout(tools)
        root.addWidget(RoundedBox(self._list), 1)
        root.addWidget(self._hint)

    def _ui_connect(self) -> None:
        self._registry.changed.connect(self._reload_timer.start)
        self._registry.replaced.connect(self._forget_originals)

        self._list.selectionModel().selectionChanged.connect(self._update_buttons)
        self._list.copy_requested.connect(self._copy)
        self._list.remove_requested.connect(self._remove)
        self._list.menu_requested.connect(self._show_row_menu)
        self._list.list_menu_requested.connect(self._show_list_menu)

        self._open_button.clicked.connect(self._open)
        self._copy_button.clicked.connect(lambda _=False: self._copy())
        self._remove_button.clicked.connect(self._remove)
        self._unreachable_button.clicked.connect(self._remove_unreachable)

        self._mode.linkActivated.connect(lambda _link: self.sharing_asked.emit())

    def cancel(self) -> None:
        """What was removed put back, for the window's Cancel."""

        if self._originals:
            self._registry.put_entries(self._originals.values())

    def close_down(self) -> None:
        """No more watching the registry or looking for files, as the
        window closes."""

        self._registry.changed.disconnect(self._reload_timer.start)
        self._registry.replaced.disconnect(self._forget_originals)
        self._reload_timer.stop()
        self._checks.stop()

    def set_sharing_to_come(self, is_shared: bool) -> None:
        """The sharing the switch on the Playlist page is at: what the
        bookmarks are put in on OK, said ahead of it."""

        # pushed on every edit of the Playlist page
        if is_shared == self._sharing_to_come:
            return

        self._sharing_to_come = is_shared
        self._show_mode()

    def _forget_originals(self) -> None:
        # Another playlist opened, or this one closed, while the dialog was
        # open: what was removed was of one that is gone, and Cancel would
        # put it into this one.
        self._originals = {}

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)

        if self._is_set_up and event.type() in {
            QEvent.Type.PaletteChange,
            QEvent.Type.FontChange,
        }:
            self._update_look()
            self._reload()

    def _update_look(self) -> None:
        palette = self.palette()
        is_dark = palette.color(QPalette.ColorRole.Base).lightness() < 128

        self._colors = {
            "reachable": QColor(
                LOOP_EDGE_COLOR_DARK if is_dark else LOOP_EDGE_COLOR_LIGHT
            ),
            "unreachable": QColor(
                WARNING_COLOR_DARK if is_dark else WARNING_COLOR_LIGHT
            ),
            "idle": secondary_text_color(),
            "gone": palette.color(
                QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text
            ),
            "count": mixed_color(
                palette.color(QPalette.ColorRole.Text),
                palette.color(QPalette.ColorRole.Base),
                TIME_FADE,
            ),
        }

        self._delegate.time_color = self._colors["count"]

        self._show_mode()
        self._show_counts()

    # What is shown

    def _show_mode(self) -> None:
        is_shared = self._registry.is_shared
        is_to_come = (
            self._sharing_to_come is not None and self._sharing_to_come != is_shared
        )

        if is_to_come and self._sharing_to_come:
            icon = "information"
            mode_txt = translate(
                "Dialog - Playlist bookmarks",
                "From OK on, bookmarks are shared by every cell playing the same file.",
            )
        elif is_to_come:
            icon = "warning"
            mode_txt = translate(
                "Dialog - Playlist bookmarks",
                "From OK on, each cell keeps its own bookmarks.",
            )
        elif is_shared:
            icon = "information"
            mode_txt = translate(
                "Dialog - Playlist bookmarks",
                "Bookmarks are shared by every cell playing the same file, and"
                " kept when a cell is closed.",
            )
        else:
            icon = "warning"
            mode_txt = translate(
                "Dialog - Playlist bookmarks",
                "Each cell keeps its own bookmarks. Those of a closed cell are"
                " removed when the playlist is saved.",
            )

        self._mode_icon.setPixmap(QIcon.fromTheme(icon).pixmap(16, 16))

        if self._sharing_to_come is None:
            self._mode.setText(html.escape(mode_txt))
            return

        #: link after how bookmarks are shared: changes it
        change_txt = translate("Dialog - Playlist bookmarks", "Change")
        set_html_with_links(
            self._mode,
            f'{html.escape(mode_txt)} <a href="sharing">{html.escape(change_txt)}</a>',
        )

    def _show_hint(self) -> None:
        """Back to the counts, from what was said."""

        self._status_timer.stop()

        self._show_counts()

    def _show_counts(self) -> None:
        # not over what is being said
        if self._status_timer.isActive():
            return

        entries = list(self._entries.values())
        count = sum(len(entry.bookmarks) for entry in entries)

        if self._registry.is_shared:
            parts = [
                translate("Dialog - Playlist bookmarks", "Bookmarks: {COUNT}").format(
                    COUNT=count
                ),
                #: count under the list: how many files have bookmarks
                translate("Dialog - Playlist bookmarks", "Files: {COUNT}").format(
                    COUNT=len(entries)
                ),
            ]
        else:
            cells = {entry.cell for entry in entries if entry.cell is not None}
            parts = [
                translate("Dialog - Playlist bookmarks", "Bookmarks: {COUNT}").format(
                    COUNT=count
                ),
                #: count under the list: how many cells have bookmarks
                translate("Dialog - Playlist bookmarks", "Cells: {COUNT}").format(
                    COUNT=len(cells)
                ),
            ]

        self._hint.setText(" · ".join(parts) if entries else "")
        set_secondary(self._hint)

    def _say(self, text: str) -> None:
        self._hint.setText(text)
        set_secondary(self._hint, False)

        self._status_timer.start()

    def _reload(self) -> None:
        """Show the registry again, keeping what was open and picked."""

        self._reload_timer.stop()

        expanded = self._expanded_keys()
        picked = self._picked_keys()
        current = self._current_key()

        blocks = [block for block in self._cells() if block.has_video]

        self._entries = {_entry_key(entry): entry for entry in self._registry.entries()}
        self._statuses = {
            key: self._status(entry, blocks) for key, entry in self._entries.items()
        }

        self._model.clear()
        self._model.setHorizontalHeaderLabels(
            [
                translate("Dialog - Playlist bookmarks", "File"),
                #: column header: the cell the bookmarks belong to
                translate("Dialog - Playlist bookmarks", "Cell"),
                translate("Dialog - Playlist bookmarks", "Bookmarks"),
                translate("Dialog - Playlist bookmarks", "Status"),
            ]
        )

        cells_by_id = {block.video_params.id: block for block in blocks}

        # a cell by where it is in the grid, first to last, for two playing
        # one file to be told apart; and its own listed in that order, those
        # of cells closed after them
        self._cell_numbers = {
            block.video_params.id: number for number, block in enumerate(blocks, 1)
        }
        in_grid_order = sorted(
            self._entries.items(),
            key=lambda item: self._cell_numbers.get(item[1].cell, len(blocks) + 1),
        )

        for key, entry in in_grid_order:
            self._model.appendRow(self._entry_row(key, entry, cells_by_id))

        for row in range(self._model.rowCount()):
            parent = self._model.index(row, 0)
            for child in range(self._model.rowCount(parent)):
                self._list.setFirstColumnSpanned(child, parent, True)

        self._fit_columns()
        self._restore_view(expanded, picked, current)

        self._show_mode()
        self._show_counts()
        self._update_buttons()

        self._check_files()

    def _entry_row(
        self,
        key: "EntryKey",
        entry: FileBookmarks,
        cells_by_id: "dict[UUID, VideoBlock]",
    ) -> list[QStandardItem]:
        status = self._statuses[key]

        file_item = QStandardItem(
            QIcon.fromTheme("add-url" if isinstance(entry.uri, str) else "video"),
            _file_txt(entry.uri),
        )
        file_item.setToolTip(str(entry.uri))
        file_item.setData(key, ENTRY_ROLE)

        if status in UNREACHABLE:
            file_item.setForeground(self._colors["gone"])

        count_item = QStandardItem(str(len(entry.bookmarks)))
        count_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        count_item.setForeground(self._colors["count"])

        row = [
            file_item,
            self._cell_item(entry, cells_by_id),
            count_item,
            self._status_item(entry, status, cells_by_id),
        ]

        # the length of a file not open is not known: its times are laid out
        # as the manager lays out those of a video as long as its last one,
        # and at least a minute, minutes and all
        length = max(MIN_LENGTH_MS, *(bookmark.time_ms for bookmark in entry.bookmarks))

        for index, bookmark in enumerate(entry.bookmarks):
            bookmark_item = QStandardItem()
            bookmark_item.setData(
                (
                    ms_time_txt(bookmark.time_ms, length),
                    bookmark.name or default_bookmark_name(index),
                    bookmark.name is not None,
                    bookmark.color,
                ),
                BOOKMARK_ROLE,
            )
            bookmark_item.setData(key, ENTRY_ROLE)
            bookmark_item.setData(bookmark.time_ms, TIME_ROLE)
            file_item.appendRow(
                [bookmark_item, *(QStandardItem() for _ in range(len(Column) - 1))]
            )

        for item in row[1:]:
            item.setData(key, ENTRY_ROLE)

        return row

    def _cell_item(
        self, entry: FileBookmarks, cells_by_id: "dict[UUID, VideoBlock]"
    ) -> QStandardItem:
        if entry.cell is None:
            item = QStandardItem("—")
            item.setForeground(self._colors["idle"])
            return item

        block = cells_by_id.get(entry.cell)

        if block is not None:
            look = (
                translate("Dialog - Playlist bookmarks", "{NUMBER} · {TITLE}").format(
                    NUMBER=self._cell_numbers[entry.cell],
                    TITLE=block.title or block.video_params.uri_name,
                ),
                block.video_params.color.as_hex(),
            )
        else:
            look = self._registry.cell_look(entry.cell)

        if look is None:
            item = QStandardItem("—")
            item.setForeground(self._colors["idle"])
            return item

        title, color = look

        return QStandardItem(_swatch(color, self._colors["count"]), title)

    def _status_item(
        self,
        entry: FileBookmarks,
        status: Status,
        cells_by_id: "dict[UUID, VideoBlock]",
    ) -> QStandardItem:
        playing = sum(
            1
            for block in cells_by_id.values()
            if file_key(block.video_params.uri) == file_key(entry.uri)
        )

        texts = {
            Status.OPEN: (
                translate("Dialog - Playlist bookmarks", "Open")
                if playing < 2
                #: Status column of the Bookmarks page: the file is open in this many
                #: cells
                else translate(
                    "Dialog - Playlist bookmarks", "Open in {COUNT} cells"
                ).format(COUNT=playing)
            ),
            Status.PLAYING: translate("Dialog - Playlist bookmarks", "Playing"),
            #: Status column of the Bookmarks page: the cell plays another file now
            Status.NOT_PLAYING: translate("Dialog - Playlist bookmarks", "Not playing"),
            #: Status column of the Bookmarks page: no cell has the file open
            Status.NOT_OPEN: translate("Dialog - Playlist bookmarks", "Not open"),
            #: Status column of the Bookmarks page: a stream no cell has open
            Status.STREAM: translate("Dialog - Playlist bookmarks", "Stream, not open"),
            Status.MISSING: translate("Dialog - Playlist bookmarks", "File missing"),
            Status.NO_FOLDER: translate(
                "Dialog - Playlist bookmarks", "Folder not found"
            ),
            #: Status column of the Bookmarks page: the cell they belonged to was closed
            Status.CLOSED_CELL: translate("Dialog - Playlist bookmarks", "Closed cell"),
        }

        item = QStandardItem(texts[status])
        item.setToolTip(self._status_tooltip(entry, status))

        if status in {Status.OPEN, Status.PLAYING}:
            item.setForeground(self._colors["reachable"])
        elif status in UNREACHABLE:
            item.setForeground(self._colors["unreachable"])
            item.setIcon(QIcon.fromTheme("warning"))
        else:
            item.setForeground(self._colors["idle"])

        return item

    def _status_tooltip(self, entry: FileBookmarks, status: Status) -> str | None:
        if (
            status == Status.NOT_OPEN
            and entry.cell is None
            and not (self._registry.is_shared)
        ):
            return translate(
                "Dialog - Playlist bookmarks",
                "They go to the next cell that opens the file",
            )

        tooltips = {
            Status.NOT_OPEN: translate(
                "Dialog - Playlist bookmarks", "Back when the file is opened again"
            ),
            Status.STREAM: translate(
                "Dialog - Playlist bookmarks", "Back when the stream is opened again"
            ),
            Status.NOT_PLAYING: translate(
                "Dialog - Playlist bookmarks",
                "The cell plays another file now, and has them back when it"
                " plays this one again",
            ),
            Status.MISSING: translate(
                "Dialog - Playlist bookmarks", "The file is not there any more"
            ),
            Status.NO_FOLDER: translate(
                "Dialog - Playlist bookmarks",
                "Its folder is not there either: a drive not connected, or a"
                " folder moved or renamed",
            ),
            Status.CLOSED_CELL: translate(
                "Dialog - Playlist bookmarks",
                "Removed when the playlist is saved; Open gives them to a new cell",
            ),
        }

        return tooltips.get(status)

    def _status(self, entry: FileBookmarks, blocks: "list[VideoBlock]") -> Status:
        key = file_key(entry.uri)

        if entry.cell is not None:
            block = next(
                (block for block in blocks if block.video_params.id == entry.cell),
                None,
            )

            if block is None:
                return Status.CLOSED_CELL

            if file_key(block.video_params.uri) == key:
                return Status.PLAYING

        elif self._registry.is_shared and any(
            file_key(block.video_params.uri) == key for block in blocks
        ):
            return Status.OPEN

        if isinstance(entry.uri, str):
            return Status.NOT_PLAYING if entry.cell is not None else Status.STREAM

        found = self._found.get(key)

        if found == Found.NO_FILE:
            return Status.MISSING

        if found == Found.NO_FOLDER:
            return Status.NO_FOLDER

        return Status.NOT_PLAYING if entry.cell is not None else Status.NOT_OPEN

    def _fit_columns(self) -> None:
        header = self._list.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(Column.FILE, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(
            Column.CELL, QHeaderView.ResizeMode.ResizeToContents
        )
        header.setSectionResizeMode(
            Column.COUNT, QHeaderView.ResizeMode.ResizeToContents
        )
        header.setSectionResizeMode(Column.STATUS, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(Column.STATUS, STATUS_COLUMN_PX)

        self._list.setColumnHidden(Column.CELL, self._registry.is_shared)

    def _check_files(self) -> None:
        """Ask whether the files not open are there, those not asked yet."""

        for key, entry in self._entries.items():
            path_key = key[0]

            if not isinstance(entry.uri, Path) or path_key in self._found:
                continue

            if self._statuses[key] in {Status.OPEN, Status.PLAYING}:
                continue

            # asked once: told, or still on its way
            self._found[path_key] = Found.FILE
            self._checks.check(path_key, entry.uri)

    def _on_checked(self, path_key: str, found: Found) -> None:
        if self._found.get(path_key) == found:
            return

        self._found[path_key] = found

        self._reload_timer.start()

    # What is picked

    def _expanded_keys(self) -> "set[EntryKey]":
        return {
            self._model.index(row, 0).data(ENTRY_ROLE)
            for row in range(self._model.rowCount())
            if self._list.isExpanded(self._model.index(row, 0))
        }

    def _picked_keys(self) -> "set[RowKey]":
        """The picked rows, by file and cell, and by the bookmark's time for
        a bookmark's row."""

        picked = set()

        for index in self._list.selectionModel().selectedRows():
            key = index.data(ENTRY_ROLE)

            if index.parent().isValid():
                picked.add((key, index.data(TIME_ROLE)))
            else:
                picked.add((key, None))

        return picked

    def _current_key(self) -> "RowKey | None":
        index = self._list.currentIndex()

        if not index.isValid():
            return None

        index = index.sibling(index.row(), 0)

        if index.parent().isValid():
            return index.data(ENTRY_ROLE), index.data(TIME_ROLE)

        return index.data(ENTRY_ROLE), None

    def _restore_view(
        self, expanded: "set[EntryKey]", picked: "set[RowKey]", current: "RowKey | None"
    ) -> None:
        selection = self._list.selectionModel()

        for row in range(self._model.rowCount()):
            file_index = self._model.index(row, 0)
            key = file_index.data(ENTRY_ROLE)

            if key in expanded:
                self._list.expand(file_index)

            indexes = [(file_index, (key, None))]
            indexes.extend(
                (
                    self._model.index(child, 0, file_index),
                    (key, self._model.index(child, 0, file_index).data(TIME_ROLE)),
                )
                for child in range(self._model.rowCount(file_index))
            )

            for index, index_key in indexes:
                if index_key == current:
                    selection.setCurrentIndex(index, selection.SelectionFlag.NoUpdate)
                if index_key in picked:
                    selection.select(
                        index,
                        selection.SelectionFlag.Select | selection.SelectionFlag.Rows,
                    )

        if not self._list.currentIndex().isValid() and self._model.rowCount():
            selection.setCurrentIndex(
                self._model.index(0, 0), selection.SelectionFlag.NoUpdate
            )

    def _picked_entries(self) -> "PickedTimes":
        """The picked bookmarks, by the entry they are in: None for the
        whole of it, picked by its file's row."""

        picked: PickedTimes = {}

        for key, time_ms in self._picked_keys():
            if key not in self._entries:
                continue

            if time_ms is None:
                picked[key] = None
                continue

            times = picked.setdefault(key, set())
            if times is not None:
                times.add(time_ms)

        return picked

    def _update_buttons(self, *_: object) -> None:
        picked = self._picked_entries()

        self._open_button.setEnabled(self._is_openable(picked))
        self._copy_button.setEnabled(bool(picked))
        self._remove_button.setEnabled(bool(picked))
        self._unreachable_button.setEnabled(
            any(status in UNREACHABLE for status in self._statuses.values())
        )

    def _is_openable(self, picked: "PickedTimes") -> bool:
        return any(
            self._statuses.get(key) in OPENABLE
            for key, times in picked.items()
            if times is None
        )

    # What the viewer does

    def _remove(self) -> None:
        picked = self._picked_entries()

        if not picked:
            return

        gone = []
        changed = []

        for key, times in picked.items():
            entry = self._entries[key]
            self._originals.setdefault(key, entry)

            if times is None:
                gone.append(entry)
                continue

            changed.append(
                entry.model_copy(
                    update={
                        "bookmarks": [
                            bookmark
                            for bookmark in entry.bookmarks
                            if bookmark.time_ms not in times
                        ]
                    }
                )
            )

        self._list.selectionModel().clearSelection()

        if gone:
            self._registry.remove_entries(gone)
        if changed:
            self._registry.put_entries(changed)

        self._reload()

    def _remove_unreachable(self) -> None:
        unreachable = [
            entry
            for key, entry in self._entries.items()
            if self._statuses[key] in UNREACHABLE
        ]

        for entry in unreachable:
            self._originals.setdefault(_entry_key(entry), entry)

        self._registry.remove_entries(unreachable)

        self._reload()

        self._say(
            translate("Dialog - Playlist bookmarks", "Files removed: {COUNT}").format(
                COUNT=len(unreachable)
            )
        )

    def _open(self) -> None:
        videos = []
        # the closed cells' entries, by the video opened for each
        closed = {}

        for key, times in self._picked_entries().items():
            if times is not None or self._statuses.get(key) not in OPENABLE:
                continue

            entry = self._entries[key]

            try:
                video = Video(uri=entry.uri)
            except ValidationError:
                continue

            if self._statuses[key] == Status.CLOSED_CELL:
                closed[video.id] = (key, entry)

            videos.append(video)

        opened = self._open_files(videos) if videos else []

        # a closed cell's go to the new one, and are its own from there; those
        # of one a full grid turned away stay where they were
        for video in opened:
            if video.id not in closed:
                continue

            key, entry = closed[video.id]

            self._originals.pop(key, None)
            self._registry.remove_entries([entry])
            self._registry.put_entries([entry.model_copy(update={"cell": video.id})])

        self._reload()

    def _copy(self, is_precise: bool = False) -> None:
        """Copy the picked bookmarks."""

        self._copy_entries(self._picked_entries(), is_precise)

    def _copy_all(self, is_precise: bool = False) -> None:
        self._copy_entries(dict.fromkeys(self._entries), is_precise)

    def _copy_entries(self, picked: "PickedTimes", is_precise: bool) -> None:
        """Copy these bookmarks, by entry (None for all of one's), as
        timestamps: those of one file as they are, to paste into its
        manager; those of several each under the name of its file, in the
        order they are listed."""

        sections = []
        count = 0

        for row in range(self._model.rowCount()):
            key = self._model.index(row, 0).data(ENTRY_ROLE)

            if key not in picked:
                continue

            times = picked[key]
            entry = self._entries[key]
            bookmarks = [
                bookmark
                for bookmark in entry.bookmarks
                if times is None or bookmark.time_ms in times
            ]

            if not bookmarks:
                continue

            # laid out alike for all of a file's, picked or not
            length = max(bookmark.time_ms for bookmark in entry.bookmarks)

            sections.append(
                (
                    self._entry_title(row, entry),
                    bookmarks_txt(bookmarks, length, is_precise),
                )
            )
            count += len(bookmarks)

        if not sections:
            return

        if len(sections) == 1:
            text = sections[0][1]
        else:
            text = "\n\n".join(
                f"{title}\n{timestamps}" for title, timestamps in sections
            )

        QApplication.clipboard().setText(text)

        self._say(
            translate("Dialog - Bookmarks", "Bookmarks copied: {COUNT}").format(
                COUNT=count
            )
        )

    def _entry_title(self, row: int, entry: FileBookmarks) -> str:
        """The file's name, or the stream's address, over its bookmarks
        copied with others; and its cell, where they are kept by cell."""

        title = entry.uri.name if isinstance(entry.uri, Path) else entry.uri

        if self._list.isColumnHidden(Column.CELL) or entry.cell is None:
            return title

        cell_txt = self._model.index(row, Column.CELL).data()

        if not cell_txt or cell_txt == "—":
            return title

        return translate("Dialog - Playlist bookmarks", "{FILE} ({CELL})").format(
            FILE=title, CELL=cell_txt
        )

    def _show_row_menu(self, global_pos: QPoint) -> None:
        picked = self._picked_entries()

        if not picked:
            return

        menu = CustomMenu(parent=self)

        open_files = menu.addAction(
            QIcon.fromTheme("add-files"),
            translate("Dialog - Playlist bookmarks", "Open"),
        )
        open_files.setEnabled(self._is_openable(picked))
        open_files.triggered.connect(lambda _=False: self._open())

        menu.addSeparator()

        copy = menu.addAction(
            QIcon.fromTheme("copy"),
            with_key_txt(
                translate("Dialog - Playlist bookmarks", "Copy"),
                QKeySequence.StandardKey.Copy,
            ),
        )
        copy.triggered.connect(lambda _=False: self._copy())

        copy_precise = menu.addAction(
            QIcon.fromTheme("empty"),
            translate("Dialog - Bookmarks", "Copy with Milliseconds"),
        )
        copy_precise.triggered.connect(lambda _=False: self._copy(is_precise=True))

        menu.addSeparator()

        remove = menu.addAction(
            QIcon.fromTheme("bookmark-remove"),
            with_key_txt(
                translate("Dialog - Playlist bookmarks", "Remove"), Qt.Key.Key_Delete
            ),
        )
        remove.triggered.connect(lambda _=False: self._remove())

        menu.exec(global_pos)
        menu.deleteLater()

    def _show_list_menu(self, global_pos: QPoint) -> None:
        """What can be done with the list as a whole, from under its rows."""

        has_any = bool(self._entries)

        menu = CustomMenu(parent=self)

        copy_all = menu.addAction(
            QIcon.fromTheme("copy"), translate("Dialog - Bookmarks", "Copy All")
        )
        copy_all.setEnabled(has_any)
        copy_all.triggered.connect(lambda _=False: self._copy_all())

        copy_all_precise = menu.addAction(
            QIcon.fromTheme("empty"),
            translate("Dialog - Bookmarks", "Copy All with Milliseconds"),
        )
        copy_all_precise.setEnabled(has_any)
        copy_all_precise.triggered.connect(
            lambda _=False: self._copy_all(is_precise=True)
        )

        menu.addSeparator()

        remove_unreachable = menu.addAction(
            QIcon.fromTheme("bookmark-remove-all"),
            translate("Dialog - Playlist bookmarks", "Remove Unreachable"),
        )
        remove_unreachable.setEnabled(self._unreachable_button.isEnabled())
        remove_unreachable.triggered.connect(lambda _=False: self._remove_unreachable())

        menu.exec(global_pos)
        menu.deleteLater()
