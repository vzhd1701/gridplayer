"""The overlay's bars: the seek bar with the bookmarks above it, the volume, and
the lines along the edge of a small cell."""

import math
from collections.abc import Iterable
from typing import Any

from PyQt6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QContextMenuEvent,
    QCursor,
    QEnterEvent,
    QGuiApplication,
    QHideEvent,
    QMouseEvent,
    QMoveEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPolygonF,
    QResizeEvent,
)
from PyQt6.QtWidgets import QSizePolicy

from gridplayer.models.seek_mark import SeekMark, SeekMarkKind, chapter_at
from gridplayer.params.static import OVERLAY_ACTIVITY_EVENT
from gridplayer.widgets.bookmark_markers import (
    BOOKMARK_MARKER,
    BOOKMARK_STRIP_HEIGHT,
    MarkerSize,
    bookmark_colors,
    bookmark_markers,
    draw_bookmark_marker,
    marker_shape,
    marker_under,
)
from gridplayer.widgets.video_overlay_base import OverlayWidget, mixed_color

# The bars' colours: pure red and blue glare over a video and in a window
# alike, so quieter ones, readable over a light picture and a dark one; green
# where the overlay's own colour is reddish. What is ahead, up to the mouse,
# in the blue faded this much of the way to the box's colour: a grey there
# came out as grey as the see-through box over a dark picture.
BAR_PROGRESS_COLOR = "#d14747"
BAR_PROGRESS_COLOR_ON_RED = "#47d147"
BAR_SELECT_COLOR = "#4775d1"
BAR_AHEAD_FADE = 0.4
# the volume bar past 100%: its fill faded this far into the bar's own, the
# mark at 100% the bar's own this far to black (seen over both), and a drag
# held to 100% this near it
BAR_PAST_FULL_FADE = 0.45
BAR_FULL_MARK_MIX = 0.45
BAR_FULL_SNAP_PX = 3

# A chapter is marked the way mpv marks it: a wedge cut into the top and the
# bottom edge of the bar, which leaves the middle of it to the loop marks'
# full-height lines.
CHAPTER_NOTCH_DEPTH = 3

# The wedges narrow along with the bar, down to a 1px tick, so a small cell
# is not all notches. As (bar width from, half the wedge's width): 7px wide
# from a 280px bar, which is a cell of about 440px, and a tick below 120px.
CHAPTER_NOTCH_WIDTHS = ((280, 3), (200, 2), (120, 1))

# Notches closer than this to the one before, past their own width, are
# left out, so a file with hundreds of chapters does not turn the bar into
# a comb.
CHAPTER_NOTCH_MIN_GAP = 2

# How far the chapter under the mouse stands out from the rest of the bar.
CHAPTER_HOVER_ALPHA = 70

# Segments are drawn in a band through the middle of the bar, a third of its
# height: over the progress, which still reads above and below them, and
# clear of the edges, where the chapters are notched.
SEGMENT_BAND_FRACTION = 3


def chapter_notch_half_width(bar_width: int) -> int:
    """How far a chapter notch reaches either side of its middle, 0 for a tick."""

    for from_width, half_width in CHAPTER_NOTCH_WIDTHS:
        if bar_width >= from_width:
            return half_width

    return 0


class OverlayBar(OverlayWidget):
    @property
    def color_progress(self) -> QColor:
        is_color_reddish = 0 <= self.color.hue() <= 50 or 310 <= self.color.hue() <= 360

        if is_color_reddish:
            return QColor(BAR_PROGRESS_COLOR_ON_RED)

        return QColor(BAR_PROGRESS_COLOR)

    @property
    def color_select(self) -> QColor:
        """What has been played, while the mouse is over the bar."""

        return QColor(BAR_SELECT_COLOR)

    @property
    def color_ahead(self) -> QColor:
        """What is ahead, up to the mouse, while it is over the bar."""

        return mixed_color(self.color_select, self.color, BAR_AHEAD_FADE)

    def paint_bar(
        self, painter: QPainter, parts: Iterable[tuple[QRect, QColor]]
    ) -> None:
        """Its box, filled part by part: (rect, colour) each, side by side,
        and the rest of it in its own fill.

        Each pixel along the box's smooth rounded edge is painted once. A part
        laid over the fill there would leave the fill showing round it, a pale
        fringe round the progress's corners over a dark picture.
        """

        box = self.box_path()
        rest = QPainterPath(box)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, not self._is_solid)
        painter.setPen(Qt.PenStyle.NoPen)

        for rect, color in parts:
            if rect.isEmpty():
                continue

            part = QPainterPath()
            part.addRect(QRectF(rect))

            painter.fillPath(box.intersected(part), QColor(color))
            rest = rest.subtracted(part)

        painter.fillPath(rest, self.fill_color)
        painter.restore()


