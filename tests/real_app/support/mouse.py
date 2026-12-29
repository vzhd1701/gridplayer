"""The mouse, as the player's window or one over it has it from the system."""

from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QCursor, QDrag, QMouseEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

LEFT = Qt.MouseButton.LeftButton
NO_KEYS = Qt.KeyboardModifier.NoModifier


def keep_videos_from_dragging() -> list:
    """Have a drag of a video, which would hold the run up until let go of, begin
    and end at once. Gives the list each such drag is added to."""

    drags = []

    def exec_(drag, *_args):
        drags.append(drag)
        return Qt.DropAction.IgnoreAction

    QDrag.exec = exec_
    return drags


def pointer_shape():
    """The pointer's shape where the app has changed it, else None."""

    cursor = QApplication.overrideCursor()
    return None if cursor is None else cursor.shape()


def mouse(d, kind, pos: QPoint, modifiers=NO_KEYS, button=LEFT) -> None:
    """The pointer put there on the screen, and the event of that kind ("move",
    "press", "release" or "double"), as the player's window has it."""

    # offscreen, where the pointer is is what it was last put at
    QCursor.setPos(pos)
    window = d.player.windowHandle()
    local = window.mapFromGlobal(pos)

    if kind == "move":
        # QTest's has no way to say which keys are held
        event = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(local),
            QPointF(pos),
            Qt.MouseButton.NoButton,
            QApplication.mouseButtons(),
            modifiers,
        )
        QApplication.sendEvent(window, event)
    elif kind == "press":
        QTest.mousePress(window, button, modifiers, local)
    elif kind == "release":
        QTest.mouseRelease(window, button, modifiers, local)
    elif kind == "double":
        QTest.mouseDClick(window, button, modifiers, local)
    else:
        raise ValueError(kind)

    d.pump(0.1)


def drag(d, start: QPoint, end: QPoint, modifiers=NO_KEYS, steps=8, release=True):
    """Pressed at start, moved to end, let go of there unless told not to."""

    mouse(d, "move", start)
    mouse(d, "press", start)
    # a pixel at a time at first, as a mouse goes: a drag of the video
    # would start there (see DragNDropManager)
    toward = end - start
    nudge = QPoint(
        (toward.x() > 0) - (toward.x() < 0), (toward.y() > 0) - (toward.y() < 0)
    )
    for _ in range(4):
        mouse(d, "move", start + nudge, modifiers)
    for step in range(1, steps + 1):
        mouse(d, "move", start + toward * step / steps, modifiers)
    if release:
        mouse(d, "release", end, modifiers)
        d.pump(0.2)


def mouse_on(d, widget, kind, point: QPoint) -> None:
    """The mouse at a point of a window over the player, as Edit Grid's. "hover" is
    a move with no button held."""

    window = widget.windowHandle()
    QCursor.setPos(widget.mapToGlobal(point))

    if kind == "hover":
        # QTest's never comes as one; after what the cursor put there brings, a
        # leave of the window among it
        d.pump(0.05)
        event = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(point),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            NO_KEYS,
        )
        QApplication.sendEvent(widget, event)
        return

    if kind == "move":
        QTest.mouseMove(window, point)
    elif kind == "press":
        QTest.mousePress(window, LEFT, NO_KEYS, point)
    elif kind == "release":
        QTest.mouseRelease(window, LEFT, NO_KEYS, point)
    else:
        raise ValueError(kind)

    d.pump(0.05)


def drag_on(d, widget, start: QPoint, end: QPoint, steps=8, release=True) -> None:
    mouse_on(d, widget, "move", start)
    mouse_on(d, widget, "press", start)
    for step in range(1, steps + 1):
        mouse_on(d, widget, "move", start + (end - start) * step / steps)
    if release:
        mouse_on(d, widget, "release", end)
    d.pump(0.3)
