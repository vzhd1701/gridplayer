"""What a cell that failed, or closed, leaves behind. A link whose server went away, and
is back: played again in every way there is, it plays in the end, by one load. And with
nothing playing the computer may sleep, and Play / Pause All plays. One that closes in
the middle of a drag is gone from it. And one with no video up yet, asked to pause with
all, or by Single Mode, comes up paused. One whose file is on its way to the Trash
leaves it alone. And the window is saved, and opened, as it is."""

import gc
import shutil
import threading

from PyQt6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PyQt6.QtGui import QDrag, QDragEnterEvent, QDragMoveEvent, QDropEvent

from gridplayer.models.grid_state import GridState
from gridplayer.params.static import AddMode, DropAction, GridMode
from gridplayer.player.managers import add_videos, delete_file, window_state
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.utils.system.keepawake import KeepAwakeMode
from tests.real_app.driver import RangesHandler
from tests.real_app.support.cells import click_overlay
from tests.real_app.support.mouse import drag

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


def _ends_and_closes(d, cell):
    """By itself, as it does for a viewer who has it set to."""

    d.act(cell, "playback.when_finished.close")
    cell.manual_seek("seek.to", cell.video_driver.length - 700)
    d.wait_until(lambda: cell not in d.cells, "it closes at its end", 15)
    # and is deleted
    d.pump(0.3)


def _two_playing(d):
    d.managers.video_blocks.close_all()
    d.open(*d.media.clips[:2])

    return d.wait_for_cell("a.mp4"), d.wait_for_cell("b.mp4")


def _over(d, kind, cell, mime, action=Qt.DropAction.CopyAction):
    """What is dragged, over the middle of a cell, as the player's window has it."""

    at = cell.mapTo(d.player, cell.rect().center())
    if kind is QDropEvent:
        at = QPointF(at)
    event = kind(
        at, action, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    )
    d.app.sendEvent(d.player, event)
    d.pump(0.1)


def _files_dragged_over_one_that_closes(d):
    one, other = _two_playing(d)
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(d.media.clips[2]))])
    _over(d, QDragEnterEvent, one, mime)
    d.check("it is over the one", d.managers.drag_n_drop._drop_block is one)

    _ends_and_closes(d, one)
    _over(d, QDragMoveEvent, other, mime)
    d.check("it goes on over the other", d.managers.drag_n_drop._drop_block is other)
    _over(d, QDropEvent, other, mime)

    d.wait_until(lambda: len(d.cells) == 2, "the file is added")
    d.check_soon("the drag is over", lambda: not d.ctx.is_drag_ui)


def _files_dragged_over_an_empty_cell(d):
    """Another cell closing, a fixed grid has its empty ones made anew."""

    one, other = _two_playing(d)
    d.managers.grid.apply_grid_config(
        GridState(mode=GridMode.FIXED, rows=1, cols=3, preallocate=True)
    )
    d.wait_until(lambda: d.managers.grid.fixed.empty_cells, "a cell is empty")
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(d.media.clips[2]))])
    (empty,) = d.managers.grid.fixed.empty_cells
    _over(d, QDragEnterEvent, empty, mime)
    d.check("it is over the empty one", d.managers.drag_n_drop._drop_block is empty)

    _ends_and_closes(d, one)
    d.check("that one is made anew", empty not in d.managers.grid.fixed.empty_cells)
    _over(d, QDragMoveEvent, other, mime)
    d.check("it goes on over the other", d.managers.drag_n_drop._drop_block is other)
    _over(d, QDropEvent, other, mime)

    d.wait_until(lambda: len(d.cells) == 2, "the file is added")
    d.managers.video_blocks.close_all()
    d.managers.grid.apply_grid_config(GridState(mode=GridMode.AUTO_ROWS))


