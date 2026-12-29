"""The mpv driver: streams."""

from gridplayer.models.media import (
    StreamAudio,
)
from tests.support.mpv import (
    driver_for_screenshots,
    live_driver,
    make_player,
    stream_player,
    tell_file_loaded,
    tell_restart,
)

_STREAM_AUDIO = StreamAudio(uri="http://proxy/audio", title="Audio 128k", language="de")


def _audio_file_track(track_id, file, **fields):
    return {
        "id": track_id,
        "type": "audio",
        "external": True,
        "external-filename": file,
        "title": "?stream_id=1&session_id=2",
        **fields,
    }


def test_a_streams_own_sound_opens_as_a_file_before_the_video():
    player = stream_player(_STREAM_AUDIO)

    player.start((100, 100))

    commands = player.mpv.commands

    assert commands.index(
        ("change-list", "audio-files", "append", "http://proxy/audio")
    ) < commands.index(("loadfile", "http://proxy/video"))


def test_a_streams_own_sound_is_no_file_to_the_menus():
    player = stream_player(_STREAM_AUDIO)
    player.mpv.track_list = [_audio_file_track(1, "http://proxy/audio")]

    tracks = player._read_tracks()

    assert tracks.external_audio_ids == ()
    assert tracks.default_audio_track_id == 1
    assert tracks.audio_tracks[1].description == "Audio 128k"
    assert tracks.audio_tracks[1].language == "de"


def test_a_file_put_beside_a_streams_sound_is_still_a_file():
    player = stream_player(_STREAM_AUDIO)
    player.mpv.track_list = [
        _audio_file_track(1, "http://proxy/audio"),
        _audio_file_track(2, "file:///commentary.m4a"),
    ]

    assert player._read_tracks().external_audio_ids == (2,)


def test_a_links_headers_go_where_mpv_takes_them():
    player = stream_player(
        http_headers={
            "User-Agent": "Box/1.0",
            "Referer": "http://ref.example/",
            "X-Token": "a, b",
        }
    )

    player.start((100, 100))

    commands = player.mpv.commands

    assert ("set", "user-agent", "Box/1.0") in commands
    assert ("set", "referrer", "http://ref.example/") in commands
    # a value that has a comma in it stays the one value
    assert ("change-list", "http-header-fields", "append", "X-Token: a, b") in commands


def test_pausing_a_live_stream_lets_it_go():
    player = stream_player(is_live=True)
    player._dims = (640, 360)
    said = []
    player.paused_changed.connect(said.append)

    player.set_pause(True)

    assert ("stop",) in player.mpv.commands
    assert ("set", "pause", "yes") not in player.mpv.commands
    assert said == [True]
    assert player.is_paused


def test_a_stopped_live_stream_has_only_black_to_draw_so_draws_nothing():
    player = stream_player(is_live=True)
    player._dims = (640, 360)

    player.set_pause(True)

    assert player.render_size() is None


def test_playing_a_live_stream_again_opens_it_again():
    player = stream_player(is_live=True)
    player._dims = (640, 360)
    player.set_pause(True)
    player.mpv.commands.clear()
    said = []
    player.paused_changed.connect(said.append)

    player.set_pause(False)

    assert ("loadfile", "http://proxy/video") in player.mpv.commands
    assert said == [False]
    assert not player.is_paused
    # the picture stays until there's another
    assert player.render_size() is None

    tell_restart(player)

    assert player.render_size() is not None


def test_a_live_stream_opened_again_is_loaded_once_with_its_tracks_read_again():
    player = stream_player(is_live=True)
    loaded, changed = [], []
    player.media_loaded.connect(loaded.append)
    player.tracks_changed.connect(changed.append)
    tell_file_loaded(player)

    player.mpv.track_list = [{"type": "audio", "id": 1, "selected": True}]
    tell_file_loaded(player)

    assert len(loaded) == 1
    assert list(changed[-1].audio_tracks) == [1]
    assert player._media is changed[-1]


def test_files_added_to_a_live_stream_are_opened_again_with_it(tmp_path):
    player = stream_player(is_live=True)

    player.add_audio_file("C:/dub.mka")
    subtitles = tmp_path / "subs.srt"
    player.add_subtitle_file(subtitles.as_uri())

    commands = player.mpv.commands

    assert ("change-list", "audio-files", "append", "C:/dub.mka") in commands
    assert ("change-list", "sub-files", "append", str(subtitles)) in commands


