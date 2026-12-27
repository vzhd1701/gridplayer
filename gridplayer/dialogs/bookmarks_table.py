"""The table of the Bookmarks window."""

from collections.abc import Sequence
from enum import IntEnum
from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import (
    QAbstractItemModel,
    QAbstractTableModel,
    QModelIndex,
    QObject,
    QPoint,
    QRectF,
    QSize,
    Qt,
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
)
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QLineEdit,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTreeView,
    QWidget,
)

from gridplayer.dialogs.list_common import (
    HERE_ICON_PX,
    ROW_HEIGHT,
    TIME_FADE,
    blank_icon,
    here_icon,
    paint_empty_txt,
)
from gridplayer.models.bookmark import Bookmark
from gridplayer.utils.qt import translate
from gridplayer.utils.time_txt import ms_time_txt
from gridplayer.utils.video.bookmarks import default_bookmark_name
from gridplayer.widgets.bookmark_colors import LIST_ICON_SHARE, bookmark_icon
from gridplayer.widgets.video_overlay_base import mixed_color

if TYPE_CHECKING:
    # the row a line across the list is drawn above, what it says, its colour
    Edge = tuple[int, str, QColor]

    from gridplayer.widgets.video_block import VideoBlock


# the name a bookmark goes by without one of its own, shown in the editor
# for a name to be typed over
DEFAULT_NAME_ROLE = Qt.ItemDataRole.UserRole

# The list's keys, said in its menus; Enter goes to the current bookmark,
# and Copy and Paste are the system's.
RENAME_KEY = Qt.Key.Key_F2
EDIT_TIME_KEY = Qt.Modifier.SHIFT.value | Qt.Key.Key_F2
MOVE_HERE_KEY = Qt.Modifier.CTRL.value | Qt.Key.Key_M
REMOVE_KEY = Qt.Key.Key_Delete
ADD_KEY = Qt.Key.Key_Insert


class Column(IntEnum):
    TIME = 0
    NAME = 1