class OverlayProgressBar(OverlayBar):
    position_changed = pyqtSignal(float)

    # where the mouse is over the top edge of the bar, how far along it, and
    # how wide the bar is, which says how much of the video a pixel covers
    mouse_over = pyqtSignal(QPoint, float, int)
    mouse_left = pyqtSignal()

    # moved, resized, shown or hidden, whether the overlay is on screen or
    # not: the bookmarks' markers above it follow it
    placed = pyqtSignal()

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.setMinimumWidth(self.minimumHeight())
        self.setMouseTracking(True)

        self._position: float = 0
        self._loop_start: float = 0
        self._loop_end: float = 100
        self._marks: tuple[SeekMark, ...] = ()
        self.progress_select_x: int | None = None

        # the video's length in ms, which the marks are placed against;
        # kept up to date along with the position, and repainted with it
        self.length = 0

    def moveEvent(self, event: QMoveEvent) -> None:
        super().moveEvent(event)

        self.placed.emit()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)

        self.placed.emit()

    def setVisible(self, visible: bool) -> None:
        # shown again at every tick of the position, which is no news
        was_hidden = self.isHidden()

        super().setVisible(visible)

        if self.isHidden() != was_hidden:
            self.placed.emit()

    def leaveEvent(self, event: QEvent) -> None:
        self.update()

        self.mouse_left.emit()

        event.ignore()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self.progress_select_x = self._get_x_within_bounds(event.pos().x())

        self.update()

        top_edge = self.mapToParent(QPoint(self.progress_select_x, 0))
        mouse_position = self.progress_select_x / self.width()

        self.mouse_over.emit(top_edge, mouse_position, self.width())

        if QGuiApplication.mouseButtons() == Qt.MouseButton.LeftButton:
            self._update_position(self.progress_select_x)
            event.accept()

            # Send activity event to keep overlay visible
            QGuiApplication.sendEvent(self.parent(), QEvent(OVERLAY_ACTIVITY_EVENT))
        else:
            event.ignore()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """Consume mouse release to avoid pausing from parent event"""

        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()
        else:
            event.ignore()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._update_position(event.pos().x())

        event.ignore()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        """Consume to avoid parent event"""
        self.mousePressEvent(event)

        event.accept()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)

        is_hovered = self.progress_select_x is not None and self.underMouse()

        self.paint_bar(painter, self._filled_parts(is_hovered))

        # the rest within the box's rounded corners too
        painter.setClipPath(self.box_path())

        if is_hovered:
            self.draw_hovered_chapter(painter)

        self.draw_segments(painter)
        self.draw_chapter_notches(painter)

        if self.loop_start > 0:
            self.draw_loop_mark(painter, self.rect(), self.loop_start)

        if self.loop_end < 100:
            self.draw_loop_mark(painter, self.rect(), self.loop_end)

    def _filled_parts(self, is_hovered: bool) -> list[tuple[QRect, QColor]]:
        """What is played from the left, and under the mouse up to it."""

        height = self.height()
        played = math.ceil(self.width() * self.position)

        if not is_hovered:
            return [(QRect(0, 0, played, height), self.color_progress)]

        mouse = self.progress_select_x

        if mouse <= played:
            return [
                (QRect(0, 0, mouse, height), self.color_select),
                (QRect(mouse, 0, played - mouse, height), self.color_progress),
            ]

        return [
            (QRect(0, 0, played, height), self.color_select),
            (QRect(played, 0, mouse - played, height), self.color_ahead),
        ]

    def draw_loop_mark(
        self, painter: QPainter, rect: QRect, loop_mark_percent: float
    ) -> None:
        cur_start_loop_rect = rect.translated(0, 0)
        cur_start_loop = math.ceil(rect.width() * loop_mark_percent)

        cur_start_loop_rect.setX(cur_start_loop)
        cur_start_loop_rect.setWidth(1)

        painter.fillRect(cur_start_loop_rect, Qt.GlobalColor.green)

    def draw_hovered_chapter(self, painter: QPainter) -> None:
        """Set the chapter under the mouse apart from the rest of the bar."""

        if not self.length:
            return

        hover_ms = self.progress_select_x / self.width() * self.length

        chapter = chapter_at(self._marks, hover_ms, self.length)

        if chapter is None:
            return

        _, start_ms, end_ms = chapter

        left = self._x_at(start_ms)
        right = self._x_at(end_ms)

        highlight = QColor(self.color_contrast)
        highlight.setAlpha(CHAPTER_HOVER_ALPHA)

        painter.fillRect(QRect(left, 0, right - left, self.height()), highlight)

    def draw_segments(self, painter: QPainter) -> None:
        """Colour the segments in, and put a diamond on each highlight."""

        if not self.length:
            return

        band_top = self.height() // SEGMENT_BAND_FRACTION
        band_height = self.height() - band_top * 2

        highlights = []

        for mark in self._marks:
            if mark.kind == SeekMarkKind.HIGHLIGHT:
                highlights.append(mark)
                continue

            if mark.kind != SeekMarkKind.SEGMENT:
                continue

            left = self._x_at(mark.time_ms)
            right = self._x_at(min(mark.end_ms, self.length))

            # one too short for a pixel of its own is still there
            painter.fillRect(
                QRect(left, band_top, max(right - left, 1), band_height),
                QColor(mark.color),
            )

        if not highlights:
            return

        # taller than the band, so that it stands out of it
        half_size = band_height // 2 + 2
        middle_y = self.height() / 2

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)

        for mark in highlights:
            x = self._x_at(mark.time_ms)

            painter.setBrush(QColor(mark.color))
            painter.drawPolygon(
                QPolygonF(
                    [
                        QPointF(x, middle_y - half_size),
                        QPointF(x + half_size, middle_y),
                        QPointF(x, middle_y + half_size),
                        QPointF(x - half_size, middle_y),
                    ]
                )
            )

        painter.restore()

    def draw_chapter_notches(self, painter: QPainter) -> None:
        if not self.length:
            return

        half_width = chapter_notch_half_width(self.width())
        min_gap = half_width * 2 + CHAPTER_NOTCH_MIN_GAP

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.color_contrast)

        last_x = None

        for mark in self._marks:
            if mark.kind != SeekMarkKind.CHAPTER:
                continue

            x = self._x_at(mark.time_ms)

            # the ends of the bar mark those places well enough already
            if x <= half_width or x >= self.width() - half_width:
                continue

            if last_x is not None and x - last_x < min_gap:
                continue

            last_x = x

            self._draw_chapter_notch(painter, x, half_width)

        painter.restore()

    def _draw_chapter_notch(self, painter: QPainter, x: int, half_width: int) -> None:
        depth = CHAPTER_NOTCH_DEPTH
        bottom = self.height()

        if not half_width:
            # a wedge with no width is no wedge; a tick is what is left
            painter.fillRect(QRect(x, 0, 1, depth), self.color_contrast)
            painter.fillRect(QRect(x, bottom - depth, 1, depth), self.color_contrast)
            return

        # (the edge it is cut into, how far in its point reaches)
        for edge_y, tip_y in ((0, depth), (bottom, bottom - depth)):
            painter.drawPolygon(
                QPolygonF(
                    [
                        QPointF(x - half_width, edge_y),
                        QPointF(x + half_width, edge_y),
                        QPointF(x, tip_y),
                    ]
                )
            )

    def _x_at(self, time_ms: int) -> int:
        return math.ceil(self.width() * time_ms / self.length)

    @property
    def position(self) -> float:
        return self._position

    @position.setter
    def position(self, position: float) -> None:
        self._position = position
        self.update()

    @property
    def marks(self) -> tuple[SeekMark, ...]:
        return self._marks

    @marks.setter
    def marks(self, marks: Iterable[SeekMark]) -> None:
        self._marks = tuple(marks)
        self.update()

    @property
    def loop_start(self) -> float:
        return self._loop_start

    @loop_start.setter
    def loop_start(self, loop_start: float) -> None:
        self._loop_start = loop_start
        self.update()

    @property
    def loop_end(self) -> float:
        return self._loop_end

    @loop_end.setter
    def loop_end(self, loop_end: float) -> None:
        self._loop_end = loop_end
        self.update()

    def _update_position(self, x: int) -> None:
        self.progress_select_x = x
        new_position = self.progress_select_x / self.width()
        self.position_changed.emit(new_position)

    def _get_x_within_bounds(self, x: int) -> int:
        if x < 0:
            return 0
        elif x > self.width():
            return self.width()
        return x


