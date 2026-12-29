"""The Video Parameters window's Audio tab: the track picked there is the one
heard, a file found beside the video too; the volume, the delay and the mode
go to the video, a slider's moves one change to undo; mute is turned on and
off, for all picked or one video's row; the card's reset puts a new video's
sound back."""

from gridplayer.params.static import AudioChannelMode
from tests.real_app.support.parameters_window import (
    choices,
    choose,
    open_parameters,
    pick_all,
    slide,
)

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

    window = open_parameters(d, feature, "track")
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

    spanish = choices(tracks)[4]
    choose(d, tracks, spanish)
    d.wait_until(
        lambda: feature.audio.track_playing == spanish[1], "the Spanish track heard"
    )
    # the window sees it at its next look, every 250 ms
    d.wait_until(lambda: tracks.currentIndex() == 4, "the window shows it")
    d.stays(
        "shown as picked",
        lambda: tracks.currentIndex() == 4,
        0.5,
        lambda: tracks.currentText(),
    )

    choose(d, tracks, choices(tracks)[5])
    d.wait_until(
        lambda: (
            feature.audio.attached_file is not None
            and feature.audio.track_playing in feature.audio.external_track_ids
        ),
        "the file beside it heard",
    )

    for volume in (90, 75, 60):
        slide(page.volume_slider, volume)
    page.delay_box.setValue(250)
    choose(d, page.mode_box, AudioChannelMode.MONO)
    params = feature.video_params

    def heard():
        return params.volume, params.audio_delay_ms, params.audio_channel_mode

    d.check_soon(
        "volume, delay and mode",
        lambda: heard() == (0.6, 250, AudioChannelMode.MONO),
        heard,
    )

    for _ in range(2):
        window.undo_button.click()
    d.check_soon(
        "the mode and the delay undone, the volume kept",
        lambda: heard() == (0.6, 0, AudioChannelMode.UNSET),
        heard,
    )
    window.undo_button.click()
    d.check_soon(
        "the slider's moves one change",
        lambda: params.volume == 1.0,
        lambda: params.volume,
    )

    pick_all(d, window)
    d.check_soon("no track to choose with two", lambda: not tracks.isEnabled())

    page.mute_button.click()
    d.check_soon("both muted", lambda: params.is_muted and clip.video_params.is_muted)

    window.each.buttons["volume"].click()
    d.pump(0.5)
    panel = window.each.panels["volume"]
    panel.toggles[feature.video_id].click()
    panel.boxes[clip.video_id].setValue(40)
    d.check_soon(
        "one unmuted, the other its own volume",
        lambda: not params.is_muted and clip.video_params.volume == 0.4,
        lambda: (params.is_muted, clip.video_params.volume),
    )
    d.stays("some muted", lambda: page.mute_button.toolTip().startswith("Some"), 0.3)
    d.shot("audio-two", window)

    window.card_resets["sound"].click()
    d.check_soon("a new video's sound", lambda: clip.video_params.volume == 1.0)
    d.stays("not muted again", lambda: clip.video_params.is_muted, 0.3)
