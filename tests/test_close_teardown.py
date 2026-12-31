from unittest.mock import MagicMock

import pytest
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QWidget

from gridplayer.models.video import Video
from gridplayer.params.static import VideoInitialState
from gridplayer.player.manager import Context
from gridplayer.player.managers.video_blocks import VideoBlocksManager
from gridplayer.player.managers.window_state import WindowStateManager
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.utils.url_resolve.url_resolve import VideoURLResolver
from gridplayer.widgets.cell_hold import CellHold
from gridplayer.widgets.cell_phase import CellPhase
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_frame_dummy import VideoFrameDummy
from gridplayer.widgets.video_frame_vlc_sw import VideoFrameVLCSW
from gridplayer.widgets.video_overlay import OverlayMode
from gridplayer.widgets.video_status import LoadStage, StepState
from tests.support.blocks import StandInCell, block_context
from tests.support.managers import app_of
from tests.support.vlc import with_no_driver

_StubSWFrame = with_no_driver(VideoFrameVLCSW)


class _StubBlock(StandInCell):
    def __init__(self, events, name):
        self._events = events
        self.id = name
        self.video_id = name
        self.video_params = MagicMock()
        self.is_meant_to_play = True
        self.can_reopen = False

    def geometry(self):
        return f"place of {self.id}"

    def hide(self):
        self._events.append(("hide", self.id))

    def isVisible(self):
        return True

    def show_reloading(self):
        self._events.append(("reloading", self.id))

    def cleanup_start(self):
        self._events.append(("start", self.id))

    def release_player(self):
        self._events.append(("release", self.id))

    def close_silently(self):
        self._events.append(("close", self.id))


@pytest.fixture
def blocks_manager():
    """The manager, and a way to give it blocks to close.

    The parent is held for the length of the test rather than returned
    with the manager: dropped, Qt takes the manager down with it, and
    every use of it raises about a deleted C++ object.
    """

    parent = QWidget()
    manager = VideoBlocksManager(context=Context(), parent=parent)
    events = []
    parent.repaint = lambda: events.append(("repaint",))

    def _with_blocks(*names):
        for name in names:
            block = _StubBlock(events, name)
            manager._ctx.video_blocks.append(block)
            manager.close_all_signal.connect(block.close_silently)
        return events

    yield manager, _with_blocks

    parent.deleteLater()


def test_frame_cleanup_start_does_not_wait():
    frame = _StubSWFrame(process_manager=MagicMock(), vlc_options=[])

    frame.cleanup_start()

    frame.video_driver.cleanup_start.assert_called_once()
    frame.video_driver.cleanup_wait.assert_not_called()


def test_frame_cleanup_start_is_idempotent():
    frame = _StubSWFrame(process_manager=MagicMock(), vlc_options=[])

    frame.cleanup_start()
    frame.cleanup()

    frame.video_driver.cleanup_start.assert_called_once()
    frame.video_driver.cleanup_wait.assert_called_once()


def test_close_all_starts_every_player_before_closing_any(blocks_manager):
    manager, with_blocks = blocks_manager
    events = with_blocks("a", "b", "c")

    manager.close_all()

    assert [e for e in events if e[0] in ("start", "close")] == [
        ("start", "a"),
        ("start", "b"),
        ("start", "c"),
        ("close", "a"),
        ("close", "b"),
        ("close", "c"),
    ]


def test_close_all_takes_every_video_off_screen_before_any_is_waited_on(
    blocks_manager,
):
    """The window is not painted while the players let go, one by one:
    whatever was still on show played on and went black in turn, and the
    grid's empty cell came up only after the last of them, the window blank
    until then."""
    manager, with_blocks = blocks_manager
    events = with_blocks("a", "b", "c")
    manager.video_count_changed.connect(lambda count: events.append(("count", count)))

    manager.close_all()

    assert events[:6] == [
        ("hide", "a"),
        ("hide", "b"),
        ("hide", "c"),
        # the grid lays itself out without them on this, empty cell and all
        ("count", 0),
        ("repaint",),
        ("start", "a"),
    ]


def test_remove_videos_starts_every_player_before_closing_any(blocks_manager):
    """And off screen, the grid laid out and painted without them, before
    any wait, as close_all does it."""
    manager, with_blocks = blocks_manager
    events = with_blocks("a", "b")
    manager.video_count_changed.connect(lambda count: events.append(("count", count)))

    manager.remove_videos(["a", "b"])

    assert events == [
        ("hide", "a"),
        ("hide", "b"),
        ("count", 0),
        ("repaint",),
        ("start", "a"),
        ("start", "b"),
        ("close", "a"),
        ("close", "b"),
    ]