class BookmarksModel(QAbstractTableModel):
    """The video's bookmarks, a row each: where it is, and what it is called.

    Read from the video, and edited by the dialog on the video: an edit
    typed in a row is handed on, to be made once its editor is gone.
    """

    renamed = pyqtSignal(int, str)
    retimed = pyqtSignal(int, str)

    def __init__(self, block: "VideoBlock", parent: QObject | None = None) -> None:
        super().__init__(parent)

        self._block = block
        self._here: int | None = None

        # the video's length, as the dialog knows it: kept while the video
        # has no player, for the times to read as they did
        self.length = 0

        self._here_icon = QIcon()
        self._blank_icon = blank_icon()
        self._colors: dict[str, QColor] = {}
        self._unnamed_font = QFont()

        # a bookmark's marker in its colour, by the colour
        self._marker_icons: dict[str | None, QIcon] = {}
        self._marker_rim = QColor()

    def set_look(self, palette: QPalette, font: QFont) -> None:
        text = palette.color(QPalette.ColorRole.Text)

        self._colors = {
            "time": mixed_color(
                text, palette.color(QPalette.ColorRole.Base), TIME_FADE
            ),
            "unnamed": palette.color(QPalette.ColorRole.PlaceholderText),
            "out_of_reach": palette.color(
                QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text
            ),
        }

        self._here_icon = here_icon(text)

        self._marker_icons = {}
        self._marker_rim = text

        self._unnamed_font = QFont(font)
        self._unnamed_font.setItalic(True)

        if self.rowCount():
            self.dataChanged.emit(
                self.index(0, 0), self.index(self.rowCount() - 1, len(Column) - 1)
            )

    def reload(self) -> None:
        self.beginResetModel()
        self._here = self._block.bookmarker.here
        self.endResetModel()

    def set_here(self, here: int | None) -> None:
        """Move the play mark to the bookmark the video is at now."""

        if here == self._here:
            return

        rows = [row for row in (self._here, here) if row is not None]

        self._here = here

        for row in rows:
            if row < self.rowCount():
                index = self.index(row, Column.TIME)
                self.dataChanged.emit(index, index, [Qt.ItemDataRole.DecorationRole])

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: B008
        if parent.isValid():
            return 0

        return len(self._block.bookmarks)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: B008
        if parent.isValid():
            return 0

        return len(Column)

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        return (
            Qt.ItemFlag.ItemIsEnabled
            | Qt.ItemFlag.ItemIsSelectable
            | Qt.ItemFlag.ItemIsEditable
        )

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        bookmarks = self._block.bookmarks

        if not index.isValid() or index.row() >= len(bookmarks):
            return None

        row = index.row()
        bookmark = bookmarks[row]
        is_time = index.column() == Column.TIME

        if role in {Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole} and is_time:
            return ms_time_txt(bookmark.time_ms, self.length)

        if role == Qt.ItemDataRole.DisplayRole:
            return bookmark.name or default_bookmark_name(row)

        if role == Qt.ItemDataRole.EditRole:
            return bookmark.name or ""

        if role == DEFAULT_NAME_ROLE:
            return default_bookmark_name(row)

        if role == Qt.ItemDataRole.DecorationRole and is_time:
            return self._here_icon if row == self._here else self._blank_icon

        if role == Qt.ItemDataRole.DecorationRole:
            return self._marker_icon(bookmark.color)

        if role == Qt.ItemDataRole.ForegroundRole:
            return self._foreground(row, bookmark, is_time)

        if role == Qt.ItemDataRole.FontRole and not is_time and not bookmark.name:
            return self._unnamed_font

        if role == Qt.ItemDataRole.ToolTipRole:
            return self._out_of_reach_txt(row, bookmark)

        return None

    def _marker_icon(self, color: str | None) -> QIcon:
        """Its marker in its colour, as the bar above draws it."""

        if color not in self._marker_icons:
            self._marker_icons[color] = bookmark_icon(
                [color], self._marker_rim, LIST_ICON_SHARE
            )

        return self._marker_icons[color]

    def setData(
        self, index: QModelIndex, value: Any, role: int = Qt.ItemDataRole.EditRole
    ) -> bool:
        if role != Qt.ItemDataRole.EditRole or not index.isValid():
            return False

        if index.column() == Column.NAME:
            self.renamed.emit(index.row(), value)
        else:
            self.retimed.emit(index.row(), value)

        return True

    def _foreground(self, row: int, bookmark: Bookmark, is_time: bool) -> QColor | None:
        block = self._block

        # with nothing playing none is in reach, nor out of it: the list
        # reads as it did, but for the play mark
        if block.is_video_initialized and not block.bookmarker.is_reachable(bookmark):
            return self._colors.get("out_of_reach")

        if is_time:
            return self._colors.get("time")

        if not bookmark.name:
            return self._colors.get("unnamed")

        return None

    def _out_of_reach_txt(self, row: int, bookmark: Bookmark) -> str | None:
        if not self._block.is_video_initialized:
            return None

        if self._block.bookmarker.is_reachable(bookmark):
            return None

        if bookmark.time_ms >= self.length:
            #: said of a bookmark's time: it is after the video ends
            return translate("Dialog - Bookmarks", "Past the end of the video")

        #: said of a bookmark's time: it is outside the loop being played
        return translate("Dialog - Bookmarks", "Outside the loop")


class _EditDelegate(QStyledItemDelegate):
    """A line to type in, over the name or the time; the name's shows what
    the bookmark goes by without one."""

    def createEditor(
        self, parent: QWidget | None, option: QStyleOptionViewItem, index: QModelIndex
    ) -> QWidget:
        editor = QLineEdit(parent)

        if index.column() == Column.NAME:
            editor.setPlaceholderText(index.data(DEFAULT_NAME_ROLE))

        return editor

    def updateEditorGeometry(
        self, editor: QWidget | None, option: QStyleOptionViewItem, index: QModelIndex
    ) -> None:
        # the whole of the cell across, or the row's highlight shows in the
        # padding beside it; its own margin keeps the text where it was
        if editor is not None:
            editor.setGeometry(option.rect.adjusted(0, 1, 0, -1))


