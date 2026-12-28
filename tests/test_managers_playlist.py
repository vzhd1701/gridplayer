import json
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call
from uuid import uuid4

import pytest
from PyQt6 import sip
from PyQt6.QtWidgets import QMessageBox, QWidget

from gridplayer.models import read_what_fits as read_what_fits_module
from gridplayer.models.audio_selection import AudioExternal
from gridplayer.models.bookmark import Bookmark
from gridplayer.models.file_bookmarks import FileBookmarks
from gridplayer.models.grid_state import GridCell, GridState
from gridplayer.models.overlay_rules import OVERLAY_SETTINGS, OverlayRules
from gridplayer.models.playlist import (
    FORMAT_ID,
    FORMAT_VERSION,
    Playlist,
    Snapshot,
    UnsupportedPlaylistVersion,
)
from gridplayer.models.video import Video
from gridplayer.params.static import (
    AudioChannelMode,
    GridMode,
    OverlayPart,
    OverlayShow,
    SeekSyncMode,
    UnsavedChangesMode,
    VideoCellViewMode,
    VideoEndAction,
    VideoInitialState,
    VideoTransform,
)
from gridplayer.player.managers.background import BACKGROUND_SETTINGS
from gridplayer.player.managers.playlist import PlaylistManager
from gridplayer.playlist_settings import (
    SAVE_ALL_KEY,
    PlaylistSettings,
    grid_overrides_from_state,
)
from gridplayer.settings import Settings, _default_settings
from tests.support.managers import app_of, video_shown_alone


class _Playlist:
    def __init__(self, error=None):
        self.error = error
        self.saved_to = None

    def save(self, filename):
        if self.error is not None:
            raise self.error
        self.saved_to = filename

    def dumps(self):
        return "#GRIDPLAYER\n"


@pytest.fixture(autouse=True)
def _settings_get(mocker):
    """Answer with the shipped defaults, never with this machine's settings."""

    mocker.patch.object(Settings(), "get", side_effect=_default_settings.__getitem__)


def _with_no_videos(ctx):
    """No video shown alone, for the window's title, unless said."""

    if not hasattr(ctx, "video_blocks"):
        ctx.video_blocks = []

    return ctx


def _app(ctx):
    """The other managers, answering as a player's without any bookmarks or
    lists would."""

    return app_of(
        add_videos={"add_media": Mock()},
        grid={
            "grid_state": lambda: ctx.grid_state,
            "apply_grid_config": Mock(return_value=True),
            "cmd_shuffle_layout": Mock(),
            "layout_order": list,
        },
        bookmarks={
            "bookmarks_to_save": list,
            "is_shared": lambda: True,
            "confirm_bookmarks_shared": lambda _is_shared: True,
            "forget_bookmarks_of_cells_gone": lambda: None,
            "bookmarks_page": lambda _window: None,
        },
        lists={
            "lists_to_save": list,
            "forget_left_lists": lambda: None,
            "let_go_of_list_window": lambda: True,
            "lists_page": lambda _window: None,
        },
        single_mode={"video_shown_alone": lambda: video_shown_alone(ctx)},
        snapshots={"snapshots": lambda: ctx.snapshots},
        window_state={"window_state": lambda: None},
    )


# the managers' parents, deleted after each test with what they hold: their
# timers would otherwise go on firing into later tests, the stand-in contexts
# lacking what the real one has
_parents = []


@pytest.fixture(autouse=True)
def _delete_parents():
    yield
    while _parents:
        parent = _parents.pop()
        if not sip.isdeleted(parent):
            sip.delete(parent)


def _make_manager(ctx=None):
    parent = QWidget()
    _parents.append(parent)
    ctx = _with_no_videos(SimpleNamespace() if ctx is None else ctx)
    manager = PlaylistManager(context=ctx, app=_app(ctx), parent=parent)
    return manager, parent


def _video(name):
    return Video(
        id=uuid4(),
        uri=f"http://example.com/{name}.mp4",
        end_action=VideoEndAction.LOOP_FILE,
        is_start_random=False,
        cell_view_mode=VideoCellViewMode.FILL,
        is_muted=True,
        is_paused=False,
        transform=VideoTransform.NONE,
        stream_quality="best",
        auto_reload_timer_min=0,
        audio_channel_mode=AudioChannelMode.UNSET,
    )


def _playlist(videos, shuffle_on_load):
    return Playlist(
        videos=videos,
        shuffle_on_load=shuffle_on_load,
        seek_sync_mode=SeekSyncMode.DISABLED,
        disable_mouse_click_events=False,
        disable_mouse_wheel_events=False,
        overlay_on_load=False,
        grid_state=GridState(
            mode=GridMode.AUTO_ROWS,
            is_fit=True,
            size=0,
            rows=1,
            cols=1,
            preallocate=False,
        ),
    )


def test_write_playlist_emits_playlist_saved(mocker):
    manager, _parent = _make_manager()
    playlist = _Playlist()
    mocker.patch.object(manager, "_set_saved_playlist")

    emitted = []
    manager.playlist_saved.connect(emitted.append)

    file_path = Path("saved.gpls")
    assert manager._write_playlist(playlist, file_path) is True

    assert playlist.saved_to == file_path
    assert emitted == [file_path]


def test_write_playlist_does_not_emit_playlist_saved_on_error(mocker):
    manager, _parent = _make_manager()
    playlist = _Playlist(error=OSError("disk full"))
    mocker.patch.object(manager, "_set_saved_playlist")

    emitted = []
    manager.playlist_saved.connect(emitted.append)

    assert manager._write_playlist(playlist, Path("saved.gpls")) is False
    assert playlist.saved_to is None
    assert emitted == []
    manager._set_saved_playlist.assert_not_called()


# each told of on its own, by its value then
_HEARD_ALONE = (
    "seek_sync_mode",
    "view_sync",
    "pause_sync",
    "rate_sync",
    "shuffle_on_load",
    "disable_mouse_click_events",
    "disable_mouse_wheel_events",
    "pause_background_videos",
    "pause_minimized",
)


def _collect_session_changes(manager):
    collected = {
        name: [] for name in (*_HEARD_ALONE, "overlay", "background", "grid_state")
    }

    def heard(name, keys, read):
        return frozenset(keys), lambda: collected[name].append(read())

    get = PlaylistSettings().get
    PlaylistSettings().listen(
        [
            *(
                heard(name, [f"playlist/{name}"], partial(get, f"playlist/{name}"))
                for name in _HEARD_ALONE
            ),
            heard("overlay", OVERLAY_SETTINGS, lambda: OverlayRules.from_settings(get)),
            heard(
                "background",
                BACKGROUND_SETTINGS,
                lambda: get("playlist/background_color"),
            ),
        ]
    )
    manager.grid_state_loaded.connect(collected["grid_state"].append)
    return collected


def _overlays(collected):
    return [
        (rules.show, rules.is_border, rules.timeout_s) for rules in collected["overlay"]
    ]


def _patch_playlist_settings(mocker, overrides):
    settings = Settings()
    real_get = settings.get

    def fake_get(key):
        if key in overrides:
            return overrides[key]
        return real_get(key)

    mocker.patch.object(settings, "get", side_effect=fake_get)


_CUSTOM_PLAYLIST_DEFAULTS = {
    "playlist/seek_sync_mode": SeekSyncMode.PERCENT,
    "playlist/view_sync": True,
    "playlist/pause_sync": True,
    "playlist/rate_sync": True,
    "playlist/shuffle_on_load": True,
    "playlist/disable_mouse_click_events": True,
    "playlist/disable_mouse_wheel_events": True,
    "playlist/overlay_show": OverlayShow.NEVER,
    "playlist/pause_background_videos": False,
    "playlist/pause_minimized": False,
    "playlist/show_overlay_border": True,
    "playlist/overlay_timeout": 7,
    "playlist/grid_mode": GridMode.AUTO_COLS,
    "playlist/grid_fit": False,
    "playlist/grid_size": 3,
    "playlist/grid_rows": 3,
    "playlist/grid_cols": 3,
    "playlist/grid_preallocate": False,
}


def test_close_playlist_resets_session_to_settings_defaults(mocker):
    manager, _parent = _make_manager(_ctx_with_grid(GridState()))
    mocker.patch.object(manager, "check_playlist_save", return_value=True)
    _patch_playlist_settings(mocker, _CUSTOM_PLAYLIST_DEFAULTS)
    PlaylistSettings().replace(
        {
            "playlist/seek_sync_mode": SeekSyncMode.TIMECODE,
            "playlist/view_sync": False,
            "playlist/pause_sync": False,
            "playlist/rate_sync": False,
            "playlist/shuffle_on_load": False,
            "playlist/disable_mouse_click_events": False,
            "playlist/disable_mouse_wheel_events": False,
            "playlist/pause_background_videos": True,
            "playlist/pause_minimized": True,
            "playlist/overlay_timeout": 12,
            "playlist/background_color": "#1e3a5f",
        }
    )

    collected = _collect_session_changes(manager)
    closed = []
    manager.playlist_closed.connect(lambda: closed.append(True))

    assert manager.cmd_close_playlist() is True

    assert closed == [True]
    assert collected["seek_sync_mode"] == [SeekSyncMode.PERCENT]
    assert collected["view_sync"] == [True]
    assert collected["pause_sync"] == [True]
    assert collected["rate_sync"] == [True]
    assert collected["shuffle_on_load"] == [True]
    assert collected["disable_mouse_click_events"] == [True]
    assert collected["disable_mouse_wheel_events"] == [True]
    assert collected["pause_background_videos"] == [False]
    assert collected["pause_minimized"] == [False]
    assert _overlays(collected) == [(OverlayShow.NEVER, True, 7)]
    default_color = _default_settings["playlist/background_color"]
    assert collected["background"] == [default_color]
    assert collected["grid_state"] == [
        GridState(mode=GridMode.AUTO_COLS, is_fit=False, size=3)
    ]


