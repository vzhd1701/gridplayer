"""How a row of the List window's table is drawn: its item's name, where it is or
what its site says of it under that, and its picture."""

from PyQt6.QtCore import (
    QModelIndex,
    QObject,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QIcon,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
)
from PyQt6.QtWidgets import (
    QApplication,
    QLineEdit,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)

from gridplayer.dialogs.list_common import ROW_HEIGHT
from gridplayer.dialogs.media_list_model import (
    DETAILS_ROLE,
    LOCATION_ROLE,
    THUMBNAIL_ROLE,
    Column,
)
from gridplayer.params.static import ListView
from gridplayer.params.theme import secondary_text_color
from gridplayer.utils.video.thumbnails import ThumbnailLoader

# a row with where its item is under its name: the name's line where it is
# in a row of one line, and the other this much further down
SECOND_LINE_PX = 18
TWO_LINE_ROW_HEIGHT = ROW_HEIGHT + SECOND_LINE_PX

# where an item is, under its name in a row picked
PICKED_LOCATION_ALPHA = 0.72

# a row with the video's picture: the picture before its two lines, and the
# number beside it in the middle
THUMBNAIL_SIZE = QSize(80, 45)
THUMBNAIL_ROW_HEIGHT = 55
THUMBNAIL_GAP_PX = 10
THUMBNAIL_RADIUS_PX = 4

# the room the rows' style leaves before what is in a cell
ITEM_PADDING_PX = 4


class RowDelegate(QStyledItemDelegate):
    """A row drawn whole, with no box round the one cell of it that has the
    focus; renamed in a line to type in, as a bookmark is.

    In two lines, where its item is goes under its name, and the rest of the
    row keeps to the name's line: the number, the mark of the one playing
    and the length. With the video's picture, the picture goes before the
    two lines, what the site says of the video under its name, and the
    number stays in the middle beside it.
    """

    # a row in sight with its picture still to be fetched
    picture_wanted = pyqtSignal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)

        self.view = ListView.TITLES

        # where the pictures come from; None for none to come
        self.thumbnails: ThumbnailLoader | None = None

    def initStyleOption(self, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        super().initStyleOption(option, index)

        option.state &= ~QStyle.StateFlag.State_HasFocus

    def paint(
        self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex
    ) -> None:
        if self.view == ListView.TITLES_AND_LOCATIONS:
            option = self._paint_ground(painter, option, index)
            self._paint_lines(painter, option, index, option.rect)
        elif self.view == ListView.THUMBNAILS and index.column() != Column.NUMBER:
            option = self._paint_ground(painter, option, index)
            lines = _thumbnail_lines(option.rect)

            if index.column() == Column.TITLE:
                picture = _thumbnail_rect(option.rect)
                self._paint_thumbnail(painter, picture, index, option.palette)

                # the lines after the picture, the style's own room before
                # them taken into account
                lines.setLeft(picture.right() + 1 + THUMBNAIL_GAP_PX - ITEM_PADDING_PX)

            self._paint_lines(painter, option, index, lines)
        else:
            super().paint(painter, option, index)

    def _paint_ground(
        self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex
    ) -> QStyleOptionViewItem:
        """The row's ground, under all of its lines; the cell as the style
        has it, for what is in it to go on."""

        option = QStyleOptionViewItem(option)
        self.initStyleOption(option, index)

        widget = option.widget
        style = widget.style() if widget is not None else QApplication.style()

        ground = QStyleOptionViewItem(option)
        ground.text = ""
        ground.icon = QIcon()
        ground.features &= ~(
            QStyleOptionViewItem.ViewItemFeature.HasDisplay
            | QStyleOptionViewItem.ViewItemFeature.HasDecoration
        )
        style.drawControl(
            QStyle.ControlElement.CE_ItemViewItem, ground, painter, widget
        )

        return option

    def _paint_lines(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex,
        lines: QRect,
    ) -> None:
        """What is in the cell, on two lines: the first one where lines
        says, and the rest of the row keeping to it."""

        widget = option.widget
        style = widget.style() if widget is not None else QApplication.style()
        is_picked = bool(option.state & QStyle.StateFlag.State_Selected)

        palette = option.palette
        color = palette.color(
            QPalette.ColorRole.HighlightedText if is_picked else QPalette.ColorRole.Text
        )
        _paint_line(style, option, _first_line(lines), color, painter)

        if index.column() != Column.TITLE:
            return

        details = index.data(DETAILS_ROLE)

        under = QStyleOptionViewItem(option)
        under.icon = QIcon()
        under.features &= ~QStyleOptionViewItem.ViewItemFeature.HasDecoration

        if details is not None and self.view == ListView.THUMBNAILS:
            under.text = details
        else:
            under.text = index.data(LOCATION_ROLE) or ""
            # the start of it, and the file's name or what tells a link apart
            under.textElideMode = Qt.TextElideMode.ElideMiddle

        font = QFont(option.font)
        font.setBold(False)
        under.font = font

        if is_picked:
            color = QColor(color)
            color.setAlphaF(PICKED_LOCATION_ALPHA)
        else:
            color = secondary_text_color()

        _paint_line(style, under, _second_line(lines), color, painter)

    def _paint_thumbnail(
        self, painter: QPainter, rect: QRect, index: QModelIndex, palette: QPalette
    ) -> None:
        url = index.data(THUMBNAIL_ROLE)
        loader = self.thumbnails
        picture = None if url is None or loader is None else loader.picture(url)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        shape = QPainterPath()
        shape.addRoundedRect(QRectF(rect), THUMBNAIL_RADIUS_PX, THUMBNAIL_RADIUS_PX)

        if picture is not None:
            painter.setClipPath(shape)
            painter.drawImage(QRectF(rect), picture)
        else:
            painter.fillPath(shape, _no_picture_color(palette))

            sign = palette.color(QPalette.ColorRole.PlaceholderText)

            if url is not None and loader is not None and not loader.is_missing(url):
                _paint_coming(painter, rect, sign)

                if loader.is_to_fetch(url):
                    self.picture_wanted.emit()
            else:
                _paint_no_picture(painter, rect, sign)

        painter.restore()

    def createEditor(
        self, parent: QWidget | None, option: QStyleOptionViewItem, index: QModelIndex
    ) -> QWidget:
        # framed, where Qt's own has none and a background of its own the
        # width of the text: a box laid over the row rather than a line in it
        return QLineEdit(parent)

    def updateEditorGeometry(
        self, editor: QWidget | None, option: QStyleOptionViewItem, index: QModelIndex
    ) -> None:
        rect = option.rect

        if self.view == ListView.TITLES_AND_LOCATIONS:
            rect = _first_line(rect)
        elif self.view == ListView.THUMBNAILS:
            rect = _first_line(_thumbnail_lines(rect))
            rect.setLeft(
                _thumbnail_rect(option.rect).right()
                + 1
                + THUMBNAIL_GAP_PX
                - ITEM_PADDING_PX
            )

        # the whole of the cell across, or the row's highlight shows in the
        # padding beside it; its own margin keeps the text where it was
        if editor is not None:
            editor.setGeometry(rect.adjusted(0, 1, 0, -1))


def _first_line(rect: QRect) -> QRect:
    return QRect(rect.left(), rect.top(), rect.width(), ROW_HEIGHT)


def _second_line(rect: QRect) -> QRect:
    return QRect(rect.left(), rect.top() + SECOND_LINE_PX, rect.width(), ROW_HEIGHT)


def _thumbnail_rect(rect: QRect) -> QRect:
    """Where a row's picture goes: first in it, in the middle of its height."""

    return QRect(
        QPoint(
            rect.left() + ITEM_PADDING_PX,
            rect.top() + (rect.height() - THUMBNAIL_SIZE.height()) // 2,
        ),
        THUMBNAIL_SIZE,
    )


def _thumbnail_lines(rect: QRect) -> QRect:
    """Where the two lines of a row with a picture go: in the middle of it."""

    top = rect.top() + (rect.height() - TWO_LINE_ROW_HEIGHT) // 2

    return QRect(rect.left(), top, rect.width(), TWO_LINE_ROW_HEIGHT)


def _no_picture_color(palette: QPalette) -> QColor:
    """A box a shade off the list's own ground, the way it goes: darker on
    a light one, lighter on a dark one."""

    base = palette.color(QPalette.ColorRole.Base)

    return base.darker(108) if base.lightness() >= 128 else base.lighter(135)


def _paint_coming(painter: QPainter, rect: QRect, color: QColor) -> None:
    """Three dots: the picture is on its way."""

    radius = rect.height() * 0.035
    step = rect.height() * 0.16
    center = QRectF(rect).center()

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)

    for n in (-1, 0, 1):
        painter.drawEllipse(center + QPointF(n * step, 0), radius, radius)


