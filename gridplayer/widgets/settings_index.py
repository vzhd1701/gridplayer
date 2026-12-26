"""The list of settings pages down the left of the Settings dialog: group
headings small and grey, and each page with its icon, the one open on a
soft round shade, straight on the dialog with no frame around it.

While searching, a page says how much was found on it, and one with
nothing found is greyed out and can't be picked."""

from PyQt6.QtCore import QModelIndex, QRect, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QMouseEvent, QPainter, QPalette
from PyQt6.QtWidgets import (
    QFrame,
    QListWidget,
    QListWidgetItem,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)

from gridplayer.params.theme import secondary_text_color
from gridplayer.widgets.settings_controls import theme_color

INDEX_WIDTH = 206

ITEM_PX = 13
ITEM_HEIGHT = 32
# Lucide's own size: smaller, its lines are scaled off the pixel grid and blur
ICON_PX = 24
# the icon in from the edge of the shade, and the name in from the icon
ICON_INSET = 10
ICON_GAP = 11
SHADE_RADIUS = 7

HEADING_PX = 11
HEADING_INSET = 8
# under a heading, to its first entry, and over it, from the last group
HEADING_BOTTOM = 6
FIRST_HEADING_HEIGHT = 24
HEADING_HEIGHT = 38

# how much of the highlight colour the shade takes: the page open, and the
# one under the pointer
PICKED_SHADE = 0.55
HOVER_SHADE = 0.25

# how much a search found on a page, None while not searching
FOUND_ROLE = Qt.ItemDataRole.UserRole + 1
# right of the count, the same as left of the icon
COUNT_INSET = 10


def _is_heading(index: QModelIndex | QListWidgetItem) -> bool:
    return not index.flags() & Qt.ItemFlag.ItemIsSelectable


def _is_missed(index: QModelIndex | QListWidgetItem) -> bool:
    return index.data(FOUND_ROLE) == 0


class _IndexDelegate(QStyledItemDelegate):
    def paint(
        self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex
    ) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        widget = option.widget
        rect = option.rect
        font = index.data(Qt.ItemDataRole.FontRole) or option.font
        painter.setFont(font)

        if _is_heading(index):
            painter.setPen(secondary_text_color())
            painter.drawText(
                rect.adjusted(HEADING_INSET, 0, 0, -HEADING_BOTTOM),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
                index.data(Qt.ItemDataRole.DisplayRole),
            )
            painter.restore()
            return

        shade = None
        if option.state & QStyle.StateFlag.State_Selected:
            shade = PICKED_SHADE
        elif option.state & QStyle.StateFlag.State_MouseOver:
            shade = HOVER_SHADE

        if shade is not None:
            color = QColor(theme_color(widget, "highlight"))
            color.setAlphaF(shade)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRoundedRect(
                QRectF(rect).adjusted(0, 1, 0, -1), SHADE_RADIUS, SHADE_RADIUS
            )

        is_missed = _is_missed(index)

        left = rect.left() + ICON_INSET
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        if isinstance(icon, QIcon) and not icon.isNull():
            top = rect.top() + (rect.height() - ICON_PX) // 2
            mode = QIcon.Mode.Disabled if is_missed else QIcon.Mode.Normal
            icon.paint(
                painter,
                QRect(left, top, ICON_PX, ICON_PX),
                Qt.AlignmentFlag.AlignCenter,
                mode,
            )
        left += ICON_PX + ICON_GAP

        right = 0
        found = index.data(FOUND_ROLE)
        if found:
            count = str(found)
            painter.setPen(secondary_text_color())
            painter.drawText(
                rect.adjusted(0, 0, -COUNT_INSET, 0),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                count,
            )
            right = COUNT_INSET + painter.fontMetrics().horizontalAdvance(count)
            right += ICON_GAP

        if is_missed:
            painter.setPen(
                widget.palette().color(
                    QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text
                )
            )
        else:
            painter.setPen(theme_color(widget, "text"))
        painter.drawText(
            rect.adjusted(left - rect.left(), 0, -right, 0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            index.data(Qt.ItemDataRole.DisplayRole),
        )

        painter.restore()


class SettingsIndex(QListWidget):
    # the page open already clicked, which changes nothing in the list
    picked_again = pyqtSignal(QListWidgetItem)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        # by name in the theme's style sheet, which leaves it on the
        # dialog's own colour
        self.setObjectName("section_index")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFixedWidth(INDEX_WIDTH)
        self.setMinimumHeight(350)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setIconSize(QSize(ICON_PX, ICON_PX))
        self.setItemDelegate(_IndexDelegate(self))

        font = self.font()
        font.setPixelSize(ITEM_PX)
        self.setFont(font)

        self._heading_font = self.font()
        self._heading_font.setBold(True)
        self._heading_font.setPixelSize(HEADING_PX)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        before = self.currentItem()
        super().mousePressEvent(event)

        item = self.itemAt(event.position().toPoint())
        if item is not None and item is before and self.can_pick(item):
            self.picked_again.emit(item)

    def sizeHint(self) -> QSize:
        """Tall enough for every entry, so none is behind a scroll."""

        rows = sum(self.sizeHintForRow(row) for row in range(self.count()))
        return QSize(INDEX_WIDTH, rows + 2 * self.frameWidth())

    def add_heading(self, title: str) -> QListWidgetItem:
        """Small and in capitals: a heading over entries, not one of them;
        and can't be picked."""

        is_first = self.count() == 0

        heading = QListWidgetItem(title.upper(), self)
        heading.setFont(self._heading_font)
        heading.setFlags(Qt.ItemFlag.NoItemFlags)
        heading.setSizeHint(
            QSize(0, FIRST_HEADING_HEIGHT if is_first else HEADING_HEIGHT)
        )
        return heading

    def page_items(self) -> list[QListWidgetItem]:
        """The entries, leaving out the headings."""

        items = (self.item(row) for row in range(self.count()))
        return [item for item in items if item is not None and not _is_heading(item)]

    @staticmethod
    def can_pick(item: QListWidgetItem) -> bool:
        """A page, and not one a search found nothing on."""

        return not _is_heading(item) and not _is_missed(item)

    def set_found(self, item: QListWidgetItem, found: int | None) -> None:
        """How much a search found on a page, or None when not searching:
        a page with nothing found can't be picked."""

        item.setData(FOUND_ROLE, found)

        flags = Qt.ItemFlag.ItemIsSelectable
        if found != 0:
            flags |= Qt.ItemFlag.ItemIsEnabled
        item.setFlags(flags)

    def add_page(self, title: str, icon: str | None) -> QListWidgetItem:
        item = QListWidgetItem(title, self)
        if icon is not None:
            item.setIcon(QIcon.fromTheme(icon))
        item.setSizeHint(QSize(0, ITEM_HEIGHT))
        return item
