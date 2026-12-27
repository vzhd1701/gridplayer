"""Applying the language preference to the tracks libVLC found in a file."""

import logging
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication

from gridplayer.drivers.wanted_tracks import wanted_audio_track_id
from gridplayer.models.audio_selection import (
    AudioDefault,
    AudioDisabled,
    AudioLanguage,
    AudioPreferred,
    AudioTrackId,
)
from gridplayer.models.media import DISABLED_TRACK, AudioTrack
from gridplayer.models.stream import Stream, Streams
from gridplayer.models.video import Video
from gridplayer.settings import Settings
from gridplayer.widgets.video_block_audio import AudioControl
from gridplayer.widgets.video_block_load import OpenedStream
from gridplayer.widgets.video_block_stream import StreamControl


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    settings = Settings()
    real_settings = settings.settings

    settings.settings = QSettings(
        str(tmp_path / "test.ini"), QSettings.Format.IniFormat
    )

    yield

    settings.settings = real_settings


def _track(language):
    return AudioTrack(
        codec="mp4a",
        bitrate=128000,
        language=language,
        description=None,
        channels=2,
        rate=48000,
    )


TRACKS = {0: _track("eng"), 1: _track("jpn"), 2: _track(None)}


def _player(mocker, languages="", selection=None):
    player = mocker.Mock()
    player._tracks_manager = mocker.Mock()
    player._tracks_manager.audio_tracks = TRACKS

    video = Video(uri="http://example.com/a.mp4")
    video.audio_languages = languages
    # this file is about the languages, so that is what these follow
    video.audio_selection = AudioPreferred() if selection is None else selection

    player.media_input = mocker.Mock()
    player.media_input.video = video

    return player


def _wanted(player):
    return wanted_audio_track_id(
        player.media_input.video, player._tracks_manager.audio_tracks
    )


@pytest.mark.parametrize(
    ("languages", "expected"),
    [
        ("en", 0),
        ("eng", 0),
        ("English", 0),
        ("ja", 1),
        ("de, ja", 1),
    ],
)
def test_the_preferred_language_decides_which_track_opens(mocker, languages, expected):
    assert _wanted(_player(mocker, languages)) == expected


def test_a_language_nothing_answers_to_leaves_the_file_alone(mocker):
    """None means "do not touch it", so the container's own default stands."""

    assert _wanted(_player(mocker, "de")) is None


def test_no_preference_leaves_the_file_alone(mocker):
    assert _wanted(_player(mocker, "")) is None


def test_an_untagged_track_answers_to_no_language(mocker):
    """Track 2 names no language, so nothing asked for can land on it."""

    assert _wanted(_player(mocker, "de, fr, qqq")) is None


def test_disabled_opens_with_no_audio_at_all(mocker):
    player = _player(mocker, "en", selection=AudioDisabled())

    assert _wanted(player) == DISABLED_TRACK


def test_a_track_picked_by_hand_outranks_the_language_asked_for(mocker):
    player = _player(mocker, "en", selection=AudioTrackId(id=1))

    assert _wanted(player) == 1


@pytest.fixture(autouse=True)
def _timers(mocker):
    # a stand-in block is no QObject for the stream part's timers to belong
    # to, and none of them is waited for here
    mocker.patch(
        "gridplayer.widgets.video_block_stream.QTimer",
        side_effect=lambda *args, **kwargs: Mock(),
    )


def _block(mocker, languages="", tracks=None):
    block = mocker.Mock()
    block.log = logging.getLogger("test")
    block.video_driver.audio_tracks = TRACKS if tracks is None else tracks
    block.video_params = Video(uri="http://example.com/a.mp4")
    block.video_params.audio_languages = languages
    block.video_params.audio_selection = AudioPreferred()
    block.video_params.video_track_id = 0
    # a file with nothing beside it, so every track is one of its own; and
    # a picture, so the sound may be turned off
    block.video_driver.external_audio_ids = ()
    block.video_driver.cur_video_track_id = 0
    block.is_video_initialized = True
    # a file is not dubbed by the site, so nothing is served per language
    block.streams = Streams()
    block.audio = AudioControl(block)
    block.stream = StreamControl(block)
    # what is loaded is the quality tests' business; here only that it is
    mocker.patch.object(block.stream, "load_quality")

    return block


def test_picking_a_track_by_hand_records_that_it_was_picked(mocker):
    block = _block(mocker)

    block.audio.set_track(1)

    assert block.video_params.audio_selection == AudioLanguage(tag="jpn")
    block.video_driver.set_audio_track.assert_called_once_with(1)


def test_disabling_audio_is_a_choice_of_its_own(mocker):
    """Silence is not a track, and is not remembered as one."""

    block = _block(mocker)

    block.audio.set_track(DISABLED_TRACK)

    assert block.video_params.audio_selection == AudioDisabled()


def test_going_back_to_preferred_applies_the_language_again(mocker):
    block = _block(mocker, "ja")

    block.audio.apply_preference()

    assert block.video_params.audio_selection == AudioPreferred()
    block.video_driver.set_audio_track.assert_called_once_with(1)


def test_going_back_to_preferred_keeps_the_track_when_nothing_matches(mocker):
    """Nothing here is in a language that was asked for, and audio is on."""

    block = _block(mocker, "de")
    block.video_driver.cur_audio_track_id = 0

    block.audio.apply_preference()

    assert block.video_params.audio_selection == AudioPreferred()
    block.video_driver.set_audio_track.assert_not_called()