def _paint_no_picture(painter: QPainter, rect: QRect, color: QColor) -> None:
    """A frame with a play sign in it: a video with no picture to show."""

    side = rect.height() * 0.28
    center = QRectF(rect).center()

    frame = QRectF(0, 0, side * 1.5, side * 1.1)
    frame.moveCenter(center)

    pen = QPen(color, max(1.2, rect.height() / 40))
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(frame, 2, 2)

    play = QPainterPath()
    play.moveTo(center + QPointF(-side * 0.22, -side * 0.28))
    play.lineTo(center + QPointF(side * 0.3, 0))
    play.lineTo(center + QPointF(-side * 0.22, side * 0.28))
    play.closeSubpath()

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawPath(play)


def _paint_line(
    style: QStyle,
    option: QStyleOptionViewItem,
    rect: QRect,
    color: QColor,
    painter: QPainter,
) -> None:
    """What is in a cell, laid out by the style as in a row of one line, on
    a line of a taller one: the row's ground is drawn under it already."""

    line = QStyleOptionViewItem(option)
    line.rect = rect
    line.state &= ~QStyle.StateFlag.State_Selected
    line.backgroundBrush = QBrush()

    palette = QPalette(option.palette)
    palette.setColor(QPalette.ColorRole.Text, color)
    line.palette = palette

    style.drawControl(
        QStyle.ControlElement.CE_ItemViewItem, line, painter, option.widget
    )


ROW_HEIGHTS = {
    ListView.TITLES_AND_LOCATIONS: TWO_LINE_ROW_HEIGHT,
    ListView.THUMBNAILS: THUMBNAIL_ROW_HEIGHT,
}
