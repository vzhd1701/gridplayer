"""The Video Parameters window's sliders for each video: with three picked, a
row's button opens a slider for each; one moved changes its video alone,
Shift moves them all by the same amount, each held at its own end, and Undo
takes that back as one change. On the Zoom page, each video its own zoom,
as it plays. Tab, Space and Page Up are the window's, not the player's."""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QAbstractSpinBox, QComboBox, QLineEdit

from tests.real_app.support.parameters_window import open_parameters, pick_all

SETTINGS = {"video_defaults/cell_view_mode": "fit"}


def scenario(d):
    d.open(*d.media.clips)
    d.wait_until(
        lambda: len(d.cells) == 3 and all(c.is_playable for c in d.cells),
        "the videos are open",
    )
    a, b, c = d.cells

    window = open_parameters(d, a, "picture")

    button = window.each.buttons["brightness"]
    d.check("no slider for each with one picked", not button.isVisible())

    pick_all(d, window)
    d.check_soon("its button with three picked", lambda: button.isVisible())

    button.click()
    d.check_soon(
        "a slider for each, in the map's order",
        lambda: (
            window.each.panels["brightness"].isVisible()
            and list(window.each.panels["brightness"].sliders)
            == [x.video_id for x in d.cells]
        ),
    )
    panel = window.each.panels["brightness"]

    panel.boxes[b.video_id].setValue(30)
    panel.boxes[c.video_id].setValue(95)
    d.check_soon(
        "each its own", lambda: _brightness(d) == [0, 30, 95], lambda: _brightness(d)
    )

    QTest.keyClick(panel.shift_slider, Qt.Key.Key_PageUp)
    d.check_soon(
        "Shift moves them all, each held at its end",
        lambda: _brightness(d) == [10, 40, 100],
        lambda: _brightness(d),
    )
    d.stays("Shift back in the middle", lambda: panel.shift_slider.value == 0, 0.3)
    d.shot("each-brightness", window)

    window.undo_button.click()
    d.check_soon(
        "Shift undone", lambda: _brightness(d) == [0, 30, 95], lambda: _brightness(d)
    )

    window.show_card("zoom")
    d.pump(0.3)
    zoom = window.zoom_page
    zoom.each.buttons["zoom"].click()
    d.pump(0.3)
    zoom.each.panels["zoom"].boxes[c.video_id].setValue(200)

    d.check_soon(
        "a zoom of its own",
        lambda: [x.video_params.scale for x in d.cells] == [1, 1, 2],
        lambda: [x.video_params.scale for x in d.cells],
    )
    d.shot("each-zoom", window)

    # Tab goes from control to control: not the player's Next Active
    active = d.managers.active_block.block
    start = window.tabs.buttons[0]
    start.setFocus(Qt.FocusReason.OtherFocusReason)
    d.pump(0.1)
    QTest.keyClick(start, Qt.Key.Key_Tab)
    d.pump(0.3)
    focused = window.focusWidget()
    behavior = QGuiApplication.styleHints().tabFocusBehavior()
    if behavior == Qt.TabFocusBehavior.TabFocusAllControls:
        is_next = focused is window.pages.links[0]
    else:
        # macOS, with its Keyboard Navigation off: only to fields and lists
        is_next = isinstance(focused, (QComboBox, QAbstractSpinBox, QLineEdit))
    d.check("Tab moves to the next control", is_next, type(focused).__name__)
    d.check("and the active video stays", d.managers.active_block.block is active)

    # Space presses a button: not the player's Play/Pause
    heading = window.effects_card.heading
    heading.setFocus(Qt.FocusReason.TabFocusReason)
    d.pump(0.1)
    QTest.keyClick(heading, Qt.Key.Key_Space)
    d.check_soon("Space folds a card", lambda: window.effects_card.is_folded)
    d.stays(
        "and the videos play on",
        lambda: not any(x.video_params.is_paused for x in d.cells),
        0.3,
    )

    # Page Up steps a box: not the player's Previous File
    box = window.boxes["gamma"]
    box.setFocus(Qt.FocusReason.TabFocusReason)
    d.pump(0.1)
    uris = [x.video_params.uri for x in d.cells]
    QTest.keyClick(box.lineEdit(), Qt.Key.Key_PageUp)
    d.check_soon("Page Up steps a box", lambda: box.value() > 0, lambda: box.value())
    d.stays(
        "and each video plays the file it did",
        lambda: [x.video_params.uri for x in d.cells] == uris,
        0.5,
    )


def _brightness(d) -> list[int]:
    return [x.video_params.picture.brightness for x in d.cells]