def test_going_back_to_preferred_lifts_a_disable_even_with_no_match(mocker):
    """Otherwise "disable" would be a one-way door on an untagged video."""

    block = _block(mocker, "de")
    block.video_params.audio_selection = AudioDisabled()
    block.video_driver.cur_audio_track_id = DISABLED_TRACK

    block.audio.apply_preference()

    assert block.video_params.audio_selection == AudioPreferred()
    block.video_driver.set_audio_track.assert_called_once_with(0)


def test_going_back_to_preferred_refetches_a_dubbed_stream(mocker):
    """There is only one track in hand, and it is the one being left behind."""

    block = _block(mocker, "en")
    block.streams = Streams(
        {
            language: Stream(url="http://host/s", protocol="http", language=language)
            for language in ("tlh", "en")
        }
    )
    block.load.stream = OpenedStream(audio_language="tlh")

    block.audio.apply_preference()

    block.reset.assert_called_once()
    block.stream.load_quality.assert_called_once()


def test_the_preferred_track_is_found_by_language(mocker):
    block = _block(mocker, "English")

    assert block.audio.preferred_track_id == 0


NAMESAKES = {0: _track("eng"), 1: _track("eng"), 2: _track("jpn")}


def test_a_pick_is_remembered_by_language_where_that_names_one_track(mocker):
    """An id is only as good as the media it was read from."""

    block = _block(mocker)

    block.audio.set_track(1)

    assert block.video_params.audio_selection == AudioLanguage(tag="jpn")


def test_a_pick_falls_back_to_the_id_where_two_tracks_share_a_language(mocker):
    """Commentary and feature are both English; only the id tells them apart."""

    block = _block(mocker, tracks=NAMESAKES)

    block.audio.set_track(1)

    assert block.video_params.audio_selection.id == 1


def test_a_pick_falls_back_to_the_id_for_an_untagged_track(mocker):
    block = _block(mocker)

    block.audio.set_track(2)

    assert block.video_params.audio_selection.id == 2


def test_namesakes_are_spotted_across_spellings_of_the_same_language(mocker):
    """ "eng" and "en" are one language however the container spelled them."""

    block = _block(mocker, tracks={0: _track("eng"), 1: _track("en")})

    block.audio.set_track(0)

    assert block.video_params.audio_selection.id == 0


def test_a_language_keyed_pick_survives_new_track_ids(mocker):
    """The stream was demuxed again and everything moved up one."""

    player = _player(mocker, selection=AudioLanguage(tag="jpn"))
    player._tracks_manager.audio_tracks = {7: _track("eng"), 8: _track("jpn")}

    assert _wanted(player) == 8


def test_an_id_keyed_pick_is_used_where_no_language_was_stored(mocker):
    player = _player(mocker, selection=AudioTrackId(id=2))

    assert _wanted(player) == 2


def test_a_language_this_source_does_not_carry_falls_back_to_the_preference(mocker):
    """What was asked for is not here, so what is left is what was asked of it."""

    player = _player(mocker, "ja", selection=AudioLanguage(tag="kor"))

    assert _wanted(player) == 1


def test_going_back_to_preferred_forgets_the_pick(mocker):
    block = _block(mocker, "ja")
    block.video_params.audio_selection = AudioLanguage(tag="fre")

    block.audio.apply_preference()

    assert block.video_params.audio_selection == AudioPreferred()


def test_disabling_audio_sticks_while_a_video_is_still_reloading(mocker):
    """A language switch reloads, and the click lands before it is done."""

    block = _block(mocker)
    block.is_video_initialized = False

    block.audio.set_track(DISABLED_TRACK)

    assert block.video_params.audio_selection == AudioDisabled()
    block.video_driver.set_audio_track.assert_not_called()

    # what the load then settles on
    assert _wanted(_player_for(block)) == DISABLED_TRACK


def test_picking_a_language_after_a_disable_is_not_still_silent(mocker):
    """One field holds the choice, so the disable cannot outlive it."""

    video = Video(uri="http://example.com/a.mp4")
    video.audio_selection = AudioDisabled()

    # the viewer now picks a language from the dubbed stream's menu
    video.audio_selection = AudioLanguage(tag="tlh")

    # VLC is handed one rendition per language, and it may name none of them
    assert wanted_audio_track_id(video, {0: _track(None)}) is None


def test_a_language_nothing_answers_to_leaves_the_video_speaking(mocker):
    """Falling back on the preference, never on the silence of a disable."""

    video = Video(uri="http://example.com/a.mp4")
    video.audio_selection = AudioLanguage(tag="kor")

    assert wanted_audio_track_id(video, TRACKS) != DISABLED_TRACK


def _player_for(block):
    player = SimpleNamespace(
        media_input=SimpleNamespace(video=block.video_params),
        _tracks_manager=SimpleNamespace(audio_tracks=block.audio.tracks),
    )
    return player


def test_a_video_left_on_its_own_default_ignores_the_languages(mocker):
    """The whole point of the default: a standing preference is not always wanted."""

    player = _player(mocker, "ja", selection=AudioDefault())

    assert _wanted(player) is None
