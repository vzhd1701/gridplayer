from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QPainter, QPaintEvent
from PyQt6.QtWidgets import QSizePolicy, QWidget

from gridplayer.utils.qt import translate
from gridplayer.utils.theme.canvas import take_canvas_color
from gridplayer.widgets.cell_chrome import (
    TEXT_ALPHA,
    chrome_color,
    dashed_frame,
    paint_solid_outline,
)

if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock


class HeldPlace(QWidget):
    """In the Fixed Strip, the place of the video shown big, kept for it:
    a frame saying so. Pointing at it is pointing at that video (see
    GridManager.strip_held_video_at)."""

    # in the colour picked for behind the videos, see utils/theme/canvas.py
    is_on_canvas = True

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        take_canvas_color(self)

        self.video_block: VideoBlock | None = None

        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAutoFillBackground(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_video(self, video_block: "VideoBlock") -> None:
        if video_block is self.video_block:
            return

        self.video_block = video_block
        self.update()

    def minimumSizeHint(self) -> QSize:
        return QSize(0, 0)

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)

        painter = QPainter(self)
        paint_solid_outline(self, painter)

        if self.video_block is None:
            return

        # not "playing": the big one may be paused
        #: label on the frame in the strip where the video shown big sits
        text = translate("Main Window", "Current")
        rect, stroke, _ = dashed_frame(self)
        inset = stroke * 4
        text_rect = rect.adjusted(inset, inset, -inset, -inset)

        painter.setPen(chrome_color(self, TEXT_ALPHA))
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignCenter,
            painter.fontMetrics().elidedText(
                text, Qt.TextElideMode.ElideRight, int(text_rect.width())
            ),
        )
