"""The mpv driver: a video opened, played and closed."""

import logging
import threading
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from gridplayer.models.chapter import Chapter
from gridplayer.models.media import (
    DISABLED_TRACK,
)
from gridplayer.mpv_player.player import (
    TIME_REPORT_MS,
    MpvPlayer,
)
from gridplayer.params.static import (
    VideoTransform,
)
from tests.support.mpv import (
    hook_answered,
    make_player,
    preloaded,
    tell_restart,
    vid_told,
    video_tracks,
)


def test_terminating_waits_for_anything_being_sent():
    player = make_player()
    player._is_closing = True
    terminated = threading.Event()
    player.mpv.terminate = terminated.set

    with player._telling:
        thread = threading.Thread(target=player._terminate)
        thread.start()

        assert not terminated.wait(0.05)

    thread.join()

    assert terminated.is_set()


def test_the_time_is_followed_only_while_paused():
    player = make_player()

    assert "time-pos" not in player.mpv.observers

    player._on_pause("pause", True)
    assert player.mpv.observers["time-pos"] == player._on_time

    player._on_pause("pause", False)
    assert "time-pos" not in player.mpv.observers


def test_loaded_paused_the_time_is_followed():
    assert "time-pos" in make_player(is_paused=True).mpv.observers


def test_the_time_is_read_while_playing():
    player = make_player()
    player._is_media_read = True
    times = []
    player.time_changed.connect(times.append)

    assert player._time_reads.interval() == TIME_REPORT_MS

    player._read_time()
    player.mpv.time_says = "1.6"
    # read when asked, however soon after the last
    player._read_time()

    assert times == [1501, 1601]


@pytest.mark.parametrize("says", ["", "(error)"])
def test_no_time_to_read_reports_nothing(says):
    player = make_player()
    player._is_media_read = True
    player.mpv.time_says = says
    times = []
    player.time_changed.connect(times.append)

    player._read_time()

    assert times == []


def test_the_time_is_not_read_while_paused_or_before_loading():
    player = make_player()

    player._read_time()
    player._is_media_read = True
    player._on_pause("pause", True)
    player._read_time()

    assert player.mpv.times_read == 0


def test_the_time_is_read_as_a_seek_lands():
    player = make_player()
    player._is_media_read = True

    tell_restart(player)

    assert player.mpv.times_read == 1


def test_a_time_standing_still_is_said_only_where_a_seek_landed():
    player = make_player()
    player._is_media_read = True
    times = []
    player.time_changed.connect(times.append)

    player._read_time()
    # a stream waiting for more
    player._read_time()
    # a seek landing where it was
    tell_restart(player)

    assert times == [1501, 1501]


@pytest.mark.parametrize("is_stopped", [True, False])
def test_a_live_stream_stopped_or_played_follows_the_time_as_paused(is_stopped):
    # mpv's pause is left as it was, so it won't say
    player = make_player(
        is_live=True, is_paused=not is_stopped, uri="http://proxy/video"
    )

    player._set_live_stopped(is_stopped)

    assert ("time-pos" in player.mpv.observers) is is_stopped


def test_closing_stops_reading_the_time():
    player = make_player()

    player.close()

    assert not player._time_reads.isActive()


def test_chapters_are_read_with_the_media():
    player = make_player()
    player.mpv.chapter_list = [
        {"title": "Intro", "time": 0.0},
        {"title": "Part One", "time": 15.0004},
        {"time": 30.5},
    ]

    media = player._media_from_tracks()

    assert media.chapters == (
        Chapter(start_ms=0, name="Intro"),
        Chapter(start_ms=15_000, name="Part One"),
        Chapter(start_ms=30_500),
    )


def test_chapters_arriving_after_the_load_are_sent_on():
    player = make_player()
    player._media = player._media_from_tracks()
    player._is_media_read = True
    sent = []
    player.chapters_changed.connect(sent.append)

    player._on_chapter_list("chapter-list", [{"title": "One", "time": 5.0}])
    player._on_chapter_list("chapter-list", [{"title": "One", "time": 5.0}])

    assert len(sent) == 1
    assert sent[0].chapters == (Chapter(start_ms=5_000, name="One"),)


def test_chapters_arriving_after_the_load_keep_the_media_shared():
    # the frame sets the tracks chosen on this same one, for the driver and player to see
    player = make_player()
    media = player._media_from_tracks()
    player._media = media
    player._is_media_read = True

    player._on_chapter_list("chapter-list", [{"title": "One", "time": 5.0}])

    assert player._media is media


def test_chapters_before_the_load_are_left_for_it_to_read():
    player = make_player()
    sent = []
    player.chapters_changed.connect(sent.append)

    player._on_chapter_list("chapter-list", [{"title": "One", "time": 5.0}])

    assert sent == []


