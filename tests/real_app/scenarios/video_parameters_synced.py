"""The Video Parameters window with everything synced (the Sync menu's
Seek, Play/Pause, Speed and Zoom and Position): the cards say so and give
no video its own; a step of two picked videos made once, all of them landing
where one step takes them; a zoom followed by the videos not picked, and
undone for them all. The cards' headings have the Sync menu's switches:
Seek's settings in its dropdown, and Speed turned off with a click, the
videos' own speeds back."""

from gridplayer.params.static import SeekSyncMode

SETTINGS = {
    "playlist/rate_sync": True,
    "playlist/seek_sync_mode": SeekSyncMode.TIMECODE,
    "playlist/pause_sync": True,
    "playlist/view_sync": True,
}


def scenario(d):
    d.open(d.media.feature, *d.media.clips[:2])
    d.wait_until(
        lambda: len(d.cells) == 3 and all(c.is_playable for c in d.cells),
        "three playing",
    )
    cells = list(d.cells)
    manager = d.player._managers_inst["video_parameters"]
    d.act(cells[0], "picture.parameters")
    window = manager._window
    d.wait_until(window.isVisible, "the window is open")
    window.map_clicked.emit(cells[1].video_id, True)
    d.pump(0.3)

    page = window.playback_page
    window.show_card("jump")
    d.stays(
        "the Jump card says it",
        lambda: page.seek_sync.is_on and page.pause_sync.is_on,
        0.3,
        lambda: page.seek_sync.toolTip(),
    )
    d.shot("synced-jump", window)

    page.play_pause_button.click()
    d.wait_until(lambda: all(c.video_params.is_paused for c in cells), "all paused")

    page.go_to_box.setText("0:05")
    page.go_to_box.returnPressed.emit()
    d.wait_until(lambda: all(abs(c.time - 5_000) < 600 for c in cells), "all at 0:05")

    # two picked: one step, not one for each
    page.seek_buttons["short", 1].click()
    d.wait_until(lambda: all(abs(c.time - 10_000) < 600 for c in cells), "all at 0:10")
    d.stays(
        "still at 0:10",
        lambda: all(abs(c.time - 10_000) < 600 for c in cells),
        1.0,
        lambda: [c.time for c in cells],
    )

    window.show_card("speed")
    d.stays("the Speed card says it", lambda: page.speed_sync.is_on, 0.3)
    d.check("no speed of its own", not page.each.buttons["rate"].isEnabled())

    window.show_card("zoom")
    d.stays("the Zoom card says it", lambda: window.zoom_page.sync_chip.is_on, 0.3)
    zoom = window.zoom_page
    d.check("no zoom of its own", not zoom.each.buttons["zoom"].isEnabled())

    zoom.zoom_slider._set_by_viewer(150)
    d.wait_until(lambda: all(c.video_params.scale > 1.0 for c in cells), "all zoomed")
    d.shot("synced-zoom", window)

    window.undo_button.click()
    d.wait_until(
        lambda: all(c.video_params.scale == 1.0 for c in cells), "all zoomed back"
    )

    window.show_card("jump")
    d.pump(0.3)
    chip = page.seek_sync
    menu = chip.menu()
    menu.popup(chip.mapToGlobal(chip.rect().bottomLeft()))
    d.wait_until(menu.isVisible, "Seek's dropdown")
    titles = [action.text() for action in menu.actions()]
    d.check(
        "Seek's settings in it",
        titles == ["Disabled", "Sync By Percent", "Sync By Timecode"],
        titles,
    )
    d.shot("synced-seek-menu", menu)
    menu.hide()

    window.show_card("speed")
    d.pump(0.3)
    page.speed_sync.click()
    d.wait_until(lambda: not d.ask("video_blocks.is_rate_sync"), "speeds not synced")
    d.wait_until(
        lambda: not page.speed_sync.is_on and page.each.buttons["rate"].isEnabled(),
        "a speed of its own again",
    )
    d.shot("unsynced-speed", window)
