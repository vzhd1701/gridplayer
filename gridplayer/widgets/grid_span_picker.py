from collections.abc import Callable

from PyQt6.QtCore import (
    QPoint,
    QRect,
    QRectF,
    QSize,
    Qt,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QColor,
    QGuiApplication,
    QHideEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
)
from PyQt6.QtWidgets import QWidget

from gridplayer.utils.qt import translate
from gridplayer.utils.system.compositor_linux import is_compositor_running
from gridplayer.widgets.closing_click import EatenClick

# the cells of the grid shown to pick from, as many as it has up to this
MAX_PICK = 10

CELL = 16
GAP = 3
PADDING = 8
# under the cells, the size picked
LABEL_HEIGHT = 20

BACK_COLOR = QColor(24, 24, 24, 238)
BORDER_COLOR = QColor("#555555")
CELL_COLOR = QColor("#6a6a6a")
CURRENT_COLOR = QColor("#e6e6e6")
PICK_COLOR = QColor("#e6e6e6")
NO_ROOM_COLOR = QColor(230, 230, 230, 70)
TEXT_COLOR = QColor("#e6e6e6")

# between the columns and the rows of the size picked
TIMES = "\u00d7"


class GridSpanPicker(QWidget):
    """A video's cell's size picked as a table's is in a word processor:
    the grid's cells shown, from the top left as far as the pointer, and
    clicked. The cell's size as it is now is outlined; one there is no
    room for is filled faintly, and says so."""

    picked = pyqtSignal(int, int)
    closed = pyqtSignal()

    def __init__(
        self,
        rows: int,
        cols: int,
        span: tuple[int, int],
        can_set: Callable[[int, int], bool],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
        )

        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        # a click outside closes it, as a menu, and does nothing else: on
        # its own button too, which so closes it
        self.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)
        self._is_translucent = is_compositor_running()
        if self._is_translucent:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)

        self._rows = min(rows, MAX_PICK)
        self._cols = min(cols, MAX_PICK)
        self._span = span
        self._can_set = can_set

        self._pick: tuple[int, int] = span
        # closed by a click inside it, not outside
        self._is_picked = False
        self._is_pick_ok = True

        self.setFixedSize(self.sizeHint())

    def sizeHint(self) -> QSize:
        return QSize(
            2 * PADDING + self._cols * (CELL + GAP) - GAP,
            2 * PADDING + self._rows * (CELL + GAP) - GAP + LABEL_HEIGHT,
        )

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        # closed by a click outside it: that click does nothing else
        if not self._is_picked:
            EatenClick()
        self.closed.emit()

    def popup_under(self, under: QRect) -> None:
        """Shown under a button, its right edge in line with the button's,
        kept on the screen."""

        place = QRect(QPoint(0, 0), self.size())
        place.moveTopRight(under.bottomRight() + QPoint(0, 4))

        screen = QGuiApplication.screenAt(under.center())
        if screen is not None:
            room = screen.availableGeometry()
            if place.bottom() > room.bottom():
                place.moveBottom(under.top() - 4)
            place.moveLeft(
                min(max(place.left(), room.left()), room.right() - place.width())
            )

        self.move(place.topLeft())
        self.show()

    def _cell_rect(self, row: int, col: int) -> QRectF:
        return QRectF(
            PADDING + col * (CELL + GAP), PADDING + row * (CELL + GAP), CELL, CELL
        )

    def _cell_at(self, point: QPoint) -> tuple[int, int]:
        col = (point.x() - PADDING) // (CELL + GAP)
        row = (point.y() - PADDING) // (CELL + GAP)
        return min(max(row, 0), self._rows - 1), min(max(col, 0), self._cols - 1)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        row, col = self._cell_at(event.pos())
        pick = (row + 1, col + 1)
        if pick != self._pick:
            self._pick = pick
            self._is_pick_ok = pick == self._span or self._can_set(*pick)
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or not self.rect().contains(
            event.pos()
        ):
            return

        if self._is_pick_ok:
            self.picked.emit(*self._pick)
        self._is_picked = True
        self.close()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        back = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if self._is_translucent:
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.setPen(QPen(BORDER_COLOR, 1))
        painter.setBrush(BACK_COLOR)
        painter.drawRoundedRect(back, 6, 6)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

        rows, cols = self._pick
        fill = PICK_COLOR if self._is_pick_ok else NO_ROOM_COLOR
        for row in range(self._rows):
            for col in range(self._cols):
                rect = self._cell_rect(row, col)
                is_current = row < self._span[0] and col < self._span[1]
                painter.setPen(QPen(CURRENT_COLOR if is_current else CELL_COLOR, 1))
                painter.setBrush(
                    fill if row < rows and col < cols else Qt.GlobalColor.transparent
                )
                painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 2, 2)

        if self._is_pick_ok:
            text = f"{cols} {TIMES} {rows}"
        else:
            #: tag while dragging or sizing a cell: it doesn't fit there
            text = translate("Edit Grid", "No room")

        label = QRectF(
            0, self.height() - PADDING - LABEL_HEIGHT, self.width(), LABEL_HEIGHT
        )
        painter.setPen(TEXT_COLOR)
        painter.drawText(label, Qt.AlignmentFlag.AlignCenter, text)