def test_skipping_frames_switches_while_playing():
    player = make_player()

    player.set_skip_frames(True)
    player.set_skip_frames(False)

    assert player.mpv.commands == [
        ("set", "vd-lavc-skipframe", "nonref"),
        ("set", "vd-lavc-skipframe", "default"),
    ]


def test_no_commands_after_closing():
    player = make_player()

    player.close()
    player.command("set", "pause", "yes")

    assert player.mpv.commands == []


def test_tracks_read_as_the_rest_of_the_app_has_them():
    player = make_player()
    player.mpv.track_list = [
        {
            "type": "video",
            "id": 1,
            "selected": True,
            "demux-w": 1920,
            "demux-h": 1080,
            "demux-fps": 25.0,
            "demux-rotation": 90,
            "codec": "h264",
        },
        {"type": "video", "id": 2, "albumart": True},
        {
            "type": "audio",
            "id": 1,
            "selected": True,
            "default": True,
            "lang": "eng",
            "demux-channel-count": 2,
            "demux-samplerate": 48000,
            "codec": "aac",
        },
        {"type": "sub", "id": 1, "lang": "fra", "codec": "subrip", "external": True},
    ]

    media = player._media_from_tracks()

    assert media.length == 20000
    assert list(media.video_tracks) == [1]
    assert media.cur_video_track_id == 1
    assert media.video_tracks[1].video_dimensions == (1920, 1080)
    assert media.video_tracks[1].orientation == VideoTransform.ROTATE_90
    assert media.audio_tracks[1].channels == 2
    assert media.default_audio_track_id == 1
    assert media.external_subtitle_ids == (1,)
    assert not media.is_audio_only


def test_no_length_is_live():
    player = make_player()
    player.mpv.duration = None

    assert player._media_from_tracks().is_live


def test_a_live_stream_has_no_length_whatever_mpv_says():
    player = make_player(is_live=True)
    player.mpv.duration = 3600.0

    assert player._media_from_tracks().is_live


def test_a_live_feed_mpv_marks_an_image_is_no_still():
    # a camera's MJPEG feed, with no sound
    player = make_player(is_live=True)
    player.mpv.duration = None
    player.mpv.track_list = [
        {"type": "video", "id": 1, "image": True, "demux-w": 640, "demux-h": 480}
    ]

    media = player._media_from_tracks()

    assert not media.is_still
    assert media.is_live


def test_a_feed_mpv_marks_an_image_is_no_still_unless_named_one():
    # a camera's MJPEG feed not marked live
    feed = make_player(uri="http://camera.local/video")
    feed.mpv.duration = None
    feed.mpv.track_list = [{"type": "video", "id": 1, "image": True}]

    assert not feed._media_from_tracks().is_still

    picture = make_player(uri="http://example.com/a.jpg")
    picture.mpv.duration = None
    picture.mpv.track_list = [{"type": "video", "id": 1, "image": True}]

    assert picture._media_from_tracks().is_still


def test_a_link_to_a_picture_with_a_query_is_a_still():
    player = make_player(uri="https://cdn.example.com/photo.jpg?w=800#top")
    player.mpv.duration = None
    player.mpv.track_list = [{"type": "video", "id": 1, "image": True}]

    assert player._media_from_tracks().is_still


def test_a_file_mpv_marks_an_image_is_a_still():
    player = make_player(uri="C:/pictures/a.avif")
    player.mpv.duration = None
    player.mpv.track_list = [{"type": "video", "id": 1, "image": True}]

    assert player._media_from_tracks().is_still


def test_video_track_picked_before_the_tracks_are_read_is_set_at_once():
    player = make_player(wid=5)
    due = MagicMock()
    player.output_due.connect(due)

    player.select_track("vid", 1)

    due.assert_not_called()
    assert vid_told(player) == [("set", "vid", "1")]


def test_video_turned_off_and_on_at_once_through_the_render_api():
    player = make_player()
    video_tracks(player)
    player._media = player._media_from_tracks()
    due = MagicMock()
    player.output_due.connect(due)

    player.select_track("vid", DISABLED_TRACK)
    player.select_track("vid", 1)

    due.assert_not_called()
    assert vid_told(player) == [("set", "vid", "no"), ("set", "vid", "1")]


def _seeks_in_place(player):
    return [c for c in player.mpv.commands if c == ("seek", 0, "relative+exact")]


def _read_with_video(player, is_paused, is_live=False):
    video_tracks(player)
    player._media = player._media_from_tracks()
    player._is_media_read = True
    player.is_paused = is_paused
    player.media_input.is_live = is_live


def test_video_back_on_while_paused_shows_its_frame():
    """mpv draws black for it otherwise, and nothing after while paused."""

    player = make_player()
    _read_with_video(player, is_paused=True)

    player.select_track("vid", DISABLED_TRACK)
    assert _seeks_in_place(player) == []

    player.select_track("vid", 1)
    assert _seeks_in_place(player) == [("seek", 0, "relative+exact")]

    # another track, the picture never gone
    player.select_track("vid", 2)
    assert len(_seeks_in_place(player)) == 1


