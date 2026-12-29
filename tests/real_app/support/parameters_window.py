"""The Video Parameters window: opened, its videos picked, its boxes and sliders
used as the viewer does."""

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from gridplayer.dialogs.video_parameters_view import ChoiceBox
from tests.real_app.support.mouse import NO_KEYS, click, click_choice


def parameters_window(d):
    """The one the app has."""

    return d.managers.video_parameters._window


def open_parameters(
    d, block, card: str | None = None, action: str = "picture.parameters"
):
    """Opened on a video by an action of its menu, at that card or where it opens by
    itself."""

    d.act(block, action)
    window = parameters_window(d)
    d.wait_until(window.isVisible, "the window is open")
    if card is not None:
        window.show_card(card)
        d.pump(0.5)

    return window


# the videos picked


def picked_videos(d) -> list[str]:
    """The ids of those the window is for now."""

    return d.managers.video_parameters._picked


def pick_video(d, window, block, is_added=False) -> None:
    """Its box on the map clicked, with Shift to add it to those picked."""

    cell_map = window.map
    box = next(box for box in cell_map._boxes if box.video_id == block.video_id)
    keys = Qt.KeyboardModifier.ShiftModifier if is_added else NO_KEYS
    click(d, cell_map, cell_map._box_rect(box).center().toPoint(), keys)


def pick_all(d, window) -> None:
    click(d, window.pick_all_button)


def states_on_map(window) -> dict[str, str]:
    """The videos drawn as failed or loading, by id."""

    return window.map._states


# what is set for them


def choices(box) -> list:
    """The keys of a list's choices, in the order they are listed."""

    return list(box._keys)


def choose(d, box, key) -> None:
    """The choice with this key picked with the mouse: from a list, opened for it,
    or in a row of buttons."""

    if isinstance(box, ChoiceBox):
        _choose_from_list(d, box, choices(box).index(key))
        return

    click_choice(d, box, key)


def _choose_from_list(d, box, index: int) -> None:
    if not box.isEnabled() or not box.isVisible():
        d.fail(f"can't open the list {box.accessibleName()!r}: greyed out or hidden")
        return

    # not by a click: a second one that soon after is taken for its double click
    box.showPopup()
    d.wait_until(box.view().isVisible, f"{box.accessibleName()!r} is open", timeout=5)

    item = box.model().index(index, box.modelColumn(), box.rootModelIndex())
    box.view().scrollTo(item)
    d.pump(0.05)
    click(d, box.view().viewport(), box.view().visualRect(item).center())


def type_in(d, box, text: str) -> None:
    """Typed over what is in the box, and Enter."""

    if not box.isEnabled() or not box.isVisible():
        d.fail(f"can't type {text!r}: the box is greyed out or hidden")
        return

    box.setFocus()
    box.selectAll()
    QTest.keyClicks(box, text)
    QTest.keyClick(box, Qt.Key.Key_Return)
    d.pump(0.05)


def slide(slider, value: int) -> None:
    """The slider moved there by the viewer, to a value a drag might not hit."""

    slider._set_by_viewer(value)


def shift_all(panel, by: int) -> None:
    """Shift, over the sliders for each video: all of them moved by so much."""

    panel._shift(by)


def slider_end(slider) -> int:
    """The highest value it goes to."""

    return slider._maximum


def equalizer_slider(page, name: str):
    """A band's, on the Audio page."""

    return page.eq_bands._sliders[name]


def pick_color(picker, color) -> None:
    """The colour taken, as from the picker's popup."""

    picker._take(color)
