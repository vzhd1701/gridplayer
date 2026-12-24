"""What is copied in other programs, told of once each: how each system tells of
it, and the waiting for it, are dealt with here."""

import time
from collections.abc import Callable
from typing import cast

from PyQt6.QtCore import QMimeData, QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QClipboard
from PyQt6.QtWidgets import QApplication

# some programs copy in a few goes, and are told of at each
READ_AFTER_MS = 100

# while another program holds the clipboard, Windows gives nothing of it: read
# again then, this many times
READS = 3
READ_AGAIN_AFTER_MS = 300

# on macOS, how close to coming back to the app what it hears of then was copied
# elsewhere
CAME_BACK_S = 0.2


class CopiedReader(QObject):
    """On Windows and X11 Qt tells of what is copied there and then. On macOS and
    Wayland only once the app is come back to, of the last thing copied; on
    Wayland each time, copied since or not."""

    # something was, and may not be read yet
    heard = pyqtSignal()
    copied = pyqtSignal(QMimeData)

    def __init__(self, is_wanted: Callable[[], bool], parent: QObject):
        """is_wanted: asked before the clipboard is read, which is left alone if
        what is there is for another player, or for none."""

        super().__init__(parent)

        self._is_wanted = is_wanted
        self._clipboard = cast("QClipboard", QApplication.clipboard())
        self._came_back_at = 0.0
        self._heard_at = 0.0

        # what was told of last, on Wayland; None before anything was
        self._last_text: str | None = None

        self._reads_left = 0
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._read)

    def start(self) -> None:
        self._clipboard.dataChanged.connect(self._heard)
        QApplication.instance().applicationStateChanged.connect(self._state_changed)

    def stop(self) -> None:
        self._clipboard.dataChanged.disconnect(self._heard)
        QApplication.instance().applicationStateChanged.disconnect(self._state_changed)
        self._timer.stop()

    def _state_changed(self, state: Qt.ApplicationState) -> None:
        if state != Qt.ApplicationState.ApplicationActive:
            return

        self._came_back_at = time.monotonic()

        if _is_wayland():
            # nothing being there may not be told of
            self._heard()

    def _heard(self) -> None:
        self._heard_at = time.monotonic()
        if not _is_wayland():
            self.heard.emit()

        self._reads_left = READS
        self._timer.start(READ_AFTER_MS)

    def _read(self) -> None:
        is_wanted = not self._is_own_copy() and self._is_wanted()

        if _is_wayland():
            # read wanted or not, to be known when it's told of again
            data = self._clipboard.mimeData()
            if data is None or not self._is_new(data):
                return

            self.heard.emit()
            if is_wanted:
                self.copied.emit(data)
            return

        if not is_wanted:
            return

        data = self._clipboard.mimeData()
        if data is not None and data.formats() and (data.text() or not data.hasText()):
            self.copied.emit(data)
            return

        self._reads_left -= 1
        if self._reads_left > 0:
            self._timer.start(READ_AGAIN_AFTER_MS)

    def _is_own_copy(self) -> bool:
        """Whether it was copied in this player."""

        if QApplication.platformName() == "cocoa":
            # where Qt can't tell, but hears of another program's only then, just
            # before the app does of being come back to
            return abs(self._heard_at - self._came_back_at) > CAME_BACK_S

        return self._clipboard.ownsClipboard()

    def _is_new(self, data: QMimeData) -> bool:
        """On Wayland, whether it wasn't there before: when the player was left,
        or started."""

        text = data.text()

        if data.hasText() and not text:
            # the program it was copied in doesn't answer: Qt gave up on it, and
            # asks again only once the player is come back to
            return False

        if not data.formats() and self._last_text is not None:
            # nothing there now, but what was may be put back
            return False

        last, self._last_text = self._last_text, text
        return last is not None and text != last


def _is_wayland() -> bool:
    return QApplication.platformName() == "wayland"