def test_video_back_on_while_playing_needs_no_seek():
    player = make_player()
    _read_with_video(player, is_paused=False)

    player.select_track("vid", DISABLED_TRACK)
    player.select_track("vid", 1)

    assert _seeks_in_place(player) == []


def test_video_back_on_on_a_paused_live_stream_needs_no_seek():
    player = make_player()
    _read_with_video(player, is_paused=True, is_live=True)

    player.select_track("vid", DISABLED_TRACK)
    player.select_track("vid", 1)

    assert _seeks_in_place(player) == []


def test_random_start_is_picked_before_anything_is_decoded():
    player = make_player(is_start_random=True)

    player._mpv_module.backend.mpv_hook_add.assert_called_once()

    preloaded(player)

    assert 0 <= float(player.mpv.start) <= 20
    assert float(player.mpv.start) * 1000 == pytest.approx(
        player.media_input.initial_time
    )
    assert hook_answered(player)


def test_only_a_random_start_picks_a_start():
    for player in (
        make_player(),
        make_player(is_start_random=True, current_position=5000),
    ):
        preloaded(player)

        assert not hasattr(player.mpv, "start")
        assert hook_answered(player)


def test_random_start_with_no_length_still_loads():
    player = make_player(is_start_random=True)
    player.mpv.duration = None
    loaded = MagicMock()
    player.media_loaded.connect(loaded)

    preloaded(player)
    player._read_media()

    loaded.assert_called_once()
    assert player.media_input.is_live
    assert hook_answered(player)


def test_closing_still_answers_the_hook_mpv_waits_on():
    player = make_player(is_start_random=True)
    player.close()

    preloaded(player)

    assert not hasattr(player.mpv, "start")
    assert hook_answered(player)


def test_a_failed_hook_is_still_answered():
    player = make_player(is_start_random=True)
    player.media_input = None

    with pytest.raises(AttributeError):
        preloaded(player)

    assert hook_answered(player)


@pytest.mark.parametrize(
    "seconds",
    [
        # 30 fps: on a whole millisecond, and on either side of one
        5.0, 5.033333, 5.066667,
        # 23.976 fps in an mp4, and in an mkv's whole milliseconds, rounded
        # up and rounded down
        5.005, 5.088417, 5.172, 5.130,
    ],
)  # fmt: skip
def test_the_time_of_a_frame_is_in_that_frame(seconds):
    fps = 30 if seconds in {5.0, 5.033333, 5.066667} else 24000 / 1001
    ms_per_frame = 1000 / fps
    player = make_player()
    player._is_media_read = True
    times = []
    player.time_changed.connect(times.append)

    player._on_time("time-pos", seconds)

    assert times[0] // ms_per_frame == round(seconds * fps)


def test_audio_only_has_no_video_tracks_even_if_the_file_does():
    player = make_player(is_audio_only=True)
    player.mpv.duration = 10.0
    player.mpv.track_list = [{"type": "video", "id": 1, "demux-w": 640, "demux-h": 360}]

    assert player._media_from_tracks().is_audio_only


class TestAskedOneAtATime:
    """A stream gone bad restarts thousands of times a second: one ask out
    for all of them, and one more after."""

    def _asks(self, sent=True):
        from gridplayer.mpv_player.player import _AskedOneAtATime

        out = []

        def send(on_read):
            out.append(on_read)
            return sent

        return _AskedOneAtATime(send), out

    def test_one_out_at_a_time(self):
        asks, out = self._asks()

        for _ in range(1000):
            asks.ask()

        assert len(out) == 1

    def test_once_more_after_if_asked_meanwhile(self):
        asks, out = self._asks()

        asks.ask()
        asks.ask()
        asks.ask()
        out[0]()

        assert len(out) == 2

        out[1]()
        assert len(out) == 2

    def test_not_again_if_not_asked_meanwhile(self):
        asks, out = self._asks()

        asks.ask()
        out[0]()
        asks.ask()

        assert len(out) == 2

    def test_one_not_sent_is_not_waited_for(self):
        asks, out = self._asks(sent=False)

        asks.ask()
        asks.ask()

        assert len(out) == 2


def test_a_full_queue_drops_the_command(caplog):

    player = SimpleNamespace(
        _telling=threading.RLock(),
        _is_closing=False,
        _log=logging.getLogger("MpvPlayer"),
        mpv=MagicMock(),
    )
    player.mpv.command_async.side_effect = MemoryError("mpv event queue full")

    with caplog.at_level(logging.WARNING):
        assert MpvPlayer.command(player, "expand-text", "x") is False

    assert "expand-text not sent" in caplog.text
