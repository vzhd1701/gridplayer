"""A video's maximum volume: raised in the Video Parameters window, its
volume set past 100% and told to its player as it is; lowered again, played
at it, the video's own kept."""

from tests.real_app.support.parameters_window import open_parameters
from tests.real_app.support.players import mpv_of, mpv_player, vlc_player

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

    window = open_parameters(d, feature, "sound")
    page = window.audio_page

    told = _told(feature)
    if told is None:
        d.left_out("what the player was told: it is in a process of its own")

    box = page.volume_max_box
    box.setCurrentIndex(box._keys.index(200))
    page.volume_box.setValue(150)
    d.check_soon(
        "past 100%",
        lambda: (params.volume_max, params.volume) == (200, 1.5),
        lambda: (params.volume_max, params.volume),
    )
    d.stays("the slider goes to 200%", lambda: page.volume_slider._maximum == 200, 0.5)
    if told is not None:
        d.wait_until(lambda: _told(feature) == 150, "told 150%")
    d.shot("1-window", window)

    bar = feature.overlay.volume_bar
    d.check("the bar three quarters up", bar.position == 0.75, bar.position)
    bar.resize(24, 120)
    d.shot("2-bar", bar)

    box.setCurrentIndex(box._keys.index(100))
    d.stays("its own kept", lambda: params.volume == 1.5, 0.5, lambda: params.volume)
    if told is not None:
        d.wait_until(lambda: _told(feature) == 100, "played at 100%")
    d.check("the bar at the top", bar.position == 1.0, bar.position)


def _told(block):
    """The volume its player was told, in percent; None for a player in a
    process of its own."""

    if mpv_player(block) is not None:
        return round(mpv_of(block).volume)
    if (player := vlc_player(block)) is not None:
        return player._media_player.audio_get_volume()
    return None
