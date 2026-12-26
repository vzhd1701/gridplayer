"""The video's own controls in the Bookmarks window: play, the time and the bar."""

from collections.abc import Iterable, Sequence
from typing import Any

from PyQt6.QtCore import QPoint
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QWidget

from gridplayer.models.seek_mark import SeekMark
from gridplayer.utils.there import there
from gridplayer.utils.time_txt import get_time_txt, ms_time_txt
from gridplayer.widgets.bookmark_markers import (
    BOOKMARK_MARKER,
    BOOKMARK_STRIP_HEIGHT,
    BOOKMARK_TAIL,
)
from gridplayer.widgets.tooltip import TipWindow
from gridplayer.widgets.video_overlay_bars import (
    OverlayBookmarkMarkers,
    OverlayProgressBar,
)
from gridplayer.widgets.video_overlay_buttons import OverlayPlayPauseButton
from gridplayer.widgets.video_overlay_labels import OverlayShortLabel

# the play button, the time and the bar, each a box of its own
PLAYER_ROW_SPACING = 6

# how far under the bar the time under the mouse is shown
HOVER_TIP_GAP = 4


class _Markers(OverlayBookmarkMarkers):
    """The markers above the bar as they are over the video, but for those
    of the bookmarks picked out in the list, drawn grown. With no hover
    label here to take the one under the mouse for its pointer, it stays."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._picked: frozenset[int] = frozenset()

    def set_picked(self, times: Iterable[int]) -> None:
        self._picked = frozenset(times)
        self.update()

    def _paint_markers(self, painter: QPainter) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        picked = []

        for x, marks in self.markers:
            if self._picked.intersection(mark.time_ms for mark in marks):
                picked.append((x, marks))
            else:
                self._draw_marker(painter, x, BOOKMARK_MARKER, marks)

        for x, marks in picked:
            self._draw_marker(painter, x, BOOKMARK_TAIL, marks)


class HoverTip(TipWindow):
    """A tooltip that keeps up with the mouse along the bar.

    The app's other tips stay put under what they are about, so along the
    bar one would hop from place to place; this one moves with every move
    of the mouse, at a height of its own, and stays up while the mouse is
    there. It looks as the others do.
    """

    def show_at(self, text: str, x: int, top: int, bottom: int) -> None:
        """Show the text centred on x, under bottom, or over top where the
        screen ends below it; all on the screen's own coordinates."""

        screen = there(
            QApplication.screenAt(QPoint(x, bottom)) or QApplication.primaryScreen(),
            "There is no screen",
        )
        area = screen.availableGeometry()

        if text != self.text():
            self.set_text(text, area.width())

        box = self.box_size()

        left = x - box.width() // 2
        left = max(area.left(), min(left, area.right() + 1 - box.width()))

        y = bottom + HOVER_TIP_GAP
        if y + box.height() > area.bottom() + 1:
            y = top - HOVER_TIP_GAP - box.height()

        self.move_box(QPoint(left, y))
        self.show_now()


class PlayerRow(QWidget):
    """The video as its overlay shows it at the foot of its cell: play and
    pause, the time, the bar and the bookmarks' markers above it, the same
    widgets in a grey of the dialog's, set apart."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.play_pause = OverlayPlayPauseButton(parent=self)
        self.time_label = OverlayShortLabel(parent=self)
        self.bar = OverlayProgressBar(parent=self)
        self.markers = _Markers(bar=self.bar, parent=self)

        # solid: the dialog is not to show through them, nor are their
        # corners to be rounded off it
        for widget in (self.play_pause, self.time_label, self.bar):
            widget.set_solid(True)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, BOOKMARK_STRIP_HEIGHT, 0, 0)
        layout.setSpacing(PLAYER_ROW_SPACING)
        layout.addWidget(self.play_pause)
        layout.addWidget(self.time_label)
        layout.addWidget(self.bar, 1)

    def set_color(self, color: QColor) -> None:
        for widget in (self.play_pause, self.time_label, self.bar, self.markers):
            widget.color = color

    def set_position(self, position_ms: int, length_ms: int) -> None:
        position_ms = max(position_ms, 0)

        position_txt = ms_time_txt(position_ms, length_ms)
        length_txt = get_time_txt(length_ms // 1000, length_ms // 1000)

        self.time_label.text = f"{position_txt} / {length_txt}"
        self.time_label.update_visuals()

        self.bar.length = length_ms
        self.bar.position = position_ms / length_ms if length_ms > 0 else 0
        self.markers.set_length(length_ms)

    def set_marks(self, marks: Sequence[SeekMark]) -> None:
        self.bar.marks = marks
        self.markers.set_marks(marks)