def _files_dropped_on_a_cell_gone_once_read(d, on_empty):
    """A folder slow to read, a cell for each file of it."""

    one, _other = _two_playing(d)
    dst = one
    if on_empty:
        d.managers.grid.apply_grid_config(
            GridState(mode=GridMode.FIXED, rows=2, cols=2, preallocate=True)
        )
        d.wait_until(lambda: d.managers.grid.fixed.empty_cells, "a cell is empty")
        dst = d.managers.grid.fixed.empty_cells[0]
    settings = PlaylistSettings()
    before = {
        name: settings.get(name)
        for name in ("playlist/add_mode", "playlist/drop_action_external")
    }
    settings.set("playlist/add_mode", AddMode.CELL_PER_FILE)
    settings.set("playlist/drop_action_external", DropAction.REPLACE)
    folder = d.out / "two files"
    folder.mkdir(exist_ok=True)
    for clip in d.media.clips[:2]:
        shutil.copy(clip, folder / f"new {clip.name}")
    read, let_go = add_videos.expand_inputs, threading.Event()

    def slowly(*args, **kwargs):
        let_go.wait(20)
        return read(*args, **kwargs)

    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(folder))])
    add_videos.expand_inputs = slowly
    try:
        _over(d, QDragEnterEvent, dst, mime)
        _over(d, QDropEvent, dst, mime)
        d.wait_until(lambda: d.managers.add_videos._is_reading, "it is read")
        _ends_and_closes(d, one)
        d.wait_until(lambda: not d.ctx.is_drag_ui, "the drag is over")
    finally:
        let_go.set()
        add_videos.expand_inputs = read

    d.wait_until(lambda: len(d.cells) == 3, "both files are added")
    for name, value in before.items():
        settings.set(name, value)
    d.wait_until(lambda: all(c.is_video_initialized for c in d.cells), "all play")
    d.managers.video_blocks.close_all()
    d.managers.grid.apply_grid_config(GridState(mode=GridMode.AUTO_ROWS))


def _a_cell_dragged_that_closes(d):
    # Linux has a drag of the app's own but for this
    Settings().set("internal/force_native_drag_events", True)
    one, other = _two_playing(d)
    dragged = []

    def held(drag, *_args):
        """The system's own loop, till let go of: videos play on in it."""

        dragged.append(drag)
        _ends_and_closes(d, one)
        _over(d, QDragMoveEvent, other, drag.mimeData())
        _over(d, QDropEvent, other, drag.mimeData())
        return Qt.DropAction.MoveAction

    exec_, QDrag.exec = QDrag.exec, held
    try:
        start = one.mapToGlobal(one.rect().center())
        drag(d, start, start + QPoint(60, 0))
    finally:
        QDrag.exec = exec_

    d.check("it was dragged", len(dragged) == 1, len(dragged))
    d.check("the drag is over", not d.ctx.is_drag_ui)
    d.stays("it does not come back", lambda: d.cells == [other], 1, len(d.cells))


def _stays_paused_where_it_is(d, cell):
    d.check("it came up paused", cell.video_params.is_paused)
    # a player already given it plays for a moment, till told
    d.pump(0.5)
    at_ms = cell.time
    d.check("from its start", at_ms < 1000, at_ms)
    d.stays("it does not play", lambda: cell.time == at_ms, 1.5, lambda: cell.time)


def _all_paused_as_one_loads(d, is_player_at_it):
    """Its link still looked up, or its player opening it already."""

    asked, let_go = threading.Event(), threading.Event()

    class Slow(RangesHandler):
        def do_GET(self):
            # a player's: what looks the link up asks for no range
            if bool(self.headers.get("Range")) == is_player_at_it:
                asked.set()
                let_go.wait(20)
            super().do_GET()

        def do_HEAD(self):
            if not is_player_at_it:
                asked.set()
                let_go.wait(20)
            super().do_HEAD()

    d.managers.video_blocks.close_all()
    link = f"{d.serve_with_ranges(d.media.folder, Slow)}/a.mp4"
    d.open(d.media.clips[1], link)
    other = d.wait_for_cell("b.mp4")
    d.wait_until(asked.is_set, "it is asked for")
    cell = d.cell("a.mp4")
    d.check("it is loading", cell.is_loading)

    d.act(other, "playback.play_pause.all")
    d.wait_until(lambda: other.video_params.is_paused, "the other is paused")
    let_go.set()

    d.wait_until(lambda: cell.is_video_initialized, "it comes up", 30)
    d.wait_until(lambda: not cell.is_state_change_in_progress, "it is told")
    _stays_paused_where_it_is(d, cell)

    d.act(other, "playback.play_pause.all")
    d.check_soon("all play", lambda: not cell.video_params.is_paused)
    at_ms = cell.time
    d.check_soon("it goes on", lambda: cell.time > at_ms + 300)


def _all_paused_as_one_reconnects(d):
    cell, server = _open_with_no_server(d)
    other = d.cell("b.mp4")
    d.wait_until(lambda: cell.recovery._retry_timer.isActive(), "it counts down")

    d.act(other, "playback.pause.all")
    server.is_up = True

    d.wait_until(lambda: cell.is_video_initialized, "it comes up", 30)
    _stays_paused_where_it_is(d, cell)