def test_reload_keeps_the_cells_until_new_ones_take_their_places(blocks_manager):
    """Closed first, the grid was shown empty, its empty cell and all, until
    the players were started again and the new cells came."""
    manager, with_blocks = blocks_manager
    events = with_blocks("a", "b")
    manager.video_count_changed.connect(lambda count: events.append(("count", count)))
    manager.reload_all_closed.connect(lambda: events.append(("restart",)))
    manager.videos_reloaded.connect(
        lambda cells: events.append(
            ("reloaded", {old.id: new.id for old, new in cells.items()})
        )
    )

    names = {id(block.video_params): block.id for block in manager._ctx.video_blocks}

    places, held = [], []
    manager._ctx.video_blocks.by_id("b").holds = {CellHold.AWAY}

    def _add(video, place, holds):
        places.append(place)
        held.append(holds)
        block = _StubBlock(events, names[id(video)] + "'")
        manager._ctx.video_blocks.append(block)
        events.append(("add", block.id))
        return block

    manager._add_video_block = _add

    manager.reload_videos()

    assert events == [
        # said by all before any player lets go, and those started at once
        ("reloading", "a"),
        ("reloading", "b"),
        ("start", "a"),
        ("start", "b"),
        ("release", "a"),
        ("release", "b"),
        ("restart",),
        # swapped for the new ones in one go, the window not painted between
        ("hide", "a"),
        ("hide", "b"),
        ("close", "a"),
        ("close", "b"),
        ("add", "a'"),
        ("add", "b'"),
        # the same videos: no change of count
        ("reloaded", {"a": "a'", "b": "b'"}),
    ]
    assert [block.id for block in manager._ctx.video_blocks] == ["a'", "b'"]
    assert places == ["place of a", "place of b"]
    assert held == [frozenset(), {CellHold.AWAY}]


def _playing_counts(manager):
    counts = []
    manager.playings_videos_count_changed.connect(counts.append)
    return counts


@pytest.mark.parametrize(
    "close",
    [
        lambda manager: manager.close_single("a"),
        lambda manager: manager.remove_videos(["a"]),
        lambda manager: manager.close_all(),
    ],
    ids=["single", "some", "all"],
)
def test_the_last_one_playing_closed_none_is_said_to_play(blocks_manager, close):
    """The computer was kept awake with no video open."""
    manager, with_blocks = blocks_manager
    with_blocks("a")
    counts = _playing_counts(manager)

    close(manager)

    assert counts[-1] == 0


def test_reloaded_all_play_on_without_a_moment_of_none_playing(blocks_manager):
    """The screen would be let go off and kept on again."""
    manager, with_blocks = blocks_manager
    events = with_blocks("a", "b")
    counts = _playing_counts(manager)

    names = iter(("c", "d"))

    def _add(_video, _place, _holds):
        block = _StubBlock(events, next(names))
        manager._ctx.video_blocks.append(block)
        # as a cell has it told as it is made
        manager.playing_count_change()
        return block

    manager._add_video_block = _add

    manager.reload_videos()

    assert counts == [2]


def test_reload_with_no_cells_restarts_the_players(blocks_manager):
    manager, _ = blocks_manager
    restarts = []
    manager.reload_all_closed.connect(lambda: restarts.append(True))

    manager.reload_videos()

    assert restarts == [True]


@pytest.fixture
def cell(mocker, tmp_path):
    """A cell on show in a window, on a player that is not there."""

    mocker.patch.object(VideoURLResolver, "resolve")

    settings = Settings()
    real_settings = settings.settings
    settings.settings = QSettings(
        str(tmp_path / "test.ini"), QSettings.Format.IniFormat
    )

    context = block_context()

    window = QWidget()
    window.resize(640, 360)
    block = VideoBlock(video_driver=VideoFrameDummy, context=context, parent=window)
    block.resize(640, 360)
    window.show()
    block.show()

    yield block, window

    if not block.is_closing:
        block.close_silently()
    VideoBlock.cleanup(block)
    window.deleteLater()

    settings.settings = real_settings
    PlaylistSettings().clear()


