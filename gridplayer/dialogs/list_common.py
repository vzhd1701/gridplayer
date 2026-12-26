"""What the windows with a list in them share."""

from PyQt6.QtCore import QKeyCombination, QPointF, QRectF, QSize, Qt
from PyQt6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QKeySequence,
    QPainter,
    QPalette,
    QPixmap,
    QPolygonF,
)
from PyQt6.QtWidgets import QAbstractItemView, QPushButton

from gridplayer.params.theme import secondary_text_color

# The times step back behind the names, this much of the list's background in
# the text's colour, mixed rather than see-through, which fringes text in
# colour.
TIME_FADE = 0.38

ROW_HEIGHT = 26
HERE_ICON_PX = 12

# how long something said in place of the hint under the list stays
STATUS_MS = 4000


def here_icon(color: QColor) -> QIcon:
    """A small play mark: the bookmark the video is at."""

    pixmap = QPixmap(24, 24)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawPolygon(QPolygonF([QPointF(6, 3), QPointF(20, 12), QPointF(6, 21)]))
    painter.end()

    return QIcon(pixmap)


def blank_icon() -> QIcon:
    """The room the play mark takes, kept in every row to line the times up."""

    pixmap = QPixmap(24, 24)
    pixmap.fill(Qt.GlobalColor.transparent)

    return QIcon(pixmap)


def with_key_txt(
    item_txt: str, key: QKeySequence.StandardKey | QKeyCombination | int
) -> str:
    """A menu item's text, the key for it to the right."""

    key_txt = QKeySequence(key).toString(QKeySequence.SequenceFormat.NativeText)

    return f"{item_txt}\t{key_txt}"


def dialog_button(
    icon: str | None, text: str, tooltip: str | None = None
) -> QPushButton:
    """A button of a dialog's row of them, with its theme icon, if any."""

    button = QPushButton(QIcon.fromTheme(icon) if icon else QIcon(), text)
    button.setIconSize(QSize(16, 16))
    button.setAutoDefault(False)

    if tooltip:
        button.setToolTip(tooltip)

    return button


def paint_empty_txt(
    view: QAbstractItemView, painter: QPainter, line_txt: str, hint_txt: str
) -> None:
    """What a list says with nothing in it: a line in the middle, and a hint
    under it."""

    rect = QRectF(view.viewport().rect())

    line_font = QFont(view.font())
    line_font.setPointSizeF(line_font.pointSizeF() * 1.15)

    line_rect = rect.adjusted(24, 0, -24, 0)
    line_rect.setBottom(rect.center().y() - 2)

    painter.setFont(line_font)
    painter.setPen(view.palette().color(QPalette.ColorRole.Text))
    painter.drawText(
        line_rect,
        Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom,
        line_txt,
    )

    hint_rect = rect.adjusted(40, 0, -40, 0)
    hint_rect.setTop(rect.center().y() + 4)

    painter.setFont(view.font())
    painter.setPen(secondary_text_color())
    painter.drawText(
        hint_rect,
        Qt.AlignmentFlag.AlignHCenter
        | Qt.AlignmentFlag.AlignTop
        | Qt.TextFlag.TextWordWrap,
        hint_txt,
    )
