"""Audio and subtitle tracks: the file's own, files found beside it, and
their delays."""


def scenario(d):
    d.open(d.media.feature)
    b = d.wait_for_cell("feature.mkv")

    audio(d, b)
    subtitles(d, b)

    d.note("end", b)


def audio(d, b):
    def audio_language():
        return b.audio.tracks[b.audio.track_playing].language

    d.menu(b, "active_block.audio_track_menu")
    d.choose(b, "active_block.audio_track_menu", "Spanish")
    d.wait_until(lambda: audio_language() == "spa", "Spanish plays")

    d.choose(b, "active_block.audio_track_menu", "Detect Audio Files")
    d.wait_until(lambda: b.audio.discovered_files, "the commentary is found")
    # Attached within a moment of the switch above, under load VLC now and
    # then never plays it; nobody clicks that fast
    d.wait(1)
    d.choose(b, "active_block.audio_track_menu", "feature.commentary.m4a")
    d.wait_until(
        lambda: b.video_params.external_audio and b.audio.track_playing not in (1, 2),
        "the commentary plays",
    )

    d.act(b, "audio.delay.later")
    d.check("audio later", b.video_params.audio_delay_ms > 0)
    d.act(b, "audio.delay.reset")
    d.check("audio on time", b.video_params.audio_delay_ms == 0)

    d.choose(b, "active_block.audio_track_menu", "English")
    d.wait_until(lambda: audio_language() == "eng", "English plays")
    # it moves the video on a track change; see external_audio_jump
    at = b.time
    d.choose(b, "active_block.audio_track_menu", "Remove External Audio")
    d.wait_until(lambda: not b.video_params.external_audio, "the commentary is gone")
    # which takes a reload, back to where it was
    d.wait_until(lambda: b.is_playable and b.time >= at, "it plays on after the reload")


def subtitles(d, b):
    def subtitle_language():
        return b.subtitles.tracks[b.subtitles.track_showing].language

    d.wait(3)
    before = b.time
    d.choose(b, "active_block.subtitle_track_menu", "French")
    d.wait_until(lambda: subtitle_language() == "fre", "French shows")
    # VLC's clock steps back a little on a track change
    d.check("it plays on from where it was", b.time > before - 500, (before, b.time))

    d.act(b, "subtitles.delay.later")
    d.check("subtitles later", b.video_params.subtitle_delay_ms > 0)
    d.act(b, "subtitles.delay.reset")
    d.check("subtitles on time", b.video_params.subtitle_delay_ms == 0)

    d.choose(b, "active_block.subtitle_track_menu", "Detect Subtitle Files")
    d.wait_until(lambda: b.subtitles.discovered_files, "German is found")
    d.choose(b, "active_block.subtitle_track_menu", "German")
    d.wait_until(
        lambda: b.subtitles.track_showing in b.subtitles.external_track_ids,
        "the German file shows",
    )
    d.wait(1)
    d.shot("german_subtitles")

    d.choose(b, "active_block.subtitle_track_menu", "Off")
    d.wait_until(lambda: b.subtitles.track_showing == -1, "no subtitles")
    d.choose(b, "active_block.subtitle_track_menu", "Remove External Subtitles")
    # found beside it still, and offered again, but no longer attached
    d.wait_until(lambda: not b.video_params.external_subtitles, "German is detached")
