"""What the overlay says of the place on the seek bar under the mouse: its time,
and the chapter, segments and bookmarks there."""

from collections.abc import Sequence
from typing import Any, NamedTuple

from PyQt6.QtCore import QPoint, QPointF, QRect, QRectF, Qt
from PyQt6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPolygonF,
)

from gridplayer.models.seek_mark import SeekMark, chapter_at, segments_at
from gridplayer.utils.qt import parent_of, translate
from gridplayer.utils.time_txt import ms_time_txt
from gridplayer.utils.video.bookmarks import bookmark_on
from gridplayer.widgets.bookmark_markers import (
    BOOKMARK_MARKER,
    BOOKMARK_STRIP_HEIGHT,
    BOOKMARK_TAIL,
    bookmark_colors,
    draw_bookmark_marker,
    fill_bookmark_marker,
    marker_shape,
)
from gridplayer.widgets.video_overlay_base import (
    BOX_RADIUS,
    OverlayWidget,
    rounded_rect_path,
)
from gridplayer.widgets.video_overlay_labels import OverlayShortLabel

# A chapter name cut down to less than this is no name, and is left off.
HOVER_LABEL_MIN_NAME_PX = 30

# half the width of the pointer under the hover label, and its height
HOVER_POINTER_HALF_WIDTH = 5
HOVER_POINTER_HEIGHT = 10

# How far off a highlight the mouse can be and still name it, a highlight
# being a place with no length to be over.
HIGHLIGHT_HOVER_PX = 4

# the square of a segment's colour in front of its name, and the gap after it
SEGMENT_SWATCH_PX = 8
SEGMENT_SWATCH_GAP_PX = 5

# In the hover label, the bookmarks of a marker are a row each, each name
# after its marker in its colour, as the bar draws it: at most this many
# rows, the last saying how many more there are past them.
BOOKMARK_ROWS_MAX = 4
BOOKMARK_ROW_MARKER_PX = int(BOOKMARK_MARKER.half_width * 2) + 1
BOOKMARK_ROW_MARKER_GAP_PX = 4

# how many more there are is said fainter than the names
BOOKMARK_MORE_OPACITY = 0.7


class _UnderLine(NamedTuple):
    """A line below the time in the hover label."""

    text: str
    # the colour of the square in front of it, None for none
    color: QColor | None
    is_bold: bool = False
    # the colour of a bookmark's marker in front of it, None for none
    marker: QColor | None = None
    # said after it, fainter: how many more there are than are named
    after: str = ""
    # one of a list, lined up on the left with the rest of it, its text as
    # far in as theirs whether it has a marker or not
    is_listed: bool = False


def _bold_font(font: QFont) -> QFont:
    bold = QFont(font)
    bold.setBold(True)

    return bold


def _after_txt(line: _UnderLine) -> str:
    """What is said after a line's text, a space between them."""

    if not line.after or not line.text:
        return line.after

    return f" {line.after}"


def _line_advance(line: _UnderLine, font: QFont) -> int:
    """How wide a line's text is, in bold where it is, and what is said
    after it."""

    text_metrics = QFontMetrics(_bold_font(font) if line.is_bold else font)
    after_metrics = QFontMetrics(font)

    return text_metrics.horizontalAdvance(line.text) + after_metrics.horizontalAdvance(
        _after_txt(line)
    )


def _swatch_width(line: _UnderLine) -> int:
    """How far in a line's text starts, past the square or the marker in
    front of it."""

    if line.color is not None:
        return SEGMENT_SWATCH_PX + SEGMENT_SWATCH_GAP_PX

    if line.is_listed:
        return BOOKMARK_ROW_MARKER_PX + BOOKMARK_ROW_MARKER_GAP_PX

    return 0