class OverlayBookmarkMarkers(OverlayWidget):
    """The bookmarks' markers, on a strip of their own right above the bar.

    It follows the bar about, and is up while the bar is and there are
    bookmarks to mark. Only the markers are its own: the mouse anywhere else
    on it is left to the video behind. The one under the mouse is left to the
    hover label, which takes it for its pointer.
    """

    # the mouse over a marker: the bar's top edge below its middle, in the
    # parent's coordinates, the bookmarks it stands for, and how wide the bar
    # is, which says how much of the video a pixel covers
    marker_over = pyqtSignal(QPoint, tuple, int)
    marker_left = pyqtSignal()

    # a marker clicked, by the times of the bookmarks it stands for
    marker_clicked = pyqtSignal(tuple)

    # a marker's menu asked for: where, and the times of its bookmarks
    marker_menu_requested = pyqtSignal(QPoint, tuple)

    # up or gone, the bar staying where it is
    shown_changed = pyqtSignal()

    # the markers are rimmed, and the strip itself is no box
    casts_shadow = False

    def __init__(self, bar: OverlayProgressBar, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._bar = bar

        self._bookmarks: tuple[SeekMark, ...] = ()
        self._length = 0

        # (where along the bar, the bookmarks it stands for)
        self._markers: list[tuple[int, list[SeekMark]]] = []
        self._hovered: int | None = None

        # a click taken on a marker, whose release is taken with it
        self._is_pressed = False

        self.setMouseTracking(True)
        self.setFixedHeight(BOOKMARK_STRIP_HEIGHT)
        self.hide()

        bar.placed.connect(self._follow_bar)

    @property
    def markers(self) -> list[tuple[int, list[SeekMark]]]:
        return self._markers

    def set_marks(self, marks: Iterable[SeekMark]) -> None:
        self._bookmarks = tuple(
            mark for mark in marks if mark.kind == SeekMarkKind.BOOKMARK
        )

        self._follow_bar()

    def set_length(self, length: int) -> None:
        if length == self._length:
            return

        self._length = length

        self._follow_bar()

    def _follow_bar(self) -> None:
        bar = self._bar

        self.setGeometry(bar.x(), bar.y() - self.height(), bar.width(), self.height())

        self._update_markers()

        was_hidden = self.isHidden()
        self.setVisible(not bar.isHidden() and bool(self._markers))
        if self.isHidden() != was_hidden:
            self.shown_changed.emit()

    def _update_markers(self) -> None:
        markers = bookmark_markers(self._bookmarks, self._length, self.width())

        if markers == self._markers:
            return

        # the one the label names may be gone, or somewhere else
        self._set_hovered(None)

        self._markers = markers

        self.update()

        # the mouse still over the strip: over whichever is under it now,
        # without waiting for it to move
        if self.isVisible():
            mouse = self.mapFromGlobal(QCursor.pos())

            if self.rect().contains(mouse):
                self._set_hovered(marker_under(self._markers, mouse.x()))

    def is_marker_at(self, x: int) -> bool:
        """Whether a press this far across would be on a marker."""

        return self._marker_at(x) is not None

    def _marker_at(self, x: int) -> tuple[int, list[SeekMark]] | None:
        index = marker_under(self._markers, x)

        if index is None:
            return None

        return self._markers[index]

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self._set_hovered(marker_under(self._markers, event.pos().x()))

        # the cell sees it all the same, which keeps the overlay up
        event.ignore()

    def leaveEvent(self, event: QEvent) -> None:
        self._set_hovered(None)

    def hideEvent(self, event: QHideEvent) -> None:
        self._set_hovered(None)

    def _set_hovered(self, index: int | None) -> None:
        if index == self._hovered:
            return

        self._hovered = index
        self.update()

        if index is None:
            self.marker_left.emit()
            return

        x, bookmarks = self._markers[index]

        self.marker_over.emit(
            self.mapToParent(QPoint(x, self.height())), tuple(bookmarks), self.width()
        )

    # A click on a marker is taken, the whole of it, or the video behind
    # would take it for its own; one beside the markers is left to the video.

    def mousePressEvent(self, event: QMouseEvent) -> None:
        marker = self._marker_at(event.pos().x())

        self._is_pressed = marker is not None

        if marker is None:
            event.ignore()
            return

        if event.button() == Qt.MouseButton.LeftButton:
            _, bookmarks = marker
            self.marker_clicked.emit(tuple(mark.time_ms for mark in bookmarks))

        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        event.setAccepted(self._is_pressed)

        self._is_pressed = False

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        event.setAccepted(self._marker_at(event.pos().x()) is not None)

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        marker = self._marker_at(event.pos().x())

        if marker is None:
            event.ignore()
            return

        _, bookmarks = marker

        self.marker_menu_requested.emit(
            event.globalPos(), tuple(mark.time_ms for mark in bookmarks)
        )

        event.accept()

    def paintEvent(self, event: QPaintEvent) -> None:
        self._paint_markers(QPainter(self))

    def _paint_markers(self, painter: QPainter) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        for index, (x, bookmarks) in enumerate(self._markers):
            # the hover label's pointer for now, drawn by the label
            if index != self._hovered:
                self._draw_marker(painter, x, BOOKMARK_MARKER, bookmarks)

    def _draw_marker(
        self, painter: QPainter, x: int, size: MarkerSize, bookmarks: Iterable[SeekMark]
    ) -> None:
        # its point on the strip's last row, just above the bar, and its rim
        # a hairline on the pixel grid whatever the screen's scale
        top = self.height() - size.height - 0.5

        draw_bookmark_marker(
            painter,
            marker_shape(x + 0.5, top, size),
            bookmark_colors(bookmarks),
            self.color_contrast,
        )


class OverlayVolumeBar(OverlayBar):
    """The volume, from 0 at the bottom to the video's maximum at the top:
    past 100% a lighter fill over a mark, which a drag holds to a moment."""

    # the volume picked, 1.0 for 100%
    position_changed = pyqtSignal(float)

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.setMinimumWidth(self.minimumHeight())
        self.setMaximumHeight(self.minimumHeight() * 4)
        self.setMinimumHeight(10)
        self.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.setMouseTracking(True)

        self._position: float = 0
        # the most it may be set to, 1.0 for 100%
        self._maximum = 1.0
        self.progress_select_y: int | None = None

    def leaveEvent(self, event: QEvent) -> None:
        self.update()

        event.ignore()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self.progress_select_y = self._get_y_within_bounds(event.pos().y())

        self.update()

        if QGuiApplication.mouseButtons() == Qt.MouseButton.LeftButton:
            self._update_position(self.progress_select_y)
            event.accept()

            # Send activity event to keep overlay visible
            QGuiApplication.sendEvent(self.parent(), QEvent(OVERLAY_ACTIVITY_EVENT))
        else:
            event.ignore()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        event.accept()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._update_position(event.pos().y())
            event.accept()
        else:
            event.ignore()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        """Consume to avoid parent event"""
        self.mousePressEvent(event)

        event.accept()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)

        is_hovered = self.progress_select_y is not None and self.underMouse()

        self.paint_bar(painter, self._past_full(self._filled_parts(is_hovered)))

        full = self._full_y()
        if full is not None:
            painter.fillRect(QRect(0, full, self.width(), 1), self.color_full_mark)

    @property
    def color_full_mark(self) -> QColor:
        """The line at 100%, across whatever is under it."""

        return mixed_color(
            self.fill_color, QColor(Qt.GlobalColor.black), BAR_FULL_MARK_MIX
        )

    def _full_y(self) -> int | None:
        """Where 100% is, None with nothing past it."""

        if self._maximum <= 1.0:
            return None

        return self.height() - round(self.height() / self._maximum)

    def _past_full(
        self, parts: list[tuple[QRect, QColor]]
    ) -> list[tuple[QRect, QColor]]:
        """The parts above 100% lighter: each cut in two there."""

        full = self._full_y()
        if full is None:
            return parts

        width = self.width()
        above = QRect(0, 0, width, full)
        below = QRect(0, full, width, self.height() - full)

        # paint_bar leaves out a part cut to nothing
        return [
            cut
            for rect, color in parts
            for cut in (
                (
                    rect.intersected(above),
                    mixed_color(QColor(color), self.fill_color, BAR_PAST_FULL_FADE),
                ),
                (rect.intersected(below), color),
            )
        ]

    def _filled_parts(self, is_hovered: bool) -> list[tuple[QRect, QColor]]:
        """The volume from the bottom, and under the mouse up to it."""

        width = self.width()
        height = self.height()
        top = height - math.ceil(height * self.position)

        if not is_hovered:
            return [(QRect(0, top, width, height - top), self.color_progress)]

        mouse = self.progress_select_y

        if mouse >= top:
            return [
                (QRect(0, mouse, width, height - mouse), self.color_select),
                (QRect(0, top, width, mouse - top), self.color_progress),
            ]

        return [
            (QRect(0, top, width, height - top), self.color_select),
            (QRect(0, mouse, width, top - mouse), self.color_ahead),
        ]

    @property
    def position(self) -> float:
        """How far up the bar the volume is, 0 to 1."""

        return self._position

    def set_volume(self, volume: float, maximum: float) -> None:
        """The volume as it plays, never past its maximum."""

        self._maximum = maximum
        self._position = volume / maximum
        self.update()

    def _update_position(self, y: int) -> None:
        self.progress_select_y = y
        volume = (1.0 - self.progress_select_y / self.height()) * self._maximum

        # held at 100% near its mark
        full = self._full_y()
        if full is not None and abs(y - full) <= BAR_FULL_SNAP_PX:
            volume = 1.0

        self.position_changed.emit(volume)

    def _get_y_within_bounds(self, y: int) -> int:
        if y < 0:
            return 0
        elif y > self.height():
            return self.height()
        return y


