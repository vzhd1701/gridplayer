"""Edit Grid: the window over the grid to edit a Fixed Grid's cells in, or the tiles
of Free Tiles and Mosaic, and the bar along its bottom."""

from PyQt6.QtCore import QPoint
from PyQt6.QtWidgets import QPushButton

from gridplayer.widgets.settings_controls import SegmentedChoice
from tests.real_app.support.grid import tag_word
from tests.real_app.support.mouse import click, click_choice


def cell_editor(d):
    """The one for a Fixed Grid's cells, None while it isn't up."""

    return d.managers.grid_edit._editor


def tile_editor(d):
    """The one for tiles, None while it isn't up."""

    return d.managers.tile_edit._editor


# the bar


def bar(editor):
    return editor._bar


def bar_button(editor, name: str):
    """A button of the bar: "undo", "redo", "reopen", "snap" and "help" in both;
    "more_cols", "fewer_cols", "more_rows", "fit_lines" and "reset_lines" for cells;
    "arrange", "overlap" and "resize" for tiles."""

    if name in editor._action_buttons:
        return editor._action_buttons[name]
    return getattr(editor, f"_{name}")


def click_bar(d, editor, name: str) -> None:
    click(d, bar_button(editor, name))


def click_done(d, editor) -> None:
    click(d, bar(editor).findChild(QPushButton, "layoutEditorDone"))


def switch_mode(d, editor, mode) -> None:
    """The grid's mode picked by the switch on the bar."""

    click_choice(d, editor._kind, mode)


def mode_on_bar(editor):
    return editor._kind.currentData()


def bar_popup(editor):
    """The popup of one of its buttons, None while none is up."""

    return editor._popup


def popup_choice(editor):
    """The row of buttons in the popup."""

    return bar_popup(editor).findChild(SegmentedChoice)


def hint(editor):
    """The line at the top saying what to do."""

    return editor._hint


# what is dragged or pointed at


def word_by_pointer(editor) -> str | None:
    return tag_word(editor._tag)


def drag_target(editor) -> tuple[tuple[int, int, int, int] | None, bool]:
    """Where the cell dragged would go, and whether there is room for it."""

    return editor._target, editor._is_target_ok


def swapped_with(editor):
    """The cell the one dragged would swap with, None for none."""

    return editor._swap_with


def line_pointed_at(editor):
    return editor._hover_line


def close_button_at(editor, point: QPoint):
    """The cell whose close button is there, None for none."""

    return editor._close_at(point)


def column_widths(editor) -> tuple[float, ...]:
    """As it draws them, as shares."""

    return editor._col_weights


def lock_point(editor, video_id) -> QPoint:
    """The middle of the lock under a tile's name."""

    return editor._label_of(video_id).tools["lock"].center().toPoint()


def tile_at(editor, point: QPoint):
    """The video whose tile is taken there, and by which side."""

    return editor._tile_at(point)
