"""A cell's size from the video itself, in a Fixed Grid: the buttons in its
overlay's title bar make it a step bigger and smaller, and the third picks
its size from a small grid, as a table's is picked. In an Auto grid the
buttons are not there. The video's menu has the sizes in Cell Size.
A step there is no room for is greyed. A cell too small for its
overlay's full layout has no size buttons.
"""

from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QCursor, QMouseEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from gridplayer.params.menu import SECTIONS
from gridplayer.params.static import GridMode
from gridplayer.widgets.grid_span_picker import CELL, GAP, PADDING, GridSpanPicker
from gridplayer.widgets.video_overlay import OverlayLayout

# three by three cells, each big enough for its overlay's full layout
WIDTH, HEIGHT = 1800, 1020


def _overlay(cell):
    return cell.overlay


def _span(d, cell):
    return d.managers.grid.fixed.span_of(cell.video_id)


def _picker():
    return next(
        (w for w in QApplication.topLevelWidgets() if isinstance(w, GridSpanPicker)),
        None,
    )


def _cell_size_menu(d, cell) -> list[str]:
    """The titles shown in the video's menu's Cell Size, opened on it. (Not
    the menu itself: offscreen, the clipboard that one of its items asks
    is None.)"""

    d.make_active(cell)
    items = next(
        item[1:]
        for item in SECTIONS["video_active"]
        if isinstance(item, tuple) and item[0] == "Cell Size"
    )
    actions = [d.managers.actions.by_id[name] for name in items if name != "---"]
    return [
        action.title for action in actions if not action.show_if or action.show_if()
    ]


def scenario(d):
    d.player.resize(WIDTH, HEIGHT)
    d.pump(0.3)

    folder = d.media.folder
    d.open(folder / "a.mp4", folder / "b.mp4", folder / "c.mp4")
    d.wait_until(lambda: len(d.cells) == 3, "three cells")
    d.wait_until(lambda: all(c.is_playable for c in d.cells), "all playing")
    a, b, c = d.cells

    overlay = _overlay(a)
    d.check("no buttons in Auto", not overlay.cell_bigger_button.isVisibleTo(overlay))

    titles = _cell_size_menu(d, a)
    d.check("no Cell Size in Auto", titles == [], titles)

    # as Edit Grid makes it, the size it is; Fixed Grid asks for one
    d.managers.grid.fixed.make()
    d.wait_until(
        lambda: d.managers.grid.grid_state().mode == GridMode.FIXED,
        "a Fixed Grid",
        timeout=5,
    )
    d.managers.grid.fixed.resize(3, 3)
    d.pump(0.5)

    d.check("the buttons there", overlay.cell_bigger_button.isVisibleTo(overlay))
    d.check("and the picker's", overlay.cell_size_button.isVisibleTo(overlay))

    # a step bigger, from its own button
    overlay.cell_bigger_button.clicked.emit()
    d.pump(0.5)
    d.check("A two by two", _span(d, a) == (2, 2), _span(d, a))
    d.shot("1_bigger")

    # and smaller again, the pointer on it: greyed at once, not once the
    # grid settles
    button = overlay.cell_smaller_button
    QCursor.setPos(button.mapToGlobal(button.rect().center()))
    button.clicked.emit()
    d.pump(0.05)
    d.check("A one cell again", _span(d, a) == (1, 1), _span(d, a))
    d.check("its Smaller greyed at once", not button.is_available)
    d.check("its Bigger not", overlay.cell_bigger_button.is_available)

    # B three wide, picked
    overlay = _overlay(b)
    overlay.cell_size_button.clicked.emit()
    d.wait_until(lambda: _picker() is not None, "the picker shown", timeout=5)
    picker = _picker()
    d.check("of the grid's size", (picker._rows, picker._cols) == (3, 3))
    d.check("its button lit", overlay.cell_size_button.is_down)
    d.check(
        "a click outside only closes it",
        picker.testAttribute(Qt.WidgetAttribute.WA_NoMouseReplay),
    )
    d.shot("2_picker", widget=picker)

    at = QPoint(PADDING + 2 * (CELL + GAP) + CELL // 2, PADDING + CELL // 2)
    QApplication.sendEvent(
        picker,
        QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(at),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        ),
    )
    d.check("three by one shown", picker._pick == (1, 3), picker._pick)
    QTest.mouseRelease(
        picker.windowHandle(),
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        at,
    )
    d.pump(0.5)
    d.check("B three wide", _span(d, b) == (1, 3), _span(d, b))
    d.check("the picker gone", _picker() is None)
    d.check("its button no longer lit", not overlay.cell_size_button.is_down)

    # back to one cell, from its menu
    d.act(b, "grid.reset_cell_size")
    d.pump(0.5)
    d.check("B one cell", _span(d, b) == (1, 1), _span(d, b))
    d.act(b, "grid.undo")
    d.pump(0.5)
    d.check("B three wide again", _span(d, b) == (1, 3), _span(d, b))
    d.shot("3_picked")

    # the menu's Cell Size
    titles = _cell_size_menu(d, c)
    d.check(
        "Cell Size in a Fixed Grid",
        titles[:7]
        == [
            "Bigger",
            "Smaller",
            "Reset Size",
            "Wider",
            "Narrower",
            "Taller",
            "Shorter",
        ],
        titles,
    )
    d.act(c, "grid.cell.taller")
    d.pump(0.5)
    d.check("C two high", _span(d, c) == (2, 1), _span(d, c))

    # small cells: no room for the size buttons
    d.player.resize(900, 560)
    overlay = _overlay(a)
    # as the pointer coming over it shows it: one hidden by then (on a slow
    # Mac) is laid out again only once shown
    a.overlay_control.show()
    d.wait_until(
        lambda: (
            overlay.layout_shown is not OverlayLayout.FULL
            and not overlay.cell_bigger_button.isVisibleTo(overlay)
        ),
        "no size buttons",
    )
    d.shot("4_small")

    d.player.resize(WIDTH, HEIGHT)
    # as the pointer coming over it shows it
    a.overlay_control.show()
    d.wait_until(
        lambda: (
            overlay.title_bar.indexOf(overlay.cell_bigger_button) >= 0
            and overlay.cell_bigger_button.isVisibleTo(overlay)
        ),
        "back in the title",
    )

    d.check(
        "still playing, all of them",
        len(d.cells) == 3 and all(cell.is_playable for cell in d.cells),
    )
