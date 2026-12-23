from types import SimpleNamespace

import pytest
from PyQt6.QtWidgets import QApplication, QWidget

from gridplayer.dialogs.playlist_settings import PlaylistSettingsDialog
from gridplayer.models.grid_state import GridState
from gridplayer.models.playlist import Playlist
from gridplayer.models.video import Video
from gridplayer.params.settings_fields.playlist import PLAYLIST_FIELDS
from gridplayer.params.static import (
    GridMode,
    ListView,
    OverlayShow,
    SeekSyncMode,
    VideoCellViewMode,
)
from gridplayer.playlist_settings import (
    PLAYLIST_SETTINGS,
    SAVE_ALL_KEY,
    PlaylistSettings,
    grid_overrides_from_state,
    overrides_from_playlist,
)
from gridplayer.settings import Settings, _default_settings
from tests.conftest import app_of


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _settings_get(mocker):
    """Answer with the shipped defaults, never with this machine's settings."""

    defaults = {
        **_default_settings,
        "video_defaults/cell_view_mode": VideoCellViewMode.STRETCH,
    }

    mocker.patch.object(Settings(), "get", side_effect=defaults.__getitem__)


def _set_grid_mode(form, mode):
    combo = form.widget("playlist/grid_mode")
    combo.setCurrentIndex(combo.findData(mode))


def test_get_uses_playlist_override():
    PlaylistSettings().set("video_defaults/cell_view_mode", VideoCellViewMode.FIT)
    assert (
        PlaylistSettings().get("video_defaults/cell_view_mode") is VideoCellViewMode.FIT
    )


def test_get_falls_back_to_settings():
    assert (
        PlaylistSettings().get("video_defaults/cell_view_mode")
        is VideoCellViewMode.STRETCH
    )


def test_a_video_made_takes_the_playlist_view_mode():
    from gridplayer.models.video import Video

    PlaylistSettings().set("video_defaults/cell_view_mode", VideoCellViewMode.FIT)
    video = Video(uri="http://example.com/a.mp4")
    assert video.cell_view_mode is VideoCellViewMode.FIT


def test_playlist_kwargs_builds_video_defaults_from_overrides(mocker):
    from gridplayer.models.playlist import Playlist

    mocker.patch.object(
        Settings(),
        "get",
        side_effect=lambda key: _default_settings[key],
    )
    PlaylistSettings().replace(
        {
            "playlist/overlay_show": OverlayShow.NEVER,
            "playlist/grid_mode": GridMode.FIXED,
            "video_defaults/cell_view_mode": VideoCellViewMode.FIT,
            "video_defaults/muted": False,
        }
    )

    playlist = Playlist(videos=[], **PlaylistSettings().playlist_kwargs())

    assert playlist.overlay_show is OverlayShow.NEVER
    assert playlist.video_defaults.cell_view_mode is VideoCellViewMode.FIT
    assert playlist.video_defaults.muted is False


def test_video_construct_picks_up_session_defaults():
    PlaylistSettings().set("video_defaults/cell_view_mode", VideoCellViewMode.FIT)
    video = Video(uri="http://example.com/a.mp4")
    assert video.cell_view_mode is VideoCellViewMode.FIT


def _heard(*keys):
    """What is told of changes to these, each time by its values then."""

    told = []
    PlaylistSettings().listen(
        [
            (
                frozenset(keys),
                lambda: told.append(tuple(PlaylistSettings().get(k) for k in keys)),
            )
        ]
    )
    return told


def _defaults_changed(mocker, **changed):
    """Other defaults saved, by the Settings window or another player."""

    values = {**_default_settings, **{f"playlist/{k}": v for k, v in changed.items()}}
    mocker.patch.object(Settings(), "get", side_effect=values.__getitem__)


