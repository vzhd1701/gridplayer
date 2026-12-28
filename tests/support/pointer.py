"""The mouse in tests: where it is, and its events as the platform sends them."""

from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import QApplication, QWidget


class FakeCursor:
    """Where the pointer is, as a manager reads it: for `QCursor` in its module."""

    at = QPoint(100, 100)

    @classmethod
    def pos(cls):
        return QPoint(cls.at)


class MouseRecorder(QWidget):
    """A widget keeping the moves and releases it hears, in `seen`."""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setMouseTracking(True)
        self.seen = []

    def mouseMoveEvent(self, event):
        self.seen.append(QEvent.Type.MouseMove)

    def mouseReleaseEvent(self, event):
        self.seen.append(QEvent.Type.MouseButtonRelease)


def mouse_to_window(
    widget, kind, x, y, button, buttons, keys=Qt.KeyboardModifier.NoModifier
):
    """As the platform delivers it: to the window, which finds the widget."""

    local = QPoint(x, y)
    FakeCursor.at = widget.mapToGlobal(local)

    QApplication.sendEvent(
        widget.windowHandle(),
        QMouseEvent(
            kind,
            QPointF(local),
            QPointF(local),
            QPointF(FakeCursor.at),
            button,
            buttons,
            keys,
        ),
    )
