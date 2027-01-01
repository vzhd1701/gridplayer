"""Each video played for a set time, chosen in the menu, then the next: along a folder, each going on from
where it was left, after the playlist is opened again too; off a live stream on a list;
and not while it is paused by the app, looped, or asked about, nor put off by reloads."""

import json
import shutil
import time
from pathlib import Path

from gridplayer.params.static import ListEndAction, VideoEndAction
from tests.real_app.support.cells import reload_video

SETTINGS = {
    "playlist/pause_minimized": True,
    "playlist/save_position": True,
    "playlist/save_state": True,
    "playlist/save_paths_relative": True,
    "video_defaults/end_action": VideoEndAction.LOOP_FILE,
}

PLAY_S = 2
# long enough for the time to be up, the next video being put in at once
UP_S = PLAY_S + 0.5


def scenario(d):
    # its own, a playlist being saved in it
    shutil.copytree(d.media.folder, _folder(d))
    d.open(_folder(d) / "a.mp4")
    d.wait_for_cell("a.mp4")

    d.part(_from_the_menu)
    d.part(_through_the_folder)
    d.part(_opened_again)
    d.part(_minimized)
    d.part(_reloaded)
    d.part(_asked_about)
    d.part(_looped)
    d.part(_a_live_stream_on_a_list)


def _folder(d):
    return d.out / "folder"


def _name(cell):
    return Path(str(cell.video_params.uri)).name


def _is_at(cell, name):
    return _name(cell) == name and cell.is_playable


def _begin(d, name="a.mp4"):
    """The cell at a file, from its start, its time beginning."""

    (cell,) = d.cells
    cell.rotation.set_time(0)
    cell.loop.reset()
    cell.navigation.switch_to(_folder(d) / name)
    d.wait_until(lambda: _is_at(cell, name) and not cell.is_paused, f"{name} plays")
    cell.video_params.file_positions = {}
    cell.rotation.set_time(PLAY_S)
    return cell


def _from_the_menu(d):
    (cell,) = d.cells

    d.act(cell, "playback.play_time.30_s")
    d.check("30 seconds", cell.video_params.play_time_sec == 30)
    d.check_soon("they count", lambda: cell.rotation.left_ms < 30_000)

    d.act(cell, "playback.play_time.whole_video.all")
    d.check("the whole video, for all", cell.video_params.play_time_sec == 0)
    d.check("nothing counts", cell.rotation.left_ms is None)


def _through_the_folder(d):
    cell = _begin(d)
    began = time.monotonic()

    d.wait_until(lambda: _name(cell) == "b.mp4", "b.mp4 comes", PLAY_S + 6.5)
    took = time.monotonic() - began
    d.check("once its time is up, not before", took > PLAY_S - 0.1, took)

    left = cell.video_params.file_positions[_folder(d) / "a.mp4"]
    d.check("where a.mp4 was left is kept", left > PLAY_S * 1000 * 0.6, left)

    d.wait_until(lambda: _is_at(cell, "c.mp4"), "then c.mp4")
    d.wait_until(lambda: _is_at(cell, "a.mp4"), "and a.mp4 again")
    d.check_soon("from where it was left", lambda: cell.time >= left - 500, left)


def _opened_again(d):
    cell = _begin(d)
    d.wait_until(lambda: _is_at(cell, "b.mp4"), "b.mp4 comes")
    left = cell.video_params.file_positions[_folder(d) / "a.mp4"]

    playlist = d.managers.playlist
    path = _folder(d) / "saved.gpls"
    playlist._write_playlist(playlist._make_playlist(), path)
    (saved,) = json.loads(path.read_text("utf-8"))["videos"]
    playlist.load_playlist_file(path)

    d.check("saved beside it", saved["file_positions"] == {"a.mp4": left}, saved)
    d.wait_until(lambda: len(d.cells) == 1 and d.cells[0].is_playable, "opened again")

    (cell,) = d.cells
    d.check("its time too", cell.video_params.play_time_sec == PLAY_S)
    cell.navigation.previous()
    d.wait_until(lambda: _is_at(cell, "a.mp4"), "a.mp4 is back")
    d.check_soon("from where it was left", lambda: cell.time >= left - 500, left)


def _minimized(d):
    cell = _begin(d)
    d.player.showMinimized()
    d.wait_until(lambda: cell.holds and not cell.is_state_change_in_progress, "held")

    d.stays(
        "minimized, it stays where it is, paused",
        lambda: _name(cell) == "a.mp4" and cell.is_paused,
        UP_S,
    )

    d.player.showNormal()
    d.wait_until(lambda: _name(cell) == "b.mp4", "seen again, it goes on")


def _reloaded(d):
    cell = _begin(d)
    deadline = time.monotonic() + 3 * PLAY_S + 5

    # each before its time is up
    while _name(cell) == "a.mp4" and time.monotonic() < deadline:
        d.pump(PLAY_S * 0.5)
        if _name(cell) == "a.mp4":
            reload_video(d, cell)

    d.check("reloaded again and again, it goes on", _name(cell) == "b.mp4")


def _asked_about(d):
    cell = _begin(d)

    def question():
        d.stays("asked about, it stays", lambda: _name(cell) == "a.mp4", UP_S)

    cell.ask(question)
    d.wait_until(lambda: _name(cell) == "b.mp4", "answered, it goes on")


def _looped(d):
    cell = _begin(d)
    cell.loop.put(1000, 3000)

    d.stays("looped, it stays", lambda: _name(cell) == "a.mp4", UP_S)
    d.check("its loop too", (cell.loop.start, cell.loop.end) == (1000, 3000))

    cell.loop.reset()
    d.wait_until(lambda: _name(cell) == "b.mp4", "looped no more, it goes on")


def _a_live_stream_on_a_list(d):
    live = d.serve_live(d.media.hls / "v0")
    path = d.out / "channels.m3u"
    path.write_text(
        f"#EXTM3U\n#EXTINF:-1,Live\n{live.url}\n#EXTINF:-1,Clip\n{_folder(d) / 'a.mp4'}\n",
        "utf-8",
    )
    d.open(path)
    d.wait_until(
        lambda: any(c.media_list and c.is_playable and c.is_live for c in d.cells),
        "the live stream plays",
    )
    cell = next(c for c in d.cells if c.media_list)

    cell.navigation.set_list_end_action(ListEndAction.PAUSE)
    cell.rotation.set_time(PLAY_S)
    d.wait_until(lambda: _is_at(cell, "a.mp4"), "off it once its time is up")
    d.check("nowhere to go back to in it", not cell.video_params.file_positions)

    d.check_soon("paused at the end of the list", lambda: cell.is_paused)
    d.stays("and it stays there", lambda: _is_at(cell, "a.mp4"), 1)
