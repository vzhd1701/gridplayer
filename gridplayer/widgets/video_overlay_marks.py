"""The small marks on a cell: its number, that it is picked, how far off its
sync is, and what is unusual about its video."""

from typing import Any, NamedTuple

from PyQt6.QtCore import QPointF, QRect, QRectF, Qt
from PyQt6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
)
from PyQt6.QtWidgets import QWidget

from gridplayer.utils.qt import parent_of, translate
from gridplayer.widgets.bookmark_markers import BOOKMARK_STRIP_HEIGHT
from gridplayer.widgets.video_overlay_bars import (
    OverlayBookmarkMarkers,
    OverlayProgressBar,
)
from gridplayer.widgets.video_overlay_base import (
    BOX_RADIUS,
    OverlayWidget,
    rounded_rect_path,
    small_font,
)
from gridplayer.widgets.video_overlay_icons import DrawSign, draw_offset
from gridplayer.widgets.video_overlay_labels import OverlayShortLabel

# the edge round a cell's ring and its corners, in a grey of its colour, that
# keeps them seen on a picture of the ring's own colour
RING_EDGE = 1


class OverlayOffsetTag(OverlayWidget):
    """A cell's offset in seeks synced by the time: a small tag with the
    Offset sign, over the picture right above the time on the bar, or the
    bar's start with the time left out; above the bookmarks' strip where
    it reaches over the bar while the strip is up. Up while the bar is and
    it has an offset to show."""

    padding = 4
    # how much smaller than the bar's its text is
    FONT_SCALE = 0.85
    # between it and the bar
    GAP = 3

    def __init__(
        self,
        bar: "OverlayProgressBar",
        time_label: QWidget,
        strip: OverlayBookmarkMarkers,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)

        self._bar = bar
        self._time_label = time_label
        self._strip = strip
        self._text = ""
        # its text's font, and how big the sign is: as last placed
        self._font = QFont()
        self._sign_side = 0

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setMinimumHeight(0)
        self.hide()

        bar.placed.connect(self._follow_bar)
        strip.shown_changed.connect(self._follow_bar)

    @property
    def text(self) -> str:
        return self._text

    @text.setter
    def text(self, text: str) -> None:
        if text == self._text:
            return

        self._text = text
        self._follow_bar()
        self.update()

    def _small_font(self) -> QFont:
        return small_font(parent_of(self).font(), self.FONT_SCALE)

    def _follow_bar(self) -> None:
        bar = self._bar

        is_up = bool(self._text) and not bar.isHidden()
        if not is_up:
            self.hide()
            return

        self._font = self._small_font()
        metrics = QFontMetrics(self._font)
        # a little taller than the text, for its markers to show
        side = self._sign_side = metrics.height() + 2
        width = (
            self.padding * 2
            + side
            + self.padding
            + metrics.horizontalAdvance(self._text)
        )
        height = side + self.padding

        anchor = bar if self._time_label.isHidden() else self._time_label
        left = anchor.x()
        top = bar.y() - self.GAP - height
        if left + width > bar.x() and not self._strip.isHidden():
            top -= BOOKMARK_STRIP_HEIGHT

        self.setGeometry(left, top, width, height)
        self.show()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)

        self.paint_box(painter)

        side = self._sign_side
        color = self.text_color

        draw_offset(
            QRectF(self.padding, (self.height() - side) // 2, side, side),
            painter,
            color,
        )

        painter.setFont(self._font)
        painter.setPen(color)
        painter.drawText(
            QRectF(self.padding * 2 + side, 0, self.width(), self.height()),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._text,
        )


def draw_picture_changed(
    painter: QPainter, center: QPointF, radius: float, color: QColor
) -> None:
    """The mark of a picture changed: a circle, half of it filled."""

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    pen = QPen(color)
    pen.setWidthF(max(1.0, radius / 4))
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(center, radius, radius)

    half = QPainterPath()
    half.moveTo(center.x(), center.y() - radius)
    half.arcTo(
        QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2),
        90,
        -180,
    )
    half.closeSubpath()
    painter.fillPath(half, color)

    painter.restore()


# the mark of a picture changed, beside a cell's number
TAG_ICON_SIZE = 12


def _tag_width(metrics: QFontMetrics, label: str, is_changed: bool, height: int) -> int:
    """A cell's number and mark, in the corner or under the title: as wide
    as they need, and no narrower than tall."""

    width = metrics.horizontalAdvance(label)
    if is_changed:
        width += TAG_ICON_SIZE + (4 if label else 0)
    return max(height, width + 10)


def _paint_tag(
    painter: QPainter, rect: QRectF, label: str, is_changed: bool, color: QColor
) -> None:
    """The number in the middle, the mark of a picture changed at the end."""

    inside = rect.adjusted(5, 0, -5, 0)

    if is_changed:
        draw_picture_changed(
            painter,
            QPointF(inside.right() - TAG_ICON_SIZE / 2, inside.center().y()),
            TAG_ICON_SIZE / 2 - 1,
            color,
        )
        inside.setRight(inside.right() - TAG_ICON_SIZE - 4)

    if label:
        painter.setPen(color)
        painter.drawText(inside, Qt.AlignmentFlag.AlignCenter, label)


