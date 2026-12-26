"""The table of the List window: its rows picked, dragged about and dropped, and
its keys."""

from collections.abc import Sequence

from PyQt6.QtCore import (
    QAbstractItemModel,
    QModelIndex,
    QPoint,
    QRect,
    QSize,
    Qt,
    pyqtBoundSignal,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QContextMenuEvent,
    QDrag,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDragMoveEvent,
    QDropEvent,
    QFontMetrics,
    QKeyEvent,
    QKeySequence,
    QPainter,
    QPaintEvent,
    QPalette,
    QPen,
    QPixmap,
)
from PyQt6.QtWidgets import QAbstractItemView, QHeaderView, QTableView, QWidget

from gridplayer.dialogs.excepthook import dragging
from gridplayer.dialogs.list_common import ROW_HEIGHT, paint_empty_txt
from gridplayer.dialogs.media_list_model import KEYS_MIME, Column
from gridplayer.dialogs.media_list_rows import ROW_HEIGHTS, RowDelegate
from gridplayer.params.static import ListView
from gridplayer.utils.qt import count_txt, translate
from gridplayer.utils.there import there

HERE_ICON_PX = 12

# what is dragged, said on a card beside the pointer
DRAG_IMAGE_MAX_PX = 240
DRAG_IMAGE_PADDING_PX = 8
DRAG_IMAGE_SHIFT_PX = 14

# the line between the rows a drop goes to
DROP_LINE_PX = 2
DROP_RING_RADIUS_PX = 3

RENAME_KEY = Qt.Key.Key_F2
REMOVE_KEY = Qt.Key.Key_Delete
ADD_KEY = Qt.Key.Key_Insert


