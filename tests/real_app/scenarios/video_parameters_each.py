"""The Video Parameters window's sliders for each video: with three picked, a
row's button opens a slider for each; one moved changes its video alone,
Shift moves them all by the same amount, each held at its own end, and Undo
takes that back as one change. On the Zoom page, each video its own zoom,
as it plays. Tab, Space and Page Up are the window's, not the player's."""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QAbstractSpinBox, QComboBox, QLineEdit

from gridplayer.dialogs.video_parameters import PICTURE_TAB, ZOOM_TAB

SETTINGS = {"video_defaults/cell_view_mode": "fit"}


def scenario(d):
    d.open(*d.media.clips)
    d.wait_until(
        lambda: len(d.cells) == 3 and all(c.is_playable for c in d.cells),
        "the videos are open",
    )
    a, b, c = d.cells

    manager = d.player._managers_inst["video_parameters"]

    d.act(a, "Video Parameters")
    window = manager._window
    d.wait_until(window.isVisible, "the window is open")
    window.show_tab(PICTURE_TAB)
    d.pump(0.3)

    button = window.each.buttons["brightness"]
    d.check("no slider for each with one picked", not button.isVisible())

    window.pick_all_asked.emit()
    d.pump(0.3)
    d.check("its button with three picked", button.isVisible())

    button.click()
    d.pump(0.3)
    panel = window.each.panels["brightness"]
    d.check(
        "a slider for each, in the map's order",
        panel.isVisible() and list(panel.sliders) == [x.video_id for x in d.cells],
    )

    panel.boxes[b.video_id].setValue(30)
    panel.boxes[c.video_id].setValue(95)
    d.pump(0.3)
    d.check(
        "each its own",
        _brightness(d) == [0, 30, 95],
        _brightness(d),
    )

    QTest.keyClick(panel.shift_slider, Qt.Key.Key_PageUp)
    d.pump(0.3)
    d.check(
        "Shift moves them all, each held at its end",
        _brightness(d) == [10, 40, 100],
        _brightness(d),
    )
    d.check("Shift back in the middle", panel.shift_slider.value == 0)
    d.shot("each-brightness", window)

    window.undo_button.click()
    d.pump(0.3)
    d.check("Shift undone", _brightness(d) == [0, 30, 95], _brightness(d))

    window.show_tab(ZOOM_TAB)
    d.pump(0.3)
    zoom = window.zoom_page
    zoom.each.buttons["zoom"].click()
    d.pump(0.3)
    zoom.each.panels["zoom"].boxes[c.video_id].setValue(200)
    d.pump(1)

    scales = [x.video_params.scale for x in d.cells]
    d.check("a zoom of its own", scales == [1, 1, 2], scales)
    d.shot("each-zoom", window)

    # Tab goes from control to control: not the player's Next Active
    active = d.ctx.active_block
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
    d.check("and the active video stays", d.ctx.active_block is active)

    # Space presses a button: not the player's Play/Pause
    heading = window.effects_card.heading
    heading.setFocus(Qt.FocusReason.TabFocusReason)
    d.pump(0.1)
    QTest.keyClick(heading, Qt.Key.Key_Space)
    d.pump(0.3)
    d.check("Space folds a card", window.effects_card.is_folded)
    d.check(
        "and the videos play on",
        not any(x.video_params.is_paused for x in d.cells),
    )

    # Page Up steps a box: not the player's Previous File
    box = window.boxes["gamma"]
    box.setFocus(Qt.FocusReason.TabFocusReason)
    d.pump(0.1)
    uris = [x.video_params.uri for x in d.cells]
    QTest.keyClick(box.lineEdit(), Qt.Key.Key_PageUp)
    d.pump(0.5)
    d.check("Page Up steps a box", box.value() > 0, box.value())
    d.check(
        "and each video plays the file it did",
        [x.video_params.uri for x in d.cells] == uris,
    )


def _brightness(d) -> list[int]:
    return [x.video_params.picture.brightness for x in d.cells]
