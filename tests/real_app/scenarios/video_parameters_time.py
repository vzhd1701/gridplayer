"""The Video Parameters window's Time rows: the time to the millisecond,
following the video and typed over to go elsewhere; clicked in and left by
Random, following again; the bar dragged; two videos, a bar for each, one
moved alone and Shift moving both."""

SETTINGS = {
    "video_defaults/cell_view_mode": "fit",
}


def scenario(d):
    d.open(d.media.feature, d.media.feature)
    d.wait_until(
        lambda: len(d.cells) == 2 and all(c.is_video_initialized for c in d.cells),
        "both loaded",
    )
    first, second = d.cells

    manager = d.player._managers_inst["video_parameters"]
    d.act(first, "picture.parameters")
    window = manager._window
    d.wait_until(window.isVisible, "the window is open")
    window.show_card("jump")
    d.pump(0.5)
    page = window.playback_page
    box = page.go_to_box

    d.check("its time", "." in box.text(), box.text())
    d.check(
        "its length", page.time_length.text().startswith("/ "), page.time_length.text()
    )

    window.activateWindow()
    box.setFocus()
    d.pump(0.3)
    box.setText("0:40.5")
    box.returnPressed.emit()
    d.wait_until(lambda: abs(first.time - 40_500) < 1_500, "gone to 0:40.5")
    d.check("still in it", box.hasFocus())

    box.setText("0:10")
    page.random_time_button.click()
    d.pump(0.6)
    d.check("let go by Random", not box.hasFocus())
    d.check("following again", box.text() != "0:10", box.text())

    page.time_slider._set_by_viewer(250)
    length = first.video_driver.length
    d.wait_until(lambda: abs(first.time - length / 4) < 2_000, "a quarter in")
    d.shot("time", window)

    window.pick_all_asked.emit()
    d.pump(0.5)
    page.each.buttons["time"].click()
    d.pump(0.5)
    panel = page.each.panels["time"]
    d.check("a bar each", len(panel.sliders) == 2)

    panel.sliders[second.video_id]._set_by_viewer(45_000)
    d.wait_until(lambda: abs(second.time - 45_000) < 2_000, "the second moved")
    d.check("the first not", abs(first.time - 45_000) > 3_000, first.time)

    before = first.time
    panel._shift(-10_000)
    d.wait_until(lambda: abs(second.time - 35_000) < 2_500, "shifted back")
    d.check("the first too", first.time < before, (before, first.time))
    d.pump(0.5)
    d.shot("time-each", window)
