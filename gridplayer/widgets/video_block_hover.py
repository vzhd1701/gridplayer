"""When the pointer brings a cell's overlay up, and takes it away.

Shown once the pointer has been on the cell a moment (Show after), so that
crossing the grid shows none on the way; gone half a second after it
leaves, rather than at the end of Hide after.

Where the pointer is is looked at, not taken from Qt's leave events: over a
hardware video the overlay is a window of its own, and the pointer going
onto it leaves the cell as far as Qt says, while going from it to another
cell leaves the cell nothing at all (see OverlayBlockChild,
OverlayBlockFloating).
"""

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QApplication

from gridplayer.widgets.video_block_guards import VideoBlockPart

# how long after the pointer is gone the overlay goes, and how often it is
# looked for meanwhile
LEAVE_HIDE_MS = 500
WATCH_MS = 100


class OverlayHover(VideoBlockPart):
    def __init__(self, block):
        super().__init__(block)

        # how long it has been away, at the last look
        self._away_ms = 0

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

    def pointer_moved(self):
        """The pointer moved on the cell, or on its overlay."""

        block = self._block
        rules = block._ctx.overlay

        if not rules.is_on_pointer:
            block.show_overlay()
            return

        self._follow()

        # up already: up a while longer
        if block.is_overlay_up or rules.delay_ms <= 0:
            self._rest_timer.stop()
            block.show_overlay()
            return

        if not self._rest_timer.isActive():
            self._rest_timer.start(rules.delay_ms)

    def stop(self):
        self._rest_timer.stop()
        self._watch_timer.stop()

    def _rested(self):
        if self._is_pointer_on():
            self._block.show_overlay()

    def _follow(self):
        self._away_ms = 0

        if not self._watch_timer.isActive():
            self._watch_timer.start()

    def _watch(self):
        is_on = self._is_pointer_on()

        # nothing to show nor take away: looked for again at its next move
        if not self._block.is_overlay_up and not (is_on and self.is_waiting):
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
        self._block.hide_overlay()

    def _is_pointer_on(self) -> bool:
        # a button held, its bar or a box dragged past the cell's edge: still
        # its own
        if QApplication.mouseButtons() != Qt.MouseButton.NoButton:
            return True

        return self._block.isVisible() and self._block.is_pointed_at()
