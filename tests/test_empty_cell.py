import pytest
from PyQt6.QtCore import QSize
from PyQt6.QtWidgets import QWidget

from gridplayer.utils.drop_zone import DropIndicator
from gridplayer.widgets.cell_chrome import (
    idle_disc_rect,
    paint_dashed_outline,
    paint_idle_disc,
    paint_solid_outline,
)
from gridplayer.widgets.empty_cell import EmptyCell


def test_paint_dashed_outline_on_widget():
    widget = QWidget()
    widget.resize(200, 150)
    paint_dashed_outline(widget)
    pixmap = widget.grab()
    assert pixmap.size() == widget.size()


def test_paint_solid_outline_on_widget():
    widget = QWidget()
    widget.resize(200, 150)
    paint_solid_outline(widget)
    pixmap = widget.grab()
    assert pixmap.size() == widget.size()


def test_paint_idle_disc_on_widget():
    widget = QWidget()
    widget.resize(200, 150)
    paint_idle_disc(widget)
    pixmap = widget.grab()
    assert pixmap.size() == widget.size()
    disc = idle_disc_rect(widget)
    assert disc.width() == pytest.approx(min(200, 150) * 0.6)
    assert disc.center().x() == pytest.approx(100)
    assert disc.center().y() == pytest.approx(75)


def test_empty_cell_paints_plus_without_message():
    cell = EmptyCell()
    cell.resize(200, 150)
    pixmap = cell.grab()
    assert pixmap.size() == cell.size()
    assert cell._message is None


def test_empty_cell_paints_message_instead_of_plus():
    cell = EmptyCell(message="Drag and drop media files or URLs here")
    cell.resize(640, 360)
    pixmap = cell.grab()
    assert pixmap.size() == cell.size()
    assert cell._message == "Drag and drop media files or URLs here"
    assert cell.is_empty_cell


@pytest.mark.parametrize(
    ("size", "is_shown"),
    [
        ((640, 360), True),
        ((400, 199), False),
        ((199, 400), False),
        ((250, 250), True),
        ((200, 200), False),
    ],
)
def test_empty_cell_message_hidden_when_too_small(size, is_shown):
    holder = QWidget()
    cell = EmptyCell(message="Drag and drop media files or URLs here", parent=holder)
    holder.show()

    # from the other of the two
    cell.resize(*((199, 199) if is_shown else (640, 360)))
    assert cell._message_label.isVisibleTo(cell) is not is_shown

    cell.resize(*size)
    assert cell._message_label.isVisibleTo(cell) is is_shown


def test_empty_cell_drop_indicator_hides_message():
    cell = EmptyCell(message="Drag and drop media files or URLs here")
    cell.resize(640, 360)
    assert cell._message_label.isVisibleTo(cell)

    cell.set_drop_indicator(DropIndicator.DOT)
    assert not cell._message_label.isVisibleTo(cell)

    cell.set_drop_indicator(DropIndicator.NONE)
    assert cell._message_label.isVisibleTo(cell)


def test_empty_cell_minimum_size_hint_is_zero():
    cell = EmptyCell(message="Drag and drop media files or URLs here")
    assert cell.minimumSizeHint() == QSize(0, 0)
