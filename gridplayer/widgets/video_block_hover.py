"""When the pointer brings a cell's overlay up, and takes it away.

Shown once the pointer has been on the cell a moment (Show after), so that
crossing the grid shows none on the way; gone half a second after it
leaves, rather than at the end of Hide after.

Where the pointer is is looked at, not taken from Qt's leave events: over a
hardware video the overlay is a window of its own, and the pointer going
onto it leaves the cell as far as Qt says, while going from it to another
cell leaves the cell nothing at all (see OverlayBlockChild,
OverlayBlockFloating).

With the pointer resting on its controls, it stays past Hide after (Keep
while pointing at controls), until they are clicked: then it goes after
its time as ever, until the pointer moves again.
"""

from typing import TYPE_CHECKING

from PyQt6.QtCore import QPoint, Qt, QTimer
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import QApplication

from gridplayer.widgets.video_block_guards import VideoBlockPart

if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock


# how long after the pointer is gone the overlay goes, and how often it is
# looked for meanwhile
LEAVE_HIDE_MS = 500
WATCH_MS = 100


class OverlayHover(VideoBlockPart):
    def __init__(self, block: "VideoBlock") -> None:
        super().__init__(block)

        # how long it has been away, at the last look
        self._away_ms = 0

        # where it was at its last move, and whether the controls were
        # clicked since it moved: what it rested on them for is done
        self._last_pos: QPoint | None = None
        self._is_rest_used = False

        self._rest_timer = QTimer(block)
        self._rest_timer.setSingleShot(True)
        self._rest_timer.timeout.connect(self._rested)

        self._watch_timer = QTimer(block)
        self._watch_timer.setInterval(WATCH_MS)
        self._watch_timer.timeout.connect(self._watch)

    @property
    def is_waiting(self) -> bool:
        """The pointer on the cell, its overlay not shown yet."""

        return self._rest_timer.isActive()

    def pointer_moved(self) -> None:
        """The pointer moved on the cell, or on its overlay."""

        block = self._block
        rules = block.ctx.overlay

        self._note_move()

        if not rules.is_on_pointer:
            block.overlay_control.show()
            return

        self._follow()

        # up already: up a while longer
        if block.overlay_control.is_up or rules.delay_ms <= 0:
            self._rest_timer.stop()
            block.overlay_control.show()
            return

        if not self._rest_timer.isActive():
            self._rest_timer.start(rules.delay_ms)

    def _note_move(self) -> None:
        # moved for real, not dragging: resting again. Qt says it moved
        # also as what is under it changes, the pointer still
        pos = QCursor.pos()
        is_dragging = QApplication.mouseButtons() != Qt.MouseButton.NoButton

        if pos != self._last_pos and not is_dragging:
            self._is_rest_used = False

        self._last_pos = pos

    def pressed(self) -> None:
        """A click on its controls, or on the cell (the title and the time
        let it through): done with them. The overlay goes after its time
        from now, the pointer on them or not."""

        self._is_rest_used = True

        timer = self._block.overlay_control.hide_timer
        if timer.isActive():
            timer.start()

    @property
    def is_resting_on_controls(self) -> bool:
        """The pointer on the overlay's controls, not clicked since it
        came to rest: the overlay kept up for it, if it is to be. Not with
        a window over them there, another program's or one of the app's."""

        if self._is_rest_used:
            return False

        pos = QCursor.pos()
        block = self._block
        window = QApplication.topLevelAt(pos)

        if window not in (block.window(), block.overlay.window()):
            return False

        return block.overlay.is_on_controls(pos)

    def stop(self) -> None:
        self._rest_timer.stop()
        self._watch_timer.stop()

    def cleaning_up(self) -> None:
        self.stop()

    def _rested(self) -> None:
        if self._is_pointer_on():
            self._block.overlay_control.show()

    def _follow(self) -> None:
        self._away_ms = 0

        if not self._watch_timer.isActive():
            self._watch_timer.start()

    def _watch(self) -> None:
        is_on = self._is_pointer_on()

        # nothing to show nor take away: looked for again at its next move
        if not self._block.overlay_control.is_up and not (is_on and self.is_waiting):
            self._rest_timer.stop()
            self._watch_timer.stop()
            return

        if is_on:
            self._away_ms = 0
            return

        self._rest_timer.stop()

        self._away_ms += WATCH_MS
        if self._away_ms < LEAVE_HIDE_MS:
            return

        self._watch_timer.stop()
        self._block.overlay_control.hide()

    def _is_pointer_on(self) -> bool:
        # a button held, its bar or a box dragged past the cell's edge: still
        # its own
        if QApplication.mouseButtons() != Qt.MouseButton.NoButton:
            return True

        return self._block.isVisible() and self._block.is_pointed_at()
