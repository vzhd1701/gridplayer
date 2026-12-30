"""A stream opened again with its link kept, in another size or language: only
where the cell plays it, or is asked to, and never beside another load."""

import pytest

from gridplayer.models.audio_selection import AudioLanguage
from gridplayer.models.stream import STREAM_QUALITY_AUTO, Stream, Streams
from gridplayer.models.video import Video
from gridplayer.params.static import NetworkRetryMode, VideoInitialState
from gridplayer.utils.url_resolve.static import ResolvedVideo
from gridplayer.utils.url_resolve.url_resolve import VideoURLResolver

FRENCH, ENGLISH = AudioLanguage(tag="fr"), AudioLanguage(tag="en")


@pytest.fixture
def cell(mocker, make_video_block):
    """A stream playing, on Auto, in the smallest of its three sizes."""

    mocker.patch.object(VideoURLResolver, "resolve")

    block = make_video_block()
    block.resize(400, 300)
    block.set_video(
        Video(
            uri="https://site.example/watch",
            stream_quality=STREAM_QUALITY_AUTO,
            playback_state=VideoInitialState.PLAYING,
            network_retry_mode=NetworkRetryMode.TIMES,
            network_retry_times=3,
        )
    )
    _resolve(block, _sizes())
    assert block.is_video_initialized
    assert block.stream.quality_playing == "360p"

    return block


def _sizes():
    return Streams(
        {
            size: Stream(url=f"http://host/{size}", protocol="http")
            for size in ("360p", "720p", "1080p")
        }
    )


def _resolve(block, streams):
    block.opening.take_resolved(
        ResolvedVideo(title="t", is_live=False, streams=streams)
    )


def _settle_at(block, height):
    """Resized, and its size kept for as long as it takes."""

    block.resize(400, height)
    block.stream._adapt_timer.stop()
    block.stream._adapt()


def test_playing_it_is_opened_in_the_size_that_fits(cell):
    _settle_at(cell, 1080)

    assert cell.stream.quality_playing == "1080p"


def test_stopped_and_resized_it_stays_stopped(cell):
    """It opened again, and stood there paused."""

    cell.stop_playback()

    _settle_at(cell, 1080)

    assert cell.is_stopped
    assert not cell.has_driver


def test_stopped_the_quality_picked_is_kept_for_when_it_plays(cell):
    cell.stop_playback()

    cell.stream.switch_quality("720p")

    assert not cell.has_driver

    cell.set_pause(False)
    _resolve(cell, _sizes())

    assert cell.stream.quality_playing == "720p"


def test_stopped_the_language_picked_is_kept_for_when_it_plays(cell):
    streams = Streams(
        {
            f"360p {language}": Stream(
                url=f"http://host/{language}", protocol="http", language=language
            )
            for language in ("en", "fr")
        }
    )
    cell.video_params.audio_selection = ENGLISH
    cell.reload()
    _resolve(cell, streams)
    assert cell.stream.audio_language_playing == "en"
    cell.stop_playback()

    cell.stream.set_audio_language("fr")

    assert not cell.has_driver
    assert cell.video_params.audio_selection == FRENCH

    cell.set_pause(False)
    _resolve(cell, streams)

    assert cell.stream.audio_language_playing == "fr"


def test_resized_as_it_reconnects_it_is_left_to_that(cell):
    """It opened, and was opened once more by the count over it."""

    cell.network_error()
    assert cell.recovery._retry_timer.isActive()

    _settle_at(cell, 1080)

    assert cell.recovery._retry_timer.isActive()
    assert not cell.has_driver


def test_a_quality_picked_as_it_reconnects_is_opened_there_and_then(cell):
    cell.network_error()

    cell.stream.switch_quality("720p")

    assert cell.stream.quality_playing == "720p"
    assert cell.is_video_initialized
    assert not cell.recovery._retry_timer.isActive()


def test_a_quality_picked_once_it_failed_is_tried(cell):
    cell.error()
    told = []
    cell.is_meant_to_play_change.connect(lambda: told.append(cell.is_meant_to_play))

    cell.stream.switch_quality("720p")

    assert not cell.is_error
    assert cell.stream.quality_playing == "720p"
    assert told[-1] is True