class TestTellingOfChanges:
    def test_a_value_set_is_told_once_in_effect(self):
        told = _heard("playlist/overlay_show")

        PlaylistSettings().set("playlist/overlay_show", OverlayShow.NEVER)
        PlaylistSettings().set("playlist/overlay_show", OverlayShow.NEVER)

        assert told == [(OverlayShow.NEVER,)]

    def test_the_default_made_the_playlists_own_is_no_change(self):
        told = _heard("playlist/overlay_show")

        PlaylistSettings().set("playlist/overlay_show", OverlayShow.POINTER)

        assert PlaylistSettings().is_overridden("playlist/overlay_show")
        assert told == []

    def test_several_changed_together_are_told_once_all_in(self):
        told = _heard("playlist/overlay_show", "playlist/overlay_timeout")
        own = {
            "playlist/overlay_show": OverlayShow.NEVER,
            "playlist/overlay_timeout": 12,
        }

        PlaylistSettings().replace(own)
        PlaylistSettings().clear()

        assert told == [(OverlayShow.NEVER, 12), (OverlayShow.POINTER, 3)]

    def test_a_reset_is_told(self):
        PlaylistSettings().set("playlist/overlay_timeout", 12)
        told = _heard("playlist/overlay_timeout")

        PlaylistSettings().reset("playlist/overlay_timeout")

        assert told == [(3,)]

    def test_only_those_who_asked_are_told_in_their_order(self):
        told = []
        PlaylistSettings().listen(
            [
                (frozenset({"playlist/overlay_show"}), lambda: told.append("show")),
                (
                    frozenset({"playlist/overlay_timeout"}),
                    lambda: told.append("timeout"),
                ),
                (
                    frozenset({"playlist/overlay_timeout", "playlist/overlay_show"}),
                    lambda: told.append("both"),
                ),
            ]
        )

        PlaylistSettings().set("playlist/overlay_timeout", 12)

        assert told == ["timeout", "both"]

    def test_a_default_changed_in_the_settings_window_is_told(self, mocker):
        told = _heard("playlist/overlay_timeout")
        _defaults_changed(mocker, overlay_timeout=12)

        PlaylistSettings().tell_changes()

        assert told == [(12,)]

    def test_a_default_under_the_playlists_own_value_is_not(self, mocker):
        PlaylistSettings().set("playlist/overlay_timeout", 5)
        told = _heard("playlist/overlay_timeout")
        _defaults_changed(mocker, overlay_timeout=12)

        PlaylistSettings().tell_changes()

        assert told == []

    def test_a_default_another_window_changed_waits_to_be_told(self, mocker):
        """What reads a setting and what is told of it go by the same value:
        the other player's is in effect here once this one is told."""

        key = "playlist/seek_sync_mode"
        PlaylistSettings().clear()
        told = _heard(key)
        assert PlaylistSettings().get(key) is SeekSyncMode.DISABLED

        _defaults_changed(mocker, seek_sync_mode=SeekSyncMode.TIMECODE)
        assert PlaylistSettings().get(key) is SeekSyncMode.DISABLED

        PlaylistSettings().tell_changes()
        assert told == [(SeekSyncMode.TIMECODE,)]
        assert PlaylistSettings().get(key) is SeekSyncMode.TIMECODE

    def test_so_does_one_nobody_is_told_of(self, mocker):
        key = "playlist/disable_mouse_click_events"
        PlaylistSettings().listen([], held=[key])
        _defaults_changed(mocker, disable_mouse_click_events=True)
        assert PlaylistSettings().get(key) is False

        PlaylistSettings().tell_changes()
        assert PlaylistSettings().get(key) is True

    def test_and_changes_at_once_for_the_playlist(self):
        key = "playlist/disable_mouse_click_events"
        PlaylistSettings().listen([], held=[key])

        PlaylistSettings().set(key, True)
        assert PlaylistSettings().get(key) is True

        PlaylistSettings().reset(key)
        assert PlaylistSettings().get(key) is False

    def test_the_playlist_window_s_ok_leaves_what_it_did_not_change(self, mocker):
        minimized, timeout = "playlist/pause_minimized", "playlist/overlay_timeout"
        told = _heard(minimized, timeout)
        _defaults_changed(mocker, pause_minimized=False)

        PlaylistSettings().revise({})
        assert told == []

        PlaylistSettings().revise({timeout: 12})
        assert told == [(True, 12)]

        PlaylistSettings().revise({})
        assert told == [(True, 12), (True, 3)]

    def test_the_playlist_window_shows_what_is_in_effect(self, mocker):
        key = "playlist/pause_minimized"
        PlaylistSettings().listen([], held=PLAYLIST_SETTINGS)
        _defaults_changed(mocker, pause_minimized=False)

        dialog = PlaylistSettingsDialog({}, GridState())

        assert dialog.widget(key).isChecked()
        assert dialog.result_overrides() == {}
        dialog.deleteLater()

    def test_all_kept_by_the_playlist_are_those_in_effect(self, mocker):
        key = "playlist/pause_minimized"
        PlaylistSettings().listen([], held=PLAYLIST_SETTINGS)
        _defaults_changed(mocker, pause_minimized=False)

        dialog = PlaylistSettingsDialog({SAVE_ALL_KEY: True}, GridState())

        assert dialog.result_overrides()[key] is True

        # let go of: it follows the defaults again, as they are here
        dialog.widget(SAVE_ALL_KEY).setChecked(False)
        assert key not in dialog.result_overrides()
        dialog.deleteLater()

    def test_a_default_another_window_changed_is_told_once_noticed(self, mocker):
        """Two players share the settings file: one of the other's shows up
        in this one with nobody telling."""

        key = "playlist/show_overlay_border"
        told = _heard(key)
        _defaults_changed(mocker, show_overlay_border=False)

        # the item still ticked here, chosen to turn it off
        PlaylistSettings().set(key, False)
        PlaylistSettings().set(key, True)

        assert told == [(False,), (True,)]

    def test_and_so_it_is_as_a_playlist_opens(self, mocker):
        told = _heard("playlist/overlay_timeout")
        _defaults_changed(mocker, overlay_timeout=12)

        PlaylistSettings().replace({"playlist/overlay_show": OverlayShow.NEVER})

        assert told == [(12,)]

    def test_from_now_on_is_told_once(self, mocker):
        values = dict(_default_settings)
        mocker.patch.object(Settings(), "get", side_effect=values.__getitem__)
        mocker.patch.object(Settings(), "set", side_effect=values.__setitem__)
        told = _heard("playlist/warn_many_cells")

        PlaylistSettings().set_from_now_on("playlist/warn_many_cells", False)

        assert told == [(False,)]


