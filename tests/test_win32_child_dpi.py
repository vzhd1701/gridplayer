import ctypes
import sys

import pytest
from PyQt6 import sip
from PyQt6.QtCore import QRect
from PyQt6.QtWidgets import QApplication, QStackedLayout, QVBoxLayout, QWidget

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")

if sys.platform == "win32":
    from gridplayer.utils.system import win32_child_dpi as child_dpi


@pytest.mark.parametrize(
    ("native", "expected"),
    [
        # laid out for 150% already: Qt would scale it once more
        ((960, 1083), True),
        ((961, 1082), True),
        # still the size of 100%: Qt's scaling is what it needs
        ((640, 722), False),
        ((1440, 1625), False),
    ],
)
def test_a_child_laid_out_for_the_new_scale_is_told(native, expected):
    assert child_dpi.is_laid_out_for(native, QRect(0, 0, 640, 722), 1.5) is expected


class Frame(QWidget):
    """Places its surface by hand: the left half of itself."""

    def __init__(self, parent):
        super().__init__(parent)
        self.surface = QWidget(self)

    def resizeEvent(self, event):
        self.surface.setGeometry(0, 0, self.width() // 2, self.height())


@pytest.fixture
def cell():
    """A grid holding a cell by its layout, the cell a frame by its layout,
    the frame its surface by hand."""

    grid = QWidget()
    grid.resize(640, 720)
    QVBoxLayout(grid).setContentsMargins(0, 0, 0, 0)

    cell = QWidget(grid)
    grid.layout().addWidget(cell)
    QStackedLayout(cell)

    frame = Frame(cell)
    cell.layout().addWidget(frame)

    grid.show()
    QApplication.processEvents()
    yield cell, frame, frame.surface
    grid.deleteLater()


def _noted(*children):
    return {
        i: (child, child.geometry(), child.parentWidget().size())
        for i, child in enumerate(children)
    }


def test_a_cell_scaled_twice_is_laid_out_again(cell):
    cell, frame, surface = cell
    watch = child_dpi._ChildDpiFilter()
    watch._places = _noted(cell)
    # as Qt leaves it: half again bigger
    cell.setGeometry(QRect(0, 0, 960, 1080))

    watch._lay_out_again()

    assert cell.geometry() == QRect(0, 0, 640, 720)
    assert frame.geometry() == QRect(0, 0, 640, 720)
    assert surface.geometry() == QRect(0, 0, 320, 720)
    assert not watch._places


def test_a_layout_places_it_as_it_does_now_not_as_noted(cell):
    cell, _frame, _surface = cell
    grid = cell.parentWidget()
    watch = child_dpi._ChildDpiFilter()
    watch._places = _noted(cell)
    # laid out anew in between: the window's size changed along with its scale
    grid.resize(800, 600)
    cell.setGeometry(QRect(0, 0, 1200, 900))

    watch._lay_out_again()

    assert cell.geometry() == QRect(0, 0, 800, 600)


def test_one_placed_by_hand_gets_its_place_back(cell):
    _cell, _frame, surface = cell
    watch = child_dpi._ChildDpiFilter()
    watch._places = _noted(surface)
    surface.setGeometry(QRect(0, 0, 480, 1080))

    watch._lay_out_again()

    assert surface.geometry() == QRect(0, 0, 320, 720)


def test_one_placed_by_hand_is_left_to_a_parent_resized_since(cell):
    _cell, frame, surface = cell
    watch = child_dpi._ChildDpiFilter()
    # noted while its frame was scaled twice: its place came from that
    frame.setGeometry(QRect(0, 0, 960, 1080))
    watch._places = _noted(frame, surface)

    watch._lay_out_again()

    # the frame laid out again first, and it placed the surface anew
    assert frame.geometry() == QRect(0, 0, 640, 720)
    assert surface.geometry() == QRect(0, 0, 320, 720)


def test_one_done_away_with_by_an_outer_one_is_passed_over(cell, mocker):
    cell, frame, surface = cell
    watch = child_dpi._ChildDpiFilter()
    cell.setGeometry(QRect(0, 0, 960, 1080))
    watch._places = _noted(cell, surface)
    # the cell laid out again does away with its frame and surface
    layout = cell.parentWidget().layout()
    activate = layout.activate
    mocker.patch.object(
        layout, "activate", side_effect=lambda: (sip.delete(frame), activate())
    )

    watch._lay_out_again()


def test_a_layout_is_laid_out_once_for_all_it_places(cell, mocker):
    cell, _frame, _surface = cell
    grid = cell.parentWidget()
    other = QWidget(grid)
    grid.layout().addWidget(other)
    QApplication.processEvents()
    watch = child_dpi._ChildDpiFilter()
    watch._places = _noted(cell, other)
    activate = mocker.spy(grid.layout(), "activate")

    watch._lay_out_again()

    assert activate.call_count == 1


def test_a_child_gone_meanwhile_is_passed_over(cell):
    _cell, _frame, surface = cell
    watch = child_dpi._ChildDpiFilter()
    watch._places = _noted(surface)
    sip.delete(surface)

    watch._lay_out_again()


def test_nothing_is_filtered_off_windows_own_platform(monkeypatch):
    monkeypatch.setattr(child_dpi, "_FILTER", [])
    monkeypatch.setattr(
        child_dpi.QGuiApplication, "platformName", staticmethod(lambda: "offscreen")
    )

    child_dpi.scale_children_once()

    assert not child_dpi._FILTER


def test_the_message_number_is_read_where_a_msg_has_it():
    from ctypes import wintypes

    msg = wintypes.MSG(message=0x02E3)

    at = ctypes.addressof(msg) + child_dpi._MSG_MESSAGE_AT

    assert ctypes.c_uint.from_address(at).value == 0x02E3
