"""What the overlay shows over a whole cell while something is done with it:
its border, zooming, and what a drop there does."""

import math
from typing import Any

from PyQt6.QtCore import QPointF, QRect, QRectF, Qt
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPolygonF,
    QRegion,
    QResizeEvent,
    QShowEvent,
)

from gridplayer.utils.drop_zone import DropIndicator
from gridplayer.utils.qt import translate
from gridplayer.widgets.video_overlay_base import OverlayWidget, paint_faded

# a drag's disc on a cell: this share of its shorter side, no smaller than
# this, in pixels
DISC_SHARE = 0.6
# a disc over a video lets it through, disc and glyph alike, evenly
DISC_OPACITY = 0.5
DISC_LEAST = 24.0


def disc_line(radius: float) -> float:
    """How thick the lines of a glyph on a disc this big are."""

    return max(2.0, radius * 0.145)


class OverlayBorder(OverlayWidget):
    border_width = 5
    # not a box: as easy to see whatever the boxes let through
    has_box_fill = False

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def showEvent(self, event: QShowEvent) -> None:
        self._apply_ring_mask()
        super().showEvent(event)

    def resizeEvent(self, event: QResizeEvent) -> None:
        self._apply_ring_mask()

    def box_path(self, inset: float = 0.0) -> QPainterPath:
        """The ring: its shadow falls inside it, onto the picture."""

        return self._ring_path()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(self.fill_color))
        painter.drawRect(self.rect())

    def _apply_ring_mask(self) -> None:
        self.setMask(self._ring_region())

    def _ring_path(self) -> QPainterPath:
        path = QPainterPath()
        path.setFillRule(Qt.FillRule.OddEvenFill)
        path.addRect(QRectF(self.rect()))
        inset = float(self.border_width)
        path.addRect(
            QRectF(
                inset,
                inset,
                max(0.0, self.width() - inset * 2),
                max(0.0, self.height() - inset * 2),
            )
        )
        return path

    def _ring_region(self) -> QRegion:
        inset = self.border_width
        return QRegion(self.rect()) - QRegion(
            QRect(
                inset,
                inset,
                max(0, self.width() - inset * 2),
                max(0, self.height() - inset * 2),
            )
        )


class OverlayZoomSelection(OverlayWidget):
    """The part of the picture being selected to zoom to, outlined.

    A line in the video's colour with one of its contrast inside it, which
    shows over any picture, and the part itself lightly veiled in the
    colour.
    """

    # the line in the video's colour, and the one in its contrast inside it
    line_width = 2
    contrast_width = 1

    # how much of the video's colour veils the part selected
    veil_alpha = 40

    # lined in the contrast colour already, which shows over any picture
    casts_shadow = False

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setMinimumSize(0, 0)

        self._selection = QRect()

        self.hide()

    @property
    def selection(self) -> QRect:
        return QRect(self._selection)

    def set_selection(self, selection: QRect | None) -> None:
        """Outline a part of the overlay, nothing for None or an empty one."""

        old_selection = self._selection
        self._selection = QRect() if selection is None else QRect(selection)

        if self._selection.isEmpty():
            self.hide()
            return

        self.update(old_selection.united(self._selection))
        self.show()

    def paintEvent(self, event: QPaintEvent) -> None:
        if self._selection.isEmpty():
            return

        painter = QPainter(self)
        inner = _inset(self._selection, self.line_width)

        veil = QColor(self.color)
        veil.setAlpha(self.veil_alpha)
        painter.fillRect(inner, veil)

        painter.setClipRegion(_band(self._selection, self.line_width))
        painter.fillRect(self._selection, self.color)

        painter.setClipRegion(_band(inner, self.contrast_width))
        painter.fillRect(inner, self.color_contrast)


