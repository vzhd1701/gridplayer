import math
from collections.abc import Callable

from PyQt6.QtCore import QPointF, QRect, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen

# a sign drawn in a box: where, with what, in which colour and on which
DrawSign = Callable[[QRect, QPainter, QColor, QColor], None]


def draw_volume_on(
    rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
) -> None:
    draw_volume_off(rect, painter, color_fg, color_bg)

    painter.fillRect(
        rect.x() + 5 + 6 + 3, rect.y() + 6, 4, rect.height() - 12, color_fg
    )


def draw_volume_off(
    rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
) -> None:
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    path = QPainterPath()

    path.moveTo(rect.x() + 5, round(rect.height() / 2) - 3)

    path.lineTo(rect.x() + 5 + 3, round(rect.height() / 2) - 3)
    path.lineTo(rect.x() + 5 + 6, 4)
    path.lineTo(rect.x() + 5 + 6, rect.height() - 4)
    path.lineTo(rect.x() + 5 + 3, round(rect.height() / 2) + 3)
    path.lineTo(rect.x() + 5, round(rect.height() / 2) + 3)

    path.lineTo(rect.x() + 5, round(rect.height() / 2) - 3)

    painter.setPen(Qt.PenStyle.NoPen)
    painter.fillPath(path, QBrush(color_fg))


def draw_play(
    rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
) -> None:
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    path = QPainterPath()

    path.moveTo(rect.x() + 5, rect.y() + 4)
    path.lineTo(rect.width() - 5, round(rect.height() / 2))
    path.lineTo(rect.x() + 5, rect.height() - 4)
    path.lineTo(rect.x() + 5, rect.y() + 4)

    painter.setPen(Qt.PenStyle.NoPen)
    painter.fillPath(path, QBrush(color_fg))


def _draw_skip(
    rect: QRect, painter: QPainter, color_fg: QColor, is_forward: bool
) -> None:
    """Play's triangle, smaller, against a bar: on to the next, or back to
    the one before, pointing the other way."""

    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    box = _icon_box(rect)
    top, bottom, left, right = box.top(), box.bottom(), box.left(), box.right()
    middle = box.center().y()
    bar = 3

    path = QPainterPath()
    if is_forward:
        path.moveTo(left, top)
        path.lineTo(right - bar, middle)
        path.lineTo(left, bottom)
        bar_left = right - bar
    else:
        path.moveTo(right, top)
        path.lineTo(left + bar, middle)
        path.lineTo(right, bottom)
        bar_left = left
    path.closeSubpath()

    painter.setPen(Qt.PenStyle.NoPen)
    painter.fillPath(path, QBrush(color_fg))
    _fill(painter, color_fg, QRectF(bar_left, top, bar, box.height()))


def draw_next(
    rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
) -> None:
    _draw_skip(rect, painter, color_fg, is_forward=True)


def draw_previous(
    rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
) -> None:
    _draw_skip(rect, painter, color_fg, is_forward=False)


def draw_pause(
    rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
) -> None:
    painter.fillRect(rect.x() + 5, rect.y() + 4, 5, rect.height() - 8, color_fg)
    painter.fillRect(rect.width() - 5 - 5, rect.y() + 4, 5, rect.height() - 8, color_fg)


def draw_stop(
    rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
) -> None:
    """A square as wide as play and pause are, as heavy as pause looks."""

    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    side = rect.width() - 10
    square = QRectF(rect.x() + 5, rect.y() + (rect.height() - side) // 2, side, side)

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color_fg)
    painter.drawRoundedRect(square, 1.5, 1.5)


def draw_cross(
    rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
) -> None:
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(QPen(color_fg, 4))

    line_len = round(math.sqrt((rect.width() - 10) ** 2 + (rect.width() - 10) ** 2))

    painter.drawLine(
        rect.x() + 5,
        rect.y() + 5,
        rect.x() + line_len,
        rect.y() + line_len,
    )
    painter.drawLine(
        rect.x() + line_len,
        rect.y() + 5,
        rect.x() + 5,
        rect.y() + line_len,
    )