def test_a_cell_closed_is_off_screen_before_its_player_is_waited_on(cell):
    """A hardware video's cell, once its player lets go, shows what was
    painted there before its picture came, the loading status, and the
    window is not painted while the player is waited on."""
    block, window = cell
    seen = []
    window.repaint = lambda: seen.append("painted")
    block.cleanup = lambda: seen.append(
        "waited off screen" if block.isHidden() else "waited on show"
    )

    block.close()

    assert seen == ["painted", "waited off screen"]


def test_a_cell_closed_off_screen_leaves_the_window_be(cell):
    """Closing them all takes them off screen and paints the window once,
    rather than once for each."""
    block, window = cell
    seen = []
    window.repaint = lambda: seen.append("painted")
    block.cleanup = lambda: seen.append("waited")
    block.hide()

    block.close_silently()

    assert seen == ["waited"]


@pytest.mark.parametrize(
    ("uri", "said", "steps"),
    [
        ("file", "Opening…", ()),
        (
            "https://example.com/v.m3u8",
            "Resolving the link…",
            (StepState.CURRENT, StepState.TODO),
        ),
    ],
)
def test_reloading_says_so_over_the_video_as_a_new_cell_does(
    cell, tmp_path, uri, said, steps
):
    block, _ = cell

    if uri == "file":
        uri = tmp_path / "a.mp4"
        uri.touch()

    block.set_video(Video(uri=uri))
    block.status.show_stage(LoadStage.VIDEO, "Buffering 100%")
    block.video_status.hide()

    block.show_reloading()

    assert not block.video_status.isHidden()
    assert block.video_status.status_text == said
    assert tuple(state for _, state in block.video_status.steps) == steps
    assert block.overlay.mode is OverlayMode.LOADING
    assert block.has_driver

    block.release_player()

    assert not block.has_driver


def test_a_video_or_a_player_that_is_not_there_is_asked_about_first(cell):
    block, _ = cell

    assert not block.has_video
    assert not block.has_driver
    with pytest.raises(RuntimeError, match="no video yet"):
        _ = block.video_params
    with pytest.raises(RuntimeError, match="no video opened"):
        _ = block.video_driver

    video = Video(uri="/video.mp4")
    block.video_params = video

    assert block.has_video
    assert block.video_params is video


def test_a_cell_closed_says_so_as_a_window_does(cell):
    block, _ = cell

    assert block.close() is True
    # and again, with nothing left to do
    assert block.close() is True


def test_reloading_leaves_a_stopped_cell_stopped(cell, tmp_path):
    block, _ = cell
    path = tmp_path / "a.mp4"
    path.touch()
    block.set_video(Video(uri=path, playback_state=VideoInitialState.STOPPED))

    block.show_reloading()

    assert block.video_status.isHidden()
    assert block.overlay.mode is OverlayMode.STOPPED


def _playing(block, path):
    block.set_video(Video(uri=path))
    block.status.show_stage(LoadStage.VIDEO, "Buffering 100%")
    block.video_status.hide()


def test_a_cell_stopped_is_painted_stopped_before_its_player_is_waited_on(
    cell, tmp_path
):
    """A hardware video's window, gone, shows what was painted under it
    before its picture came, the loading status, until the cell is painted
    again; the window is not painted while the player is waited on."""
    block, _ = cell
    path = tmp_path / "a.mp4"
    path.touch()
    _playing(block, path)

    seen = []
    block.repaint = lambda: seen.append(
        "painted" if block.video_status.isHidden() else "painted with status"
    )
    block.video_driver.cleanup = lambda: seen.append("waited")

    block.stop_playback()

    assert seen == ["painted", "waited"]


@pytest.mark.parametrize("how", ["reload", "next"])
def test_a_load_begun_again_says_so_while_the_old_player_is_waited_on(
    cell, tmp_path, how
):
    """Not how far the load before it got, painted over the video as the
    old player lets go."""
    block, _ = cell
    path = tmp_path / "a.mp4"
    other = tmp_path / "b.mp4"
    path.touch()
    other.touch()
    _playing(block, path)

    seen = []
    block.video_driver.cleanup = lambda: seen.append(
        (block.video_status.isHidden(), block.video_status.status_text)
    )

    if how == "reload":
        block.reload()
    else:
        block.navigation.switch_to(other)

    assert seen == [(False, "Opening…")]


def _window_state_manager(playlist):
    window = QWidget()
    app = app_of(playlist=playlist)

    return WindowStateManager(context=Context(), app=app, parent=window), window, app


