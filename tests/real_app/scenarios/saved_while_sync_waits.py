"""A video Sync has paused until its start is reached is one the viewer wants playing:
kept so in a playlist, a snapshot and among the closed videos. One held at its end stays
there."""

import json

from gridplayer.models.playlist import Playlist
from gridplayer.params.static import SeekSyncMode, VideoEndAction
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.widgets.video_block_sync import SyncHold

SETTINGS = {"playlist/save_state": True, "playlist/save_position": True}


def scenario(d):
    d.open(*d.media.clips[:2])
    _all_up(d)
    PlaylistSettings().set("playlist/seek_sync_mode", SeekSyncMode.TIMECODE)

    d.part(_put_back_by_a_snapshot)
    d.part(_closed_and_opened_again)
    d.part(_held_at_its_end_and_put_back_by_a_snapshot)
    d.part(_saved_in_a_playlist)


def _all_up(d):
    d.wait_until(
        lambda: len(d.cells) == 2 and all(c.is_playable for c in d.cells), "up", 30
    )


def _plays(d, what, cell):
    before = cell.time
    d.check_soon(what, lambda: not cell.is_paused and cell.time != before)


def _one_waits(d):
    """The second one, for a start the first is a long way from."""

    d.managers.video_blocks.cmd_all_play()
    lead, follow = d.cells
    follow.sync.set_offset(-15_000)
    lead.manual_seek("seek.to", 1000)
    d.wait_until(
        lambda: follow.sync.hold == SyncHold.WAITING and follow.is_paused, "waiting"
    )
    d.wait_until(lambda: not follow.is_state_change_in_progress, "paused")
    # held at its end before, it says that time till the seek has landed: kept with
    # it, it would be opened there, to be held at its end again
    d.wait_until(lambda: follow.time < 1000, "at its start")
    return lead, follow


def _put_back_by_a_snapshot(d):
    lead, follow = _one_waits(d)
    d.managers.snapshots.cmd_save_snapshot(1)

    d.managers.video_blocks.cmd_all_pause()
    d.wait_until(lambda: lead.is_paused, "all paused")
    d.managers.snapshots.cmd_load_snapshot(1)

    _plays(d, "the first plays again", lead)
    _plays(d, "and the one that waited", follow)


def _held_at_its_end_and_put_back_by_a_snapshot(d):
    d.managers.video_blocks.cmd_all_play()
    lead, follow = d.cells
    lead.sync.set_offset(0)
    follow.sync.set_offset(15_000)
    follow.video_params.end_action = VideoEndAction.CLOSE
    lead.manual_seek("seek.to", 12_000)
    d.wait_until(
        lambda: follow.sync.hold == SyncHold.ENDED and follow.is_paused, "at its end"
    )
    d.wait_until(lambda: not follow.is_state_change_in_progress, "paused")

    d.managers.snapshots.cmd_save_snapshot(1)
    d.managers.snapshots.cmd_load_snapshot(1)

    d.stays("at its end still, not closed", lambda: len(d.cells) == 2, 2)
    d.check("and still", follow.is_paused, d.state(follow))
    follow.video_params.end_action = VideoEndAction.LOOP_FILE


def _closed_and_opened_again(d):
    _lead, follow = _one_waits(d)
    d.act(follow, "video.close")
    d.wait_until(lambda: len(d.cells) == 1, "closed")
    d.managers.closed_videos.reopen()
    _all_up(d)

    _plays(d, "opened again, it plays", d.cells[1])


def _saved_in_a_playlist(d):
    _one_waits(d)
    playlist = d.managers.playlist
    path = d.out / "waiting.gpls"
    playlist._write_playlist(playlist._make_playlist(), path)
    videos = json.loads(path.read_text("utf-8"))["videos"]
    states = [v["playback_state"] for v in videos]
    d.check("saved as playing", states == ["playing", "playing"], states)

    playlist.load_playlist(Playlist.read(path))
    _all_up(d)
    for cell in d.cells:
        _plays(d, "opened again, it plays", cell)