def _all_paused_as_a_list_is_to_go_on(d):
    d.managers.video_blocks.close_all()
    broken = d.out / "broken_first.mp4"
    broken.write_bytes(b"not a video" * 500)
    a_list = d.out / "broken_first.m3u"
    a_list.write_text(f"{broken}\n{d.media.clips[1]}\n", encoding="utf-8")
    d.open(d.media.clips[0], a_list)
    other = d.wait_for_cell("a.mp4")
    d.wait_until(lambda: len(d.cells) == 2, "the list is there")
    (cell,) = [cell for cell in d.cells if cell is not other]
    d.wait_until(lambda: cell.recovery.is_skip_counting, "it is to go on", 30)
    # as long as it takes to be seen, from now
    cell.recovery.set_fail_wait(2)

    d.act(other, "playback.pause.all")

    d.wait_until(lambda: cell.is_video_initialized, "the next comes up", 30)
    d.check("the next it is", cell.video_params.uri == d.media.clips[1])
    _stays_paused_where_it_is(d, cell)


def _single_mode_as_one_loads(d):
    """Out of sight, it is paused, and plays again once it is back."""

    let_go = threading.Event()

    class Slow(RangesHandler):
        def do_GET(self):
            if self.headers.get("Range"):
                let_go.wait(20)
            super().do_GET()

    d.managers.video_blocks.close_all()
    PlaylistSettings().set("playlist/pause_background_videos", True)
    link = f"{d.serve_with_ranges(d.media.folder, Slow)}/a.mp4"
    d.open(d.media.clips[1], link)
    shown = d.wait_for_cell("b.mp4")
    cell = d.cell("a.mp4")

    d.act(shown, "single_mode.toggle")
    d.wait_until(cell.isHidden, "it is out of sight")
    let_go.set()
    d.wait_until(lambda: cell.is_video_initialized, "it comes up", 30)
    d.wait_until(lambda: not cell.is_state_change_in_progress, "it is told")
    _stays_paused_where_it_is(d, cell)

    d.act(shown, "single_mode.toggle")
    d.check_soon("back, it plays", lambda: not cell.video_params.is_paused)


def _next_in_subfolders_once_it_failed(d):
    d.managers.video_blocks.close_all()
    tree = d.out / "tree"
    (tree / "sub").mkdir(parents=True)
    (tree / "a_broken.mp4").write_bytes(b"not a video" * 500)
    shutil.copy(d.media.clips[1], tree / "sub" / "b_next.mp4")
    d.open(tree / "a_broken.mp4")
    d.wait_until(lambda: d.cells and d.cells[0].is_error, "it fails", 30)
    cell = d.cells[0]
    d.act(cell, "navigation.include_subfolders.on.all")

    d.act(cell, "navigation.next_file")

    d.wait_until(lambda: cell.is_video_initialized, "the next plays", 30)
    d.check("from the subfolder", cell.video_params.uri.name == "b_next.mp4")


def _played_with_all_as_its_file_is_deleted(d, is_gone):
    """The Trash portal's answer, in a Flatpak or a Snap a while later, is stood
    in for."""

    d.managers.video_blocks.close_all()
    folder = d.out / f"deleted_{is_gone}"
    folder.mkdir()
    file = folder / "a_deleted.mp4"
    shutil.copy(d.media.clips[0], file)
    shutil.copy(d.media.clips[2], folder / "c_next.mp4")
    d.open(file, d.media.clips[1])
    cell, other = d.wait_for_cell("a_deleted.mp4"), d.wait_for_cell("b.mp4")
    Settings().set("player/ask_before_delete", False)
    answers = []
    move = delete_file.move_to_trash
    delete_file.move_to_trash = lambda _path, done: answers.append(done)
    try:
        d.act(cell, "video.delete_file")
    finally:
        delete_file.move_to_trash = move
    d.wait_until(lambda: answers, "the Trash is asked")
    (answer,) = answers

    d.act(other, "playback.pause.all")
    d.check_soon("the other is paused", lambda: other.video_params.is_paused)
    d.act(other, "playback.play_pause.all")
    d.check_soon("the other plays", lambda: not other.video_params.is_paused)
    d.stays("its file is left alone", lambda: not cell.has_driver, 1.5)

    if is_gone:
        file.unlink()
        answer(True)
    else:
        # no Trash for it, nor to be deleted for good: Cancel
        d.through_modal(lambda: answer(False), "not moved")

    d.wait_until(lambda: cell.is_video_initialized, "it plays", 30)
    name = "c_next.mp4" if is_gone else "a_deleted.mp4"
    d.check(f"it is {name}", cell.video_params.uri.name == name)
    d.check_soon("and goes on", lambda: cell.time > 300)


