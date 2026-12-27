"""Playing a file: pause, seek, the loop, sound, zoom and a screenshot, and
the same commands sent to every cell at once."""


def scenario(d):
    clip, other = d.media.clips[0], d.media.clips[1]
    d.open(clip, other)
    a = d.wait_for_cell("a.mp4")
    b = d.wait_for_cell("b.mp4")

    d.act(a, "playback.play_pause")
    d.wait_until(lambda: a.video_params.is_paused, "a is paused")
    d.check("b plays on", not b.video_params.is_paused)
    d.act(a, "playback.play_pause")
    d.wait_until(lambda: not a.video_params.is_paused, "a plays again")

    d.act(a, "seek.to_percent.50")
    d.wait_until(lambda: 9_500 <= a.time <= 12_500, "a is halfway")

    d.act(a, "loop.set_start")
    start = a.loop.start
    d.check("the loop starts where it was set", 9_500 <= start <= 12_500, start)
    d.wait(1)
    d.act(a, "loop.set_end")
    d.check("the loop ends after it starts", a.loop.end > start, a.loop.end)
    d.note("a with a loop", a)
    d.act(a, "loop.reset")
    d.check("the loop is reset", a.loop.start == 0, (a.loop.start, a.loop.end))

    volume = a.video_params.volume
    d.act(a, "audio.volume.down")
    d.check("quieter", a.video_params.volume < volume, a.video_params.volume)
    muted = a.video_params.is_muted
    d.act(a, "audio.mute_unmute")
    d.check("mute toggled", a.video_params.is_muted is not muted)
    d.act(a, "audio.mute_unmute")
    d.check("mute toggled back", a.video_params.is_muted is muted)

    d.act(a, "view.zoom.in")
    d.check("zoomed in", a.video_params.scale > 1, a.video_params.scale)
    d.shot("zoomed")
    d.act(a, "view.zoom.reset")
    d.check("zoom reset", a.video_params.scale == 1, a.video_params.scale)

    d.act(a, "video.screenshot")
    saved = d.out / "screenshots"
    d.wait_until(lambda: any(saved.glob("a_*")), "the screenshot is saved")

    d.run(a, "video_blocks.do", "view.scale_increase")
    d.check("all zoomed", all(c.video_params.scale > 1 for c in d.cells))
    d.run(a, "video_blocks.do", "view.scale_reset")
    d.run(a, "video_blocks.do", "audio.set_muted", True)
    d.check("all muted", all(c.video_params.is_muted for c in d.cells))

    d.note("end")
    d.shot("end")
