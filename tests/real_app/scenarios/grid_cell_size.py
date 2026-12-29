"""A cell's size from the video itself, in a Fixed Grid: the buttons in its
overlay's title bar make it a step bigger and smaller, and the third picks
its size from a small grid, as a table's is picked; a click outside that
only closes it. In an Auto grid the
buttons are not there. The video's menu has the sizes in Cell Size.
A step there is no room for is greyed. A cell too small for its
overlay's full layout has no size buttons.
"""

from PyQt6.QtCore import QPoint
from PyQt6.QtWidgets import QApplication

from gridplayer.params.menu import SECTIONS
from gridplayer.params.static import GridMode
from gridplayer.widgets.grid_span_picker import CELL, GAP, PADDING, GridSpanPicker
from gridplayer.widgets.video_overlay import OverlayLayout
from tests.real_app.support.cells import click_overlay, open_videos
from tests.real_app.support.mouse import click, mouse_on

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
    a, b, c = open_videos(d, *d.media.clips, size=(WIDTH, HEIGHT))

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

    d.stays(
        "the buttons there",
        lambda: overlay.cell_bigger_button.isVisibleTo(overlay),
        0.5,
    )
    d.check("and the picker's", overlay.cell_size_button.isVisibleTo(overlay))

    # a step bigger, from its own button
    click_overlay(d, a, "cell_bigger_button")
    d.check_soon("A two by two", lambda: _span(d, a) == (2, 2), lambda: _span(d, a))
    d.shot("1_bigger")

    # and smaller again, the pointer on it: greyed at once, not once the
    # grid settles
    button = overlay.cell_smaller_button
    # no wait after it: at once is what this is about
    click_overlay(d, a, "cell_smaller_button")
    d.check("A one cell again", _span(d, a) == (1, 1), _span(d, a))
    d.check("its Smaller greyed at once", not button.is_available)
    d.check("its Bigger not", overlay.cell_bigger_button.is_available)

    # B three wide, picked
    overlay = _overlay(b)
    click_overlay(d, b, "cell_size_button")
    d.wait_until(lambda: _picker() is not None, "the picker shown", timeout=5)
    picker = _picker()
    d.check("of the grid's size", (picker._rows, picker._cols) == (3, 3))
    d.check("its button lit", overlay.cell_size_button.is_down)
    d.shot("2_picker", widget=picker)

    # pressed outside, over A's Bigger, where it would show. A desktop may hand the
    # press on to what is under it once the picker is gone, which offscreen never
    # comes: pressed once more for it
    a.overlay_control.show()
    d.pump(0.05)
    under = a.overlay.cell_bigger_button
    at = under.mapTo(d.player, under.rect().center())
    mouse_on(d, d.player, "press", at)
    d.check("closed by a click outside", _picker() is None)
    mouse_on(d, d.player, "press", at)
    mouse_on(d, d.player, "release", at)
    d.stays(
        "a click outside only closes it",
        lambda: _span(d, a) == (1, 1),
        0.5,
        lambda: _span(d, a),
    )
    click_overlay(d, b, "cell_size_button")
    d.wait_until(lambda: _picker() is not None, "the picker again", timeout=5)
    picker = _picker()

    at = QPoint(PADDING + 2 * (CELL + GAP) + CELL // 2, PADDING + CELL // 2)
    mouse_on(d, picker, "hover", at)
    d.check("three by one shown", picker._pick == (1, 3), picker._pick)
    click(d, picker, at)
    d.check_soon("B three wide", lambda: _span(d, b) == (1, 3), lambda: _span(d, b))
    d.check_soon("the picker gone", lambda: _picker() is None)
    d.check_soon(
        "its button no longer lit", lambda: not overlay.cell_size_button.is_down
    )

    # back to one cell, from its menu
    d.act(b, "grid.reset_cell_size")
    d.check_soon("B one cell", lambda: _span(d, b) == (1, 1), lambda: _span(d, b))
    d.act(b, "grid.undo")
    d.check_soon(
        "B three wide again", lambda: _span(d, b) == (1, 3), lambda: _span(d, b)
    )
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
    d.check_soon("C two high", lambda: _span(d, c) == (2, 1), lambda: _span(d, c))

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