def _saved_as(d, name):
    path = d.out / f"{name}.gpls"
    d.managers.playlist._set_saved_playlist(path)
    d.managers.playlist.cmd_save_playlist()
    return path


def _the_window_saved_and_opened(d):
    window, manager = d.player, d.managers.window_state
    d.managers.video_blocks.close_all()
    PlaylistSettings().set("playlist/save_window", True)
    window.showNormal()
    d.wait_until(lambda: not window.isFullScreen(), "a normal window")
    d.open(d.media.clips[0])
    cell = d.wait_for_cell("a.mp4")
    normal = _saved_as(d, "normal")
    d.act(cell, "program.fullscreen")
    d.wait_until(window.isFullScreen, "full screen")
    full = _saved_as(d, "full")
    d.act(cell, "program.fullscreen")

    window.showMaximized()
    d.wait_until(window.isMaximized, "maximized")
    d.act(cell, "program.fullscreen")
    d.wait_until(window.isFullScreen, "full screen from there")
    d.open(normal)
    d.wait_until(
        lambda: not window.isFullScreen() and not window.isMaximized(),
        "the normal one opened over it",
    )
    said = manager.window_state()
    d.check("it is saved as normal", not said.is_maximized and not said.is_fullscreen)

    tray = d.managers.tray
    is_shown = tray.is_shown
    tray.is_shown = lambda: True
    try:
        manager.toggle_window()
        d.wait_until(lambda: not window.isVisible(), "in the tray")
        # its file opened by another player started, which hands it over
        d.open(full)
        d.wait_for_cell("a.mp4")
        manager.activate_window()
    finally:
        tray.is_shown = is_shown
    d.check_soon("it comes back full screen", window.isFullScreen)

    window.showNormal()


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


def _several_files_in_one_cell(d):
    """It waits for its list under the first of them."""

    settings = PlaylistSettings()
    before = settings.get("playlist/add_mode")
    settings.set("playlist/add_mode", AddMode.ONE_CELL)
    try:
        d.managers.video_blocks.close_all()
        d.open(*d.media.clips[:2])
        cell = d.wait_for_cell("a.mp4")
    finally:
        settings.set("playlist/add_mode", before)

    d.check("in one cell", len(d.cells) == 1, len(d.cells))
    d.check("not paused", not cell.video_params.is_paused)
    d.act(cell, "navigation.next_file")
    d.wait_until(
        lambda: "b.mp4" in str(cell.video_params.uri) and cell.is_video_initialized,
        "its next plays",
        15,
    )


def scenario(d):
    d.part(_stop_then_play)
    d.part(_several_files_in_one_cell)
    d.part(_stop_then_play_all)
    d.part(_play_all_as_it_reconnects)
    d.part(_next_as_it_loads)
    d.part(_next_once_it_failed)
    d.part(_tried_again_as_its_list_is_to_go_on)
    d.part(_a_stopped_stream)
    d.part(_a_stream_resized_as_it_reconnects)
    d.part(_files_dragged_over_one_that_closes)
    d.part(_files_dragged_over_an_empty_cell)
    d.part(_files_dropped_on_a_cell_gone_once_read, False)
    d.part(_files_dropped_on_a_cell_gone_once_read, True)
    d.part(_a_cell_dragged_that_closes)
    d.part(_all_paused_as_one_loads, False)
    d.part(_all_paused_as_one_loads, True)
    d.part(_all_paused_as_one_reconnects)
    d.part(_all_paused_as_a_list_is_to_go_on)
    d.part(_single_mode_as_one_loads)
    d.part(_next_in_subfolders_once_it_failed)
    d.part(_played_with_all_as_its_file_is_deleted, True)
    d.part(_played_with_all_as_its_file_is_deleted, False)
    d.part(_the_window_saved_and_opened)
    d.part(_the_last_one_closed)
    d.part(_one_failed_the_rest_paused)
    d.part(_all_reloaded)
    d.part(_quit_while_it_plays)
