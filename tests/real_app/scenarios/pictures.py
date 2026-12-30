"""Pictures among videos in a folder: which files Next goes to, a still's
time on show (Loop going on from it all the same), Play/Pause only where
there is a time to pause, a picture drawn pixelated and inverted, an animated
GIF played as a video, a short video's bar by the tenth, and the folder
dropped."""

import re

from gridplayer.params.static import FolderKinds, PictureScaling, VideoEndAction

SETTINGS = {
    "video_defaults/end_action": VideoEndAction.LOOP_FILE,
    # shown for good, until given a time
    "video_defaults/picture_time": 0,
}


def scenario(d):
    folder = d.media.pictures

    d.open(folder / "1 clip.mp4")
    b = d.wait_for_cell("1 clip.mp4")

    # 5 s long: its bar moves between the player's reports, 5 a second at most,
    # by the tenth
    d.wait_until(lambda: b.time > 0, "the clip plays")
    shown = []
    b.time_shown_change.connect(lambda time_ms, length: shown.append(time_ms))
    d.pump(1)
    d.check("its bar moves often", len(shown) >= 8, len(shown))
    label = b.overlay.label_progress.text
    d.check(
        "by the tenth", re.fullmatch(r"0:0\d\.\d / 0:05\.\d", label) is not None, label
    )

    def at(name, timeout=20):
        return d.wait_until(
            lambda: b.video_params.uri.name == name and b.is_video_initialized,
            f"at {name}",
            timeout=timeout,
        )

    # the same kind: past the still, the GIF and the song
    d.act(b, "navigation.next_file")
    at("4 clip.mp4")

    d.act(b, "navigation.folder_files.everything")
    d.check("everything", b.video_params.folder_kinds == FolderKinds.EVERYTHING)
    d.act(b, "navigation.next_file")
    at("5 tone.m4a")
    d.act(b, "navigation.next_file")
    at("1 clip.mp4")
    d.act(b, "navigation.next_file")
    at("2 still.jpg")

    d.check("a still", b.is_still)
    d.check("drawn by Qt", b.is_picture)
    b.seek.by(500)
    d.check("nothing to seek in", b.time == 0, b.time)
    # shown for good: nothing counting down in place of the time, nothing
    # to pause
    d.check("no time shown", b.overlay._still_txt == "", b.overlay._still_txt)
    d.check("no Play/Pause", not b.is_pausable)
    d.check(
        "none on the bar",
        not b.overlay._wanted[b.overlay.play_pause_button],
    )
    d.shot("still")

    # drawn bigger pixel by pixel
    d.act(b, "view.scaling.pixelated")
    d.check(
        "pixelated",
        b.video_params.picture_scaling is PictureScaling.PIXELATED
        and not b.video_driver.video_surface.is_smooth,
    )
    for _ in range(6):
        d.act(b, "view.zoom.in")
    d.pump(0.5)
    d.shot("still-pixelated")
    d.act(b, "view.zoom.reset")
    d.act(b, "view.scaling.smooth")

    # its picture changed as a video's is: by Qt, not a player
    def middle():
        image = b.video_driver.video_surface.frame_image()
        colour = image.pixelColor(image.width() // 2, image.height() // 2)
        return colour.red(), colour.green(), colour.blue()

    plain = middle()
    d.act(b, "picture.effect.invert")
    d.wait_until(
        lambda: all(
            abs(a + c - 255) <= 2 for a, c in zip(plain, middle(), strict=True)
        ),
        "inverted",
    )
    d.shot("still-inverted")
    d.act(b, "picture.reset")
    d.wait_until(lambda: middle() == plain, "as it was")

    # given a time, looped: on to the next file all the same
    b.still.set_time(1)
    d.wait_until(
        lambda: b.overlay._still_txt == "Next in 1 s", "counting down", timeout=5
    )
    d.check("Play/Pause", b.is_pausable)
    at("3 anim.gif", timeout=5)
    d.check("an animation is no still", not b.is_still)
    d.check("it has a length", b.video_driver.length == 1000, b.video_driver.length)
    d.wait_until(lambda: b.time > 0, "it plays", timeout=5)
    d.shot("animation")
    # and the GIF on once it played
    d.act(b, "playback.when_finished.next_file")
    at("4 clip.mp4", timeout=5)
    d.act(b, "playback.when_finished.loop_file")
    b.still.set_time(0)

    # the same kind, from a picture: the pictures alone
    d.act(b, "navigation.previous_file")
    at("3 anim.gif")
    d.act(b, "navigation.folder_files.same_kind")
    d.act(b, "navigation.previous_file")
    at("2 still.jpg")
    d.act(b, "navigation.previous_file")
    at("3 anim.gif")

    # the folder itself is a list of all of it: of the same kind is of a
    # file playing, and a folder has none
    d.open(folder)
    d.wait_until(lambda: len(d.cells) == 2, "the folder's cell")
    listed = d.cells[1]
    d.wait_until(lambda: listed.media_list is not None, "its list")
    names = [item.uri.name for item in listed.media_list.items]
    d.check(
        "all of it",
        names
        == ["1 clip.mp4", "2 still.jpg", "3 anim.gif", "4 clip.mp4", "5 tone.m4a"],
        names,
    )
