"""Where a cell has got to, `VideoBlock.phase`: what each thing asked of it does in
every phase, and that what one counts down to goes no further than it."""

import pytest

from gridplayer.models.stream import STREAM_QUALITY_AUTO, Stream, Streams
from gridplayer.models.video import Video
from gridplayer.params.static import NetworkRetryMode, VideoInitialState
from gridplayer.utils.url_resolve.static import ResolvedVideo
from gridplayer.utils.url_resolve.url_resolve import VideoURLResolver
from gridplayer.widgets.cell_phase import CellPhase, may_follow

LINK = "https://site.example/watch"

STOPPED, WAITING, LOADING = CellPhase.STOPPED, CellPhase.WAITING, CellPhase.LOADING
RECONNECTING, READY = CellPhase.RECONNECTING, CellPhase.READY
FAILED, CLOSING = CellPhase.FAILED, CellPhase.CLOSING

PLAYING, PAUSED = VideoInitialState.PLAYING, VideoInitialState.PAUSED
NOT_PLAYED = VideoInitialState.STOPPED


def _resolve(cell):
    streams = Streams(
        {
            quality: Stream(url=f"http://host/{quality}", protocol="http")
            for quality in ("360p", "720p")
        }
    )
    cell.opening.take_resolved(ResolvedVideo(title="t", is_live=False, streams=streams))


@pytest.fixture
def cell_in(mocker, make_video_block):
    """A cell brought to a phase as it is in the app, its link's streams known
    by then, where they can be: it had played."""

    mocker.patch.object(VideoURLResolver, "resolve")

    def _make(phase):
        cell = make_video_block()
        cell.resize(640, 360)
        video = Video(
            uri=LINK,
            playback_state=PLAYING,
            network_retry_mode=NetworkRetryMode.INFINITE,
            stream_quality=STREAM_QUALITY_AUTO,
        )

        if phase is WAITING:
            cell.ctx.lists.wait_for_list(video.id)

        cell.set_video(video)

        if phase not in {WAITING, LOADING}:
            _resolve(cell)

        if phase is STOPPED:
            cell.stop_playback()
        elif phase is RECONNECTING:
            cell.network_error()
        elif phase is FAILED:
            cell.video_params.network_retry_mode = NetworkRetryMode.OFF
            cell.network_error()
        elif phase is CLOSING:
            cell.enter(CLOSING)

        assert cell.phase is phase
        return cell

    return _make


def _resized(cell):
    cell.resize(1280, 720)
    cell.stream.schedule_adapt()
    cell.stream._adapt()


ASKED = {
    "play": lambda cell: cell.set_pause(False),
    "pause": lambda cell: cell.set_pause(True),
    "the same again": lambda cell: cell.navigation.switch_to(LINK),
    "reload": lambda cell: cell.reload(),
    "stop": lambda cell: cell.stop_playback(),
    "resized": _resized,
}

# what is asked: in each phase, where that brings it, whether to play, and whether
# a load is begun
EXPECTED = {
    "play": {
        STOPPED: (LOADING, PLAYING, True),
        WAITING: (WAITING, PLAYING, False),
        LOADING: (LOADING, PLAYING, False),
        RECONNECTING: (LOADING, PLAYING, True),
        READY: (READY, PLAYING, False),
        FAILED: (FAILED, PLAYING, False),
        CLOSING: (CLOSING, PLAYING, False),
    },
    "pause": {
        STOPPED: (STOPPED, NOT_PLAYED, False),
        WAITING: (WAITING, PAUSED, False),
        LOADING: (LOADING, PAUSED, False),
        RECONNECTING: (RECONNECTING, PAUSED, False),
        READY: (READY, PAUSED, False),
        FAILED: (FAILED, PLAYING, False),
        CLOSING: (CLOSING, PLAYING, False),
    },
    "the same again": {
        STOPPED: (LOADING, PLAYING, True),
        WAITING: (WAITING, PLAYING, False),
        LOADING: (LOADING, PLAYING, False),
        RECONNECTING: (LOADING, PLAYING, True),
        READY: (READY, PLAYING, False),
        FAILED: (LOADING, PLAYING, True),
        CLOSING: (CLOSING, PLAYING, False),
    },
    "reload": {
        STOPPED: (STOPPED, NOT_PLAYED, False),
        WAITING: (WAITING, PLAYING, False),
        LOADING: (LOADING, PLAYING, True),
        RECONNECTING: (LOADING, PLAYING, True),
        READY: (LOADING, PLAYING, True),
        FAILED: (LOADING, PLAYING, True),
        CLOSING: (CLOSING, PLAYING, False),
    },
    "stop": {
        phase: (STOPPED, NOT_PLAYED, False) for phase in CellPhase if phase != CLOSING
    }
    | {CLOSING: (CLOSING, PLAYING, False)},
    # opened again from the link known already, which looks nothing up
    "resized": {
        STOPPED: (STOPPED, NOT_PLAYED, False),
        WAITING: (WAITING, PLAYING, False),
        LOADING: (LOADING, PLAYING, False),
        RECONNECTING: (RECONNECTING, PLAYING, False),
        READY: (READY, PLAYING, False),
        FAILED: (FAILED, PLAYING, False),
        CLOSING: (CLOSING, PLAYING, False),
    },
}