def test_files_added_to_a_video_are_not_kept_for_opening_again():
    player = stream_player()

    player.add_audio_file("C:/dub.mka")

    assert not [c for c in player.mpv.commands if c[0] == "change-list"]


def test_a_live_stream_stopped_stays_so_whatever_mpv_says_late():
    """Loaded paused, played and paused again at once: mpv says it's no longer
    paused once it's stopped."""

    player = stream_player(is_live=True)
    player.set_pause(False)
    player.set_pause(True)
    said = []
    player.paused_changed.connect(said.append)

    player._on_pause("pause", False)

    assert player.is_paused
    assert said == []


def test_a_live_stream_stopped_keeps_its_picture_whatever_mpv_says_late():
    """Played and stopped again before mpv says it plays: it has only black left
    to draw."""

    player = stream_player(is_live=True)
    player._dims = (640, 360)
    player.set_pause(True)
    player.set_pause(False)
    player.set_pause(True)

    tell_restart(player)

    assert player.render_size() is None


def test_pausing_a_video_stays_a_pause():
    player = stream_player()

    player.set_pause(True)

    assert ("set", "pause", "yes") in player.mpv.commands
    assert ("stop",) not in player.mpv.commands


def test_no_length_means_no_going_round():
    player = stream_player()
    player.mpv.duration = None

    tell_file_loaded(player)

    assert player.media_input.is_live
    assert ("set", "loop-file", "no") in player.mpv.commands


def test_staying_open_at_the_end_is_no_pause_of_the_viewers():
    assert stream_player().mpv.options["keep_open_pause"] is False


def test_a_live_stream_is_not_seeked_or_sped_up():
    driver = live_driver()

    driver.set_time(5000)
    driver.set_playback_rate(2.0)

    assert not [
        command
        for command in driver._player.mpv.commands
        if command[0] == "seek" or command[:2] == ("set", "speed")
    ]


def test_a_live_stream_that_wont_play_again_times_out(settings):
    settings.set("network/buffering_timeout", 7)
    driver = live_driver()
    driver.set_pause(True)
    said = []
    driver.error.connect(lambda message, _lines: said.append(message))

    driver.set_pause(False)

    assert driver._rejoin_timeout.interval() == 7000
    assert driver._rejoin_timeout.isActive()

    driver._rejoin_timeout.timeout.emit()

    assert said == ["Buffering timeout"]


def test_a_live_stream_playing_again_is_in_time():
    driver = live_driver()
    driver.set_pause(True)
    driver.set_pause(False)

    driver._on_playback_restarted()

    assert not driver._rejoin_timeout.isActive()


def test_a_live_stream_paused_again_is_not_waited_on():
    driver = live_driver()
    driver.set_pause(True)
    driver.set_pause(False)

    driver.set_pause(True)

    assert not driver._rejoin_timeout.isActive()


def test_a_screenshot_of_a_stopped_live_stream_is_of_what_is_up():
    driver = driver_for_screenshots()
    driver._player = stream_player(is_live=True)
    driver._player._dims = (640, 360)
    driver._player.set_pause(True)

    driver.screenshot()

    assert driver.taken == [""]


def test_a_proxy_link_goes_in_with_any_segment_allowed():
    # the proxy's look like no file: see player._ANY_SEGMENT_LINK
    player = stream_player()

    assert "extension_picky=0" in player.mpv.options["demuxer_lavf_o"]


def test_a_playlist_on_disk_keeps_ffmpeg_picky():
    assert "demuxer_lavf_o" not in make_player().mpv.options


def test_a_link_mpv_opens_itself_keeps_ffmpeg_picky():
    player = stream_player(is_proxied=False)

    assert "demuxer_lavf_o" not in player.mpv.options


def test_a_stream_with_a_file_in_fragments_is_not_sought_in_through_its_cache():
    player = stream_player(has_fragmented_file=True)

    assert player.mpv.options["demuxer_seekable_cache"] == "no"


def test_any_other_stream_keeps_its_cache_for_seeks():
    # the sound comes out behind after a seek on HLS of TS segments without it
    assert "demuxer_seekable_cache" not in stream_player().mpv.options