class OverlayZoomHint(OverlayWidget):
    """How to select a part of the picture to zoom to, in the middle of it.

    Shown once Zoom to Selection is picked, until the selecting starts. A
    box like the overlay's other labels, in the video's colour with the
    text in its contrast: shorter where the cell is too small for all of
    it, left out where it is too small for any.
    """

    line_gap = 4

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setMinimumSize(0, 0)

        self._is_wanted = False

        self.hide()

    def set_shown(self, is_shown: bool) -> None:
        self._is_wanted = is_shown
        self._sync_shown()

    def resizeEvent(self, event: QResizeEvent) -> None:
        if self._is_wanted:
            self._sync_shown()

    def box_rect(self) -> QRectF:
        _, box = self._layout()

        return QRectF() if box is None else QRectF(box)

    def paintEvent(self, event: QPaintEvent) -> None:
        lines, box = self._layout()

        if box is None:
            return

        painter = QPainter(self)
        self.paint_box(painter)
        painter.setPen(self.text_color)

        metrics = QFontMetrics(self.font())
        line_box = QRect(box.adjusted(0, self.padding, 0, 0))
        line_box.setHeight(metrics.height())

        for line in lines:
            painter.drawText(line_box, Qt.AlignmentFlag.AlignCenter, line)
            line_box.translate(0, metrics.height() + self.line_gap)

    def _layout(self) -> tuple[tuple[str, ...], QRect | None]:
        """What it says and where, whatever of it fits the cell."""

        metrics = QFontMetrics(self.font())
        room = self.rect().adjusted(
            self.padding, self.padding, -self.padding, -self.padding
        )

        for lines in self._wordings():
            width = max(metrics.horizontalAdvance(line) for line in lines)
            height = metrics.height() * len(lines) + self.line_gap * (len(lines) - 1)

            box = QRect(0, 0, width + self.padding * 2, height + self.padding * 2)

            if box.width() <= room.width() and box.height() <= room.height():
                box.moveCenter(self.rect().center())
                return lines, box

        return (), None

    @staticmethod
    def _wordings() -> tuple[tuple[str, ...], ...]:
        """Each shorter than the one before, for smaller cells."""

        return (
            (
                translate("Zoom", "Drag to select an area to zoom in"),
                translate("Zoom", "Esc to cancel"),
            ),
            (translate("Zoom", "Drag to zoom in"),),
        )

    def _sync_shown(self) -> None:
        _, box = self._layout()

        self.setVisible(self._is_wanted and box is not None)
        self.update()


def _inset(rect: QRect, width: int) -> QRect:
    return rect.adjusted(width, width, -width, -width)


def _band(rect: QRect, width: int) -> QRegion:
    """The edge of a rectangle so wide inside it, all of a narrower one."""

    inside = _inset(rect, width)

    if inside.isEmpty():
        return QRegion(rect)

    return QRegion(rect) - QRegion(inside)


