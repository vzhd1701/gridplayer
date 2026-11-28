"""The release of a tile or a line dragged (LayoutDragManager), in a real
window: no click of the widget pressed on, and the hover of the buttons
under the pointer goes on after it, without a click first."""

from types import SimpleNamespace

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QPushButton, QWidget

from gridplayer.player.managers.layout_drag import LayoutDragManager

LEFT = Qt.MouseButton.LeftButton
NO_KEYS = Qt.KeyboardModifier.NoModifier


class _Drags(LayoutDragManager):
    """A drag started from a press the widget had, as a tile is moved, or
    from one taken at the window, as an edge or a line is."""

    def __init__(self, parent):
        super().__init__(context=SimpleNamespace(), parent=parent)
        self.is_press_taken = False

    def _press(self, _event):
        if not self.is_press_taken:
            return None
        self._drag = object()
        self._swallowed_buttons.add(LEFT)
        return True

    def start_from_widget_press(self):
        # gone far enough from where the widget was pressed on
        self._drag = object()
        self._swallowed_buttons.add(LEFT)

    def mouse_move(self, _event):
        # the moves of a drag its own
        return self._drag is not None or None

    def mouse_double_click(self, _event):
        return None

    def _finish(self):
        self._drag = None

    def _leave(self):
        pass

    def _hover_under_pointer(self):
        pass


@pytest.fixture
def window():
    widget = QWidget()
    widget.setGeometry(0, 0, 300, 100)
    layout = QHBoxLayout(widget)
    buttons = [QPushButton("1"), QPushButton("2")]
    clicks = []
    for i, button in enumerate(buttons):
        layout.addWidget(button)
        button.clicked.connect(lambda _checked, i=i: clicks.append(i))
    widget.show()
    QTest.qWaitForWindowExposed(widget)

    drags = _Drags(widget)
    # every handler there: one missing, the filter would let all go by
    assert drags.event_map
    QApplication.instance().installEventFilter(drags)

    yield SimpleNamespace(widget=widget, buttons=buttons, clicks=clicks, drags=drags)

    QApplication.instance().removeEventFilter(drags)
    widget.close()
    widget.deleteLater()


def _at(window, i):
    button = window.buttons[i]
    return button.mapTo(window.widget, button.rect().center())


def _move(window, i):
    QTest.mouseMove(window.widget.windowHandle(), _at(window, i))
    QTest.qWait(1)


def _press(window, i):
    QTest.mousePress(window.widget.windowHandle(), LEFT, NO_KEYS, _at(window, i))


def _release(window, i):
    QTest.mouseRelease(window.widget.windowHandle(), LEFT, NO_KEYS, _at(window, i))


def test_moved_from_a_widget_press_no_click_and_hover_goes_on(window):
    _move(window, 0)
    _press(window, 0)
    window.drags.start_from_widget_press()
    _release(window, 0)

    _move(window, 1)

    assert window.clicks == []
    assert window.buttons[1].underMouse()
    assert not window.buttons[0].underMouse()


def test_from_a_press_taken_at_the_window_the_next_click_is_one(window):
    window.drags.is_press_taken = True
    _move(window, 0)
    _press(window, 0)
    _release(window, 0)
    window.drags.is_press_taken = False

    _move(window, 1)
    _press(window, 1)
    _release(window, 1)

    assert window.clicks == [1]
    assert window.buttons[1].underMouse()
