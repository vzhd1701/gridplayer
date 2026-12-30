"""A link whose server went away, and is back: played again in every way there is, it
plays in the end, by one load."""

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


def scenario(d):
    d.part(_stop_then_play)
    d.part(_stop_then_play_all)
    d.part(_play_all_as_it_reconnects)