def test_close_event_hides_window_before_tearing_players_down(mocker):
    mocker.patch("gridplayer.player.managers.window_state.force_terminate")

    events = []
    manager, window, _ = _window_state_manager(
        {
            "check_playlist_save": lambda: (events.append("ask"), True)[1],
            "remember_last_playlist": lambda: events.append("remember"),
            "cmd_force_close_playlist": lambda: events.append("close"),
        }
    )
    mocker.patch.object(window, "hide", side_effect=lambda: events.append("hide"))

    manager.closeEvent(MagicMock())

    assert events == ["ask", "remember", "hide", "close"]


def test_close_event_keeps_window_when_save_is_cancelled(mocker):
    terminate = mocker.patch("gridplayer.player.managers.window_state.force_terminate")

    manager, _, app = _window_state_manager(
        {
            "check_playlist_save": lambda: False,
            "remember_last_playlist": MagicMock(),
            "cmd_force_close_playlist": MagicMock(),
        }
    )
    event = MagicMock()

    assert manager.closeEvent(event) is True

    event.ignore.assert_called_once()
    app.playlist.remember_last_playlist.assert_not_called()
    app.playlist.cmd_force_close_playlist.assert_not_called()
    terminate.assert_not_called()


def test_videos_closed_are_said_to_be_gone_at_once(blocks_manager):
    """The active one among them too, in the middle of a reload's batch, before
    anything else can reach it."""

    manager, with_blocks = blocks_manager
    with_blocks("a", "b")
    removed = []
    manager.videos_removed.connect(removed.append)
    blocks = list(manager._ctx.video_blocks)

    with manager.batch():
        manager.close_all()

        assert removed == [blocks]


class TestPausedWhileLoading:
    """A cell of a reload, as Single Mode is left or the window is back
    before it is up: a load begun over the one under way could leave it
    paused for good."""

    @pytest.fixture
    def loading(self, cell, mocker):
        block, _ = cell
        block.video_params = Video(uri="/video.mp4")
        block.video_params.playback_state = VideoInitialState.PAUSED
        block.video_driver = mocker.Mock(is_video_initialized=False)
        block.opening.start = mocker.Mock()
        block.enter(CellPhase.LOADING)
        yield block
        block.video_driver = None

    def _loaded(self, block, is_paused=True):
        block.video_driver.is_video_initialized = True
        block.enter(CellPhase.READY)
        block.playback_status_changed(is_paused)

    def test_it_plays_once_loaded_with_no_second_load(self, loading):
        loading.set_pause(False)

        loading.opening.start.assert_not_called()
        assert loading.is_meant_to_play

        self._loaded(loading)

        loading.video_driver.set_pause.assert_called_once_with(False)

    def test_paused_again_before_it_is_up_it_stays_paused(self, loading):
        loading.set_pause(False)
        loading.set_pause(True)

        self._loaded(loading)

        loading.video_driver.set_pause.assert_not_called()
        assert loading.video_params.is_paused

    def test_one_loading_to_play_is_left_to(self, loading):
        loading.video_params.playback_state = VideoInitialState.PLAYING

        loading.set_pause(False)
        self._loaded(loading, is_paused=False)

        loading.opening.start.assert_not_called()
        loading.video_driver.set_pause.assert_not_called()

    def test_a_stopped_one_is_loaded_to_play(self, loading):
        loading.video_driver = None
        loading.stop_playback()

        loading.set_pause(False)

        loading.opening.start.assert_called_once()


@pytest.mark.parametrize("how", ["stopped", "another video"])
def test_a_cell_done_with_a_live_stream_is_not_reloaded_by_its_timer(
    cell, tmp_path, how
):
    """Auto Reload is a live stream's: its timer went on, and opened what the
    cell had on next again, over and over."""
    block, _ = cell
    first, second = tmp_path / "a.mp4", tmp_path / "b.mp4"
    first.touch()
    second.touch()
    _playing(block, first)
    # what comes next not loaded yet, or never
    block.opening.finish = lambda: None
    block.stream._reload_timer.start(60_000)

    if how == "stopped":
        block.stop_playback()
    else:
        block.navigation.switch_to(second)

    assert not block.stream._reload_timer.isActive()


def test_a_live_stream_reloaded_is_reloaded_by_its_timer_still(cell, tmp_path):
    block, _ = cell
    path = tmp_path / "a.mp4"
    path.touch()
    _playing(block, path)
    block.opening.finish = lambda: None
    block.stream._reload_timer.start(60_000)

    block.reload()

    assert block.stream._reload_timer.isActive()