class OverlayCellMarks(OverlayWidget):
    """What the cell is marked with, over all of it, while the Video
    Parameters window is open: its number, as on the window's map, with the
    mark of its picture changed beside it; and a ring when the window is
    for its video, its corners alone while its box is pointed at.

    The number and the mark are in one box in the top left corner only with
    the controls out of sight: with them, the same box is the tag under the
    title (OverlayCellTag), which shows the mark with the window closed too.
    """

    casts_shadow = False

    ring_inset = 7
    ring_width = 2
    # inside the ring, clear of it
    badge_margin = 14
    # the corners of a cell pointed at: a little bolder than the ring
    corner_width = 3
    corner_arm_least = 10
    corner_arm_most = 32

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.number: int | None = None
        self.is_picked = False
        self.is_pointed = False
        self.is_changed = False
        self.is_badges_shown = True

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def set_marks(
        self, number: int | None, is_picked: bool, is_pointed: bool, is_changed: bool
    ) -> None:
        self.number = number
        self.is_picked = is_picked
        self.is_pointed = is_pointed
        self.is_changed = is_changed
        self.update()

    def set_badges_shown(self, is_shown: bool) -> None:
        if is_shown != self.is_badges_shown:
            self.is_badges_shown = is_shown
            self.update()

    def has_marks(self) -> bool:
        return self.is_picked or self.is_pointed or self._badge_rect() is not None

    def _ring_rect(self) -> QRect:
        inset = self.ring_inset
        return self.rect().adjusted(inset, inset, -inset, -inset)

    def _label(self) -> str:
        return "" if self.number is None else str(self.number)

    def _badge_rect(self) -> QRect | None:
        """The number and the mark, in one box, as on the tag."""

        # the window open: every cell is numbered then
        label = self._label()
        if not self.is_badges_shown or not label:
            return None

        height = self.box_height()
        width = _tag_width(self.fontMetrics(), label, self.is_changed, height)

        return QRect(self.badge_margin, self.badge_margin, width, height)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        if self.is_picked:
            self._paint_ring(painter)
        elif self.is_pointed:
            self._paint_corners(painter)

        badge = self._badge_rect()
        if badge is not None:
            self._paint_badge(painter, badge)

    def _paint_badge(self, painter: QPainter, badge: QRect) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.fillPath(rounded_rect_path(QRectF(badge), BOX_RADIUS), self.fill_color)
        _paint_tag(
            painter, QRectF(badge), self._label(), self.is_changed, self.text_color
        )

    def _paint_ring(self, painter: QPainter) -> None:
        ring = QRectF(self._ring_rect()).adjusted(
            self.ring_width / 2,
            self.ring_width / 2,
            -self.ring_width / 2,
            -self.ring_width / 2,
        )

        painter.setBrush(Qt.BrushStyle.NoBrush)
        for pen in self._ring_pens(self.ring_width):
            painter.setPen(pen)
            painter.drawRect(ring)

    def _ring_pens(self, width: float) -> tuple[QPen, QPen]:
        """The line, and the edge under it that keeps it seen on any
        picture."""

        edge = QPen(self.color_contrast_mid)
        edge.setWidthF(width + 2 * RING_EDGE)
        line = QPen(self.color)
        line.setWidthF(width)

        for pen in (edge, line):
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)

        return edge, line

    def _corner_arm(self) -> int:
        ring = self._ring_rect()
        arm = min(ring.width(), ring.height()) // 5
        return min(max(arm, self.corner_arm_least), self.corner_arm_most)

    def _paint_corners(self, painter: QPainter) -> None:
        """The ring's corners alone, as a viewfinder's."""

        half = self.corner_width / 2
        ring = QRectF(self._ring_rect()).adjusted(half, half, -half, -half)
        arm = self._corner_arm() - half

        path = QPainterPath()
        for corner, across, down in (
            (ring.topLeft(), 1, 1),
            (ring.topRight(), -1, 1),
            (ring.bottomLeft(), 1, -1),
            (ring.bottomRight(), -1, -1),
        ):
            path.moveTo(corner.x(), corner.y() + down * arm)
            path.lineTo(corner)
            path.lineTo(corner.x() + across * arm, corner.y())

        painter.setBrush(Qt.BrushStyle.NoBrush)
        for pen in self._ring_pens(self.corner_width):
            painter.setPen(pen)
            painter.drawPath(path)


