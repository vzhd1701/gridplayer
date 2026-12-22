"""The Video Parameters window's Audio tab: the track picked there is the one
heard, a file found beside the video too; the volume, the delay and the mode
go to the video, a slider's moves one change to undo; mute is turned on and
off, for all picked or one video's row; the card's reset puts a new video's
sound back."""

from gridplayer.params.static import AudioChannelMode

SETTINGS = {
    "video_defaults/cell_view_mode": "fit",
    "video_defaults/external_audio_autodiscover": True,
    "video_defaults/muted": False,
}


def scenario(d):
    d.open(d.media.feature, d.media.clips[0])
    d.wait_until(
        lambda: len(d.cells) == 2 and all(c.is_playable for c in d.cells),
        "the videos are open",
    )
    feature, clip = d.cells
    d.wait_until(lambda: len(feature.audio.tracks) == 2, "two audio tracks")

    manager = d.player._managers_inst["video_parameters"]
    d.act(feature, "picture.parameters")
    window = manager._window
    d.wait_until(window.isVisible, "the window is open")
    window.show_card("track")
    d.pump(0.5)
    page = window.audio_page
    tracks = page.track_box

    names = [tracks.itemText(i) for i in range(tracks.count())]
    d.check(
        "its tracks and the file beside it",
        names[:3] == ["Default", "Preferred", "Disable Audio"]
        and names[3].startswith("English")
        and names[4].startswith("Spanish")
        and names[5] == "feature.commentary.m4a",
        names,
    )
    d.shot("audio-one", window)

    spanish = tracks._keys[4]
    tracks.activated.emit(tracks._keys.index(spanish))
    d.wait_until(
        lambda: feature.audio.track_playing == spanish[1], "the Spanish track heard"
    )
    d.pump(0.5)
    d.check("shown as picked", tracks.currentIndex() == 4, tracks.currentText())

    tracks.activated.emit(5)
    d.wait_until(
        lambda: (
            feature.audio.attached_file is not None
            and feature.audio.track_playing in feature.audio.external_track_ids
        ),
        "the file beside it heard",
    )

    for volume in (90, 75, 60):
        page.volume_slider._set_by_viewer(volume)
    page.delay_box.setValue(250)
    page.mode_box.activated.emit(page.mode_box._keys.index(AudioChannelMode.MONO))
    d.pump(0.3)
    params = feature.video_params
    d.check(
        "volume, delay and mode",
        (params.volume, params.audio_delay_ms, params.audio_channel_mode)
        == (0.6, 250, AudioChannelMode.MONO),
        (params.volume, params.audio_delay_ms, params.audio_channel_mode),
    )

    for _ in range(2):
        window.undo_button.click()
    d.pump(0.3)
    d.check(
        "the mode and the delay undone, the volume kept",
        (params.volume, params.audio_delay_ms, params.audio_channel_mode)
        == (0.6, 0, AudioChannelMode.UNSET),
        (params.volume, params.audio_delay_ms, params.audio_channel_mode),
    )
    window.undo_button.click()
    d.pump(0.3)
    d.check("the slider's moves one change", params.volume == 1.0, params.volume)

    window.pick_all_asked.emit()
    d.pump(0.5)
    d.check("no track to choose with two", not tracks.isEnabled())

    page.mute_button.click()
    d.pump(0.3)
    d.check("both muted", params.is_muted and clip.video_params.is_muted)

    window.each.buttons["volume"].click()
    d.pump(0.5)
    panel = window.each.panels["volume"]
    panel.toggles[feature.video_id].click()
    panel.boxes[clip.video_id].setValue(40)
    d.pump(0.3)
    d.check(
        "one unmuted, the other its own volume",
        not params.is_muted and clip.video_params.volume == 0.4,
        (params.is_muted, clip.video_params.volume),
    )
    d.check("some muted", page.mute_button.toolTip().startswith("Some"))
    d.shot("audio-two", window)

    window.card_resets["sound"].click()
    d.pump(0.3)
    d.check("a new video's sound", clip.video_params.volume == 1.0)
    d.check("not muted again", clip.video_params.is_muted)