def _draw_arrows(
    rect: QRect, painter: QPainter, color_fg: QColor, is_out: bool
) -> None:
    """Two arrows along the diagonal: out to the corners, or in from them
    to the middle.

    Each a single path, so that where its lines meet a see-through colour
    is not laid on twice; its head's sides on whole pixels, to be sharp.
    """

    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(_line_pen(color_fg))
    painter.setBrush(Qt.BrushStyle.NoBrush)

    box = _icon_box(rect)
    center = box.center()
    head = round(box.width() * 0.4)
    gap = 1.5

    for corner, sign_x, sign_y in (
        (box.topRight(), 1, -1),
        (box.bottomLeft(), -1, 1),
    ):
        near = QPointF(center.x() + sign_x * gap, center.y() + sign_y * gap)
        tip, tail = (corner, near) if is_out else (near, corner)
        if not is_out:
            tip = QPointF(round(tip.x()), round(tip.y()))

        # the head's two sides, back from its tip along the axes, and the
        # shaft
        back = -1 if is_out else 1
        path = QPainterPath()
        path.moveTo(tip.x() + back * sign_x * head, tip.y())
        path.lineTo(tip)
        path.lineTo(tip.x(), tip.y() + back * sign_y * head)
        path.moveTo(tip)
        path.lineTo(tail)
        painter.drawPath(path)


def draw_grow(
    rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
) -> None:
    _draw_arrows(rect, painter, color_fg, is_out=True)


def draw_shrink(
    rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
) -> None:
    _draw_arrows(rect, painter, color_fg, is_out=False)


def draw_cell_size(
    rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
) -> None:
    """A grid of two by two, its first cell filled: a cell's size picked.
    Its lines on whole pixels, to be sharp."""

    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    box = _icon_box(rect)
    half = round(box.width() / 2)

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color_fg)
    painter.drawRect(QRectF(box.topLeft(), box.center()))

    painter.setPen(QPen(color_fg, 2))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(box, 1.5, 1.5)
    painter.drawLine(
        QPointF(box.left() + half, box.top()), QPointF(box.left() + half, box.bottom())
    )
    painter.drawLine(
        QPointF(box.left(), box.top() + half), QPointF(box.right(), box.top() + half)
    )


def _icon_box(rect: QRect) -> QRectF:
    return QRectF(QRect(rect).adjusted(6, 6, -6, -6))


def _line_pen(color_fg: QColor) -> QPen:
    return QPen(
        color_fg,
        2,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )


def _part(box: QRectF, left: float, top: float, right: float, bottom: float) -> QRectF:
    # a part of the box, its edges as shares of the box's width and height
    return QRectF(
        box.left() + left * box.width(),
        box.top() + top * box.height(),
        (right - left) * box.width(),
        (bottom - top) * box.height(),
    )


def _draw_corners(painter: QPainter, color_fg: QColor, box: QRectF, arm: float) -> None:
    """The four corners of a box, each a line along either edge."""

    path = QPainterPath()
    for corner, sign_x, sign_y in (
        (box.topLeft(), 1, 1),
        (box.topRight(), -1, 1),
        (box.bottomRight(), -1, -1),
        (box.bottomLeft(), 1, -1),
    ):
        path.moveTo(corner.x() + sign_x * arm, corner.y())
        path.lineTo(corner)
        path.lineTo(corner.x(), corner.y() + sign_y * arm)

    painter.setPen(_line_pen(color_fg))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(path)


def _fill(painter: QPainter, color_fg: QColor, box: QRectF) -> None:
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color_fg)
    painter.drawRect(box)


def draw_fill_space(
    rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
) -> None:
    """A tile in the middle and the corners of the room round it: the tile
    made as big as the room. As the icon grid-fill-space."""

    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    box = _icon_box(rect)
    _draw_corners(painter, color_fg, box, box.width() * 0.26)
    _fill(painter, color_fg, _part(box, 0.34, 0.34, 0.66, 0.66))


