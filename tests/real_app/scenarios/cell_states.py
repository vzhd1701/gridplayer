"""What a cell that failed, or closed, leaves behind. A link whose server went away, and
is back: played again in every way there is, it plays in the end, by one load. And with
nothing playing the computer may sleep, and Play / Pause All plays."""

from gridplayer.player.managers import window_state
from gridplayer.utils.system.keepawake import KeepAwakeMode
from tests.real_app.driver import RangesHandler

SETTINGS = {
    "video_defaults/network_retry_mode": "times",
    "video_defaults/network_retry_times": 3,
}

# longer than the reload counted down to on the third try, 5 s
PAST_THE_COUNT_S = 6


class _Server(RangesHandler):
    is_up = False

    def do_GET(self):
        if type(self).is_up:
            super().do_GET()
            return

        self.send_response(503)
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_HEAD = do_GET


def _open_with_no_server(d):
    """Its link in one cell, a file playing in another, for what is done to all."""

    d.managers.video_blocks.close_all()

    class Server(_Server):
        """Up or not on its own."""

    link = f"{d.serve_with_ranges(d.media.folder, Server)}/a.mp4"
    d.open(d.media.clips[1], link)
    d.wait_for_cell("b.mp4")

    return d.cell("a.mp4"), Server


def _loads_of(cell) -> list:
    """What its players are given to open, from now on. Not by its `load_video`: a
    reload lets go of all that listens to that."""

    loads = []
    send = cell.opening.send

    def counted(media_input):
        loads.append(media_input.uri)
        send(media_input)

    cell.opening.send = counted
    return loads


def _plays_by_one_load(d, cell, what):
    loads = _loads_of(cell)
    what()

    d.wait_until(lambda: cell.is_video_initialized, "it plays", 15)
    d.check("nothing is counted down to", not cell.recovery._retry_timer.isActive())

    return loads


def _failed_then_stopped_and_played(d, play):
    cell, server = _open_with_no_server(d)
    cell.recovery.set_retry_times(1)
    d.wait_until(lambda: cell.is_error, "it gives up", 30)
    server.is_up = True

    d.act(cell, "playback.stop")
    d.check("it is stopped", cell.is_stopped and not cell.has_driver)
    loads = _plays_by_one_load(d, cell, lambda: d.act(cell, play))
    d.check("it is loaded once", len(loads) == 1, loads)


def _stop_then_play(d):
    _failed_then_stopped_and_played(d, "playback.play_pause")


def _stop_then_play_all(d):
    _failed_then_stopped_and_played(d, "playback.play.all")


def _play_all_as_it_reconnects(d):
    cell, server = _open_with_no_server(d)
    d.wait_until(
        lambda: cell.recovery.retries == 3 and cell.recovery._retry_timer.isActive(),
        "it counts down to its third try",
        30,
    )
    server.is_up = True

    loads = _plays_by_one_load(d, cell, lambda: d.act(cell, "playback.play.all"))
    d.stays("it is not loaded again", lambda: len(loads) == 1, PAST_THE_COUNT_S, loads)
    d.check("it plays still", cell.is_video_initialized)


def _is_kept_awake(d) -> bool:
    return d.managers.screensaver.keepawake.mode is not KeepAwakeMode.NONE


def _the_last_one_closed(d):
    d.managers.video_blocks.close_all()
    d.open(d.media.clips[0])
    cell = d.wait_for_cell("a.mp4")
    d.check_soon("kept awake as it plays", lambda: _is_kept_awake(d))

    d.act(cell, "video.close")
    d.wait_until(lambda: not d.cells, "it is closed")
    d.check_soon("let sleep", lambda: not _is_kept_awake(d))


def _one_failed_the_rest_paused(d):
    d.managers.video_blocks.close_all()
    broken = d.out / "broken.mp4"
    broken.write_bytes(b"not a video" * 500)
    d.open(d.media.clips[0], broken)
    good, failed = d.wait_for_cell("a.mp4"), d.cell("broken.mp4")
    d.wait_until(lambda: failed.is_error, "the other fails", 30)
    d.check_soon("kept awake by the one that plays", lambda: _is_kept_awake(d))

    d.act(good, "playback.play_pause.all")
    d.wait_until(lambda: good.video_params.is_paused, "Play / Pause All pauses it")
    d.check_soon("let sleep", lambda: not _is_kept_awake(d))

    d.act(good, "playback.play_pause.all")
    d.wait_until(lambda: not good.video_params.is_paused, "and plays it again")
    d.check_soon("kept awake again", lambda: _is_kept_awake(d))


def _all_reloaded(d):
    d.managers.video_blocks.close_all()
    d.open(d.media.clips[0])
    d.wait_for_cell("a.mp4")
    d.check_soon("kept awake as it plays", lambda: _is_kept_awake(d))
    modes = []
    keepawake = d.managers.screensaver.keepawake
    set_mode = keepawake.set_mode
    keepawake.set_mode = lambda mode: (modes.append(mode), set_mode(mode))

    d.managers.video_blocks.reload_videos()
    d.wait_for_cell("a.mp4")

    keepawake.set_mode = set_mode
    d.check("never let go of", set(modes) == {KeepAwakeMode.SCREEN}, modes)


def _quit_while_it_plays(d):
    """The last one: the player is gone after it."""

    d.managers.video_blocks.close_all()
    d.open(d.media.clips[0])
    d.wait_for_cell("a.mp4")
    d.check_soon("kept awake as it plays", lambda: _is_kept_awake(d))
    ended = []
    terminate = window_state.force_terminate
    window_state.force_terminate = lambda *_: ended.append(_is_kept_awake(d))

    d.managers.window_state.cmd_quit()

    d.wait_until(lambda: ended, "the process would end")
    window_state.force_terminate = terminate
    d.check("let sleep by then", ended == [False], ended)


def scenario(d):
    d.part(_stop_then_play)
    d.part(_stop_then_play_all)
    d.part(_play_all_as_it_reconnects)
    d.part(_the_last_one_closed)
    d.part(_one_failed_the_rest_paused)
    d.part(_all_reloaded)
    d.part(_quit_while_it_plays)