class OverlayDiscBadge(OverlayWidget):
    """Centered disc badge used by drag targets."""

    casts_shadow = False

    def __init__(self, opacity: float = 1.0, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setMinimumSize(0, 0)

        self._colors = (QColor(0, 0, 0), QColor(255, 255, 255))

        # over a cell with no picture, the cell's own disc's colours, as the
        # empty and the stopped cells draw theirs
        self._chrome_colors: tuple[QColor, QColor] | None = None

        # how much of the video behind it it covers (DISC_OPACITY over one);
        # solid over a cell with no picture
        self._opacity = opacity

        self.hide()

    @property
    def opacity(self) -> float:
        """How much of it covers what is behind it, disc and glyph alike."""

        return 1.0 if self._shown_chrome_colors else self._opacity

    def set_colors(self, circle: QColor, glyph: QColor) -> None:
        self._colors = (QColor(circle), QColor(glyph))
        self.update()

    def set_chrome_colors(self, circle: QColor, glyph: QColor) -> None:
        self._chrome_colors = (QColor(circle), QColor(glyph))
        self.update()

    @property
    def _shown_chrome_colors(self) -> tuple[QColor, QColor] | None:
        return self._chrome_colors if self._is_on_chrome else None

    @property
    def circle_color(self) -> QColor:
        return QColor((self._shown_chrome_colors or self._colors)[0])

    @property
    def glyph_color(self) -> QColor:
        return QColor((self._shown_chrome_colors or self._colors)[1])

    def paintEvent(self, event: QPaintEvent) -> None:
        if not self._is_badge_visible():
            return

        painter = QPainter(self)
        painter.setPen(Qt.PenStyle.NoPen)

        if self.opacity >= 1:
            self._paint_disc(painter)
            return

        # as large as the disc, the rest of it being empty
        area = self._glyph_rect().toAlignedRect().adjusted(-1, -1, 1, 1)
        paint_faded(painter, area, self.opacity, self._paint_disc)

    def _paint_disc(self, painter: QPainter) -> None:
        circle = self._glyph_rect()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QBrush(self.circle_color))
        painter.drawEllipse(circle)
        self._draw_glyph(painter, circle)

    def _is_badge_visible(self) -> bool:
        return self.isVisible()

    def _draw_glyph(self, painter: QPainter, circle: QRectF) -> None:
        raise NotImplementedError

    def _glyph_rect(self) -> QRectF:
        side = max(min(self.width(), self.height()) * DISC_SHARE, DISC_LEAST)
        return QRectF(
            (self.width() - side) / 2,
            (self.height() - side) / 2,
            side,
            side,
        )


