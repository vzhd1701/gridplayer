"""The grid's area and the lines between its cells."""

from PyQt6.QtCore import QPoint


def grid_point(d, x, y) -> QPoint:
    """A point of the grid, on the screen."""

    return d.managers.grid.grid_area().topLeft() + QPoint(x, y)


def line_word(d) -> str | None:
    """What the word beside a line being moved says, None where there is none."""

    return tag_word(d.managers.grid_lines._tag)


def tag_word(tag) -> str | None:
    """What such a word says (GridLineTag), None where it isn't shown."""

    if tag is None or not tag.isVisible():
        return None
    return tag._text


def undo_steps(d) -> list:
    """The grid as it was before each change that can be undone, last one last."""

    return d.managers.grid._history._undo