class ItemList(QTableView):
    """The rows of the list, with keys of their own for what their menus
    offer, the player's being its own window's.

    A table rather than a tree: a tree lays out every row before it shows
    any, which for a channel list of a few hundred thousand is a second.
    """

    play_requested = pyqtSignal()
    rename_requested = pyqtSignal()
    remove_requested = pyqtSignal()
    add_requested = pyqtSignal()
    copy_requested = pyqtSignal()
    paste_requested = pyqtSignal()

    # for a row, and for the list itself, from the space under the rows
    menu_requested = pyqtSignal(QPoint)
    list_menu_requested = pyqtSignal(QPoint)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setTabKeyNavigation(False)
        self.horizontalHeader().hide()
        self.verticalHeader().hide()
        self.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        # rows as tall as they are told: Qt holds them to what the hidden
        # header's text would need, more than a row in a big system font
        self.verticalHeader().setMinimumSectionSize(ROW_HEIGHT)
        self.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setIconSize(QSize(HERE_ICON_PX, HERE_ICON_PX))
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # draws the rows, by what each item is shown by
        self.row_delegate = RowDelegate(self)
        self.setItemDelegate(self.row_delegate)

        # where a drop goes is marked by a line between the rows, see
        # paintEvent: Qt's own marks one cell of the row
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(False)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setDragDropOverwriteMode(False)

        # where the pointer is in a drag over the list it can be dropped in
        self._drop_pos: QPoint | None = None
        # rows of its own being dragged, the only ones it moves
        self._is_dragging_rows = False

        self.setStyleSheet(
            """
            QTableView::item {
                padding-left: 4px;
                padding-right: 8px;
            }
            """
        )

        # what the list says with nothing in it: a line, and a hint under it
        self.empty_txt = ("", "")

    def _rows_model(self) -> QAbstractItemModel:
        return there(self.model(), "The list has no items to show")

    def header(self) -> QHeaderView:
        return self.horizontalHeader()

    def show_rows_for(self, view: ListView) -> None:
        """The rows drawn for what each item is shown by, as tall as that
        takes."""

        self.row_delegate.view = view
        self.verticalHeader().setDefaultSectionSize(ROW_HEIGHTS.get(view, ROW_HEIGHT))
        self.viewport().update()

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
        if event.matches(QKeySequence.StandardKey.Copy):
            return self.copy_requested

        if event.matches(QKeySequence.StandardKey.Paste):
            return self.paste_requested

        modifiers = (event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier).value

        if event.key() in {Qt.Key.Key_Return, Qt.Key.Key_Enter} and not modifiers:
            return self.play_requested

        return {
            RENAME_KEY: self.rename_requested,
            REMOVE_KEY: self.remove_requested,
            ADD_KEY: self.add_requested,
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
            if not self.selectionModel().isSelected(index):
                self.setCurrentIndex(index)
            self.menu_requested.emit(global_pos)
        else:
            self.list_menu_requested.emit(global_pos)

        event.accept()

    # dragging rows about, and dropping in

    def startDrag(self, supported_actions: Qt.DropAction) -> None:
        """The rows picked, dragged by their keys, and beside the pointer a
        card of what they are rather than Qt's picture of them, the rows as
        wide as the list, made a part of the pointer on Windows: that came
        out as black boxes."""

        model = self._rows_model()
        rows = [
            index
            for index in self.selectionModel().selectedRows()
            if model.flags(index) & Qt.ItemFlag.ItemIsDragEnabled
        ]

        if not rows:
            return

        drag = QDrag(self)
        drag.setMimeData(model.mimeData(rows))
        drag.setPixmap(self._drag_image(rows))
        # beside the pointer, below it to the right
        drag.setHotSpot(QPoint(-DRAG_IMAGE_SHIFT_PX, -DRAG_IMAGE_SHIFT_PX))

        # what goes wrong as the rows are dropped said once the drag is
        # over, as for a cell's: a dialog under a drag cannot be clicked
        self._is_dragging_rows = True
        try:
            with dragging():
                drag.exec(supported_actions, Qt.DropAction.MoveAction)
        finally:
            self._is_dragging_rows = False

    def _drag_image(self, rows: Sequence[QModelIndex]) -> QPixmap:
        """A card saying what is dragged: the item, or how many."""

        if len(rows) == 1:
            index = rows[0].siblingAtColumn(Column.TITLE)
            text = str(self._rows_model().data(index))
        else:
            #: on the card dragged with several items of the list
            text = translate("Dialog - List", "{COUNT} items").format(
                COUNT=count_txt(len(rows))
            )

        metrics = QFontMetrics(self.font())
        text = metrics.elidedText(
            text,
            Qt.TextElideMode.ElideRight,
            DRAG_IMAGE_MAX_PX - 2 * DRAG_IMAGE_PADDING_PX,
        )
        size = QSize(
            metrics.horizontalAdvance(text) + 2 * DRAG_IMAGE_PADDING_PX,
            metrics.height() + DRAG_IMAGE_PADDING_PX,
        )

        ratio = self.devicePixelRatioF()
        pixmap = QPixmap(size * ratio)
        pixmap.setDevicePixelRatio(ratio)

        palette = self.palette()
        pixmap.fill(palette.color(QPalette.ColorRole.Base))

        painter = QPainter(pixmap)
        painter.setPen(palette.color(QPalette.ColorRole.Mid))
        painter.drawRect(0, 0, size.width() - 1, size.height() - 1)
        painter.setFont(self.font())
        painter.setPen(palette.color(QPalette.ColorRole.Text))
        painter.drawText(QRect(QPoint(0, 0), size), Qt.AlignmentFlag.AlignCenter, text)
        painter.end()

        return pixmap

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        super().dragEnterEvent(event)

        self._take_drag(event)

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        # scrolls the list, near its top or bottom
        super().dragMoveEvent(event)

        self._take_drag(event)

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        super().dragLeaveEvent(event)

        self._mark_drop(None)

    def dropEvent(self, event: QDropEvent) -> None:
        # as Qt's own drop ends: no more scrolling, nor dragging over it
        self.dragLeaveEvent(QDragLeaveEvent())

        action = self._drop_action(event)

        if action == Qt.DropAction.IgnoreAction:
            event.ignore()
            return

        row = self.drop_row_at(event.position().toPoint())

        if not self._rows_model().dropMimeData(
            event.mimeData(), action, row, Column.NUMBER, QModelIndex()
        ):
            event.ignore()
            return

        event.setDropAction(action)
        event.accept()

    def drop_row_at(self, pos: QPoint) -> int:
        """The row a drop at a point goes before: the nearer edge of the row
        it is over, past the last one the end."""

        row = self.rowAt(pos.y())

        if row < 0:
            return self._rows_model().rowCount()

        if pos.y() - self.rowViewportPosition(row) >= self.rowHeight(row) / 2:
            return row + 1

        return row

    def _take_drag(self, event: QDropEvent) -> None:
        action = self._drop_action(event)

        if action == Qt.DropAction.IgnoreAction:
            event.ignore()
            self._mark_drop(None)
            return

        event.setDropAction(action)
        event.accept()
        self._mark_drop(event.position().toPoint())

    def _drop_action(self, event: QDropEvent) -> Qt.DropAction:
        """Rows of its own are moved, not another list's; what comes from
        elsewhere is added, never moved: a file taken by a move would be
        gone from its folder."""

        data = event.mimeData()
        is_own = data.hasFormat(KEYS_MIME)

        if is_own and not self._is_dragging_rows:
            return Qt.DropAction.IgnoreAction

        if not self._rows_model().canDropMimeData(
            data, event.proposedAction(), -1, -1, QModelIndex()
        ):
            return Qt.DropAction.IgnoreAction

        if is_own:
            return Qt.DropAction.MoveAction

        for action in (Qt.DropAction.CopyAction, Qt.DropAction.LinkAction):
            if event.possibleActions() & action:
                return action

        return Qt.DropAction.IgnoreAction

    def _mark_drop(self, pos: QPoint | None) -> None:
        if pos == self._drop_pos:
            return

        self._drop_pos = pos
        self.viewport().update()

    def _drop_line_y(self) -> int:
        """Where between the rows a drop goes, in the list as it is scrolled
        now: it scrolls under the pointer, near the top or bottom."""

        row = self.drop_row_at(there(self._drop_pos, "Nothing is dragged over it"))
        count = self._rows_model().rowCount()

        if row < count:
            y = self.rowViewportPosition(row)
        elif count:
            y = self.rowViewportPosition(count - 1) + self.rowHeight(count - 1)
        else:
            y = 0

        # on show at the very top and bottom
        half = DROP_LINE_PX // 2 + 1

        return max(half, min(y, self.viewport().height() - half))

    def _paint_drop_line(self, painter: QPainter) -> None:
        y = self._drop_line_y()
        right = self.viewport().width() - DROP_LINE_PX

        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(self.palette().color(QPalette.ColorRole.Text), DROP_LINE_PX)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        # a ring at its start, the line from it across the row
        radius = DROP_RING_RADIUS_PX
        center = QPoint(radius + DROP_LINE_PX, y)
        painter.drawEllipse(center, radius, radius)
        painter.drawLine(center.x() + radius, y, right, y)

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)

        model = self.model()
        if model is None:
            return

        is_empty = not model.rowCount()

        if not is_empty and self._drop_pos is None:
            return

        painter = QPainter(self.viewport())

        if is_empty:
            paint_empty_txt(self, painter, *self.empty_txt)

        if self._drop_pos is not None:
            self._paint_drop_line(painter)

        painter.end()