PHASES = [phase for phase in CellPhase if phase is not CellPhase.EMPTY]


def _counts_only_what_its_phase_does(cell) -> bool:
    # the count to fitting a stream to its size may run in any, and does nothing
    # but in READY: "resized", in what is asked
    recovery = cell.recovery

    return (
        recovery._retry_timer.isActive() == (cell.phase is RECONNECTING)
        and (not recovery.is_skip_counting or cell.phase is FAILED)
        and (not recovery._stall_timer.isActive() or cell.phase is READY)
    )


@pytest.mark.parametrize("phase", PHASES, ids=lambda phase: phase.name)
@pytest.mark.parametrize("asked", ASKED)
def test_what_is_asked_of_a_cell_does_as_its_phase_has_it(cell_in, asked, phase):
    cell = cell_in(phase)
    VideoURLResolver.resolve.reset_mock()

    ASKED[asked](cell)

    is_load_begun = VideoURLResolver.resolve.called
    assert (cell.phase, cell.video_params.playback_state, is_load_begun) == (
        EXPECTED[asked][phase]
    )
    assert _counts_only_what_its_phase_does(cell)


def test_resized_the_stream_that_fits_is_opened(cell_in):
    cell = cell_in(READY)
    before = cell.video_driver
    assert cell.stream.quality_playing == "360p"

    _resized(cell)

    assert cell.stream.quality_playing == "720p"
    assert cell.video_driver is not before


@pytest.mark.parametrize("phase", PHASES, ids=lambda phase: phase.name)
def test_what_the_others_ask_goes_by_the_phase(cell_in, phase):
    cell = cell_in(phase)

    assert cell.is_stopped == (phase is STOPPED)
    assert cell.is_error == (phase is FAILED)
    assert cell.is_closing == (phase is CLOSING)
    assert cell.is_playable == (phase in {READY, STOPPED})
    assert cell.is_loading == (phase in {WAITING, LOADING, RECONNECTING})


@pytest.mark.parametrize(
    ("before", "phase"),
    [
        (STOPPED, READY),
        (WAITING, READY),
        (RECONNECTING, READY),
        (FAILED, READY),
        (STOPPED, RECONNECTING),
        (FAILED, RECONNECTING),
        (CLOSING, LOADING),
    ],
)
def test_a_step_that_makes_no_sense_is_one(before, phase):
    assert not may_follow(before, phase)


def test_one_closing_begins_nothing(cell_in, mocker):
    cell = cell_in(CLOSING)
    told = mocker.patch.object(cell, "_tell_wrong_step")

    cell.enter(LOADING)

    told.assert_called_once_with(CLOSING, LOADING)
    assert cell.is_closing


def test_a_wrong_step_is_taken_all_the_same_for_the_cell_to_go_on(cell_in, mocker):
    cell = cell_in(FAILED)
    told = mocker.patch.object(cell, "_tell_wrong_step")

    cell.enter(READY)

    told.assert_called_once_with(FAILED, READY)
    assert cell.phase is READY