def test_force_close_playlist_does_not_ask(mocker):
    """Closing the window asks first, then force closes.

    A second prompt after a Discard would be a regression, so make the stub
    refuse: if the check ran at all, the close could not go through.
    """
    manager, _parent = _make_manager(_ctx_with_grid(GridState()))
    check = mocker.patch.object(manager, "check_playlist_save", return_value=False)

    closed = []
    manager.playlist_closed.connect(lambda: closed.append(True))

    manager.cmd_force_close_playlist()

    check.assert_not_called()
    assert closed == [True]


def test_close_playlist_does_not_reset_when_save_cancelled(mocker):
    manager, _parent = _make_manager()
    mocker.patch.object(manager, "check_playlist_save", return_value=False)

    collected = _collect_session_changes(manager)
    closed = []
    manager.playlist_closed.connect(lambda: closed.append(True))

    assert manager.cmd_close_playlist() is False

    assert closed == []
    assert not any(collected.values())


def test_load_playlist_applies_file_settings_after_reset(mocker):
    manager, _parent = _make_manager(_ctx_with_grid(GridState()))
    mocker.patch.object(manager, "check_playlist_save", return_value=True)
    _patch_playlist_settings(mocker, _CUSTOM_PLAYLIST_DEFAULTS)

    collected = _collect_session_changes(manager)

    playlist = Playlist(
        videos=[],
        seek_sync_mode=SeekSyncMode.TIMECODE,
        view_sync=False,
        pause_sync=False,
        rate_sync=False,
        shuffle_on_load=False,
        disable_mouse_click_events=False,
        disable_mouse_wheel_events=False,
        overlay_show=OverlayShow.POINTER,
        pause_background_videos=True,
        pause_minimized=True,
        show_overlay_border=False,
        overlay_timeout=3,
        grid_state=GridState(mode=GridMode.AUTO_ROWS, is_fit=True, size=0),
    )

    assert manager.load_playlist(playlist) is True

    # only what changes is told: closed, it had none of its own
    assert collected["seek_sync_mode"] == [SeekSyncMode.TIMECODE]
    assert collected["view_sync"] == [False]
    assert collected["pause_sync"] == [False]
    assert collected["rate_sync"] == [False]
    assert collected["shuffle_on_load"] == [False]
    assert collected["disable_mouse_click_events"] == [False]
    assert collected["disable_mouse_wheel_events"] == [False]
    assert collected["pause_background_videos"] == [True]
    assert collected["pause_minimized"] == [True]
    assert _overlays(collected) == [(OverlayShow.POINTER, False, 3)]
    assert collected["background"] == []
    assert collected["grid_state"] == [
        GridState(mode=GridMode.AUTO_COLS, is_fit=False, size=3),
        GridState(mode=GridMode.AUTO_ROWS, is_fit=True, size=0),
    ]


def test_load_playlist_emits_videos_in_file_order(mocker):
    manager, _parent = _make_manager(_ctx_with_grid(GridState()))
    mocker.patch.object(manager, "check_playlist_save", return_value=True)
    _patch_playlist_settings(mocker, _CUSTOM_PLAYLIST_DEFAULTS)

    videos = [_video("a"), _video("b")]
    loaded = []
    manager.videos_loaded.connect(loaded.append)

    playlist = _playlist(videos, shuffle_on_load=False)
    assert manager.load_playlist(playlist) is True

    assert loaded == [videos]
    manager._app.grid.cmd_shuffle_layout.assert_not_called()


def test_load_playlist_shuffles_layout_when_flag_on(mocker):
    manager, _parent = _make_manager(_ctx_with_grid(GridState()))
    mocker.patch.object(manager, "check_playlist_save", return_value=True)
    _patch_playlist_settings(mocker, _CUSTOM_PLAYLIST_DEFAULTS)

    videos = [_video("a"), _video("b")]
    loaded = []
    manager.videos_loaded.connect(loaded.append)

    playlist = _playlist(videos, shuffle_on_load=True)
    assert manager.load_playlist(playlist) is True

    assert loaded == [videos]
    manager._app.grid.cmd_shuffle_layout.assert_called_once_with()


def test_a_playlist_with_no_word_on_it_opens_in_its_order(mocker):
    """Whatever Settings say: shuffled, its next save would lose the order."""
    manager, _parent = _make_manager(_ctx_with_grid(GridState()))
    mocker.patch.object(manager, "check_playlist_save", return_value=True)
    _patch_playlist_settings(mocker, {"playlist/shuffle_on_load": True})

    assert manager.load_playlist(_playlist([_video("a")], shuffle_on_load=None))

    manager._app.grid.cmd_shuffle_layout.assert_not_called()


@pytest.mark.parametrize("whose", ["settings", "playlist", "playlist keeps all"])
def test_the_order_is_left_out_only_of_a_playlist_shuffled_by_its_own(mocker, whose):
    """Shuffle on Load turned on in Settings changes no open playlist, nor
    has its next save lose the order."""
    ctx = _ctx_with_grid(GridState())
    b, a = _video("b"), _video("a")
    blocks = [
        SimpleNamespace(has_video=True, video_params=b),
        SimpleNamespace(has_video=True, video_params=a),
    ]
    ctx.video_blocks = SimpleNamespace(
        videos=[b, a], blocks_for_ids=lambda _ids: blocks
    )
    manager, _parent = _make_manager(ctx)
    defaults = {"playlist/shuffle_on_load": whose != "playlist"}
    if whose == "playlist":
        PlaylistSettings().replace({"playlist/shuffle_on_load": True})
    elif whose == "playlist keeps all":
        defaults[SAVE_ALL_KEY] = True
    _patch_playlist_settings(mocker, defaults)

    videos, _grid_state = manager._playlist_videos_and_grid_state()

    assert videos == ([b, a] if whose == "settings" else [a, b])


def test_process_arguments_adds_files_to_layout(mocker):
    manager, _parent = _make_manager()
    mocker.patch(
        "gridplayer.player.managers.playlist.get_playlist_path",
        return_value=None,
    )

    manager.process_arguments(["a.mp4"])

    # read and put into cells the way anything added is; see AddVideosManager
    manager._app.add_videos.add_media.assert_called_once_with(["a.mp4"])
    manager._app.grid.cmd_shuffle_layout.assert_not_called()


class TestArgumentsWhileADialogIsOpen:
    """Files and playlists sent from outside, as one opened from the file
    manager is, wait for an open dialog to close."""

    @pytest.fixture
    def manager(self, mocker):
        manager, parent = _make_manager()
        manager.kept_parent = parent
        mocker.patch(
            "gridplayer.player.managers.playlist.get_playlist_path",
            return_value=None,
        )
        return manager

    @pytest.fixture
    def modal(self, mocker):
        state = SimpleNamespace(is_open=True)
        mocker.patch(
            "gridplayer.player.managers.playlist.is_modal_open",
            side_effect=lambda: state.is_open,
        )
        return state

    def test_they_wait(self, manager, modal):
        manager.process_arguments(["a.mp4"])
        manager._process_waiting_arguments()

        manager._app.add_videos.add_media.assert_not_called()

    def test_the_window_comes_up_on_the_dialog(self, manager, modal):
        alerts = []
        manager.alert.connect(lambda: alerts.append(True))

        manager.process_arguments(["a.mp4"])

        assert alerts == [True]

    def test_once_it_is_closed_they_come_in_order(self, manager, modal):
        manager.process_arguments(["a.mp4"])
        manager.process_arguments(["b.mp4"])

        modal.is_open = False
        manager._process_waiting_arguments()

        assert manager._app.add_videos.add_media.call_args_list == [
            call(["a.mp4"]),
            call(["b.mp4"]),
        ]
        assert not manager._arguments_timer.isActive()


def test_playlist_dumps_with_none_videos():
    text = Playlist(videos=None).dumps()
    parsed = Playlist.parse(text)
    assert parsed.videos == []
    assert json.loads(text) == {"format": FORMAT_ID, "version": FORMAT_VERSION}


def test_playlist_parse_accepts_header_only():
    parsed = Playlist.parse("#GRIDPLAYER\n")
    assert parsed.videos == []
    assert parsed.snapshots is None


def test_playlist_omits_inherited_session_fields():
    text = Playlist(videos=[], overlay_on_load=True).dumps()
    parsed = Playlist.parse(text)
    assert parsed.overlay_on_load is True
    assert parsed.seek_sync_mode is None
    assert parsed.video_defaults.muted is None


def test_playlist_dump_omits_position_and_state_by_default(mocker):
    _patch_playlist_settings(
        mocker, {"playlist/save_position": False, "playlist/save_state": False}
    )
    video = Video(uri="http://example.com/a.mp4", current_position=125, is_paused=True)

    text = Playlist(videos=[video]).dumps()

    assert "current_position" not in text
    assert "is_paused" not in text
    assert "is_stopped" not in text
    assert "playback_state" not in text


def test_playlist_dump_keeps_position_and_state_with_overrides():
    video = Video(uri="http://example.com/a.mp4", current_position=125, is_paused=True)

    text = Playlist(videos=[video], save_position=True, save_state=False).dumps()
    video_dump = json.loads(text)["videos"][0]
    assert video_dump["current_position"] == 125
    assert "is_paused" not in video_dump
    assert "playback_state" not in video_dump
    parsed = Playlist.parse(text)
    assert parsed.videos[0].current_position == 125

    text = Playlist(videos=[video], save_state=True).dumps()
    video_dump = json.loads(text)["videos"][0]
    assert video_dump["playback_state"] == "paused"
    assert "is_paused" not in video_dump
    assert "is_stopped" not in video_dump
    parsed = Playlist.parse(text)
    assert parsed.videos[0].is_paused is True
    assert parsed.videos[0].is_stopped is False
    assert parsed.videos[0].playback_state is VideoInitialState.PAUSED