# what stays of the overlay with its controls out of sight: a line along the
# bottom edge for where the video is, this thick, over a track dark enough
# to see it by on a bright picture
TRACE_LINE_PX = 3
TRACE_TRACK_ALPHA = 0.45


class OverlayTraceLine(OverlayBar):
    """Where the video is, along the bottom edge of its cell while its
    controls are out of sight; in the seek bar's colour."""

    casts_shadow = False

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._fraction = 0.0
        # how far up from the bottom edge: inside the active cell's border
        self._inset = 0

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    @property
    def fraction(self) -> float:
        return self._fraction

    def set_inset(self, inset: int) -> None:
        if inset != self._inset:
            self._inset = inset
            self.update()

    def set_fraction(self, fraction: float) -> None:
        # told the time several times a second: painted again only once it
        # reaches another pixel, a whole window of its own over a hardware
        # video being sent again each time
        was_px = self._filled_px()
        self._fraction = min(max(fraction, 0.0), 1.0)

        if self._filled_px() != was_px:
            self.update(self._line_rect())

    @property
    def line_px(self) -> int:
        return TRACE_LINE_PX

    def _filled_px(self) -> int:
        return round((self.width() - 2 * self._inset) * self._fraction)

    def _line_rect(self) -> QRect:
        inset = self._inset
        return QRect(
            inset,
            self.height() - inset - self.line_px,
            self.width() - 2 * inset,
            self.line_px,
        )

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        line = self._line_rect()

        track = QColor(0, 0, 0)
        track.setAlphaF(TRACE_TRACK_ALPHA)
        painter.fillRect(line, track)

        played = QRect(line)
        played.setWidth(self._filled_px())
        painter.fillRect(played, self.color_progress)


