"""Qt in tests: waiting, the wheel, and what runs off the GUI thread."""

import time

from PyQt6.QtCore import QPoint, QPointF, Qt
from PyQt6.QtGui import QWheelEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

WAIT_STEP_MS = 5


def wait_until(condition, timeout=5.0):
    """Qt's events handled until the condition holds. One that doesn't in
    `timeout` seconds fails the test."""

    deadline = time.monotonic() + timeout

    while True:
        QTest.qWait(WAIT_STEP_MS)
        if condition():
            return
        if time.monotonic() > deadline:
            raise AssertionError(f"not so after {timeout} s")


class AtOnce:
    """OffThread, done at once rather than on a thread: patched in as the
    class. What it was asked to run with is in ran."""

    def __init__(self, parent=None, mostly_waits=False):
        self.done = _Signal()
        self.ran = []

    def run(self, what, function, *args):
        self.ran.append(args)
        try:
            result, error = function(*args), None
        except Exception as e:
            result, error = None, e
        self.done.emit(what, result, error)


class _Signal:
    def __init__(self):
        self._slots = []

    def connect(self, slot):
        self._slots.append(slot)

    def emit(self, *args):
        for slot in self._slots:
            slot(*args)


def wheel_over(widget, turn: int, pos: QPointF | None = None) -> QWheelEvent:
    """The wheel turned over a widget, in its middle or at pos, as Qt gives
    it: its filters first. The event, to see whether it was taken."""

    if pos is None:
        pos = QPointF(widget.rect().center())
    wheel = QWheelEvent(
        pos,
        QPointF(widget.mapToGlobal(pos)),
        QPoint(),
        QPoint(0, turn),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(widget, wheel)
    return wheel
