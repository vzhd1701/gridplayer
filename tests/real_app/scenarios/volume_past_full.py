"""A video's maximum volume: raised in the Video Parameters window, its
volume set past 100% and told to its player as it is; lowered again, played
at it, the video's own kept."""

SETTINGS = {
    "video_defaults/cell_view_mode": "fit",
    "video_defaults/muted": False,
}


def scenario(d):
    d.open(d.media.feature)
    d.wait_until(
        lambda: len(d.cells) == 1 and d.cells[0].is_playable, "the video is open"
    )
    (feature,) = d.cells
    d.wait_until(lambda: len(feature.audio.tracks) == 2, "its sound")
    params = feature.video_params

    manager = d.player._managers_inst["video_parameters"]
    d.act(feature, "picture.parameters")
    window = manager._window
    d.wait_until(window.isVisible, "the window is open")
    window.show_card("sound")
    d.pump(0.5)
    page = window.audio_page

    told = _told(feature)
    if told is None:
        d.note("a player in a process of its own: what it was told isn't seen")

    box = page.volume_max_box
    box.setCurrentIndex(box._keys.index(200))
    page.volume_box.setValue(150)
    d.pump(0.5)
    d.check(
        "past 100%",
        (params.volume_max, params.volume) == (200, 1.5),
        (params.volume_max, params.volume),
    )
    d.check("the slider goes to 200%", page.volume_slider._maximum == 200)
    if told is not None:
        d.wait_until(lambda: _told(feature) == 150, "told 150%")
    d.shot("1-window", window)

    bar = feature.overlay.volume_bar
    d.check("the bar three quarters up", bar.position == 0.75, bar.position)
    bar.resize(24, 120)
    d.shot("2-bar", bar)

    box.setCurrentIndex(box._keys.index(100))
    d.pump(0.5)
    d.check("its own kept", params.volume == 1.5, params.volume)
    if told is not None:
        d.wait_until(lambda: _told(feature) == 100, "played at 100%")
    d.check("the bar at the top", bar.position == 1.0, bar.position)


def _told(block):
    """The volume its player was told, in percent; None for a player in a
    process of its own."""

    frame = block.video_driver
    name = type(frame).__name__
    if name.startswith("VideoFrameMpv"):
        return round(frame.video_driver._player.mpv.volume)
    if name in ("VideoFrameVLCSWSP", "VideoFrameVLCHWSP"):
        return frame.video_driver.player._media_player.audio_get_volume()
    return None