def test_playlist_dump_writes_stopped_when_save_state():
    video = Video(
        uri="http://example.com/a.mp4",
        is_paused=True,
        is_stopped=True,
    )

    text = Playlist(videos=[video], save_state=True).dumps()
    video_dump = json.loads(text)["videos"][0]
    assert video_dump["playback_state"] == "stopped"
    assert "is_paused" not in video_dump
    assert "is_stopped" not in video_dump
    parsed = Playlist.parse(text)
    assert parsed.videos[0].is_paused is True
    assert parsed.videos[0].is_stopped is True
    assert parsed.videos[0].playback_state is VideoInitialState.STOPPED


def test_playlist_parse_playback_state_stopped():
    text = (
        "#GRIDPLAYER\n"
        '#P:{"save_state":true}\n'
        '#V0:{"playback_state":"stopped"}\n'
        "http://example.com/a.mp4\n"
    )
    parsed = Playlist.parse(text)
    assert parsed.videos[0].playback_state is VideoInitialState.STOPPED
    assert parsed.videos[0].is_paused is True
    assert parsed.videos[0].is_stopped is True
    dumped = json.loads(parsed.dumps())["videos"][0]
    assert "is_paused" not in dumped
    assert dumped["playback_state"] == "stopped"


def test_playlist_parse_old_paused_video_is_not_stopped():
    text = (
        "#GRIDPLAYER\n"
        '#P:{"save_state":true}\n'
        '#V0:{"is_paused":true}\n'
        "http://example.com/a.mp4\n"
    )
    parsed = Playlist.parse(text)
    assert parsed.videos[0].is_paused is True
    assert parsed.videos[0].is_stopped is False


def test_playlist_migrates_repeat_video_default():
    playlist = Playlist.model_validate(
        {"videos": [], "video_defaults": {"repeat": "none"}}
    )

    assert playlist.video_defaults.end_action is VideoEndAction.STOP
    dumped = json.loads(playlist.dumps())
    defaults = dumped["settings"]["video_defaults"]
    assert "repeat" not in defaults
    assert defaults["end_action"] == "stop"


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("fit", VideoCellViewMode.FILL),
        ("none", VideoCellViewMode.FIT),
        ("stretch", VideoCellViewMode.STRETCH),
    ],
)
def test_playlist_migrates_aspect_video_default(old, new):
    playlist = Playlist.model_validate(
        {"videos": [], "video_defaults": {"aspect": old}}
    )

    assert playlist.video_defaults.cell_view_mode is new
    defaults = json.loads(playlist.dumps())["settings"]["video_defaults"]
    assert "aspect" not in defaults
    assert defaults["cell_view_mode"] == new.value


def test_playlist_migrates_aspect_mode_on_video():
    """The old "fit" covered the cell: that is Fill now, not Fit."""

    video = Video(uri="http://example.com/a.mp4", aspect_mode="fit")

    assert video.cell_view_mode is VideoCellViewMode.FILL
    dumped = json.loads(Playlist(videos=[video]).dumps())["videos"][0]
    assert "aspect_mode" not in dumped
    assert dumped["cell_view_mode"] == "fill"


def test_a_video_saved_with_a_view_mode_keeps_it():
    video = Video(uri="http://example.com/a.mp4", cell_view_mode="fit")

    assert video.cell_view_mode is VideoCellViewMode.FIT


def test_playlist_migrates_repeat_mode_on_video():
    video = Video(uri="http://example.com/a.mp4", repeat_mode="dir")

    assert video.end_action is VideoEndAction.NEXT_FILE
    dumped = json.loads(Playlist(videos=[video]).dumps())["videos"][0]
    assert "repeat_mode" not in dumped
    assert dumped["end_action"] == "next_file"


def test_playlist_migrates_paused_video_default():
    playlist = Playlist.model_validate(
        {"videos": [], "video_defaults": {"paused": True}}
    )

    assert playlist.video_defaults.initial_state is VideoInitialState.PAUSED
    dumped = json.loads(playlist.dumps())
    defaults = dumped["settings"]["video_defaults"]
    assert "paused" not in defaults
    assert defaults["initial_state"] == "paused"


def test_load_playlist_file_accepts_empty_template(tmp_path, mocker):
    manager, _parent = _make_manager()
    mocker.patch.object(manager, "load_playlist", return_value=True)
    mocker.patch.object(manager, "_make_playlist", return_value=Playlist(videos=[]))

    path = tmp_path / "template.gpls"
    path.write_text(
        Playlist(
            videos=[],
            grid_state=GridState(
                mode=GridMode.FIXED,
                is_fit=True,
                size=0,
                rows=3,
                cols=4,
                preallocate=True,
            ),
            seek_sync_mode=SeekSyncMode.PERCENT,
            view_sync=True,
            pause_sync=True,
            rate_sync=True,
        ).dumps(),
        encoding="utf-8",
    )

    errors = []
    loaded = []
    manager.error.connect(errors.append)
    manager.warning.connect(errors.append)
    manager.playlist_file_loaded.connect(loaded.append)

    manager.load_playlist_file(path)

    assert errors == []
    assert loaded == [path]
    loaded_playlist = manager.load_playlist.call_args[0][0]
    assert loaded_playlist.videos == []
    assert loaded_playlist.grid_state.mode == GridMode.FIXED
    assert loaded_playlist.grid_state.cols == 4
    assert loaded_playlist.grid_state.rows == 3
    assert loaded_playlist.seek_sync_mode == SeekSyncMode.PERCENT
    assert loaded_playlist.view_sync is True
    assert loaded_playlist.pause_sync is True
    assert loaded_playlist.rate_sync is True
    assert manager._saved_playlist_path == path


def test_load_playlist_file_accepts_header_only_empty_playlist(tmp_path, mocker):
    manager, _parent = _make_manager()
    mocker.patch.object(manager, "load_playlist", return_value=True)
    mocker.patch.object(manager, "_make_playlist", return_value=Playlist(videos=[]))

    path = tmp_path / "empty.gpls"
    path.write_text("#GRIDPLAYER\n", encoding="utf-8")

    errors = []
    loaded = []
    manager.error.connect(errors.append)
    manager.warning.connect(errors.append)
    manager.playlist_file_loaded.connect(loaded.append)

    manager.load_playlist_file(path)

    assert errors == []
    assert loaded == [path]
    loaded_playlist = manager.load_playlist.call_args[0][0]
    assert loaded_playlist.videos == []
    assert manager._saved_playlist_path == path


def test_load_playlist_file_rejects_blank_file(tmp_path, mocker):
    manager, _parent = _make_manager()
    mocker.patch.object(manager, "load_playlist", return_value=True)

    path = tmp_path / "blank.gpls"
    path.write_text("   \n\n", encoding="utf-8")

    errors = []
    manager.error.connect(errors.append)

    manager.load_playlist_file(path)

    assert len(errors) == 1
    assert "Invalid playlist format!" in errors[0]
    manager.load_playlist.assert_not_called()


def test_playlist_settings_applies_grid_via_config_not_restore(mocker):
    ctx = SimpleNamespace(
        grid_state=GridState(
            mode=GridMode.FIXED,
            rows=3,
            cols=3,
            preallocate=True,
        ),
        video_blocks=[],
    )
    manager, _parent = _make_manager(ctx)
    new_state = GridState(mode=GridMode.FIXED, rows=1, cols=1, preallocate=True)
    dialog = mocker.Mock()
    dialog.exec.return_value = True
    dialog.is_for_all_videos = False
    dialog.result_overrides.return_value = {}
    dialog.result_grid_state.return_value = new_state
    mocker.patch(
        "gridplayer.player.managers.playlist.PlaylistSettingsDialog",
        return_value=dialog,
    )
    restored = []
    manager.grid_state_loaded.connect(restored.append)

    manager.cmd_playlist_settings()

    manager._app.grid.apply_grid_config.assert_called_once_with(new_state)
    assert restored == []
    dialog.deleteLater.assert_called_once_with()


def test_playlist_settings_dialog_is_disposed_of_on_cancel(mocker):
    manager, _parent = _make_manager(
        SimpleNamespace(grid_state=GridState(), video_blocks=[])
    )
    dialog = mocker.Mock()
    dialog.exec.return_value = False
    mocker.patch(
        "gridplayer.player.managers.playlist.PlaylistSettingsDialog",
        return_value=dialog,
    )

    manager.cmd_playlist_settings()

    dialog.deleteLater.assert_called_once_with()


def test_check_playlist_save_skips_unsaved_empty(mocker):
    manager, _parent = _make_manager(SimpleNamespace(video_blocks=[]))
    question = mocker.patch(
        "gridplayer.player.managers.playlist.QCustomMessageBox.cancellable_question"
    )

    assert manager.check_playlist_save() is True
    question.assert_not_called()


def test_check_playlist_save_prompts_dirty_empty_template(mocker):
    manager, _parent = _make_manager(SimpleNamespace(video_blocks=[]))
    manager._saved_playlist_path = Path("template.gpls")
    mocker.patch.object(manager, "_is_playlist_changed", return_value=True)
    question = mocker.patch(
        "gridplayer.player.managers.playlist.QCustomMessageBox.cancellable_question",
        return_value=QMessageBox.StandardButton.Discard,
    )

    assert manager.check_playlist_save() is True
    question.assert_called_once()


def test_check_playlist_save_discard_mode_skips_prompt(mocker):
    manager, _parent = _make_manager(SimpleNamespace(video_blocks=[]))
    manager._saved_playlist_path = Path("x.gpls")
    mocker.patch.object(manager, "_is_playlist_changed", return_value=True)
    save = mocker.patch.object(manager, "cmd_save_playlist")
    question = mocker.patch(
        "gridplayer.player.managers.playlist.QCustomMessageBox.cancellable_question"
    )
    PlaylistSettings().set("playlist/unsaved_changes", UnsavedChangesMode.DISCARD)

    assert manager.check_playlist_save() is True
    save.assert_not_called()
    question.assert_not_called()