class OverlayCellTag(OverlayShortLabel):
    """Under the title, with the controls shown: the cell's number while
    the Video Parameters window is open, and the mark of a picture changed
    (see OverlayCellMarks)."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.number: int | None = None
        self.is_changed = False

    def set_marks(self, number: int | None, is_changed: bool) -> None:
        self.number = number
        self.is_changed = is_changed
        self.text = self._label()
        self.update_visuals()

    def has_marks(self) -> bool:
        return self.number is not None or self.is_changed

    def _label(self) -> str:
        return "" if self.number is None else str(self.number)

    def update_visuals(self) -> None:
        self.setMinimumWidth(
            _tag_width(
                self.fontMetrics(), self._label(), self.is_changed, self.box_height()
            )
        )
        self._is_visuals_updated = True

    def paintEvent(self, event: QPaintEvent) -> None:
        if not self._is_visuals_updated:
            self.update_visuals()

        painter = QPainter(self)
        self.paint_box(painter)
        _paint_tag(
            painter,
            QRectF(self.rect()),
            self._label(),
            self.is_changed,
            self.text_color,
        )


class StatusMark(NamedTuple):
    """A tag on a cell: a sign drawn, as the overlay's buttons draw theirs,
    a short text, or the two, the sign first."""

    draw: DrawSign | None = None
    text: str = ""


def draw_offset_mark(
    rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
) -> None:
    """The sync offset's sign, as a mark draws its signs."""

    draw_offset(QRectF(rect).adjusted(4, 4, -4, -4), painter, color_fg)


def draw_effects_mark(
    rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
) -> None:
    """The sign of a picture changed, for any effect on the picture or the
    sound."""

    draw_picture_changed(painter, QRectF(rect).center(), rect.height() * 0.28, color_fg)


# the tags in the corner: this much in from the cell's edges, this far apart
STATUS_MARK_MARGIN = 6
STATUS_MARK_GAP = 3
# a cell narrower than this shows its first tag alone, and how many more
STATUS_MARKS_SMALL_CELL = 220


class OverlayStatusMarks(OverlayWidget):
    """What is unusual about a video, in small tags in its cell's top right
    corner while its controls are out of sight: those of OverlayMark the
    playlist picks. Where they don't all fit, the first, and how many more
    ("+2")."""

    casts_shadow = False
    font_height = 11
    padding = 6

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._marks: tuple[StatusMark, ...] = ()
        # how far in from the edges past their margin: inside the active
        # cell's border
        self._inset = 0

        self.setFont(small_font(self.font(), OverlayOffsetTag.FONT_SCALE))

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    @property
    def marks(self) -> tuple[StatusMark, ...]:
        return self._marks

    def set_marks(self, marks: tuple[StatusMark, ...]) -> None:
        if marks != self._marks:
            self._marks = marks
            self.update()

    def set_inset(self, inset: int) -> None:
        if inset != self._inset:
            self._inset = inset
            self.update()

    @property
    def _margin(self) -> int:
        return STATUS_MARK_MARGIN + self._inset

    def _tag_width(self, mark: StatusMark) -> int:
        width = self.box_height() if mark.draw is not None else self.padding
        if mark.text:
            width += self.fontMetrics().horizontalAdvance(mark.text) + self.padding
        return width

    def shown_marks(self) -> tuple[StatusMark, ...]:
        """Those there is room for: all, or the first and how many more."""

        marks = self._marks
        if len(marks) < 2:
            return marks

        room = self.width() - 2 * self._margin
        needed = sum(self._tag_width(mark) for mark in marks)
        needed += STATUS_MARK_GAP * (len(marks) - 1)

        if self.width() >= STATUS_MARKS_SMALL_CELL and needed <= room:
            return marks

        #: on a cell's tag: how many more there are than are shown
        more = translate("Overlay", "+{COUNT}").format(COUNT=len(marks) - 1)
        return marks[0], StatusMark(text=more)

    def paintEvent(self, event: QPaintEvent) -> None:
        shown = self.shown_marks()
        if not shown:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        height = self.box_height()
        right = self.width() - self._margin

        for mark in reversed(shown):
            width = self._tag_width(mark)
            tag = QRect(right - width, self._margin, width, height)
            right = tag.left() - STATUS_MARK_GAP

            painter.setPen(Qt.PenStyle.NoPen)
            painter.fillPath(
                rounded_rect_path(QRectF(tag), BOX_RADIUS), self.fill_color
            )

            text_rect = tag.adjusted(self.padding, 0, -self.padding, 0)
            if mark.draw is not None:
                # the signs are drawn for the buttons' size, and made smaller
                sign = OverlayWidget.font_height + OverlayWidget.padding
                painter.save()
                painter.translate(QPointF(tag.topLeft()))
                painter.scale(height / sign, height / sign)
                mark.draw(
                    QRect(0, 0, sign, sign),
                    painter,
                    self.text_color,
                    self.fill_color,
                )
                painter.restore()
                text_rect.setLeft(tag.left() + height)

            if mark.text:
                painter.setPen(self.text_color)
                painter.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, mark.text)
