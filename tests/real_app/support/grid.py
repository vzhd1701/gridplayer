"""The grid's area and the lines between its cells."""

from PyQt6.QtCore import QPoint


def grid_point(d, x, y) -> QPoint:
    """A point of the grid, on the screen."""

    return d.managers.grid.grid_area().topLeft() + QPoint(x, y)


def line_word(d) -> str | None:
    """What the word beside a line being moved says, None where there is none."""

    tag = d.managers.grid_lines._tag
    if tag is None or not tag.isVisible():
        return None
    return tag._text