def test_check_playlist_save_auto_save_discard_saves_named_playlist(mocker):
    manager, _parent = _make_manager(SimpleNamespace(video_blocks=[]))
    manager._saved_playlist_path = Path("x.gpls")
    mocker.patch.object(manager, "_is_playlist_changed", return_value=True)
    save = mocker.patch.object(manager, "cmd_save_playlist", return_value=True)
    question = mocker.patch(
        "gridplayer.player.managers.playlist.QCustomMessageBox.cancellable_question"
    )
    PlaylistSettings().set(
        "playlist/unsaved_changes", UnsavedChangesMode.AUTO_SAVE_DISCARD
    )

    assert manager.check_playlist_save() is True
    save.assert_called_once_with()
    question.assert_not_called()


def test_check_playlist_save_auto_save_discard_drops_unnamed_playlist(mocker):
    manager, _parent = _make_manager(SimpleNamespace(video_blocks=[]))
    mocker.patch.object(manager, "_is_playlist_changed", return_value=True)
    save = mocker.patch.object(manager, "cmd_save_playlist")
    question = mocker.patch(
        "gridplayer.player.managers.playlist.QCustomMessageBox.cancellable_question"
    )
    PlaylistSettings().set(
        "playlist/unsaved_changes", UnsavedChangesMode.AUTO_SAVE_DISCARD
    )

    assert manager.check_playlist_save() is True
    save.assert_not_called()
    question.assert_not_called()


def test_check_playlist_save_auto_save_ask_saves_named_playlist(mocker):
    manager, _parent = _make_manager(SimpleNamespace(video_blocks=[]))
    manager._saved_playlist_path = Path("x.gpls")
    mocker.patch.object(manager, "_is_playlist_changed", return_value=True)
    save = mocker.patch.object(manager, "cmd_save_playlist", return_value=True)
    question = mocker.patch(
        "gridplayer.player.managers.playlist.QCustomMessageBox.cancellable_question"
    )
    PlaylistSettings().set("playlist/unsaved_changes", UnsavedChangesMode.AUTO_SAVE_ASK)

    assert manager.check_playlist_save() is True
    save.assert_called_once_with()
    question.assert_not_called()


def test_check_playlist_save_auto_save_ask_prompts_unnamed_playlist(mocker):
    manager, _parent = _make_manager(SimpleNamespace(video_blocks=[]))
    mocker.patch.object(manager, "_is_playlist_changed", return_value=True)
    save = mocker.patch.object(manager, "cmd_save_playlist")
    question = mocker.patch(
        "gridplayer.player.managers.playlist.QCustomMessageBox.cancellable_question",
        return_value=QMessageBox.StandardButton.Discard,
    )
    PlaylistSettings().set("playlist/unsaved_changes", UnsavedChangesMode.AUTO_SAVE_ASK)

    assert manager.check_playlist_save() is True
    save.assert_not_called()
    question.assert_called_once()


def test_check_playlist_save_auto_save_failure_falls_back_to_ask(mocker):
    manager, _parent = _make_manager(SimpleNamespace(video_blocks=[]))
    manager._saved_playlist_path = Path("x.gpls")
    mocker.patch.object(manager, "_is_playlist_changed", return_value=True)
    save = mocker.patch.object(manager, "cmd_save_playlist", return_value=False)
    question = mocker.patch(
        "gridplayer.player.managers.playlist.QCustomMessageBox.cancellable_question",
        return_value=QMessageBox.StandardButton.Discard,
    )
    PlaylistSettings().set(
        "playlist/unsaved_changes", UnsavedChangesMode.AUTO_SAVE_DISCARD
    )

    assert manager.check_playlist_save() is True
    save.assert_called_once_with()
    question.assert_called_once()


def test_playlist_parse_migrates_legacy_track_changes_true():
    playlist = Playlist.parse(
        '#GRIDPLAYER\n#P:{"track_changes": true}\nhttp://example.com/a.mp4\n'
    )

    assert playlist.unsaved_changes is UnsavedChangesMode.ASK


def test_playlist_parse_migrates_legacy_track_changes_false():
    playlist = Playlist.parse(
        '#GRIDPLAYER\n#P:{"track_changes": false}\nhttp://example.com/a.mp4\n'
    )

    assert playlist.unsaved_changes is UnsavedChangesMode.DISCARD


def test_is_playlist_saved_command():
    manager, _parent = _make_manager()
    assert manager.asks["is_saved"]() is False
    manager._saved_playlist_path = Path("template.gpls")
    assert manager.asks["is_saved"]() is True


def _grid_in_dump(text):
    return json.loads(text)["settings"]["grid_state"]


def test_playlist_dump_omits_inherited_grid_keys():
    text = Playlist(
        videos=[],
        grid_state=GridState(mode=GridMode.FIXED, rows=3, cols=3),
    ).dumps()

    grid = _grid_in_dump(text)

    assert set(grid) == {"mode", "rows", "cols"}
    assert "preallocate" not in grid
    assert "is_fit" not in grid
    assert "size" not in grid
    assert "cells" not in grid
    assert "video_order" not in grid

    parsed = Playlist.parse(text)
    overrides = grid_overrides_from_state(parsed.grid_state)

    assert "playlist/grid_preallocate" not in overrides
    assert "playlist/grid_fit" not in overrides
    assert "playlist/grid_size" not in overrides
    assert overrides["playlist/grid_mode"] is GridMode.FIXED


def test_playlist_dump_keeps_explicit_grid_keys():
    text = Playlist(
        videos=[],
        grid_state=GridState(preallocate=True),
    ).dumps()

    parsed = Playlist.parse(text)
    overrides = grid_overrides_from_state(parsed.grid_state)

    assert overrides == {"playlist/grid_preallocate": True}


def test_playlist_dump_keeps_snapshot_grid_state():
    text = Playlist(
        videos=[],
        grid_state=GridState(preallocate=False),
        snapshots={
            1: Snapshot(
                grid_state=GridState(
                    mode=GridMode.FIXED, rows=3, cols=3, preallocate=True
                ),
                videos=[],
            ),
        },
    ).dumps()

    parsed = Playlist.parse(text)

    assert parsed.snapshots[1].grid_state.rows == 3
    assert parsed.snapshots[1].grid_state.cols == 3
    assert parsed.snapshots[1].grid_state.preallocate is True


def test_playlist_dump_omits_empty_grid_state_and_snapshots():
    text = Playlist(videos=[]).dumps()

    assert json.loads(text) == {"format": FORMAT_ID, "version": FORMAT_VERSION}

    parsed = Playlist.parse(text)

    assert parsed.videos == []
    assert parsed.snapshots is None
    assert parsed.grid_state.cells == []
    assert parsed.grid_state.video_order == []


def test_playlist_dump_keeps_nonempty_cells_and_order():
    text = Playlist(
        videos=[],
        grid_state=GridState(
            cells=[GridCell(video_id="a", row=0, col=0)],
            video_order=["a"],
        ),
    ).dumps()

    grid = _grid_in_dump(text)

    assert set(grid) == {"cells", "video_order"}
    assert grid["cells"] == [
        {"video_id": "a", "row": 0, "col": 0, "rowspan": 1, "colspan": 1}
    ]
    assert grid["video_order"] == ["a"]


class _NoBlocks(list):
    videos = ()

    """No videos open, as the blocks' manager has it."""

    def blocks_for_ids(self, ids):
        return []


def _ctx_with_grid(live_grid):
    return SimpleNamespace(
        grid_state=live_grid,
        snapshots={},
        video_blocks=_NoBlocks(),
    )


def test_make_playlist_dumps_only_session_grid_overrides():
    manager, _parent = _make_manager(
        _ctx_with_grid(
            GridState(
                mode=GridMode.FIXED,
                is_fit=True,
                size=0,
                rows=3,
                cols=3,
                preallocate=True,
            )
        )
    )
    PlaylistSettings().replace(
        {
            "playlist/grid_mode": GridMode.FIXED,
            "playlist/grid_rows": 3,
            "playlist/grid_cols": 3,
        }
    )

    playlist = manager._make_playlist()
    grid = _grid_in_dump(playlist.dumps())

    assert set(grid) == {"mode", "rows", "cols"}


def test_reset_grid_override_marks_playlist_changed():
    manager, _parent = _make_manager(
        _ctx_with_grid(
            GridState(
                mode=GridMode.FIXED,
                is_fit=True,
                size=0,
                rows=3,
                cols=3,
                preallocate=True,
            )
        )
    )
    grid_state = GridState(mode=GridMode.FIXED, rows=3, cols=3, preallocate=True)
    PlaylistSettings().replace(grid_overrides_from_state(grid_state))
    manager._set_saved_playlist(Path("x.gpls"))

    assert manager._is_playlist_changed() is False

    PlaylistSettings().reset("playlist/grid_preallocate")

    assert manager._is_playlist_changed() is True


def test_init_baselines_fresh_session():
    manager, _parent = _make_manager(_ctx_with_grid(GridState()))

    manager.start()

    assert manager._saved_playlist_path is None
    assert manager._is_playlist_changed() is False


def test_check_playlist_save_alerts_modified_empty_playlist(mocker):
    manager, _parent = _make_manager(_ctx_with_grid(GridState()))
    manager.start()
    PlaylistSettings().set("playlist/overlay_on_load", True)
    question = mocker.patch(
        "gridplayer.player.managers.playlist.QCustomMessageBox.cancellable_question",
        return_value=QMessageBox.StandardButton.Discard,
    )

    assert manager.check_playlist_save() is True
    question.assert_called_once()