def test_playlist_settings_saves_view_mode_even_without_edit_signal():
    parent = QWidget()
    dialog = PlaylistSettingsDialog(
        overrides={},
        grid_state=GridState(),
        parent=parent,
    )
    combo = dialog._video_form.widget("video_defaults/cell_view_mode")
    combo.blockSignals(True)
    combo.setCurrentIndex(combo.findData(VideoCellViewMode.FIT))
    combo.blockSignals(False)

    assert (
        dialog._video_form.values()["video_defaults/cell_view_mode"]
        is VideoCellViewMode.FIT
    )
    assert "video_defaults/cell_view_mode" not in dialog._video_form.overridden_keys()
    assert (
        dialog.result_overrides()["video_defaults/cell_view_mode"]
        is VideoCellViewMode.FIT
    )


def test_playlist_settings_does_not_mark_inherited_empty_cells():
    parent = QWidget()
    live = GridState(
        mode=GridMode.FIXED,
        is_fit=True,
        size=0,
        rows=3,
        cols=3,
        preallocate=False,
    )
    dialog = PlaylistSettingsDialog(
        overrides={
            "playlist/grid_mode": GridMode.FIXED,
            "playlist/grid_rows": 3,
            "playlist/grid_cols": 3,
        },
        grid_state=live,
        parent=parent,
    )

    assert "playlist/grid_preallocate" not in dialog._playlist_form.overridden_keys()
    assert "playlist/grid_preallocate" not in dialog.result_overrides()


def test_grid_overrides_keep_file_preallocate_when_it_matches_settings(mocker):
    def fake_get(key):
        if key == "playlist/grid_preallocate":
            return True
        return _default_settings[key]

    mocker.patch.object(Settings(), "get", side_effect=fake_get)
    state = GridState.model_validate(
        {
            "mode": GridMode.FIXED,
            "rows": 3,
            "cols": 3,
            "preallocate": True,
        }
    )

    overrides = grid_overrides_from_state(state)

    assert overrides["playlist/grid_preallocate"] is True
    assert "playlist/grid_fit" not in overrides
    assert "playlist/grid_size" not in overrides


def test_grid_overrides_omit_preallocate_when_file_omits_it():
    state = GridState.model_validate({"mode": GridMode.FIXED, "rows": 3, "cols": 3})

    overrides = grid_overrides_from_state(state)

    assert "playlist/grid_preallocate" not in overrides
    assert overrides["playlist/grid_mode"] is GridMode.FIXED


def test_recent_list_add_uses_playlist_video_defaults(mocker):
    from gridplayer.player.managers.add_videos import _video

    PlaylistSettings().set("video_defaults/cell_view_mode", VideoCellViewMode.FIT)

    assert _video("http://example.com/a.mp4").cell_view_mode is VideoCellViewMode.FIT


