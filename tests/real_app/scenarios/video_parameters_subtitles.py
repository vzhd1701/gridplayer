"""The Video Parameters window's Subtitles tab: the track picked there is the
one shown, a file found beside the video too; the delay goes to the video, a
slider's moves one change to undo, and its reset puts it back; its own look
goes to its player, and the card's reset back to New Videos'; with two picked,
Off turns both off; one with no subtitles of its own has its delay greyed
out."""

from PyQt6.QtGui import QColor

from gridplayer.models.subtitle_style import SubtitleStyle, style_of
from gridplayer.vlc_player import core_vars
from tests.real_app.support.parameters_window import open_parameters
from tests.real_app.support.players import mpv_player, vlc_player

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

    window = open_parameters(d, feature, "subtitle_track")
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
    # the window sees it at its next look, every 250 ms
    d.wait_until(
        lambda: tracks.currentText().startswith("French"), "the window shows it"
    )
    d.stays("shown as picked", lambda: tracks.currentText().startswith("French"), 0.5)

    tracks.activated.emit(tracks._keys.index(files[0]))
    d.wait_until(
        lambda: feature.subtitles.track_showing in feature.subtitles.external_track_ids,
        "the German file shows",
    )

    for delay in (300, 600, 900):
        page.delay_slider._set_by_viewer(delay)
    d.check_soon(
        "the delay",
        lambda: feature.video_params.subtitle_delay_ms == 900,
        lambda: feature.video_params.subtitle_delay_ms,
    )
    params = feature.video_params

    window.undo_button.click()
    d.check_soon("the slider's moves one change", lambda: params.subtitle_delay_ms == 0)

    page.delay_box.setValue(-1500)
    d.check_soon("a reset to use", lambda: page.delay_reset.isEnabled())
    reset = page.delay_reset
    reset.click()
    d.check_soon(
        "on time again",
        lambda: params.subtitle_delay_ms == 0,
        lambda: params.subtitle_delay_ms,
    )

    page.size_box.setValue(150)
    page.margin_box.setValue(40)
    page.color_picker._take(QColor("#ffff00"))
    d.check_soon(
        "its look",
        lambda: style_of(params) == SubtitleStyle(size=150, margin=40, color="#ffff00"),
        lambda: style_of(params),
    )
    # a player on a thread of its own hears of it a moment later
    is_told = _player_look(feature) is not None
    if is_told:
        d.check_soon(
            "its player told",
            lambda: _player_look(feature) == (150, 40, "#ffff00"),
            lambda: _player_look(feature),
        )
    else:
        d.left_out("what the player was told: it is in a process of its own")
    # VLC draws the next line so
    d.pump(5.5)
    d.shot("subtitles-look", feature)

    window.card_resets["subtitle_look"].click()
    d.check_soon("back to New Videos'", lambda: style_of(params) == SubtitleStyle())
    if is_told:
        d.check_soon(
            "its player told",
            lambda: _player_look(feature) == (100, 0, "#ffffff"),
            lambda: _player_look(feature),
        )

    window.pick_all_asked.emit()
    d.stays(
        "the choices both have",
        lambda: [tracks.itemText(i) for i in range(tracks.count())][:1] == ["Off"],
        0.5,
        lambda: [tracks.itemText(i) for i in range(tracks.count())],
    )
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

    d.managers.video_parameters._picked = [clip.video_id]
    d.managers.video_parameters._refresh()
    d.check_soon(
        "a clip with none: no delay", lambda: not page.delay_card.body.isEnabled()
    )
    d.check_soon("and a line why", lambda: page.no_subtitles_note.isVisible())


def _player_look(block):
    """The size, the raise and the colour its player has, as (150, 40,
    "#ffff00"); None for a player in a process of its own."""

    if (player := mpv_player(block)) is not None:
        options = player._subtitle_options
        plain = float(player._subtitle_view.height)
        return (
            round(float(options["sub-scale"]) / plain * 100),
            # mpv's place is a share of the picture: the raise as asked
            player.media_input.video.subtitle_margin,
            options["sub-color"].lower()[:7],
        )
    if (player := vlc_player(block)) is not None:
        media_player = player._media_player
        color = core_vars.get_integer(media_player, "freetype-color")
        return (
            core_vars.get_integer(media_player, "sub-text-scale"),
            core_vars.get_integer(media_player, "sub-margin"),
            None if color is None else f"#{color:06x}",
        )
    return None
