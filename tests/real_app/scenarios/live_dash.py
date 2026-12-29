"""A live DASH stream, whichever driver: played on as it goes, back to it after a
pause, and nothing asked for before it's out. VLC follows the manifest itself; mpv,
whose DASH reader can't, is served it by the proxy as live HLS."""

from tests.real_app.support.pictures import frame_bytes, wait_for_motion

SETTINGS = {
    "video_defaults/network_retry_mode": "times",
    "video_defaults/network_retry_times": 1,
}


def scenario(d):
    live = d.serve_live_dash(d.media.dash)
    d.open(live.url)
    cell = d.wait_for_cell("live.mpd")

    d.check("it's live", cell.is_live)
    wait_for_motion(d, cell)
    d.check("with its sound", cell.video_driver.media.cur_audio_track is not None)

    d.act(cell, "playback.play_pause")
    d.wait_until(lambda: cell.video_params.is_paused, "it's paused")
    d.wait(3)
    d.act(cell, "playback.play_pause")
    d.wait_until(lambda: cell.is_playable and not cell.video_params.is_paused, "again")

    # past what was out when it was opened: it's followed, not read once
    d.wait(15)
    held = frame_bytes(cell)
    d.check_soon("still moving", lambda: frame_bytes(cell) != held)
    d.stays(
        "nothing asked for too early",
        lambda: not live.too_early,
        1,
        lambda: live.too_early[:5],
    )
    d.shot("later")