class OverlayShortLabelFloating(OverlayShortLabel):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        # the video's length in ms, 0 while it has none
        self.length = 0
        self.marks: tuple[SeekMark, ...] = ()

        # the bookmarks of the marker under the mouse, named below the time a
        # row each; none for none
        self.bookmark_rows: tuple[_UnderLine, ...] = ()

        # where the video is, for the one of a marker's it is on
        self.position = 0

        # the marker under the mouse: where, its bookmarks, and how wide the
        # bar is; None while it is over none
        self._marker: tuple[QPoint, Sequence[SeekMark], int] | None = None

        # which of its bookmarks the video is on, where it stands for several
        self._bookmark_on: int | None = None

        # the segments under the mouse, named on a line of their own below
        # that: their names and the colour of the first; None for none
        self.segment_line: tuple[str, QColor] | None = None

        # where the pointer sits along the label, None for the middle
        self._pointer_x: int | None = None

        # over a bookmark's marker, whose place the pointer takes
        self._is_on_marker = False

    def on_mouse_over(self, pos: QPoint, progress_pos: float, bar_width: int) -> None:
        """The mouse over the bar: the time there, and what it is in.

        Bookmarks are named over their markers only, where a click goes to
        them; over the bar, one goes exactly where the mouse is.
        """

        if not self.length:
            return

        self._is_on_marker = False
        self._marker = None
        self._bookmark_on = None

        self._show_at(pos, int(self.length * progress_pos), bar_width, ())

    def on_marker_over(
        self, pos: QPoint, bookmarks: Sequence[SeekMark], bar_width: int
    ) -> None:
        """The mouse over a bookmark's marker: where it is, and every bookmark
        it stands for, with the marker for the label's pointer.

        Each bookmark is a row, after its marker in its colour, as the
        segments' names are after their squares; of a marker standing for
        several, that tells the stripes of the pointer apart, the one the
        video is on is in bold, and its time is the one told; a click goes
        to the one after it.
        """

        if not self.length:
            return

        self._is_on_marker = True
        self._marker = (pos, bookmarks, bar_width)

        self._show_marker(*self._marker)

    def on_position(self, position: int) -> None:
        """The video somewhere else: over a marker standing for several,
        the one it is on may be another."""

        self.position = position

        if self._marker is None or not self.isVisible():
            return

        _, bookmarks, _ = self._marker

        if self._on_marker_bookmark(bookmarks) != self._bookmark_on:
            self._show_marker(*self._marker)

    def _on_marker_bookmark(self, bookmarks: Sequence[SeekMark]) -> int | None:
        if len(bookmarks) < 2:
            return None

        return bookmark_on(bookmarks, self.position)

    def _show_marker(
        self, pos: QPoint, bookmarks: Sequence[SeekMark], bar_width: int
    ) -> None:
        self._bookmark_on = self._on_marker_bookmark(bookmarks)
        told = bookmarks[0 if self._bookmark_on is None else self._bookmark_on]

        self._show_at(pos, told.time_ms, bar_width, bookmarks)

    def _show_at(
        self, pos: QPoint, time_ms: int, bar_width: int, bookmarks: Sequence[SeekMark]
    ) -> None:
        self.text = self._hover_text(time_ms)

        rows = BOOKMARK_ROWS_MAX
        self.bookmark_rows = self._bookmark_rows(bookmarks, rows)

        near_ms = self.length * HIGHLIGHT_HOVER_PX / bar_width
        self.segment_line = self._hover_segment_line(time_ms, near_ms)

        # sized now rather than at the next paint, since where it goes
        # depends on how wide it is
        self.update_visuals()

        # a cell too short for the lines below the time above the bar goes
        # without them: SponsorBlock's first, then the bookmarks' a row at a
        # time, down to one
        if self.segment_line is not None and pos.y() < self.height():
            self.segment_line = None
            self.update_visuals()

        while self.bookmark_rows and pos.y() < self.height():
            rows = min(rows, len(self.bookmark_rows)) - 1
            self.bookmark_rows = self._bookmark_rows(bookmarks, rows)
            self.update_visuals()

        # kept inside the overlay, with the pointer still under the mouse
        width = self.width()
        overlay_width = parent_of(self).width()

        left = min(max(pos.x() - width // 2, 0), max(overlay_width - width, 0))

        self._pointer_x = min(
            max(pos.x() - left, HOVER_POINTER_HALF_WIDTH),
            width - HOVER_POINTER_HALF_WIDTH,
        )

        self.move(left, pos.y() - self.height())
        self.show()
        self.update()

    def _bookmark_rows(
        self, bookmarks: Sequence[SeekMark], most: int
    ) -> tuple[_UnderLine, ...]:
        """The bookmarks of the marker under the mouse, in at most this many
        rows; none where even one has no room.

        Each is a row, its name after its marker. Past the rows there is room
        for, those around the one the video is on are named, one before it
        where there is one, and the last row says how many more there are; on
        a single row, the one the video is on says it after its name.
        """

        if most < 1 or not bookmarks:
            return ()

        on = self._bookmark_on
        count = len(bookmarks)

        if count <= most:
            named = range(count)
        elif most == 1:
            named = [0 if on is None else on]
        else:
            first = 0 if on is None else min(max(on - 1, 0), count - (most - 1))
            named = range(first, first + most - 1)

        more = count - len(named)
        more_txt = (
            #: on the video, after the bookmarks named: how many more there are
            translate("Bookmarks", "+{COUNT} more").format(COUNT=more) if more else ""
        )
        # one row has no room for another to say how many more
        after = more_txt if most == 1 else ""

        rows = []

        for index in named:
            bookmark = bookmarks[index]
            is_bold = index == on

            name = self._bookmark_row_text(bookmark.label, is_bold, after)

            if name is None:
                return ()

            rows.append(
                _UnderLine(
                    name,
                    None,
                    is_bold,
                    marker=bookmark_colors((bookmark,))[0],
                    after=after,
                    is_listed=True,
                )
            )

        if more and not after:
            rows.append(_UnderLine("", None, after=more_txt, is_listed=True))

        return tuple(rows)

    def _bookmark_row_text(self, name: str, is_bold: bool, after: str) -> str | None:
        """A bookmark's name cut down to what fits on its row, past its
        marker and before what is said after it; None where none does."""

        font = _bold_font(self.font()) if is_bold else self.font()

        room = (
            parent_of(self).width()
            - OverlayWidget.padding * 2
            - BOOKMARK_ROW_MARKER_PX
            - BOOKMARK_ROW_MARKER_GAP_PX
        )

        if after:
            room -= QFontMetrics(self.font()).horizontalAdvance(f" {after}")

        if room < HOVER_LABEL_MIN_NAME_PX:
            return None

        return QFontMetrics(font).elidedText(name, Qt.TextElideMode.ElideRight, room)

    def _hover_text(self, time_ms: int) -> str:
        """The time under the mouse, to the millisecond, and the chapter it is
        in where there is one."""

        time_txt = ms_time_txt(time_ms, strip=True)

        chapter = chapter_at(self.marks, time_ms, self.length)

        if chapter is None:
            return time_txt

        prefix = f"{time_txt} - "

        metrics = QFontMetrics(self.font())

        room = (
            parent_of(self).width()
            - OverlayWidget.padding * 2
            - metrics.horizontalAdvance(prefix)
        )

        if room < HOVER_LABEL_MIN_NAME_PX:
            return time_txt

        name = metrics.elidedText(chapter[0].label, Qt.TextElideMode.ElideRight, room)

        return f"{prefix}{name}"

    def _hover_segment_line(
        self, time_ms: int, near_ms: float
    ) -> tuple[str, QColor] | None:
        """The segments under the mouse, for the line below the time."""

        segments = segments_at(self.marks, time_ms, near_ms)

        if not segments:
            return None

        # pieces of one kind that overlap are one kind to name
        names = ", ".join(dict.fromkeys(mark.label for mark in segments))

        text = self._segment_line_text(names)

        if text is None:
            return None

        return text, QColor(segments[0].color)

    def _segment_line_text(self, names: str) -> str | None:
        """Names cut down to what fits past their square, None where none
        do."""

        room = (
            parent_of(self).width()
            - OverlayWidget.padding * 2
            - SEGMENT_SWATCH_PX
            - SEGMENT_SWATCH_GAP_PX
        )

        if room < HOVER_LABEL_MIN_NAME_PX:
            return None

        return QFontMetrics(self.font()).elidedText(
            names, Qt.TextElideMode.ElideRight, room
        )

    def _under_lines(self) -> list[_UnderLine]:
        """The lines below the time: the bookmarks, then the segments."""

        lines = list(self.bookmark_rows)

        if self.segment_line is not None:
            name, color = self.segment_line
            lines.append(_UnderLine(name, color))

        return lines

    def on_mouse_left(self) -> None:
        self._marker = None
        self._bookmark_on = None

        self.hide()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)

        if not self._is_visuals_updated:
            self.update_visuals()

        text_box = self._text_box()

        # the box and its pointer in one, or the fill would be laid on twice
        # where they meet
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillPath(self.box_path(), self.fill_color)
        painter.restore()

        painter.setPen(self.text_color)

        under_lines = self._under_lines()

        if under_lines:
            self.draw_lines(painter, text_box, under_lines)
        else:
            painter.drawText(text_box, Qt.AlignmentFlag.AlignCenter, self.text)

        self.draw_pointer(painter)

    def box_path(self, inset: float = 0.0) -> QPainterPath:
        """The text's box, rounded, with the pointer under it: but over a
        marker, which is a marker of its own, rimmed."""

        path = rounded_rect_path(
            QRectF(self._text_box()).adjusted(inset, inset, -inset, -inset),
            max(BOX_RADIUS - inset, 0),
        )

        if self._is_on_marker:
            return path

        pointer = QPainterPath()
        pointer.addPolygon(self._pointer())
        pointer.closeSubpath()

        return path.united(pointer)

    def _pointer_height(self) -> int:
        if self._is_on_marker:
            return BOOKMARK_STRIP_HEIGHT

        return HOVER_POINTER_HEIGHT

    def _text_box(self) -> QRect:
        """Where the text goes, above the pointer."""

        text_box = self.rect()
        text_box.setHeight(text_box.height() - self._pointer_height())

        return text_box

    def _pointer(self) -> QPolygonF:
        """The pointer below the text, over where the mouse is: over a
        bookmark's marker, the marker, standing where it stands on the strip."""

        middle_x = self._pointer_x
        if middle_x is None:
            middle_x = round(self.width() / 2)

        bottom = self.height()
        top = bottom - self._pointer_height()

        if self._is_on_marker:
            return marker_shape(middle_x + 0.5, top, BOOKMARK_TAIL)

        half_width = HOVER_POINTER_HALF_WIDTH

        return QPolygonF(
            [
                QPointF(middle_x - half_width, top),
                QPointF(middle_x + half_width, top),
                QPointF(middle_x, bottom),
            ]
        )

    def draw_lines(
        self, painter: QPainter, text_box: QRect, under_lines: list[_UnderLine]
    ) -> None:
        """The time, over what is under the mouse, each by its colour."""

        metrics = QFontMetrics(self.font())
        line_height = metrics.height()

        top = (
            text_box.top()
            + (text_box.height() - line_height * (1 + len(under_lines))) // 2
        )

        painter.drawText(
            QRect(text_box.left(), top, text_box.width(), line_height),
            Qt.AlignmentFlag.AlignCenter,
            self.text,
        )

        bold_font = _bold_font(self.font())

        # the rows of a list lined up on the left, the list in the middle
        listed_width = max(
            (
                _swatch_width(line) + _line_advance(line, self.font())
                for line in under_lines
                if line.is_listed
            ),
            default=0,
        )

        for line in under_lines:
            name_left = _swatch_width(line)

            if line.is_listed:
                line_width = listed_width
            else:
                line_width = name_left + _line_advance(line, self.font())

            left = text_box.left() + (text_box.width() - line_width) // 2
            top += line_height

            if line.color is not None:
                self._draw_square_swatch(painter, left, top, line_height, line.color)

            if line.marker is not None:
                self._draw_row_marker(painter, left, top, line_height, line.marker)

            text_left = left + name_left

            if line.text:
                painter.setFont(bold_font if line.is_bold else self.font())
                text_width = painter.fontMetrics().horizontalAdvance(line.text)

                painter.drawText(
                    QRect(text_left, top, text_width, line_height),
                    Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                    line.text,
                )

                text_left += text_width
                painter.setFont(self.font())

            after = _after_txt(line)

            if after:
                painter.save()
                painter.setOpacity(BOOKMARK_MORE_OPACITY)
                painter.drawText(
                    QRect(
                        text_left,
                        top,
                        painter.fontMetrics().horizontalAdvance(after),
                        line_height,
                    ),
                    Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                    after,
                )
                painter.restore()

    def _draw_row_marker(
        self, painter: QPainter, left: int, top: int, line_height: int, color: QColor
    ) -> None:
        """A bookmark's marker in front of its name, as the bar draws it,
        its rim on the pixel grid."""

        size = BOOKMARK_MARKER

        shape = marker_shape(
            left + size.half_width + 0.5,
            top + (line_height - size.height) // 2 + 0.5,
            size,
        )

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        draw_bookmark_marker(painter, shape, [color], self.color_contrast)
        painter.restore()

    @staticmethod
    def _draw_square_swatch(
        painter: QPainter, left: int, top: int, line_height: int, color: QColor
    ) -> None:
        swatch = QRect(
            left,
            top + (line_height - SEGMENT_SWATCH_PX) // 2,
            SEGMENT_SWATCH_PX,
            SEGMENT_SWATCH_PX,
        )

        painter.fillRect(swatch, color)

        # rimmed in the colour of the text, or yellow on white is nowhere
        painter.drawRect(swatch.adjusted(0, 0, -1, -1))

    def draw_pointer(self, painter: QPainter) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        pointer = self._pointer()

        if self._is_on_marker:
            bookmarks = self._marker[1] if self._marker is not None else ()
            fill_bookmark_marker(painter, pointer, bookmark_colors(bookmarks))

            # rimmed as the markers are, down its sides and round its point;
            # along its top it runs into the label
            rim = QPen(self.color_contrast)
            rim.setCosmetic(True)

            painter.setPen(rim)
            around = (*range(1, pointer.count()), 0)
            painter.drawPolyline(QPolygonF([pointer[at] for at in around]))

        # else filled along with the box, see paintEvent

    def update_visuals(self) -> None:
        padding = 10

        metrics = QFontMetrics(self.font())
        size = metrics.size(0, self._text)

        width = size.width()
        height = size.height()

        for line in self._under_lines():
            width = max(width, _swatch_width(line) + _line_advance(line, self.font()))
            height += metrics.height()

        self.setFixedSize(width + padding, height + padding + self._pointer_height())

        self._is_visuals_updated = True
