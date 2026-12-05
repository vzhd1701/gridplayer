"""The Video Parameters window's Subtitles tab: the track picked there is the
one shown, a file found beside the video too; the delay goes to the video, a
slider's moves one change to undo, and its reset puts it back; with
two picked, Off turns both off; one with no subtitles of its own has its
delay greyed out."""

SETTINGS = {
    "video_defaults/cell_view_mode": "fit",
    "video_defaults/external_subtitle_autodiscover": True,
}


def scenario(d):
    d.open(d.media.feature, d.media.clips[0])
    d.wait_until(
        lambda: len(d.cells) == 2 and all(c.is_playable for c in d.cells),
        "the videos are open",
    )
    feature, clip = d.cells
    d.wait_until(lambda: len(feature.subtitles.tracks) >= 2, "two subtitle tracks")

    manager = d.player._managers_inst["video_parameters"]
    d.act(feature, "Video Parameters")
    window = manager._window
    d.wait_until(window.isVisible, "the window is open")
    window.show_card("subtitle_track")
    d.pump(0.5)
    page = window.subtitles_page
    tracks = page.track_box

    names = [tracks.itemText(i) for i in range(tracks.count())]
    keys = list(tracks._keys)
    files = [key for key in keys if key[0] == "file"]
    d.check(
        "its tracks and the file beside it",
        names[0] == "Off"
        and any(name.startswith("Preferred") for name in names)
        and any(name.startswith("English") for name in names)
        and any(name.startswith("French") for name in names)
        and len(files) == 1
        and files[0][1].endswith("feature.de.srt"),
        names,
    )
    d.shot("subtitles-one", window)

    def language():
        showing = feature.subtitles.track_showing
        track = feature.subtitles.tracks.get(showing)
        return None if track is None else track.language

    french = next(
        key
        for key, name in zip(keys, names, strict=True)
        if key[0] == "track" and name.startswith("French")
    )
    tracks.activated.emit(keys.index(french))
    d.wait_until(lambda: language() == "fre", "French shows")
    d.pump(0.5)
    d.check("shown as picked", tracks.currentText().startswith("French"))

    tracks.activated.emit(tracks._keys.index(files[0]))
    d.wait_until(
        lambda: feature.subtitles.track_showing in feature.subtitles.external_track_ids,
        "the German file shows",
    )

    for delay in (300, 600, 900):
        page.delay_slider._set_by_viewer(delay)
    d.pump(0.3)
    params = feature.video_params
    d.check("the delay", params.subtitle_delay_ms == 900, params.subtitle_delay_ms)

    window.undo_button.click()
    d.pump(0.3)
    d.check("the slider's moves one change", params.subtitle_delay_ms == 0)

    page.delay_box.setValue(-1500)
    d.pump(0.3)
    reset = page.delay_reset
    d.check("a reset to use", reset.isEnabled())
    reset.click()
    d.pump(0.3)
    d.check("on time again", params.subtitle_delay_ms == 0, params.subtitle_delay_ms)

    window.pick_all_asked.emit()
    d.pump(0.5)
    shared = [tracks.itemText(i) for i in range(tracks.count())]
    d.check("the choices both have", shared[:1] == ["Off"], shared)
    tracks.activated.emit(0)
    d.wait_until(lambda: feature.subtitles.track_showing == -1, "none on the feature")
    d.check(
        "both off",
        all(
            type(cell.video_params.subtitle_selection).__name__ == "SubtitleDisabled"
            for cell in (feature, clip)
        ),
    )
    d.shot("subtitles-two", window)

    manager._picked = [clip.video_id]
    manager._refresh()
    d.pump(0.5)
    d.check("a clip with none: no delay", not page.delay_card.body.isEnabled())
    d.check("and a line why", page.no_subtitles_note.isVisible())