class BookmarkList(QTreeView):
    """The rows of bookmarks, the loop's edges drawn across them.

    It has keys of its own for what its menus offer, and Space plays or
    pauses, the player's own keys being out of reach while the dialog is up.
    """

    jump_requested = pyqtSignal()
    rename_requested = pyqtSignal()
    edit_time_requested = pyqtSignal()
    move_here_requested = pyqtSignal()
    remove_requested = pyqtSignal()
    add_requested = pyqtSignal()
    copy_requested = pyqtSignal()
    paste_requested = pyqtSignal()
    play_pause_requested = pyqtSignal()

    # for a row, and for the list itself, from the space under the rows
    menu_requested = pyqtSignal(QPoint)
    list_menu_requested = pyqtSignal(QPoint)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.setRootIsDecorated(False)
        self.setUniformRowHeights(True)
        self.setHeaderHidden(True)
        self.setAllColumnsShowFocus(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setEditTriggers(QAbstractItemView.EditTrigger.SelectedClicked)
        self.setIconSize(QSize(HERE_ICON_PX, HERE_ICON_PX))
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setItemDelegate(_EditDelegate(self))

        self.setStyleSheet(
            f"""
            QTreeView::item {{
                height: {ROW_HEIGHT}px;
                padding-left: 4px;
                padding-right: 8px;
            }}
            """
        )

        # what the list says with nothing in it: a line, and a hint under it
        self.empty_txt = ("", "")

        # lines across the list: (the row each is drawn above, what it says,
        # its colour), a row past the last for one under them all
        self.edges: Sequence[Edge] = ()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if self.state() == QAbstractItemView.State.EditingState:
            super().keyPressEvent(event)
            return

        signal = self._signal_for_key(event)

        if signal is None:
            super().keyPressEvent(event)
            return

        signal.emit()
        event.accept()

    def _signal_for_key(self, event: QKeyEvent) -> pyqtBoundSignal | None:
        # (the view's own copies the current cell's text)
        if event.matches(QKeySequence.StandardKey.Copy):
            return self.copy_requested

        if event.matches(QKeySequence.StandardKey.Paste):
            return self.paste_requested

        modifiers = (event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier).value

        if event.key() in {Qt.Key.Key_Return, Qt.Key.Key_Enter} and not modifiers:
            return self.jump_requested

        return {
            RENAME_KEY: self.rename_requested,
            EDIT_TIME_KEY: self.edit_time_requested,
            MOVE_HERE_KEY: self.move_here_requested,
            REMOVE_KEY: self.remove_requested,
            ADD_KEY: self.add_requested,
            Qt.Key.Key_Space: self.play_pause_requested,
        }.get(modifiers | event.key())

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
        if model is None:
            return

        painter = QPainter(self.viewport())

        if model.rowCount():
            self._paint_edges(painter, model)
        else:
            self._paint_empty(painter)

        painter.end()

    def _paint_empty(self, painter: QPainter) -> None:
        paint_empty_txt(self, painter, *self.empty_txt)

    def _paint_edges(self, painter: QPainter, model: QAbstractItemModel) -> None:
        rows = model.rowCount()
        width = self.viewport().width()

        font = QFont(self.font())
        font.setPointSizeF(font.pointSizeF() * 0.85)
        painter.setFont(font)
        metrics = painter.fontMetrics()

        for row, edge_txt, color in self.edges:
            if row < rows:
                y = self.visualRect(model.index(row, 0)).top()
            else:
                y = self.visualRect(model.index(rows - 1, 0)).bottom() + 1

            tag_width = metrics.horizontalAdvance(edge_txt) + 12
            # one above the first row hangs below the line, out of the way of
            # the list's edge
            tag_top = max(y - metrics.height() / 2, 0)
            tag = QRectF(width - tag_width - 6, tag_top, tag_width, metrics.height())

            painter.fillRect(QRectF(0, y - 0.5, width, 1), color)
            painter.fillRect(tag, self.palette().color(QPalette.ColorRole.Base))
            painter.setPen(color)
            painter.drawText(tag, Qt.AlignmentFlag.AlignCenter, edge_txt)