# the line of a Mini cell, and under the pointer: thick enough to aim at, and
# thicker for a sign that it can be clicked
SEEK_LINE_PX = 5
SEEK_LINE_HOVER_PX = 8


class OverlaySeekLine(OverlayTraceLine):
    """The bar of a cell too small for one: the line along its bottom
    edge, seeking where it is clicked or dragged along. Laid over that edge
    alone, for the controls above to be clicked."""

    position_changed = pyqtSignal(float)

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        # a band as thin as it's placed, not a bar's box
        self.setMinimumSize(0, 0)

        self._is_hovered = False

    @property
    def line_px(self) -> int:
        return SEEK_LINE_HOVER_PX if self._is_hovered else SEEK_LINE_PX

    def enterEvent(self, event: QEnterEvent) -> None:
        super().enterEvent(event)
        self._is_hovered = True
        self.update()

    def leaveEvent(self, event: QEvent) -> None:
        super().leaveEvent(event)
        self._is_hovered = False
        self.update()

    def _seek_to(self, x: float) -> None:
        inset = self._inset
        width = max(self.width() - 2 * inset, 1)
        fraction = min(max((x - inset) / width, 0.0), 1.0)

        self.position_changed.emit(fraction)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._seek_to(event.position().x())

        # on to the cell, as the bar's: made the active one; its moves and
        # release still come here
        event.ignore()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._seek_to(event.position().x())
            event.accept()

            # kept up while it's dragged along
            QGuiApplication.sendEvent(self.parent(), QEvent(OVERLAY_ACTIVITY_EVENT))
        else:
            event.ignore()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        # not a click on the cell, which would pause it
        event.accept()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        event.accept()