class OverlayDropIndicator(OverlayDiscBadge):
    """Full-block drag target glyph: arrows, swap, source asterisk, or dot."""

    def __init__(self, opacity: float = 1.0, **kwargs: Any) -> None:
        super().__init__(opacity=opacity, **kwargs)

        self._indicator = DropIndicator.NONE

    @property
    def indicator(self) -> DropIndicator:
        return self._indicator

    def set_indicator(self, indicator: DropIndicator) -> None:
        self._indicator = indicator
        self.setVisible(indicator != DropIndicator.NONE)
        self.update()

    def _is_badge_visible(self) -> bool:
        return self._indicator != DropIndicator.NONE

    def _draw_glyph(self, painter: QPainter, circle: QRectF) -> None:
        painter.setBrush(QBrush(self.glyph_color))
        if self._indicator == DropIndicator.SWAP:
            self._draw_swap(painter, circle)
        elif self._indicator == DropIndicator.SOURCE:
            self._draw_asterisk(painter, circle)
        elif self._indicator == DropIndicator.DOT:
            self._draw_dot(painter, circle)
        elif self._indicator == DropIndicator.REPLACE:
            self._draw_replace(painter, circle)
        elif self._indicator == DropIndicator.ADD_TO_LIST:
            self._draw_add_to_list(painter, circle)
        else:
            self._draw_arrow(painter, circle)

    def _arrow_tip_degrees(self) -> float:
        return {
            DropIndicator.ARROW_RIGHT: 0.0,
            DropIndicator.ARROW_UP: 90.0,
            DropIndicator.ARROW_LEFT: 180.0,
            DropIndicator.ARROW_DOWN: 270.0,
        }[self._indicator]

    def _draw_dot(self, painter: QPainter, circle: QRectF) -> None:
        cx, cy = circle.center().x(), circle.center().y()
        radius = circle.width() / 2 * 0.22
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)

    def _draw_replace(self, painter: QPainter, circle: QRectF) -> None:
        cx, cy = circle.center().x(), circle.center().y()
        arm = circle.width() / 2 * 0.38
        stroke = disc_line(circle.width() / 2)
        painter.setPen(
            QPen(
                self.glyph_color, stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap
            )
        )
        painter.drawLine(QPointF(cx - arm, cy - arm), QPointF(cx + arm, cy + arm))
        painter.drawLine(QPointF(cx + arm, cy - arm), QPointF(cx - arm, cy + arm))

    def _draw_add_to_list(self, painter: QPainter, circle: QRectF) -> None:
        cx, cy = circle.center().x(), circle.center().y()
        arm = circle.width() / 2 * 0.5
        stroke = disc_line(circle.width() / 2)
        painter.setPen(
            QPen(
                self.glyph_color, stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap
            )
        )
        painter.drawLine(QPointF(cx - arm, cy), QPointF(cx + arm, cy))
        painter.drawLine(QPointF(cx, cy - arm), QPointF(cx, cy + arm))

    def _draw_asterisk(self, painter: QPainter, circle: QRectF) -> None:
        cx, cy = circle.center().x(), circle.center().y()
        radius = circle.width() / 2
        length = radius * 0.52
        stroke = disc_line(radius)
        painter.setPen(
            QPen(
                self.glyph_color, stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap
            )
        )
        for deg in (90.0, 150.0, 210.0):
            rad = math.radians(deg)
            dx = math.cos(rad) * length
            dy = -math.sin(rad) * length
            painter.drawLine(QPointF(cx - dx, cy - dy), QPointF(cx + dx, cy + dy))

    def _draw_arrow(self, painter: QPainter, circle: QRectF) -> None:
        # Head plus a short shaft so it reads as an arrow, not a play icon.
        cx, cy = circle.center().x(), circle.center().y()
        scale = circle.width() / 2
        rad = math.radians(self._arrow_tip_degrees())
        ux, uy = math.cos(rad), -math.sin(rad)
        vx, vy = -uy, ux

        # (forward, side) in units of the badge radius; stays inside the disc.
        local = (
            (0.60, 0.00),
            (-0.10, 0.50),
            (-0.10, 0.16),
            (-0.56, 0.16),
            (-0.56, -0.16),
            (-0.10, -0.16),
            (-0.10, -0.50),
        )
        points = [
            QPointF(
                cx + (fwd * ux + side * vx) * scale, cy + (fwd * uy + side * vy) * scale
            )
            for fwd, side in local
        ]
        painter.drawPolygon(QPolygonF(points))

    def _draw_swap(self, painter: QPainter, circle: QRectF) -> None:
        cx, cy = circle.center().x(), circle.center().y()
        radius = circle.width() / 2
        arc_r = radius * 0.44
        stroke = disc_line(radius)
        color = self.glyph_color

        pen = QPen(
            color,
            stroke,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.FlatCap,
            Qt.PenJoinStyle.RoundJoin,
        )
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        arc_rect = QRectF(cx - arc_r, cy - arc_r, 2 * arc_r, 2 * arc_r)
        span = 118
        starts = (42, 222)
        painter.drawArc(arc_rect, int(starts[0] * 16), span * 16)
        painter.drawArc(arc_rect, int(starts[1] * 16), span * 16)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(color))
        self._draw_arc_arrow_head(painter, cx, cy, arc_r, starts[0] + span, stroke)
        self._draw_arc_arrow_head(painter, cx, cy, arc_r, starts[1] + span, stroke)

    def _draw_arc_arrow_head(
        self,
        painter: QPainter,
        cx: float,
        cy: float,
        r: float,
        angle_deg: float,
        stroke: float,
    ) -> None:
        rad = math.radians(angle_deg)
        tx, ty = -math.sin(rad), -math.cos(rad)
        nx, ny = -ty, tx

        px = cx + r * math.cos(rad)
        py = cy - r * math.sin(rad)
        tip = QPointF(px + tx * stroke * 1.55, py + ty * stroke * 1.55)
        half = stroke * 1.35
        back = stroke * 0.45
        bx, by = px - tx * back, py - ty * back
        painter.drawPolygon(
            QPolygonF(
                [
                    tip,
                    QPointF(bx + nx * half, by + ny * half),
                    QPointF(bx - nx * half, by - ny * half),
                ]
            )
        )
