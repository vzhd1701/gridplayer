"""The Video Parameters window for a video that failed to load: its cell's
gear is there and opens the window on Playback; the header says it isn't
loaded; what needs a loaded video is greyed out, Play and what a stream
does on failing are not. Picked with a loaded one, it is left out of what
only that one can take."""

SETTINGS = {
    "video_defaults/cell_view_mode": "fit",
}


def scenario(d):
    base = d.serve(d.media.folder)
    d.open(d.media.feature, f"{base}/missing.mp4")
    d.wait_until(lambda: len(d.cells) == 2, "both open")
    feature = d.cell("feature.mkv")
    failed = next(c for c in d.cells if c is not feature)
    d.wait_until(lambda: feature.is_video_initialized, "the file loaded")
    d.wait_until(lambda: failed.is_error, "the URL failed", timeout=60)

    gear = failed.overlay.parameters_button
    d.check("its gear", not gear.isHidden())

    # left on another tab, then opened by the failed one's gear
    manager = d.player._managers_inst["video_parameters"]
    d.act(feature, "Video Parameters")
    window = manager._window
    d.wait_until(window.isVisible, "the window is open")
    window.show_card("picture")
    d.pump(0.3)
    gear.clicked.emit()
    d.pump(0.5)
    page = window.playback_page

    d.check("opened on Playback", window.tabs.current_index() == 0)
    d.check(
        "its name", window.title.text().endswith("missing.mp4"), window.title.text()
    )
    d.check(
        "not loaded",
        window.detail.text() == "Video 2 · Not loaded",
        window.detail.text(),
    )
    d.check("Play still there", page.play_pause_button.isEnabled())
    d.check("no time", not page.time_slider.isEnabled())
    d.check("no time to type", not page.go_to_box.isEnabled())
    d.check("no speed", not page.speed_card.body.isEnabled())
    d.check("no loop", not page.loop_card.body.isEnabled())
    d.check("its source", page.source_card.isEnabled())
    d.shot("unloaded", window)

    window.pick_all_asked.emit()
    d.pump(0.5)
    d.check("both", window.title.text() == "2 videos", window.title.text())
    d.check(
        "one not loaded",
        window.detail.text() == "Videos 1, 2 · Not all loaded",
        window.detail.text(),
    )
    d.check("the speed for the loaded one", page.speed_card.body.isEnabled())

    page.speed_slider._set_by_viewer(150)
    d.pump(0.3)
    d.check(
        "set for the loaded one alone",
        (feature.video_params.rate, failed.video_params.rate) == (1.5, 1.0),
        (feature.video_params.rate, failed.video_params.rate),
    )
    d.shot("unloaded-with-loaded", window)
