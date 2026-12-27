"""The head of the Video Parameters window, beside the map: the name of the
video picked on up to two lines, and a line of how the videos picked are
doing, each state with its sign."""

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QFontMetrics, QPainter, QPainterPath, QPaintEvent, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget

from gridplayer.dialogs.video_parameters_controls import OneLineLabel
from gridplayer.params.theme import secondary_text_color
from gridplayer.utils.cell_map import FAILED, LOADING, PAUSED, PLAYING, STOPPED

# where a name may go on to its second line: after these, or at a space
BREAK_AFTER = "-_."

# between a sign and its text, and between the parts of the line
SIGN_GAP = 4
SEPARATOR = " · "


def two_lines(text: str, metrics: QFontMetrics, width: int) -> list[str]:
    """The text as one line where it fits; else two, broken at a space or
    after a dash, and the second cut short in the middle, so its end (a
    file's extension) stays."""

    if width <= 0 or metrics.horizontalAdvance(text) <= width:
        return [text]

    # the last place to break at where the first line still fits
    cut = next(
        (
            at
            for at in range(len(text) - 1, 0, -1)
            if (text[at] == " " or text[at - 1] in BREAK_AFTER)
            and metrics.horizontalAdvance(text[:at].rstrip()) <= width
        ),
        0,
    )

    if not cut:
        # nowhere to break: as much as fits
        cut = 1
        while cut < len(text) and metrics.horizontalAdvance(text[: cut + 1]) <= width:
            cut += 1

    rest = text[cut:].lstrip()
    second = metrics.elidedText(rest, Qt.TextElideMode.ElideMiddle, width)
    return [text[:cut].rstrip(), second]


class TitleLabel(OneLineLabel):
    """The video's name, on two lines where it is long, the whole of it in
    its tooltip where it is cut short: it never makes the window wider."""

    def _fit_text(self) -> None:
        lines = two_lines(self._full_text, self.fontMetrics(), self.width())
        is_new_height = len(lines) != self.text().count("\n") + 1

        self.setText("\n".join(lines))
        is_whole = "".join(lines).replace(" ", "") == self._full_text.replace(" ", "")
        self.setToolTip("" if is_whole else self._full_text)

        if is_new_height:
            self.updateGeometry()


class StateLine(QWidget):
    """How the videos picked are doing: parts of a sign (one of the states,
    or None) and a text, flowing on to another line where they don't fit."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._parts: list[tuple[str | None, str]] = []

        policy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def set_parts(self, parts: list[tuple[str | None, str]]) -> None:
        if parts == self._parts:
            return

        self._parts = list(parts)
        self.updateGeometry()
        self.update()

    def parts(self) -> list[tuple[str | None, str]]:
        return list(self._parts)

    def text(self) -> str:
        return SEPARATOR.join(text for _sign, text in self._parts)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        if not self._parts:
            return 0

        rows = 1 + max((row for row, *_ in self._flow(width)), default=0)
        return rows * self._line_height()

    def sizeHint(self) -> QSize:
        return QSize(0, self.heightForWidth(self.width()))

    def minimumSizeHint(self) -> QSize:
        return QSize(0, 0)

    def _line_height(self) -> int:
        return self.fontMetrics().height()

    def _sign_width(self) -> int:
        return round(self.fontMetrics().ascent() * 0.75)

    def _part_width(self, sign: str | None, text: str) -> int:
        width = self.fontMetrics().horizontalAdvance(text)
        if sign is not None:
            width += self._sign_width() + SIGN_GAP
        return width

    def _flow(self, width: int) -> list[tuple[int, int, str | None, str]]:
        """Each part's row and left edge; a part goes on to the next row
        where it doesn't fit, unless it is first on its row."""

        separator = self.fontMetrics().horizontalAdvance(SEPARATOR)
        placed = []
        row, left = 0, 0

        for sign, text in self._parts:
            part = self._part_width(sign, text)

            if left and left + separator + part > width:
                row, left = row + 1, 0
            elif left:
                left += separator

            placed.append((row, left, sign, text))
            left += part

        return placed

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        color = secondary_text_color()
        painter.setPen(color)

        metrics = self.fontMetrics()
        line = self._line_height()
        sign_size = self._sign_width()
        placed = self._flow(self.width())

        for at, (row, left, sign, text) in enumerate(placed):
            top = row * line

            # the dot before it, where it goes on from the one before
            if at and placed[at - 1][0] == row:
                dot = metrics.horizontalAdvance(SEPARATOR)
                painter.drawText(
                    QRectF(left - dot, top, dot, line),
                    Qt.AlignmentFlag.AlignCenter,
                    SEPARATOR.strip(),
                )

            if sign is not None:
                box = QRectF(left, top + (line - sign_size) / 2, sign_size, sign_size)
                _paint_sign(painter, sign, box, color)
                painter.setPen(color)
                left += sign_size + SIGN_GAP

            painter.drawText(
                QRectF(left, top, self.width() - left, line),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                text,
            )


def _paint_sign(painter: QPainter, sign: str, box: QRectF, color: QColor) -> None:
    """A state's sign, as small as a letter: the play and pause buttons',
    a square, a warning, three dots."""

    painter.save()
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)

    x, y, w, h = box.x(), box.y(), box.width(), box.height()

    if sign == PLAYING:
        path = QPainterPath()
        path.moveTo(x + w * 0.1, y)
        path.lineTo(x + w * 0.95, y + h / 2)
        path.lineTo(x + w * 0.1, y + h)
        path.closeSubpath()
        painter.drawPath(path)
    elif sign == PAUSED:
        bar = w * 0.3
        painter.drawRect(QRectF(x + w * 0.1, y, bar, h))
        painter.drawRect(QRectF(x + w * 0.9 - bar, y, bar, h))
    elif sign == STOPPED:
        painter.drawRect(box.adjusted(w * 0.05, h * 0.05, -w * 0.05, -h * 0.05))
    elif sign == LOADING:
        dot = w * 0.22
        for share in (0.15, 0.5, 0.85):
            painter.drawEllipse(QPointF(x + w * share, y + h * 0.6), dot / 2, dot / 2)
    elif sign == FAILED:
        pen = QPen(color, max(1.0, w / 9))
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath()
        path.moveTo(x + w / 2, y)
        path.lineTo(x + w, y + h)
        path.lineTo(x, y + h)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawLine(
            QPointF(x + w / 2, y + h * 0.38), QPointF(x + w / 2, y + h * 0.66)
        )
        painter.drawPoint(QPointF(x + w / 2, y + h * 0.84))

    painter.restore()
