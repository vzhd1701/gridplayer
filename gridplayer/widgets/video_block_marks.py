"""What a cell is marked with: while the Video Parameters window is open,
its number, as on the window's map, and a ring when the window is for its
video, corners alone while its box is pointed at; and a mark of its picture
changed, shown with the controls, or beside the number while the window is
open (see OverlayCellMarks).

Marks are on the overlay, as nothing painted in the player's window shows
over a hardware video. While the window is open, a cell keeps its overlay up
when it would go, with its controls out of sight
(VideoBlock.put_overlay_away).
"""

from typing import TYPE_CHECKING

from gridplayer.widgets.video_block_guards import VideoBlockPart

if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock


class CellMarks(VideoBlockPart):
    def __init__(self, block: "VideoBlock") -> None:
        super().__init__(block)

        self._number: int | None = None
        self._is_picked = False
        self._is_pointed = False

    @property
    def number(self) -> int | None:
        return self._number

    @property
    def is_picked(self) -> bool:
        return self._is_picked

    def set_window_marks(
        self, number: int | None, is_picked: bool, is_pointed: bool
    ) -> None:
        """As the Video Parameters window has it: None and False for none."""

        marks = (number, is_picked, is_pointed)
        if marks == (self._number, self._is_picked, self._is_pointed):
            return

        self._number, self._is_picked, self._is_pointed = marks
        self.sync()

    def clear_window_marks(self) -> None:
        self.set_window_marks(None, False, False)

    @property
    def is_picture_changed(self) -> bool:
        params = self._block.video_params
        return params is not None and params.picture.is_changed

    @property
    def is_kept(self) -> bool:
        """Whether there is anything to show with the controls out of sight:
        only the window's marks. A picture changed alone is marked only with
        the controls."""

        return self._number is not None or self._is_picked or self._is_pointed

    def sync(self) -> None:
        """The marks on the overlay as they are now."""

        self._block.overlay.set_cell_marks(
            self._number, self._is_picked, self._is_pointed, self.is_picture_changed
        )
        self._block.keep_overlay_marks()