def test_close_playlist_rebaselines_to_pristine(mocker):
    manager, _parent = _make_manager(
        _ctx_with_grid(GridState(mode=GridMode.FIXED, rows=3, cols=3, preallocate=True))
    )
    PlaylistSettings().replace(
        {
            "playlist/grid_mode": GridMode.FIXED,
            "playlist/grid_rows": 3,
            "playlist/grid_cols": 3,
        }
    )
    manager._set_saved_playlist(Path("x.gpls"))
    mocker.patch.object(manager, "check_playlist_save", return_value=True)
    closed = []
    manager.playlist_closed.connect(lambda: closed.append(True))

    assert manager.cmd_close_playlist() is True

    assert closed == [True]
    assert manager._saved_playlist_path is None
    assert manager._is_playlist_changed() is False


def _local_video_file(tmp_path, name):
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"0")
    return path


def test_playlist_dump_relative_paths(tmp_path):
    video_file = _local_video_file(tmp_path, "videos/a.mp4")
    playlist = Playlist(
        videos=[Video(uri=video_file), _video("b")],
        save_paths_relative=True,
    )

    text = playlist.dumps(base_dir=tmp_path)

    doc = json.loads(text)
    assert set(doc) <= {"format", "version", "settings", "videos", "snapshots"}
    assert doc["settings"]["save_paths_relative"] is True
    assert [video["uri"] for video in doc["videos"]] == [
        "videos/a.mp4",
        "http://example.com/b.mp4",
    ]
    assert str(tmp_path) not in text


def test_playlist_dump_relative_paths_requires_flag(tmp_path):
    video_file = _local_video_file(tmp_path, "videos/a.mp4")
    playlist = Playlist(videos=[Video(uri=video_file)])

    text = playlist.dumps(base_dir=tmp_path)

    assert json.loads(text)["videos"][0]["uri"] == str(video_file)
    assert "save_paths_relative" not in text


def test_playlist_dump_relative_paths_falls_back_to_absolute(tmp_path, mocker):
    video_file = _local_video_file(tmp_path, "videos/a.mp4")
    playlist = Playlist(videos=[Video(uri=video_file)], save_paths_relative=True)
    mocker.patch(
        "gridplayer.models.video_uri.os.path.relpath",
        side_effect=ValueError("different drive"),
    )

    text = playlist.dumps(base_dir=tmp_path)

    assert json.loads(text)["videos"][0]["uri"] == str(video_file)


def test_playlist_parse_resolves_relative_paths_against_base_dir(tmp_path):
    video_file = _local_video_file(tmp_path, "videos/a.mp4")
    text = "#GRIDPLAYER\nvideos/a.mp4\n"

    playlist = Playlist.parse(text, base_dir=tmp_path)

    assert playlist.videos[0].uri == video_file


def test_playlist_parse_keeps_urls_with_base_dir(tmp_path):
    playlist = Playlist.parse(
        "#GRIDPLAYER\nhttp://example.com/a.mp4\n", base_dir=tmp_path
    )

    assert playlist.videos[0].uri == "http://example.com/a.mp4"


