"""The Video Parameters window for a video that failed to load: its cell's
Parameters button is there and opens the window on Playback; the head
says it failed, and its box is hatched; what needs a loaded video is
greyed out, Play and what a stream does on failing are not. Picked with a
loaded one, it is left out of what only that one can take."""

from tests.real_app.support.cells import click_overlay
from tests.real_app.support.parameters_window import (
    open_parameters,
    pick_all,
    slide,
    states_on_map,
)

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
    window = open_parameters(d, feature, "picture")
    click_overlay(d, failed, "parameters_button")
    page = window.playback_page

    d.check_soon("opened on Playback", lambda: window.tabs.current_index() == 0)
    d.check_soon(
        "its name",
        lambda: window.title.text().endswith("missing.mp4"),
        lambda: window.title.text(),
    )
    d.check_soon(
        "its number",
        lambda: window.detail.text() == "Cell 2",
        lambda: window.detail.text(),
    )
    d.check_soon(
        "failed",
        lambda: window.state_line.text() == "Failed",
        lambda: window.state_line.text(),
    )
    d.stays(
        "its box hatched",
        lambda: states_on_map(window) == {failed.video_id: "failed"},
        0.5,
    )
    d.check("Play still there", page.play_pause_button.isEnabled())
    d.check_soon("no time", lambda: not page.time_slider.isEnabled())
    d.check_soon("no time to type", lambda: not page.go_to_box.isEnabled())
    d.check_soon("no speed", lambda: not page.speed_card.body.isEnabled())
    d.check_soon("no loop", lambda: not page.loop_card.body.isEnabled())
    d.check("its source", page.source_card.isEnabled())
    d.shot("unloaded", window)

    pick_all(d, window)
    d.check_soon(
        "both", lambda: window.title.text() == "2 cells", lambda: window.title.text()
    )
    d.check_soon(
        "one failed",
        lambda: "1 failed" in window.state_line.text().split(" · "),
        lambda: window.state_line.text(),
    )
    d.check_soon(
        "the speed for the loaded one", lambda: page.speed_card.body.isEnabled()
    )

    slide(page.speed_slider, 150)
    d.check_soon(
        "set for the loaded one alone",
        lambda: (feature.video_params.rate, failed.video_params.rate) == (1.5, 1.0),
        lambda: (feature.video_params.rate, failed.video_params.rate),
    )
    d.shot("unloaded-with-loaded", window)