def draw_fit_video(
    rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
) -> None:
    """A picture and the corners of the tile close round it: the tile made
    the picture's shape. As the icon grid-fit-tile."""

    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    # opened up from the icon's, the button's being so small
    box = _icon_box(rect)
    _draw_corners(painter, color_fg, _part(box, 0, 0.16, 1, 0.84), box.width() * 0.28)
    _fill(painter, color_fg, _part(box, 0.26, 0.38, 0.74, 0.62))


def draw_lock(
    rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
) -> None:
    """A padlock: the tile locked."""

    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    box = _icon_box(rect)
    body = QRectF(box.left(), box.top() + box.height() * 0.45, box.width(), 0)
    body.setBottom(box.bottom())

    shackle = box.width() * 0.6
    arc = QRectF(box.center().x() - shackle / 2, box.top(), shackle, box.height() * 0.6)
    path = QPainterPath()
    path.moveTo(arc.left(), body.top())
    path.lineTo(arc.left(), arc.center().y())
    path.arcTo(arc, 180, -180)
    path.lineTo(arc.right(), body.top())

    painter.setPen(_line_pen(color_fg))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(path)

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color_fg)
    painter.drawRoundedRect(body, 1.5, 1.5)


def draw_list(
    rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
) -> None:
    """Three lines, the list's sign."""

    thickness = max(2, round(rect.height() / 4.5))

    for row in range(3):
        y = rect.y() + (rect.height() - thickness) * row // 2
        painter.fillRect(rect.x(), y, rect.width(), thickness, color_fg)


def draw_spin_circle(
    rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor, spin: int
) -> None:
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    rect_spin = rect.adjusted(5, 5, -5, -5)

    # a ring with a gap going round, drawn rather than cut out of the ring:
    # the box under it may let the picture through
    painter.setPen(QPen(color_fg, 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.drawArc(rect_spin, (-spin + 90) * 16, 16 * 270)


def draw_sliders(
    rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
) -> None:
    """Three sliders, each a line and its knob: the video's parameters, as
    the menu's icon has it."""

    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    # as big as the cross beside it
    box = QRectF(QRect(rect).adjusted(4, 4, -4, -4))
    knob = box.width() * 0.17
    line = QPen(_line_pen(color_fg))
    line.setWidthF(max(2.0, box.width() * 0.14))

    for row, at in ((0.16, 0.3), (0.5, 0.7), (0.84, 0.45)):
        y = box.top() + row * box.height()
        painter.setPen(line)
        painter.drawLine(QPointF(box.left() + 1, y), QPointF(box.right() - 1, y))

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color_fg)
        painter.drawEllipse(QPointF(box.left() + at * box.width(), y), knob, knob)


def draw_offset(rect: QRectF, painter: QPainter, color_fg: QColor) -> None:
    """The Offset sign, as the sync-offset icon is: two tracks, a marker
    above the one and below the other, apart. Drawn on a 24-unit square."""

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.translate(rect.topLeft())
    painter.scale(rect.width() / 24, rect.height() / 24)
    painter.setPen(Qt.PenStyle.NoPen)

    path = QPainterPath()
    path.addRect(QRectF(1.5, 9, 21, 1.5))
    path.addRect(QRectF(1.5, 13.5, 21, 1.5))
    for points in (
        ((4.5, 2.25), (10.5, 2.25), (10.5, 5.25), (7.5, 7.5), (4.5, 5.25)),
        ((13.5, 21.75), (19.5, 21.75), (19.5, 18.75), (16.5, 16.5), (13.5, 18.75)),
    ):
        path.moveTo(*points[0])
        for point in points[1:]:
            path.lineTo(*point)
        path.closeSubpath()

    painter.fillPath(path, QBrush(color_fg))
    painter.restore()