def test_recent_list_add_goes_the_way_anything_added_does(mocker):
    from gridplayer.player.managers.recent_list import RecentListManager

    parent = QWidget()
    app = app_of(add_videos={"add_media": mocker.Mock()})
    manager = RecentListManager(context=SimpleNamespace(), app=app, parent=parent)
    manager._keep_parent = parent

    manager.cmd_add_video("http://example.com/a.mp4")

    # a folder or a list read again, for what is in it now
    app.add_videos.add_media.assert_called_once_with(["http://example.com/a.mp4"])


def test_settings_form_disables_hidden_grid_fields():
    from gridplayer.widgets.settings_form import SettingsForm

    form = SettingsForm(PLAYLIST_FIELDS)

    _set_grid_mode(form, GridMode.FIXED)
    _set_grid_mode(form, GridMode.AUTO_ROWS)

    auto_hidden = (
        "playlist/grid_rows",
        "playlist/grid_cols",
        "playlist/grid_preallocate",
    )
    auto_shown = ("playlist/grid_size", "playlist/grid_fit")
    for key in auto_hidden:
        assert form._rows[key].isHidden()
        assert not form.is_enabled(key)
    for key in auto_shown:
        assert not form._rows[key].isHidden()
        assert form.is_enabled(key)

    _set_grid_mode(form, GridMode.FIXED)

    for key in auto_hidden:
        assert not form._rows[key].isHidden()
        assert form.is_enabled(key)
    for key in auto_shown:
        assert form._rows[key].isHidden()
        assert not form.is_enabled(key)


def test_result_overrides_drops_hidden_grid_overrides():
    live = GridState(mode=GridMode.FIXED, rows=3, cols=3, preallocate=False)
    dialog = PlaylistSettingsDialog(
        overrides={
            "playlist/grid_mode": GridMode.FIXED,
            "playlist/grid_rows": 3,
            "playlist/grid_cols": 3,
        },
        grid_state=live,
    )

    _set_grid_mode(dialog._playlist_form, GridMode.AUTO_ROWS)

    overrides = dialog.result_overrides()

    assert overrides["playlist/grid_mode"] is GridMode.AUTO_ROWS
    assert "playlist/grid_rows" not in overrides
    assert "playlist/grid_cols" not in overrides


def test_result_grid_state_keeps_live_values_for_hidden_keys():
    live = GridState(
        mode=GridMode.FIXED, is_fit=True, size=0, rows=3, cols=3, preallocate=False
    )
    dialog = PlaylistSettingsDialog(
        overrides={"playlist/grid_mode": GridMode.FIXED},
        grid_state=live,
    )

    _set_grid_mode(dialog._playlist_form, GridMode.AUTO_ROWS)

    result = dialog.result_grid_state(live)

    assert result.mode is GridMode.AUTO_ROWS
    assert result.is_fit is True
    assert result.size == 0
    assert result.rows == 3
    assert result.cols == 3


def test_settings_dialog_save_skips_hidden_grid_fields(mocker):
    from gridplayer.dialogs.settings import SettingsDialog

    dialog = SettingsDialog(None)

    form = dialog.forms["playlist"]
    current_mode = form.widget("playlist/grid_mode").currentData()
    other_mode = (
        GridMode.FIXED if current_mode is not GridMode.FIXED else GridMode.AUTO_ROWS
    )
    _set_grid_mode(form, other_mode)

    if other_mode is GridMode.FIXED:
        hidden_key = "playlist/grid_size"
    else:
        hidden_key = "playlist/grid_rows"
    hidden_widget = form.widget(hidden_key)
    assert not form.is_enabled(hidden_key)
    hidden_widget.setValue(hidden_widget.value() + 5)

    written = {}
    mocker.patch.object(
        Settings(),
        "set",
        side_effect=lambda key, value: written.__setitem__(key, value),
    )

    dialog.save_settings()

    assert hidden_key not in written
    assert written["playlist/grid_mode"] is other_mode


def test_what_lists_are_shown_by_is_the_playlist_s_to_keep():
    playlist = Playlist.parse(Playlist(list_view=ListView.LOCATIONS).dumps())

    assert overrides_from_playlist(playlist)["playlist/list_view"] == (
        ListView.LOCATIONS
    )
    assert _default_settings["playlist/list_view"] == ListView.TITLES
