"""The Video Parameters window: opened for the video under the mouse, its
cells numbered and the one picked ringed while it is open; a slider changes
the videos picked alone, Shift-click picks more, an effect switched on goes
to all of them, Apply to All gives every video the picture, Reset takes it
back. Closed, the marks go, and a cell's picture changed is marked only
with its controls; and the actions step the picture a cell at a time."""

from gridplayer.models.video_picture import VideoPicture

SETTINGS = {"video_defaults/cell_view_mode": "fit"}


def scenario(d):
    d.open(*d.media.clips)
    d.wait_until(
        lambda: len(d.cells) == 3 and all(c.is_playable for c in d.cells),
        "the videos are open",
    )
    a, b, c = d.cells

    manager = d.player._managers_inst["video_parameters"]

    d.act(b, "picture.parameters")
    window = manager._window
    d.wait_until(window.isVisible, "the window is open")

    d.check("for the video it was opened on", manager._picked == [b.video_id])
    d.check(
        "the cells numbered, that one ringed",
        [(x.marks.number, x.marks.is_picked) for x in d.cells]
        == [(1, False), (2, True), (3, False)],
        [(x.marks.number, x.marks.is_picked) for x in d.cells],
    )

    window.sliders["brightness"]._set_by_viewer(30)
    d.check_soon(
        "a slider changes the one picked alone",
        lambda: [x.video_params.picture.brightness for x in d.cells] == [0, 30, 0],
        lambda: [x.video_params.picture for x in d.cells],
    )

    window.map_clicked.emit(c.video_id, True)
    d.check_soon(
        "Shift-click picks one more",
        lambda: manager._picked == [b.video_id, c.video_id],
    )
    d.check_soon("their values differ", lambda: window.sliders["brightness"].is_mixed)

    window.sliders["contrast"]._set_by_viewer(-20)
    d.check_soon(
        "both get it",
        lambda: [x.video_params.picture.contrast for x in d.cells] == [0, -20, -20],
    )

    window.switches["invert"].click()
    d.check_soon(
        "an effect switched on for both",
        lambda: [x.video_params.picture.invert for x in d.cells] == [False, True, True],
    )
    window.switches["invert"].click()

    window.map_clicked.emit(b.video_id, False)
    d.pump(0.3)
    window.apply_card.give()
    d.check_soon(
        "every video has its picture",
        lambda: all(
            x.video_params.picture == VideoPicture(brightness=30, contrast=-20)
            for x in d.cells
        ),
        lambda: [x.video_params.picture for x in d.cells],
    )

    window.pick_all_asked.emit()
    d.pump(0.3)
    window.card_resets["adjust"].click()
    d.check_soon(
        "reset, as they were",
        lambda: not any(x.video_params.picture.is_changed for x in d.cells),
    )

    window.close()
    d.check_soon(
        "closed, the cells are marked no more",
        lambda: all(x.marks.number is None and not x.marks.is_picked for x in d.cells),
    )

    d.act(a, "picture.brightness.up")
    d.act(a, "picture.contrast.down")
    d.check(
        "a step at a time",
        a.video_params.picture.brightness > 0 and a.video_params.picture.contrast < 0,
        a.video_params.picture,
    )

    d.check("with the controls, its tag marks it", a.overlay.label_cell_tag.is_changed)

    # the pointer off the videos: none active, so no border kept up either
    d.make_active(None)
    for x in d.cells:
        x.is_active = False
        x.overlay_control.hide()
    d.check_soon(
        "the window closed, no overlay is kept up for the mark",
        lambda: not any(x.overlay.is_shown for x in d.cells),
    )
