"""Videos the app pauses for a while, minimized or in Single Mode: what the viewer wants
of them is kept. Paused with all meanwhile, they stay paused; the media keys leave alone
those they don't play; and a playlist saved meanwhile has them playing."""

import json

from gridplayer.utils.system.media_session import KEY_NEXT, KEY_PLAY_PAUSE

SETTINGS = {
    "playlist/pause_background_videos": True,
    "playlist/pause_minimized": True,
    "playlist/save_state": True,
}

# to see that one moves, or stands still
WATCHED_S = 0.8


def scenario(d):
    d.open(*d.media.clips)
    d.wait_until(lambda: len(d.cells) == 3, "three cells")

    d.part(_paused_with_all_in_single_mode)
    d.part(_played_with_all_in_single_mode)
    d.part(_a_media_key_that_does_nothing_while_minimized)
    d.part(_all_played_and_paused_by_the_media_key_while_minimized)
    d.part(_the_next_big_one_by_the_media_key_while_minimized)
    d.part(_saved_meanwhile)
    d.part(_reloaded_meanwhile)


def _moving(d):
    """Which move, by their players' time."""

    d.wait_until(
        lambda: not any(c.is_state_change_in_progress for c in d.cells), "all told"
    )
    before = [c.time for c in d.cells]
    d.pump(WATCHED_S)
    return [c.time != was for c, was in zip(d.cells, before, strict=True)]


def _are(d, what, moving):
    d.check_soon(what, lambda: _moving(d) == moving, lambda: _moving(d))
    d.check(
        f"{what}: and said so",
        [not c.is_paused for c in d.cells] == moving,
        [c.is_paused for c in d.cells],
    )


def _all_play(d):
    if d.managers.single_mode.is_on:
        d.ctx.commands.resolve("single_mode.toggle")()
    d.player.showNormal()
    d.managers.video_blocks.cmd_all_play()
    d.wait_until(lambda: all(c.is_playable for c in d.cells), "all up", 30)
    _are(d, "all play", [True] * 3)


def _single_mode(d):
    d.act(d.cells[0], "single_mode.toggle")


def _paused_with_all_in_single_mode(d):
    _all_play(d)
    _single_mode(d)
    _are(d, "only the big one plays", [True, False, False])

    d.act(d.cells[0], "playback.play_pause.all")
    _are(d, "none plays", [False] * 3)

    _single_mode(d)
    _are(d, "left, all stay paused", [False] * 3)


def _played_with_all_in_single_mode(d):
    _all_play(d)
    d.managers.video_blocks.cmd_all_pause()
    _are(d, "all paused", [False] * 3)

    _single_mode(d)
    d.act(d.cells[0], "playback.play_pause.all")
    _are(d, "played with all, only the big one plays", [True, False, False])

    _single_mode(d)
    _are(d, "left, the others play too", [True] * 3)


def _a_media_key_that_does_nothing_while_minimized(d):
    _all_play(d)
    d.player.showMinimized()
    _are(d, "minimized, none plays", [False] * 3)

    d.managers.media_session.run_media_key(KEY_NEXT)
    d.player.showNormal()
    _are(d, "back, all play", [True] * 3)


def _all_played_and_paused_by_the_media_key_while_minimized(d):
    _all_play(d)
    d.player.showMinimized()
    _are(d, "minimized, none plays", [False] * 3)

    d.managers.media_session.run_media_key(KEY_PLAY_PAUSE)
    _are(d, "played by the media key, all play", [True] * 3)

    d.managers.media_session.run_media_key(KEY_PLAY_PAUSE)
    _are(d, "paused by it", [False] * 3)

    d.player.showNormal()
    _are(d, "back, they stay paused", [False] * 3)


def _the_next_big_one_by_the_media_key_while_minimized(d):
    _all_play(d)
    _single_mode(d)
    d.player.showMinimized()
    _are(d, "minimized, none plays", [False] * 3)

    d.managers.media_session.run_media_key(KEY_NEXT)
    _are(d, "the next one plays", [False, True, False])

    d.player.showNormal()
    _are(d, "back, only it plays", [False, True, False])

    d.act(d.cells[1], "single_mode.toggle")
    _are(d, "Single Mode left, all play", [True] * 3)


def _saved(d, name):
    path = d.out / f"{name}.gpls"
    playlist = d.managers.playlist
    playlist._write_playlist(playlist._make_playlist(), path)
    videos = json.loads(path.read_text("utf-8"))["videos"]
    return [video["playback_state"] for video in videos]


def _saved_meanwhile(d):
    _all_play(d)
    d.managers.video_blocks.cmd_all_pause()
    _are(d, "all paused", [False] * 3)
    d.act(d.cells[1], "playback.play_pause")
    _are(d, "one plays", [False, True, False])

    _single_mode(d)
    wanted = ["paused", "playing", "paused"]
    saved = _saved(d, "single_mode")
    d.check("saved in Single Mode as they are wanted", saved == wanted, saved)

    _single_mode(d)
    d.player.showMinimized()
    _are(d, "minimized, none plays", [False] * 3)
    saved = _saved(d, "minimized")
    d.check("and minimized", saved == wanted, saved)


def _reloaded_meanwhile(d):
    _all_play(d)
    _single_mode(d)
    d.ctx.commands.resolve("video_blocks.reload")()
    d.wait_until(lambda: all(c.is_playable for c in d.cells), "loaded again", 30)
    _are(d, "only the big one plays", [True, False, False])

    _single_mode(d)
    _are(d, "left, all play", [True] * 3)
