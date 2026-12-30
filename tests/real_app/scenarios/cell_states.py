"""What a cell that failed, or closed, leaves behind. A link whose server went away, and
is back: played again in every way there is, it plays in the end, by one load. And with
nothing playing the computer may sleep, and Play / Pause All plays."""

import gc
import threading

from gridplayer.player.managers import window_state
from gridplayer.utils.system.keepawake import KeepAwakeMode
from tests.real_app.driver import RangesHandler
from tests.real_app.support.cells import click_overlay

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


def _the_one_of_a_list(d):
    """Its link in a list of its own, from a server up or not."""

    d.managers.video_blocks.close_all()

    class Server(_Server):
        """Up or not on its own."""

    link = f"{d.serve_with_ranges(d.media.folder, Server)}/a.mp4"
    a_list = d.out / "one.m3u"
    a_list.write_text(f"#EXTM3U\n#EXTINF:-1,Only\n{link}\n", encoding="utf-8")
    d.open(a_list)
    d.wait_until(lambda: len(d.cells) == 1 and d.cells[0].has_video, "it is there")

    return d.cells[0], Server


def _mpv_players() -> list:
    return [
        thing
        for thing in gc.get_objects()
        if type(thing).__name__ == "MpvPlayer" and not thing._is_closing
    ]


def _next_as_it_loads(d):
    """With nothing else to go to: the one load goes on."""

    asked, let_go = threading.Event(), threading.Event()

    class Slow(RangesHandler):
        def do_GET(self):
            # a player's: what looks the link up asks for no range
            if self.headers.get("Range"):
                asked.set()
                let_go.wait(20)
            super().do_GET()

    d.managers.video_blocks.close_all()
    d.wait_until(lambda: not _mpv_players(), "no player is left from before")
    link = f"{d.serve_with_ranges(d.media.folder, Slow)}/a.mp4"
    a_list = d.out / "slow.m3u"
    a_list.write_text(f"#EXTM3U\n#EXTINF:-1,Only\n{link}\n", encoding="utf-8")
    d.open(a_list)
    d.wait_until(asked.is_set, "the player asks for it")
    cell = d.cells[0]
    d.check("it is loading", cell.is_loading)

    loads = _loads_of(cell)
    d.act(cell, "navigation.next_file")
    let_go.set()

    d.wait_until(lambda: cell.is_video_initialized, "it plays", 30)
    d.check("not loaded over", not loads, loads)
    d.check("no more than one player", len(_mpv_players()) <= 1, len(_mpv_players()))

    d.managers.video_blocks.close_all()
    d.check_soon("none plays on once closed", lambda: not _mpv_players())


def _next_once_it_failed(d):
    cell, server = _the_one_of_a_list(d)
    cell.recovery.set_retry_times(1)
    cell.recovery.set_fail_wait(1)
    d.wait_until(lambda: cell.is_error, "it gives up", 30)
    server.is_up = True
    d.stays("its list, with nothing else, leaves it", lambda: cell.is_error, 3)

    d.act(cell, "navigation.next_file")

    d.wait_until(lambda: cell.is_video_initialized, "it plays", 30)
    d.check("it is not paused", not cell.video_params.is_paused)


def _tried_again_as_its_list_is_to_go_on(d):
    """The item asked for is played, not the next one."""

    d.managers.video_blocks.close_all()
    broken = d.out / "later_mended.mp4"
    broken.write_bytes(b"not a video" * 500)
    a_list = d.out / "two.m3u"
    a_list.write_text(f"{broken}\n{d.media.clips[1]}\n", encoding="utf-8")
    d.open(a_list)
    d.wait_until(lambda: d.cells and d.cells[0].is_error, "the first fails", 30)
    cell = d.cells[0]
    # as long as it takes to be seen, from now
    cell.recovery.set_fail_wait(2)
    d.check("its list is to go on", cell.recovery.is_skip_counting)
    broken.write_bytes(d.media.clips[0].read_bytes())

    click_overlay(d, cell, "retry_button")

    d.wait_until(lambda: cell.is_video_initialized, "it plays", 30)
    d.stays("it is the one tried again", lambda: cell.video_params.uri == broken, 3)


def _open_stream(d):
    """One in three sizes, in the biggest, on Auto."""

    d.managers.video_blocks.close_all()
    d.player.resize(1280, 720)
    d.open(f"{d.serve(d.media.hls)}/master.m3u8")
    cell = d.wait_for_cell("master.m3u8")
    cell.stream.set_adapt_delay(1)
    d.choose(cell, "active_block.stream_quality_menu", "Auto")
    d.wait_until(
        lambda: cell.is_video_initialized and cell.stream.quality_playing == "360p",
        "the biggest plays",
    )

    return cell


def _resize_and_settle(d, cell):
    """Smaller, for longer than a playing stream takes to follow."""

    d.player.resize(320, 180)
    d.check_soon("it is to be fitted", cell.stream._adapt_timer.isActive)
    d.wait_until(lambda: not cell.stream._adapt_timer.isActive(), "its size settles")


def _a_stopped_stream(d):
    cell = _open_stream(d)
    d.act(cell, "playback.stop")
    d.wait_until(lambda: cell.is_stopped, "it is stopped")

    _resize_and_settle(d, cell)
    d.check("resized, it stays stopped", cell.is_stopped and not cell.has_driver)

    d.choose(cell, "active_block.stream_quality_menu", "90p")
    d.check("a size picked, too", cell.is_stopped and not cell.has_driver)

    d.act(cell, "playback.play_pause")
    d.wait_until(lambda: cell.is_video_initialized, "it plays", 30)
    d.check(
        "in the size picked",
        cell.stream.quality_playing == "90p",
        cell.stream.quality_playing,
    )
    d.check("not paused", not cell.video_params.is_paused)


def _a_stream_resized_as_it_reconnects(d):
    cell = _open_stream(d)
    # as its player has it said: with the server gone, MPV hadn't given up in 45 s.
    # The third count is a long one
    for tries in (1, 2, 3):
        d.wait_until(lambda: cell.is_video_initialized, "it plays", 30)
        cell.video_driver_error("Player error")
        d.wait_until(
            lambda tries=tries: cell.recovery.retries == tries, f"it counts to {tries}"
        )
    loads = _loads_of(cell)

    _resize_and_settle(d, cell)
    d.check("resized, it counts on", cell.recovery._retry_timer.isActive())

    d.wait_until(lambda: not cell.recovery._retry_timer.isActive(), "it is over", 30)
    d.wait_until(lambda: cell.is_video_initialized, "it plays again", 30)
    d.stays("loaded once", lambda: len(loads) == 1, 1, loads)
    d.check(
        "in the size that fits now",
        cell.stream.quality_playing != "360p",
        cell.stream.quality_playing,
    )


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
    d.part(_next_as_it_loads)
    d.part(_next_once_it_failed)
    d.part(_tried_again_as_its_list_is_to_go_on)
    d.part(_a_stopped_stream)
    d.part(_a_stream_resized_as_it_reconnects)
    d.part(_the_last_one_closed)
    d.part(_one_failed_the_rest_paused)
    d.part(_all_reloaded)
    d.part(_quit_while_it_plays)
