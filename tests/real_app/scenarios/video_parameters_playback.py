"""The Video Parameters window's Playback tab: the speed goes to the videos
picked, a slider's moves one change to undo; a chapter chosen and stepped
to is played; the loop's times typed, Set to Now and the chapter as the
loop; a list's and a live stream's own rows, Source (a list to make) and
Network Stream for the stream; the card's reset puts a new video's back;
Play/Pause; a percent and a time gone to, a jump by the long seek step, the
next file of the folder, and a list made of it."""

from gridplayer.params.static import FolderKinds, ListEndAction, VideoEndAction
from tests.real_app.support.parameters_window import open_parameters

SETTINGS = {
    "video_defaults/cell_view_mode": "fit",
    # the feature's folder has one video, and sound beside it to step to
    "video_defaults/folder_kinds": FolderKinds.EVERYTHING,
}


def _type(box, text: str):
    box.setFocus()
    box.setText(text)
    box.setModified(True)
    box.returnPressed.emit()


def scenario(d):
    live = d.serve_live(d.media.hls / "v0")
    d.open(d.media.feature, d.media.list_m3u, live.url)
    d.wait_until(
        lambda: len(d.cells) == 3 and all(c.is_playable for c in d.cells),
        "the videos are open",
    )
    feature = d.cell("feature.mkv")
    listed = next(c for c in d.cells if c.media_list is not None)
    stream = d.cell("live.m3u8")
    d.wait_until(lambda: len(feature.chapters.all) == 4, "four chapters")
    d.check("it's live", stream.is_live)

    window = open_parameters(d, feature, "jump")
    page = window.playback_page

    d.check("the Playback tab first", window.tabs.current_index() == 0)
    d.check("no Network Stream card for a file", page.stream_card.isHidden())
    box = page.chapter_box
    names = [box.itemText(i) for i in range(box.count())]
    d.check(
        "its chapters", names == ["Intro", "Part One", "Part Two", "Credits"], names
    )

    box.activated.emit(2)
    d.wait_until(lambda: feature.chapters.playing == 2, "Part Two playing")
    page.chapter_back.click()
    d.wait_until(lambda: feature.chapters.playing == 1, "back to Part One")
    # the window sees it at its next look, every 250 ms
    d.wait_until(lambda: box.currentText() == "Part One", "the window shows it")
    d.stays(
        "shown as playing",
        lambda: box.currentText() == "Part One",
        0.5,
        lambda: box.currentText(),
    )

    for speed in (125, 150, 175):
        page.speed_slider._set_by_viewer(speed)
    d.check_soon(
        "the speed",
        lambda: feature.video_params.rate == 1.75,
        lambda: feature.video_params.rate,
    )
    params = feature.video_params
    window.undo_button.click()
    d.check_soon(
        "the slider's moves one change", lambda: params.rate == 1.0, lambda: params.rate
    )

    _type(page.loop_start_box, "0:20")
    _type(page.loop_end_box, "0:40")
    d.check_soon(
        "the loop typed",
        lambda: (params.loop_start, params.loop_end) == (20_000, 40_000),
        lambda: (params.loop_start, params.loop_end),
    )
    page.loop_start_clear.click()
    page.loop_chapter_button.click()
    d.check_soon(
        "the chapter as the loop",
        lambda: (params.loop_start, params.loop_end) == (15_000, 30_000),
        lambda: (params.loop_start, params.loop_end),
    )
    page.end_box.activated.emit(page.end_box._keys.index(VideoEndAction.STOP))
    d.pump(0.5)
    d.shot("playback-file", window)

    window.card_resets["loop"].click()
    d.check_soon(
        "the loop reset",
        lambda: (params.loop_start, params.loop_end) == (None, None),
        lambda: (params.loop_start, params.loop_end),
    )

    window.map_clicked.emit(listed.video_id, False)
    d.check_soon("the list's rows", lambda: not page.list_end_box.isHidden())
    d.check_soon(
        "its place",
        lambda: page.list_place.text() == "1/3",
        lambda: page.list_place.text(),
    )
    page.list_end_box.activated.emit(page.list_end_box._keys.index(ListEndAction.STOP))
    d.check_soon(
        "its end",
        lambda: listed.video_params.list_end_action == ListEndAction.STOP,
        lambda: listed.video_params.list_end_action,
    )
    d.shot("playback-list", window)
    window.show_card("source")
    d.pump(0.5)
    d.shot("playback-list-source", window)

    window.map_clicked.emit(stream.video_id, False)
    d.check_soon(
        "Source and Network Stream for a live stream",
        lambda: (
            [
                card.isHidden()
                for card in (
                    page.jump_card,
                    page.speed_card,
                    page.loop_card,
                    page.source_card,
                    page.stream_card,
                )
            ]
            == [True, True, True, False, False]
        ),
    )
    d.stays("its list to make", lambda: page.make_list_button.isEnabled(), 0.5)
    page.reload_check.click()
    d.check_soon(
        "an auto reload",
        lambda: stream.video_params.auto_reload_timer_min > 0,
        lambda: stream.video_params.auto_reload_timer_min,
    )
    d.shot("playback-live", window)

    window.pick_all_asked.emit()
    d.pump(0.5)
    page.speed_slider._set_by_viewer(200)
    d.check_soon(
        "the speed to all but the live one",
        lambda: (
            [c.video_params.rate for c in (feature, listed, stream)] == [2.0, 2.0, 1.0]
        ),
        lambda: [c.video_params.rate for c in (feature, listed, stream)],
    )
    d.shot("playback-all", window)

    # a jump by the long step, and the next file of its folder
    window.map_clicked.emit(feature.video_id, False)
    d.pump(0.5)
    d.shot("playback-jumps", window)
    was_paused = feature.video_params.is_paused
    page.play_pause_button.click()
    d.wait_until(lambda: feature.video_params.is_paused != was_paused, "Play/Pause")
    window.show_card("jump")
    d.pump(0.5)
    d.shot("playback-paused", window)
    page.play_pause_button.click()
    d.wait_until(lambda: feature.video_params.is_paused == was_paused, "and back")
    page.go_to_box.setText("50%")
    page.go_to_box.returnPressed.emit()
    half_ms = feature.video_driver.length // 2
    d.wait_until(lambda: abs(feature.time - half_ms) < 2_000, "gone to the middle")
    page.go_to_box.setText("0:05")
    page.go_to_box.returnPressed.emit()
    d.wait_until(lambda: abs(feature.time - 5_000) < 2_000, "gone to 0:05")
    start_ms = feature.time
    page.seek_buttons["long", 1].click()
    d.wait_until(lambda: feature.time > start_ms + 10_000, "jumped on")
    uri = feature.video_params.uri
    page.file_on.click()
    d.wait_until(lambda: feature.video_params.uri != uri, "the next file")

    # the cell, playing one video, made to play a list of it: asked over the
    # window
    def make_it(dialog):
        d.check("asked over the window", dialog.parent() is window)
        dialog.accept()

    d.through_modal(page.make_list_button.click, "playback-make-list", make_it)
    d.wait_until(lambda: feature.media_list is not None, "a list made")
    d.check_soon("its rows now a list's", lambda: page.make_list_button.isHidden())