def test_playlist_parse_without_base_dir_keeps_cwd_resolution(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    video_file = _local_video_file(tmp_path, "a.mp4")

    playlist = Playlist.parse("#GRIDPLAYER\na.mp4\n")

    assert playlist.videos[0].uri == video_file


def test_load_playlist_file_resolves_relative_paths(tmp_path):
    video_file = _local_video_file(tmp_path, "videos/a.mp4")
    playlist_file = tmp_path / "p.gpls"
    playlist_file.write_text("#GRIDPLAYER\nvideos/a.mp4\n", encoding="utf-8")

    manager, _parent = _make_manager(_ctx_with_grid(GridState()))
    loaded = []
    manager.videos_loaded.connect(loaded.append)

    manager.load_playlist_file(playlist_file)

    assert [v.uri for v in loaded[0]] == [video_file]


def test_playlist_dump_relative_paths_follows_settings_when_unset(tmp_path, mocker):
    _patch_playlist_settings(mocker, {"playlist/save_paths_relative": True})
    video_file = _local_video_file(tmp_path, "videos/a.mp4")
    playlist = Playlist(videos=[Video(uri=video_file)])

    text = playlist.dumps(base_dir=tmp_path)

    assert json.loads(text)["videos"][0]["uri"] == "videos/a.mp4"
    assert str(tmp_path) not in text


def test_playlist_dump_parent_relative_paths_roundtrip(tmp_path):
    media_dir = tmp_path / "media"
    playlist_dir = tmp_path / "playlists"
    playlist_dir.mkdir()
    video_file = _local_video_file(media_dir, "a.mp4")
    playlist = Playlist(
        videos=[Video(uri=video_file)],
        save_paths_relative=True,
    )

    text = playlist.dumps(base_dir=playlist_dir)

    assert json.loads(text)["videos"][0]["uri"] == "../media/a.mp4"

    parsed = Playlist.parse(text, base_dir=playlist_dir)

    assert parsed.videos[0].uri == video_file


def test_playlist_save_read_relative_paths(tmp_path):
    video_file = _local_video_file(tmp_path, "videos/a.mp4")
    playlist_file = tmp_path / "p.gpls"
    Playlist(videos=[Video(uri=video_file)], save_paths_relative=True).save(
        playlist_file
    )

    text = playlist_file.read_text(encoding="utf-8")
    assert json.loads(text)["videos"][0]["uri"] == "videos/a.mp4"

    parsed = Playlist.read(playlist_file)
    assert parsed.videos[0].uri == video_file


def test_playlist_relative_snapshot_uris_match_videos(tmp_path):
    video_file = _local_video_file(tmp_path, "videos/a.mp4")
    video = Video(uri=video_file)
    playlist = Playlist(
        videos=[video],
        snapshots={
            0: Snapshot(grid_state=GridState(), videos=[video.model_copy()]),
        },
        save_paths_relative=True,
    )

    text = playlist.dumps(base_dir=tmp_path)
    doc = json.loads(text)
    assert doc["videos"][0]["uri"] == "videos/a.mp4"
    assert doc["snapshots"]["0"]["videos"][0]["uri"] == "videos/a.mp4"

    parsed = Playlist.parse(text, base_dir=tmp_path)

    assert parsed.videos[0].uri == parsed.snapshots[0].videos[0].uri == video_file
    assert isinstance(parsed.videos[0].uri, Path)
    assert isinstance(parsed.snapshots[0].videos[0].uri, Path)


def test_playlist_parse_resolves_snapshot_uris_when_cwd_differs(tmp_path, monkeypatch):
    playlist_dir = tmp_path / "playlist"
    other_dir = tmp_path / "other"
    playlist_dir.mkdir()
    other_dir.mkdir()
    video_file = _local_video_file(playlist_dir, "a.mp4")
    _local_video_file(other_dir, "a.mp4")
    monkeypatch.chdir(other_dir)

    text = (
        "#GRIDPLAYER\n"
        '#P:{"snapshots":{"0":{"grid_state":{},"videos":[{"uri":"a.mp4"}]}}}\n'
        "a.mp4\n"
    )
    parsed = Playlist.parse(text, base_dir=playlist_dir)

    assert parsed.videos[0].uri == video_file
    assert parsed.snapshots[0].videos[0].uri == video_file


def test_playlist_parse_converts_absolute_snapshot_file_uris_to_path(tmp_path):
    video_file = _local_video_file(tmp_path, "a.mp4")
    text = (
        "#GRIDPLAYER\n"
        '#P:{"snapshots":{"0":{"grid_state":{},"videos":[{"uri":'
        + json.dumps(str(video_file))
        + "}]}}}\n"
        f"{video_file}\n"
    )

    parsed = Playlist.parse(text)

    assert parsed.videos[0].uri == parsed.snapshots[0].videos[0].uri == video_file
    assert isinstance(parsed.snapshots[0].videos[0].uri, Path)


def test_playlist_json_dump_uses_envelope_keys():
    video = _video("a")
    text = Playlist(
        videos=[video],
        overlay_on_load=True,
        snapshots={
            0: Snapshot(grid_state=GridState(), videos=[video.model_copy()]),
        },
    ).dumps()
    doc = json.loads(text)

    assert list(doc)[:2] == ["format", "version"]
    assert doc["format"] == FORMAT_ID
    assert doc["version"] == FORMAT_VERSION
    assert set(doc) == {"format", "version", "settings", "videos", "snapshots"}
    assert "overlay_on_load" not in doc
    assert doc["settings"]["overlay_on_load"] is True
    assert doc["videos"][0]["uri"] == "http://example.com/a.mp4"
    assert "snapshots" not in doc["settings"]
    assert b'"format": "gridplayer-playlist"' in text.encode("utf-8")[:64]

    parsed = Playlist.parse(text)
    assert parsed.overlay_on_load is True
    assert parsed.videos[0].uri == video.uri
    assert parsed.snapshots[0].videos[0].uri == video.uri


def test_playlist_json_round_trip():
    playlist = Playlist(
        videos=[_video("a")],
        overlay_on_load=True,
        seek_sync_mode=SeekSyncMode.PERCENT,
        save_state=True,
    )
    parsed = Playlist.parse(playlist.dumps())

    assert parsed.overlay_on_load is True
    assert parsed.seek_sync_mode is SeekSyncMode.PERCENT
    assert parsed.videos[0].uri == "http://example.com/a.mp4"


def test_playlist_parse_json_missing_version_is_v1():
    parsed = Playlist.parse(
        json.dumps(
            {
                "format": FORMAT_ID,
                "settings": {"overlay_on_load": True},
                "videos": [{"uri": "http://example.com/a.mp4"}],
            }
        )
    )

    assert parsed.overlay_on_load is True
    assert parsed.videos[0].uri == "http://example.com/a.mp4"


def test_playlist_parse_rejects_wrong_format_id():
    with pytest.raises(ValueError, match="Playlist format is not valid"):
        Playlist.parse(json.dumps({"format": "other", "version": 1}))


def test_playlist_parse_rejects_newer_version():
    with pytest.raises(UnsupportedPlaylistVersion) as exc_info:
        Playlist.parse(json.dumps({"format": FORMAT_ID, "version": FORMAT_VERSION + 1}))

    assert exc_info.value.version == FORMAT_VERSION + 1


def test_playlist_parse_rejects_invalid_json():
    with pytest.raises(ValueError, match="Playlist format is not valid"):
        Playlist.parse("{not json")


def test_playlist_parse_header_plus_json_uses_legacy_path():
    json_body = Playlist(videos=[], overlay_on_load=True).dumps()
    parsed = Playlist.parse("#GRIDPLAYER\n" + json_body)

    assert parsed.videos == []
    assert parsed.overlay_on_load is None


def test_playlist_read_strips_utf8_bom(tmp_path):
    path = tmp_path / "bom.gpls"
    body = Playlist(videos=[], overlay_on_load=True).dumps()
    path.write_bytes(b"\xef\xbb\xbf" + body.encode("utf-8"))

    parsed = Playlist.read(path)

    assert parsed.overlay_on_load is True
    assert parsed.videos == []


def test_playlist_parse_compact_json():
    body = json.dumps(
        {
            "format": FORMAT_ID,
            "version": FORMAT_VERSION,
            "settings": {"overlay_on_load": True},
            "videos": [{"uri": "http://example.com/a.mp4"}],
        },
        separators=(",", ":"),
    )

    parsed = Playlist.parse(body)

    assert parsed.overlay_on_load is True
    assert parsed.videos[0].uri == "http://example.com/a.mp4"
    assert b'"format":"gridplayer-playlist"' in body.encode("utf-8")[:64]


def test_playlist_parse_json_skips_invalid_videos():
    parsed = Playlist.parse(
        json.dumps(
            {
                "format": FORMAT_ID,
                "version": 1,
                "videos": [
                    {"uri": "http://example.com/good.mp4"},
                    "not-an-object",
                    {"uri": 123},
                    {"no_uri": True},
                    {"uri": "http://example.com/also-good.mp4"},
                ],
            }
        )
    )

    assert [video.uri for video in parsed.videos] == [
        "http://example.com/good.mp4",
        "http://example.com/also-good.mp4",
    ]


def _parsed_with(videos=(), snapshots=None, **settings) -> Playlist:
    doc = {
        "format": FORMAT_ID,
        "version": FORMAT_VERSION,
        "settings": {"overlay_timeout": 7, **settings},
        "videos": list(videos),
    }
    if snapshots is not None:
        doc["snapshots"] = snapshots
    return Playlist.parse(json.dumps(doc))


class TestWhatCantBeReadIsLeftOut:
    """A choice of a newer version, or a number edited wrong: one turned the
    whole playlist down, or took its video away."""

    A, B = "http://example.com/a.mp4", "http://example.com/b.mp4"

    @pytest.mark.parametrize(
        "wrong",
        [{"end_action": "of_a_newer_one"}, {"scale": 99}, {"crop": [1, 2, "x", 4]}],
    )
    def test_of_a_video(self, wrong):
        first, second = _parsed_with(
            [{"uri": self.A, "rate": 2.0, **wrong}, {"uri": self.B}]
        ).videos

        name = next(iter(wrong))
        assert (first.uri, second.uri) == (self.A, self.B)
        assert first.rate == 2.0
        assert getattr(first, name) == getattr(Video(uri=self.A), name)

    @pytest.mark.parametrize(
        ("name", "value"),
        [("seek_sync_mode", "of_a_newer_one"), ("zoom_step", "abc")],
    )
    def test_of_the_settings(self, name, value):
        playlist = _parsed_with([{"uri": self.A}], **{name: value})

        assert getattr(playlist, name) is None
        assert playlist.overlay_timeout == 7
        assert len(playlist.videos) == 1

    def test_of_the_new_videos_settings(self):
        defaults = _parsed_with(
            video_defaults={"end_action": "of_a_newer_one", "muted": True}
        ).video_defaults

        assert defaults.end_action is None
        assert defaults.muted is True

    def test_one_of_several(self):
        playlist = _parsed_with(overlay_parts=["title", "of_a_newer_one", "time"])

        assert set(playlist.overlay_parts) == {OverlayPart.TITLE, OverlayPart.TIME}

    def test_none_of_several_is_not_none_to_show(self):
        """It hid the whole overlay."""

        playlist = _parsed_with(overlay_parts=["of_a_newer_one", "of_another"])

        assert playlist.overlay_parts is None

    def test_a_video_has_the_defaults_of_its_own_playlist(self):
        """It had those of the playlist open before."""

        PlaylistSettings().set("video_defaults/end_action", VideoEndAction.NEXT_FILE)
        PlaylistSettings().set("video_defaults/rate", 3.0)
        video = {"uri": self.A, "end_action": "of_a_newer_one"}

        own = _parsed_with([video], video_defaults={"end_action": "pause"}).videos[0]
        plain = _parsed_with([video]).videos[0]

        assert own.end_action is VideoEndAction.PAUSE
        assert plain.end_action is Settings().get("video_defaults/end_action")
        assert plain.rate == 1.0
        # and a new one, those of the playlist open, as before
        assert Video(uri=self.A).end_action is VideoEndAction.NEXT_FILE

    @pytest.mark.parametrize("params", ["null", "5", "[]", "{not json"])
    def test_settings_that_are_none_are_still_turned_down(self, params):
        with pytest.raises(ValueError):  # noqa: PT011
            Playlist.parse(f"#GRIDPLAYER\n#P:{params}\n{self.A}\n")

    def test_a_default_out_of_range_is_left_out_too(self):
        """It took the place of the video's own, as wrong."""

        wrong = {"rate": 99, "scale": 99}
        playlist = _parsed_with([{"uri": self.A, **wrong}], video_defaults=wrong)

        assert playlist.videos[0].rate == 1.0
        assert playlist.videos[0].scale == 1.0
        assert not Playlist.parse(playlist.dumps()).left_out

    @pytest.mark.parametrize("key", ["audio", "subtitle"])
    @pytest.mark.parametrize("file", [{}, {"file": 5}])
    def test_a_file_picked_that_is_none(self, key, file):
        """The playlist didn't open, nor say why."""

        name = f"{key}_selection"
        picked = {name: {"kind": "external", **file}}
        playlist = _parsed_with([{"uri": self.A, "rate": 2.0, **picked}])

        assert playlist.videos[0].rate == 2.0
        assert playlist.left_out == (f"{self.A}.{name}",)

    @pytest.mark.parametrize("name", ["external_audio", "external_subtitles"])
    @pytest.mark.parametrize("files", [5, [5]])
    def test_files_beside_a_video_that_are_none(self, name, files):
        playlist = _parsed_with([{"uri": self.A, name: files}])

        assert getattr(playlist.videos[0], name) == getattr(Video(uri=self.A), name)
        assert playlist.left_out == (f"{self.A}.{name}",)

    @pytest.mark.parametrize(
        ("wrong", "left_out"),
        [
            ({"videos": ["none"]}, "videos.0"),
            ({"videos": [{"uri": 5}]}, "5"),
            ({"lists": 5}, "lists"),
            ({"lists": [{"id": "bad"}]}, "lists.0"),
            ({"lists": [{"items": [{"uri": A}, {}]}]}, "lists.0.items"),
            ({"bookmarks": 5}, "bookmarks"),
            ({"bookmarks": [{"uri": A}]}, "bookmarks.0"),
            (
                {"bookmarks": [{"uri": A, "bookmarks": [{"time_ms": "abc"}]}]},
                "bookmarks.0.bookmarks.0",
            ),
        ],
    )
    def test_what_goes_whole_is_told_of(self, wrong, left_out):
        """Gone from the file once saved, with nothing said."""

        doc = json.dumps({"format": FORMAT_ID, **wrong})

        assert Playlist.parse(doc).left_out == (left_out,)

    def test_a_file_that_is_gone_is_not(self, tmp_path):
        playlist = _parsed_with([{"uri": str(tmp_path / "gone.mp4")}])

        assert playlist.videos == []
        assert playlist.left_out == ()

    def test_a_tile_gone_wrong_takes_the_tiles_with_it(self):
        """A box with three edges would break the grid later."""

        state = _parsed_with(
            grid_state={
                "rows": 5,
                "tiles": [{"video_id": "a", "box": [0, 0, "x", 1]}],
            }
        ).grid_state

        assert state.tiles == []
        assert state.rows == 5

    def test_of_a_snapshot(self):
        videos = [{"uri": self.A, "end_action": "of_a_newer_one"}, {"uri": self.B}]
        snapshots = _parsed_with(
            snapshots={"1": {"grid_state": {}, "videos": videos}, "x": {}}
        ).snapshots

        assert [video.uri for video in snapshots[1].videos] == [self.A, self.B]
        assert list(snapshots) == [1]

    @pytest.mark.parametrize("wrong", [{"uri": 5}, {"id": "bad"}])
    def test_a_snapshot_goes_with_a_video_it_cant_tell(self, wrong):
        """Short of one, or with one of another id, it can't be loaded."""

        videos = [{"uri": self.A}, {"uri": self.B, **wrong}]
        playlist = _parsed_with(snapshots={"1": {"grid_state": {}, "videos": videos}})

        assert playlist.snapshots == {}
        assert playlist.left_out == ("snapshots.1",)

    def test_each_video_of_a_snapshot_is_read_on_its_own(self, mocker):
        """All of them read again for each value left out took half a minute."""

        read = mocker.spy(read_what_fits_module.logging, "getLogger")
        validated = mocker.patch.object(
            Playlist, "model_validate", side_effect=Playlist.model_validate
        )
        video = {"uri": self.A, "end_action": "of_a_newer_one"}
        snapshot = {"grid_state": {}, "videos": [video] * 20}
        playlist = _parsed_with(snapshots={"1": snapshot, "2": snapshot})

        assert len(playlist.left_out) == read.call_count == 40
        assert validated.call_count == 1

    def test_in_a_playlist_of_an_older_version(self):
        playlist = Playlist.parse(
            "#GRIDPLAYER\n"
            '#P:{"seek_sync_mode": "of_another", "overlay_timeout": 7}\n'
            '#V0:{"end_action": "of_another", "rate": 2.0}\n'
            f"{self.A}\n"
        )

        assert playlist.overlay_timeout == 7
        assert playlist.videos[0].rate == 2.0

    def test_the_log_says_what(self, caplog):
        _parsed_with([{"uri": self.A, "scale": 99}], zoom_step="abc")

        assert [r.getMessage().split(" (")[0] for r in caplog.records] == [
            "Left out, can't be read: zoom_step",
            f"Left out, can't be read: {self.A}.scale",
        ]


def test_playlist_parse_json_rejects_non_object_settings():
    with pytest.raises(ValueError, match="Playlist format is not valid"):
        Playlist.parse(json.dumps({"format": FORMAT_ID, "version": 1, "settings": []}))


def test_playlist_parse_json_rejects_version_zero():
    with pytest.raises(ValueError, match="Playlist format is not valid"):
        Playlist.parse(json.dumps({"format": FORMAT_ID, "version": 0}))


def test_playlist_parse_json_rejects_bool_version():
    with pytest.raises(ValueError, match="Playlist format is not valid"):
        Playlist.parse(json.dumps({"format": FORMAT_ID, "version": True}))


def test_load_playlist_file_rejects_newer_version(tmp_path, mocker):
    manager, _parent = _make_manager()
    mocker.patch.object(manager, "load_playlist", return_value=True)

    path = tmp_path / "new.gpls"
    path.write_text(
        json.dumps({"format": FORMAT_ID, "version": FORMAT_VERSION + 1}),
        encoding="utf-8",
    )

    errors = []
    manager.error.connect(errors.append)

    manager.load_playlist_file(path)

    assert len(errors) == 1
    assert "This playlist was saved with a newer GridPlayer" in errors[0]
    manager.load_playlist.assert_not_called()


def test_load_playlist_file_opens_with_a_setting_it_cant_read(tmp_path, mocker):
    manager, _parent = _make_manager()
    mocker.patch.object(manager, "load_playlist", return_value=True)
    mocker.patch.object(manager, "_make_playlist", return_value=Playlist(videos=[]))

    path = tmp_path / "bad.gpls"
    path.write_text(
        json.dumps(
            {
                "format": FORMAT_ID,
                "version": 1,
                "settings": {"overlay_timeout": "nope", "zoom_step": 15},
            }
        ),
        encoding="utf-8",
    )

    errors, warnings = [], []
    manager.error.connect(errors.append)
    manager.warning.connect(warnings.append)

    manager.load_playlist_file(path)

    assert errors == []
    assert len(warnings) == 1
    assert str(path) in warnings[0]
    opened = manager.load_playlist.call_args[0][0]
    assert opened.overlay_timeout is None
    assert opened.zoom_step == 15


@pytest.mark.parametrize(
    "mode",
    [UnsavedChangesMode.AUTO_SAVE_DISCARD, UnsavedChangesMode.AUTO_SAVE_ASK],
)
def test_whats_left_out_is_not_saved_over_without_asking(tmp_path, mocker, mode):
    manager, _parent = _make_manager()
    mocker.patch.object(manager, "load_playlist", return_value=True)
    mocker.patch.object(manager, "_make_playlist", return_value=Playlist(videos=[]))
    mocker.patch.object(manager, "_is_playlist_changed", return_value=True)
    asked = mocker.patch.object(manager, "_ask_playlist_save", return_value=True)
    PlaylistSettings().set("playlist/unsaved_changes", mode)

    path = tmp_path / "newer.gpls"
    newer = {"format": FORMAT_ID, "settings": {"zoom_step": "of a newer one"}}
    path.write_text(json.dumps(newer), encoding="utf-8")
    manager.load_playlist_file(path)

    assert manager.check_playlist_save()
    asked.assert_called_once()
    assert json.loads(path.read_text(encoding="utf-8")) == newer

    # saved by the viewer, it is as any other from then on
    manager._write_playlist(Playlist(videos=[]), path)
    assert manager.check_playlist_save()
    asked.assert_called_once()


def test_playlist_dump_relative_external_audio(tmp_path):
    """Audio kept beside a video travels with it or it is not found again."""

    video_file = _local_video_file(tmp_path, "videos/a.mp4")
    audio_file = _local_video_file(tmp_path, "videos/a.rus.mp3")
    playlist = Playlist(
        videos=[Video(uri=video_file, external_audio=[audio_file])],
        save_paths_relative=True,
    )

    text = playlist.dumps(base_dir=tmp_path)

    assert json.loads(text)["videos"][0]["external_audio"] == ["videos/a.rus.mp3"]
    assert str(tmp_path) not in text


def test_playlist_dump_keeps_external_audio_absolute_without_the_flag(tmp_path):
    video_file = _local_video_file(tmp_path, "videos/a.mp4")
    audio_file = _local_video_file(tmp_path, "videos/a.rus.mp3")
    playlist = Playlist(videos=[Video(uri=video_file, external_audio=[audio_file])])

    text = playlist.dumps(base_dir=tmp_path)

    assert json.loads(text)["videos"][0]["external_audio"] == [str(audio_file)]


def test_playlist_dump_leaves_out_external_audio_nobody_picked(tmp_path):
    playlist = Playlist(videos=[Video(uri=_local_video_file(tmp_path, "a.mp4"))])

    assert "external_audio" not in json.loads(playlist.dumps())["videos"][0]


def test_playlist_parse_resolves_external_audio_against_base_dir(tmp_path):
    video_file = _local_video_file(tmp_path, "videos/a.mp4")
    audio_file = _local_video_file(tmp_path, "videos/a.rus.mp3")
    playlist = Playlist(
        videos=[Video(uri=video_file, external_audio=[audio_file])],
        save_paths_relative=True,
    )

    reopened = Playlist.parse(playlist.dumps(base_dir=tmp_path), base_dir=tmp_path)

    assert reopened.videos[0].external_audio == [audio_file]


def test_playlist_keeps_external_audio_that_has_gone_missing(tmp_path):
    """A file that is not there any more must not cost the whole playlist."""

    video_file = _local_video_file(tmp_path, "a.mp4")
    playlist = Playlist(
        videos=[Video(uri=video_file, external_audio=[tmp_path / "gone.mp3"])]
    )

    reopened = Playlist.parse(playlist.dumps(base_dir=tmp_path), base_dir=tmp_path)

    assert reopened.videos[0].external_audio == [tmp_path / "gone.mp3"]


def test_playlist_snapshot_keeps_which_track_of_a_file_was_chosen(tmp_path):
    """Undoing something else must not move the sound to another dub."""

    video_file = _local_video_file(tmp_path, "videos/a.mp4")
    audio_file = _local_video_file(tmp_path, "videos/a.dubs.m4a")
    chosen = AudioExternal(file=audio_file, track=1)
    video = Video(uri=video_file, external_audio=[audio_file], audio_selection=chosen)
    playlist = Playlist(
        videos=[video],
        snapshots={0: Snapshot(grid_state=GridState(), videos=[video.model_copy()])},
        save_paths_relative=True,
    )

    parsed = Playlist.parse(playlist.dumps(base_dir=tmp_path), base_dir=tmp_path)

    assert parsed.snapshots[0].videos[0].audio_selection == chosen


class TestBookmarks:
    ENTRIES = [
        FileBookmarks(
            uri="http://example.com/a.mp4", bookmarks=[Bookmark(time_ms=5000)]
        )
    ]

    def _manager(self, entries, is_shared=True):
        manager, parent = _make_manager(_ctx_with_grid(GridState()))
        manager._app.bookmarks.bookmarks_to_save = lambda: list(entries)
        manager._app.bookmarks.is_shared = lambda: is_shared
        return manager, parent

    def test_they_are_saved_with_the_playlist(self):
        manager, _parent = self._manager(self.ENTRIES)

        playlist = manager._make_playlist()

        assert playlist.bookmarks == self.ENTRIES

    def test_shared_the_playlist_says_so(self):
        manager, _parent = self._manager(self.ENTRIES)

        assert manager._make_playlist().bookmarks_shared is True

    def test_kept_by_cell_the_playlist_says_so(self):
        manager, _parent = self._manager(self.ENTRIES, is_shared=False)

        assert manager._make_playlist().bookmarks_shared is False

    def test_without_any_it_says_nothing_of_how(self):
        manager, _parent = self._manager([], is_shared=False)

        assert manager._make_playlist().bookmarks_shared is None

    def test_they_are_in_place_before_the_videos_open(self, mocker):
        manager, _parent = _make_manager(_ctx_with_grid(GridState()))
        mocker.patch.object(manager, "check_playlist_save", return_value=True)
        _patch_playlist_settings(mocker, _CUSTOM_PLAYLIST_DEFAULTS)

        order = []
        manager.bookmarks_loaded.connect(
            lambda entries, cells: order.append((entries, cells))
        )
        manager.videos_loaded.connect(lambda _videos: order.append("videos"))

        video = _video("a")
        playlist = _playlist([video], shuffle_on_load=False)
        playlist.bookmarks = self.ENTRIES
        manager.load_playlist(playlist)

        # with the cells the videos open in, to tell those that do not
        assert order == [(self.ENTRIES, [video.id]), "videos"]

    def test_once_saved_those_of_cells_closed_are_forgotten(self, mocker):
        manager, _parent = _make_manager()
        mocker.patch.object(manager, "_set_saved_playlist")
        forgotten = []
        manager._app.bookmarks.forget_bookmarks_of_cells_gone = lambda: (
            forgotten.append(True)
        )

        manager._write_playlist(_Playlist(), Path("x.gpls"))

        assert forgotten == [True]

    def test_not_saved_they_are_kept(self, mocker):
        manager, _parent = _make_manager()
        manager.error.connect(lambda _message: None)
        forgotten = []
        manager._app.bookmarks.forget_bookmarks_of_cells_gone = lambda: (
            forgotten.append(True)
        )

        manager._write_playlist(_Playlist(error=OSError("full")), Path("x.gpls"))

        assert forgotten == []

    def test_sharing_thought_better_of_stays_as_it_was(self):
        manager, _parent = _make_manager()
        manager._app.bookmarks.confirm_bookmarks_shared = lambda _is_shared: False

        overrides = manager._with_bookmarks_sharing_confirmed(
            {"playlist/bookmarks_shared": False, "playlist/overlay_timeout": 5}
        )

        assert overrides == {
            "playlist/bookmarks_shared": True,
            "playlist/overlay_timeout": 5,
        }

    def test_sharing_gone_on_with_is_changed(self):
        manager, _parent = _make_manager()

        overrides = manager._with_bookmarks_sharing_confirmed(
            {"playlist/bookmarks_shared": False}
        )

        assert overrides == {"playlist/bookmarks_shared": False}


class TestLastPlaylist:
    @pytest.fixture
    def settings(self, mocker):
        """The shipped defaults with the flag turned on, and where the
        player would have written."""

        values = {
            **_default_settings,
            "player/reopen_last_playlist": True,
        }

        mocker.patch.object(Settings(), "get", side_effect=values.__getitem__)
        mocker.patch.object(Settings(), "set", side_effect=values.__setitem__)
        mocker.patch.object(Settings(), "sync")

        return values

    @pytest.fixture
    def manager(self):
        manager, parent = _make_manager(SimpleNamespace(video_blocks=[]))
        yield manager
        parent.deleteLater()

    @pytest.fixture
    def last_playlist(self, tmp_path, settings):
        path = tmp_path / "last.gpls"
        path.write_text("#GRIDPLAYER\n", encoding="utf-8")
        settings["last_playlist"] = str(path)
        return path

    def test_the_open_playlist_is_remembered(self, manager, settings, tmp_path):
        manager._saved_playlist_path = tmp_path / "open.gpls"

        manager.remember_last_playlist()

        assert settings["last_playlist"] == str(tmp_path / "open.gpls")
        Settings().sync.assert_called_once()

    def test_no_playlist_open_forgets_it(self, manager, settings):
        settings["last_playlist"] = "before.gpls"

        manager.remember_last_playlist()

        assert settings["last_playlist"] == ""
        Settings().sync.assert_called_once()

    def test_flag_off_forgets_it(self, manager, settings, tmp_path):
        settings["player/reopen_last_playlist"] = False
        settings["last_playlist"] = "before.gpls"
        manager._saved_playlist_path = tmp_path / "open.gpls"

        manager.remember_last_playlist()

        assert settings["last_playlist"] == ""

    def test_restore_opens_it(self, manager, mocker, last_playlist):
        load = mocker.patch.object(manager, "load_playlist_file")

        manager.restore_last_playlist()

        load.assert_called_once_with(last_playlist)

    def test_restore_forgets_it_before_opening(
        self, manager, mocker, settings, last_playlist
    ):
        seen = []
        mocker.patch.object(
            manager,
            "load_playlist_file",
            side_effect=lambda _path: seen.append(settings["last_playlist"]),
        )

        manager.restore_last_playlist()

        assert seen == [""]
        Settings().sync.assert_called_once()

    def test_restore_with_flag_off_does_nothing(
        self, manager, mocker, settings, last_playlist
    ):
        settings["player/reopen_last_playlist"] = False
        load = mocker.patch.object(manager, "load_playlist_file")

        manager.restore_last_playlist()

        load.assert_not_called()
        assert settings["last_playlist"] == str(last_playlist)

    def test_restore_of_a_missing_file_says_nothing(
        self, manager, mocker, settings, tmp_path
    ):
        settings["last_playlist"] = str(tmp_path / "gone.gpls")
        load = mocker.patch.object(manager, "load_playlist_file")
        errors = []
        manager.error.connect(errors.append)

        manager.restore_last_playlist()

        load.assert_not_called()
        assert errors == []

    def test_restore_leaves_videos_opened_meanwhile(
        self, manager, mocker, last_playlist
    ):
        manager._ctx.video_blocks = [object()]
        load = mocker.patch.object(manager, "load_playlist_file")

        manager.restore_last_playlist()

        load.assert_not_called()

    def test_restore_leaves_a_playlist_opened_meanwhile(
        self, manager, mocker, last_playlist, tmp_path
    ):
        manager._saved_playlist_path = tmp_path / "other.gpls"
        load = mocker.patch.object(manager, "load_playlist_file")

        manager.restore_last_playlist()

        load.assert_not_called()

    def test_restore_loads_the_real_file(self, manager, mocker, last_playlist):
        mocker.patch.object(manager, "load_playlist", return_value=True)
        mocker.patch.object(manager, "_make_playlist", return_value=Playlist(videos=[]))
        loaded = []
        manager.playlist_file_loaded.connect(loaded.append)

        manager.restore_last_playlist()

        assert loaded == [last_playlist]
        assert manager._saved_playlist_path == last_playlist


class TestOverlaySettingsFromBefore:
    """A playlist saved with Disable overlay or Hide overlay after timeout:
    Show overlay's Never and Always now."""

    def test_disabled_is_never_with_nothing_left_on_the_cells(self):
        playlist = Playlist.model_validate({"disable_overlay": True})

        assert playlist.overlay_show is OverlayShow.NEVER
        assert playlist.show_overlay_border is False
        # off by default anyway
        assert playlist.overlay_line is None

    def test_not_hidden_after_a_while_is_always(self):
        playlist = Playlist.model_validate({"overlay_hide_on_timeout": False})

        assert playlist.overlay_show is OverlayShow.ALWAYS
        assert playlist.overlay_line is None

    def test_as_they_were_by_default_it_is_the_global_setting(self):
        playlist = Playlist.model_validate(
            {"disable_overlay": False, "overlay_hide_on_timeout": True}
        )

        assert playlist.overlay_show is None

    def test_show_overlay_saved_with_them_wins(self):
        playlist = Playlist.model_validate(
            {"disable_overlay": True, "overlay_show": "always"}
        )

        assert playlist.overlay_show is OverlayShow.ALWAYS
        assert playlist.overlay_line is None


class TestSavedAs:
    """Where a playlist is saved, asked of the viewer."""

    @pytest.fixture
    def manager(self, mocker):
        manager, _parent = _make_manager()
        mocker.patch.object(manager, "_make_playlist", return_value=_Playlist())
        mocker.patch.object(manager, "_set_saved_playlist")
        return manager

    @pytest.fixture
    def ask(self, mocker):
        return mocker.patch(
            "gridplayer.player.managers.playlist.QFileDialog.getSaveFileName"
        )

    @pytest.fixture
    def confirm(self, mocker):
        return mocker.patch(
            "gridplayer.player.managers.playlist.QCustomMessageBox.confirm"
        )

    def _saved_to(self, manager):
        return manager._make_playlist.return_value.saved_to

    def test_one_with_no_file_yet_is_asked_about(self, manager, ask, tmp_path):
        ask.return_value = (str(tmp_path / "new.gpls"), "")

        assert manager.cmd_save_playlist()

        assert Path(ask.call_args.kwargs["directory"]).name == "Untitled.gpls"
        assert self._saved_to(manager) == tmp_path / "new.gpls"

    def test_one_with_a_file_is_not(self, manager, ask, tmp_path):
        manager._saved_playlist_path = tmp_path / "old.gpls"

        assert manager.cmd_save_playlist()

        ask.assert_not_called()
        assert self._saved_to(manager) == tmp_path / "old.gpls"

    def test_but_for_save_as_from_that_file_on(self, manager, ask, tmp_path):
        manager._saved_playlist_path = tmp_path / "old.gpls"
        ask.return_value = (str(tmp_path / "new.GPLS"), "")

        assert manager.cmd_save_playlist_as()

        assert ask.call_args.kwargs["directory"] == str(tmp_path / "old.gpls")
        # Windows has the two the same, as paths
        assert self._saved_to(manager).name == "new.GPLS"

    def test_cancelled_nothing_is_saved(self, manager, ask):
        ask.return_value = ("", "")

        assert not manager.cmd_save_playlist()
        assert self._saved_to(manager) is None

    def test_a_name_with_no_ending_gets_it(self, manager, ask, confirm, tmp_path):
        ask.return_value = (str(tmp_path / "new"), "")

        assert manager.cmd_save_playlist()

        confirm.assert_not_called()
        assert self._saved_to(manager) == tmp_path / "new.gpls"

    @pytest.mark.parametrize("is_replaced", [True, False])
    def test_and_is_not_saved_over_another_unasked(
        self, manager, ask, confirm, tmp_path, is_replaced
    ):
        # the window asked about "new", which there is none of
        other = tmp_path / "new.gpls"
        other.write_text("another playlist")
        ask.return_value = (str(tmp_path / "new"), "")
        confirm.return_value = is_replaced

        assert manager.cmd_save_playlist() is is_replaced

        assert "new.gpls" in confirm.call_args.args[2]
        assert self._saved_to(manager) == (other if is_replaced else None)


@pytest.mark.parametrize(
    ("is_picked", "files"), [(True, ["a.gpls"]), (True, []), (False, ["a.gpls"])]
)
def test_open_playlist_opens_the_one_picked(mocker, is_picked, files):
    manager, _parent = _make_manager()
    dialog = mocker.patch("gridplayer.player.managers.playlist.QFileDialog")
    dialog.return_value.exec.return_value = is_picked
    dialog.return_value.selectedFiles.return_value = files
    load = mocker.patch.object(manager, "load_playlist_file")

    manager.cmd_open_playlist()

    assert load.call_args_list == (
        [call(Path("a.gpls"))] if is_picked and files else []
    )
