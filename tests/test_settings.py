import json
import os
import subprocess
import sys
import threading

import pytest
from PyQt6.QtCore import QSettings

from gridplayer import settings as settings_module
from gridplayer.models.recent_list import RecentListVideos
from gridplayer.params.static import (
    OverlayShow,
    SubtitleOutline,
    UnsavedChangesMode,
    VideoCellViewMode,
    VideoEndAction,
    VideoInitialState,
)
from gridplayer.settings import SHARED_SETTINGS, _default_settings, _Settings


def _make_settings(tmp_path, values):
    ini_path = tmp_path / "settings.ini"

    writer = QSettings(str(ini_path), QSettings.Format.IniFormat)
    for key, value in values.items():
        writer.setValue(key, value)
    writer.sync()

    settings = _Settings.__new__(_Settings)
    settings.settings = QSettings(str(ini_path), QSettings.Format.IniFormat)
    return settings


def test_a_setting_read_on_another_thread_while_a_list_is_saved(tmp_path):
    """Saving a list goes into a group of its own: a read on another thread
    meanwhile looked for its key in there, and was given the default."""

    settings = _make_settings(tmp_path, {"player/language": "de_DE"})
    videos = RecentListVideos([f"https://example.com/{i}" for i in range(20)])

    read = []
    is_saving = threading.Event()

    def reader():
        while not is_saving.is_set():
            pass
        read.extend(settings.get("player/language") for _ in range(2000))

    thread = threading.Thread(target=reader)
    thread.start()
    is_saving.set()
    while thread.is_alive():
        settings.set("recent_list_videos", videos)
    thread.join()

    assert set(read) == {"de_DE"}


@pytest.mark.skipif(not hasattr(os, "fork"), reason="no fork here")
def test_a_process_forked_while_another_thread_reads_a_setting(tmp_path):
    """The lock held by that thread was held for good in the new process."""

    settings = _make_settings(tmp_path, {"player/language": "de_DE"})
    is_done = threading.Event()

    def reader():
        while not is_done.is_set():
            settings.get("player/language")

    thread = threading.Thread(target=reader)
    thread.start()
    try:
        for _ in range(50):
            pid = os.fork()
            if pid == 0:
                is_free = _Settings._lock.acquire(timeout=5)
                os._exit(0 if is_free else 1)
            _, status = os.waitpid(pid, 0)
            assert status == 0
    finally:
        is_done.set()
        thread.join()


def test_no_thread_holds_the_lock_as_a_process_is_forked(monkeypatch):
    monkeypatch.setattr(_Settings, "_lock", threading.RLock())

    def is_free():
        got = []

        def take():
            got.append(_Settings._lock.acquire(blocking=False))
            if got[0]:
                _Settings._lock.release()

        thread = threading.Thread(target=take)
        thread.start()
        thread.join()
        return got[0]

    _Settings.hold_for_fork()
    assert not is_free()
    _Settings.forked()
    assert is_free()

    _Settings.hold_for_fork()
    _Settings.forked_in_child()
    assert is_free()


def test_migrate_track_changes_true_to_ask(tmp_path):
    settings = _make_settings(tmp_path, {"playlist/track_changes": True})

    settings._migrate_track_changes_flag()

    assert not settings.settings.contains("playlist/track_changes")
    assert settings.settings.value("playlist/unsaved_changes") == "ask"


def test_migrate_track_changes_false_to_discard(tmp_path):
    settings = _make_settings(tmp_path, {"playlist/track_changes": False})

    settings._migrate_track_changes_flag()

    assert not settings.settings.contains("playlist/track_changes")
    assert settings.settings.value("playlist/unsaved_changes") == "discard"


def test_migrate_track_changes_keeps_existing_mode(tmp_path):
    settings = _make_settings(
        tmp_path,
        {
            "playlist/track_changes": True,
            "playlist/unsaved_changes": UnsavedChangesMode.DISCARD.value,
        },
    )

    settings._migrate_track_changes_flag()

    assert not settings.settings.contains("playlist/track_changes")
    assert settings.settings.value("playlist/unsaved_changes") == "discard"


def test_migrate_track_changes_noop_without_legacy_key(tmp_path):
    settings = _make_settings(tmp_path, {"player/language": "en_US"})

    settings._migrate_track_changes_flag()

    assert not settings.settings.contains("playlist/unsaved_changes")
    assert settings.settings.value("player/language") == "en_US"


def test_migrate_paused_true_to_paused_state(tmp_path):
    settings = _make_settings(tmp_path, {"video_defaults/paused": True})

    settings._migrate_paused_to_initial_state()

    assert not settings.settings.contains("video_defaults/paused")
    assert settings.settings.value("video_defaults/initial_state") == "paused"


def test_migrate_paused_false_to_playing_state(tmp_path):
    settings = _make_settings(tmp_path, {"video_defaults/paused": False})

    settings._migrate_paused_to_initial_state()

    assert not settings.settings.contains("video_defaults/paused")
    assert settings.settings.value("video_defaults/initial_state") == "playing"


def test_migrate_paused_keeps_existing_initial_state(tmp_path):
    settings = _make_settings(
        tmp_path,
        {
            "video_defaults/paused": True,
            "video_defaults/initial_state": VideoInitialState.STOPPED.value,
        },
    )

    settings._migrate_paused_to_initial_state()

    assert not settings.settings.contains("video_defaults/paused")
    assert settings.settings.value("video_defaults/initial_state") == "stopped"


def test_migrate_repeat_key_and_value(tmp_path):
    settings = _make_settings(tmp_path, {"video_defaults/repeat": "none"})

    settings._migrate_repeat_to_end_action()

    assert not settings.settings.contains("video_defaults/repeat")
    assert settings.settings.value("video_defaults/end_action") == "stop"


def test_migrate_repeat_single_file_to_loop_file(tmp_path):
    settings = _make_settings(tmp_path, {"video_defaults/repeat": "single_file"})

    settings._migrate_repeat_to_end_action()

    assert settings.settings.value("video_defaults/end_action") == "loop_file"


def test_migrate_repeat_keeps_existing_end_action(tmp_path):
    settings = _make_settings(
        tmp_path,
        {
            "video_defaults/repeat": "none",
            "video_defaults/end_action": VideoEndAction.PAUSE.value,
        },
    )

    settings._migrate_repeat_to_end_action()

    assert not settings.settings.contains("video_defaults/repeat")
    assert settings.settings.value("video_defaults/end_action") == "pause"


def test_migrate_repeat_remaps_legacy_value_on_new_key(tmp_path):
    settings = _make_settings(tmp_path, {"video_defaults/end_action": "dir"})

    settings._migrate_repeat_to_end_action()

    assert settings.settings.value("video_defaults/end_action") == "next_file"


def test_migrate_paused_noop_without_legacy_key(tmp_path):
    settings = _make_settings(tmp_path, {"player/language": "en_US"})

    settings._migrate_paused_to_initial_state()

    assert not settings.settings.contains("video_defaults/initial_state")
    assert settings.settings.value("player/language") == "en_US"


def test_migrate_mouse_triggers_into_the_keymap(tmp_path):
    settings = _make_settings(
        tmp_path,
        {
            "player/pan_trigger": "ctrl",
            "player/zoom_select_trigger": "middle",
            "playlist/drop_modifier": "alt",
        },
    )

    settings._migrate_mouse_triggers()

    for old_key in (
        "player/pan_trigger",
        "player/zoom_select_trigger",
        "playlist/drop_modifier",
    ):
        assert not settings.settings.contains(old_key)

    assert settings.get("player/keymap").root == {
        "gesture:pan": ["Ctrl+Drag"],
        "gesture:zoom_select": ["Middle-Drag"],
        "gesture:drop_switch": ["Hold Alt"],
    }


def test_migrate_mouse_triggers_turned_off_are_set_to_nothing(tmp_path):
    settings = _make_settings(
        tmp_path,
        {"player/pan_trigger": "none", "playlist/drop_modifier": "none"},
    )

    settings._migrate_mouse_triggers()

    assert settings.get("player/keymap").root == {
        "gesture:pan": [],
        "gesture:drop_switch": [],
    }


def test_migrate_mouse_triggers_left_at_default_add_nothing(tmp_path):
    settings = _make_settings(
        tmp_path,
        {
            "player/pan_trigger": "middle",
            "player/zoom_select_trigger": "none",
            "playlist/drop_modifier": "shift",
        },
    )

    settings._migrate_mouse_triggers()

    assert not settings.settings.contains("player/pan_trigger")
    assert settings.get("player/keymap").root == {}


def test_migrate_mouse_triggers_keeps_the_rest_of_the_keymap(tmp_path):
    settings = _make_settings(
        tmp_path,
        {
            "player/keymap": '{"playback.play_pause": ["P"], "gesture:pan": ["Back-Drag"]}',
            "player/pan_trigger": "shift",
            "player/zoom_select_trigger": "alt",
        },
    )

    settings._migrate_mouse_triggers()

    # one already in the keymap is newer than the setting it came from
    assert settings.get("player/keymap").root == {
        "playback.play_pause": ["P"],
        "gesture:pan": ["Back-Drag"],
        "gesture:zoom_select": ["Alt+Drag"],
    }


def test_migrate_mouse_triggers_noop_without_legacy_keys(tmp_path):
    settings = _make_settings(tmp_path, {"player/language": "en_US"})

    settings._migrate_mouse_triggers()

    assert not settings.settings.contains("player/keymap")


@pytest.mark.parametrize(
    ("old", "new"), [("fit", "fill"), ("none", "fit"), ("stretch", "stretch")]
)
def test_migrate_aspect_to_the_view_mode_it_was(tmp_path, old, new):
    settings = _make_settings(tmp_path, {"video_defaults/aspect": old})

    settings._migrate_aspect_to_cell_view_mode()

    assert not settings.settings.contains("video_defaults/aspect")
    assert settings.settings.value("video_defaults/cell_view_mode") == new


def test_migrate_aspect_keeps_a_view_mode_already_set(tmp_path):
    settings = _make_settings(
        tmp_path,
        {
            "video_defaults/aspect": "none",
            "video_defaults/cell_view_mode": VideoCellViewMode.STRETCH.value,
        },
    )

    settings._migrate_aspect_to_cell_view_mode()

    assert not settings.settings.contains("video_defaults/aspect")
    assert settings.settings.value("video_defaults/cell_view_mode") == "stretch"


def test_shortcuts_saved_by_the_actions_old_names_go_to_their_ids(tmp_path):
    settings = _make_settings(
        tmp_path,
        {
            "player/keymap": (
                '{"Play / Pause": ["P"], "Aspect Fit": ["F2"],'
                ' "Aspect Stretch [ALL]": ["Ctrl+F4"], "Stop": [],'
                ' "Audio Delay Set [ALL]": ["F3"], "gesture:pan": ["Alt+Drag"],'
                ' "Not Known": ["F5"]}'
            ),
        },
    )

    settings._migrate_action_names()

    keymap = {
        "playback.play_pause": ["P"],
        "view.mode.fill": ["F2"],
        "view.mode.stretch.all": ["Ctrl+F4"],
        "playback.stop": [],
        "audio.delay.set.all": ["F3"],
        "gesture:pan": ["Alt+Drag"],
        "Not Known": ["F5"],
    }
    assert settings.get("player/keymap").root == keymap

    # and again: nothing left to do
    saved = settings.settings.value("player/keymap")
    settings._migrate_action_names()
    assert settings.settings.value("player/keymap") == saved


def test_a_shortcut_saved_by_the_id_too_keeps_the_ids(tmp_path):
    settings = _make_settings(
        tmp_path,
        {"player/keymap": '{"Stop": ["F2"], "playback.stop": ["F3"]}'},
    )

    settings._migrate_action_names()

    assert settings.get("player/keymap").root == {"playback.stop": ["F3"]}


@pytest.mark.parametrize("for_all", ["", " [ALL]"])
@pytest.mark.parametrize("is_older_first", [True, False])
def test_of_two_old_names_the_later_one_s_shortcut_is_kept(
    tmp_path, for_all, is_older_first
):
    """The View Mode was called Aspect before 0.6: a keymap can hold both,
    in either order."""

    saved = [(f"Aspect Fit{for_all}", ["F1"]), (f"View Mode Fill{for_all}", ["F2"])]
    if not is_older_first:
        saved.reverse()
    settings = _make_settings(tmp_path, {"player/keymap": json.dumps(dict(saved))})

    settings._migrate_action_names()

    action_id = "view.mode.fill.all" if for_all else "view.mode.fill"
    assert settings.get("player/keymap").root == {action_id: ["F2"]}


def test_no_keymap_is_written_where_none_was_saved(tmp_path):
    settings = _make_settings(tmp_path, {"player/language": "en_US"})

    settings._migrate_action_names()

    assert not settings.settings.contains("player/keymap")


def test_migrate_aspect_noop_without_legacy_keys(tmp_path):
    settings = _make_settings(tmp_path, {"player/language": "en_US"})

    settings._migrate_aspect_to_cell_view_mode()

    assert not settings.settings.contains("video_defaults/cell_view_mode")
    assert not settings.settings.contains("player/keymap")


def test_the_subtitle_style_of_0_6_0_becomes_new_videos(tmp_path):
    settings = _make_settings(
        tmp_path,
        {
            "subtitles/size_scale": 150,
            "subtitles/color": "#ffff00",
            "subtitles/bold": True,
            "subtitles/outline": SubtitleOutline.THICK.value,
        },
    )

    settings._migrate_legacy_keys()

    assert settings.get("video_defaults/subtitle_size") == 150
    assert settings.get("video_defaults/subtitle_color") == "#ffff00"
    assert settings.get("video_defaults/subtitle_bold") is True
    assert settings.get("video_defaults/subtitle_outline") is SubtitleOutline.THICK
    assert not any(key.startswith("subtitles/") for key in settings.settings.allKeys())


@pytest.mark.parametrize("was_on", [True, False])
def test_sponsorblock_stays_as_it_was_before_it_was_a_plugin(tmp_path, was_on):
    settings = _make_settings(tmp_path, {"sponsorblock/enabled": was_on})

    settings._migrate_legacy_keys()

    assert settings.get("plugins/sponsorblock") is was_on
    assert not settings.settings.contains("sponsorblock/enabled")


def test_the_opaque_overlay_switch_is_let_go_of(tmp_path):
    settings = _make_settings(tmp_path, {"internal/opaque_hw_overlay": True})

    settings._migrate_legacy_keys()

    assert not settings.settings.contains("internal/opaque_hw_overlay")


class TestMigrateOverlayShow:
    """Disable overlay and Hide overlay after timeout: Show overlay's Never
    and Always now."""

    @staticmethod
    def _migrated(tmp_path, values):
        settings = _make_settings(tmp_path, values)
        settings._migrate_legacy_keys()
        return settings

    def test_disabled_is_never_with_nothing_left_on_the_cells(self, tmp_path):
        settings = self._migrated(tmp_path, {"playlist/disable_overlay": True})

        assert settings.get("playlist/overlay_show") is OverlayShow.NEVER
        assert settings.get("playlist/show_overlay_border") is False
        # off by default anyway
        assert not settings.settings.contains("playlist/overlay_line")
        assert not settings.settings.contains("playlist/disable_overlay")

    def test_one_set_already_is_kept(self, tmp_path):
        settings = self._migrated(
            tmp_path,
            {"playlist/disable_overlay": True, "playlist/show_overlay_border": True},
        )

        assert settings.get("playlist/show_overlay_border") is True

    def test_not_hidden_after_a_while_is_always(self, tmp_path):
        settings = self._migrated(tmp_path, {"playlist/overlay_hide_on_timeout": False})

        assert settings.get("playlist/overlay_show") is OverlayShow.ALWAYS
        assert not settings.settings.contains("playlist/overlay_line")
        assert not settings.settings.contains("playlist/overlay_hide_on_timeout")

    def test_as_they_were_by_default_nothing_is_written(self, tmp_path):
        settings = self._migrated(
            tmp_path,
            {
                "playlist/disable_overlay": False,
                "playlist/overlay_hide_on_timeout": True,
            },
        )

        assert not settings.settings.contains("playlist/overlay_show")
        assert not settings.settings.contains("playlist/disable_overlay")

    def test_the_older_names_too(self, tmp_path):
        settings = self._migrated(tmp_path, {"misc/overlay_hide": False})

        assert settings.get("playlist/overlay_show") is OverlayShow.ALWAYS


def test_resolvers_saved_before_read_as_their_ids(tmp_path):
    """The ids were an enum's values once; the same strings now."""

    settings = _make_settings(
        tmp_path,
        {
            "streaming/resolver_priority": "yt_dlp",
            "streaming/resolver_patterns": '[{"pattern": "x.com",'
            ' "pattern_type": "wildcard_host", "resolver": "direct"}]',
        },
    )

    assert settings.get("streaming/resolver_priority") == "yt_dlp"
    assert settings.get("streaming/resolver_patterns")[0].resolver == "direct"


class TestMigrateResolverPatterns:
    """Regexes saved when they were matched from the start of a link keep
    to it now they are matched anywhere."""

    OLD = "streaming/resolver_priority_patterns"
    NEW = "streaming/resolver_patterns"

    @staticmethod
    def _saved(*rows):
        return (
            "["
            + ",".join(
                f'{{"pattern": "{pattern}", "pattern_type": "{kind}",'
                ' "resolver": "yt_dlp"}'
                for pattern, kind in rows
            )
            + "]"
        )

    def test_a_regex_gets_a_caret(self, tmp_path):
        settings = _make_settings(
            tmp_path,
            {
                self.OLD: self._saved(
                    ("https://x", "regex"), ("*.x.com", "wildcard_host")
                )
            },
        )

        settings._migrate_resolver_patterns()

        assert [p.pattern for p in settings.get(self.NEW)] == ["^https://x", "*.x.com"]
        assert not settings.settings.contains(self.OLD)

    def test_once_only(self, tmp_path):
        settings = _make_settings(tmp_path, {self.OLD: self._saved(("x", "regex"))})

        settings._migrate_resolver_patterns()
        settings._migrate_resolver_patterns()

        assert [p.pattern for p in settings.get(self.NEW)] == ["^x"]

    def test_patterns_saved_under_the_new_key_win(self, tmp_path):
        settings = _make_settings(
            tmp_path,
            {
                self.OLD: self._saved(("old", "regex")),
                self.NEW: self._saved(("new", "regex")),
            },
        )

        settings._migrate_resolver_patterns()

        assert [p.pattern for p in settings.get(self.NEW)] == ["new"]
        assert not settings.settings.contains(self.OLD)

    def test_unreadable_ones_are_kept_for_a_version_that_can_read_them(self, tmp_path):
        settings = _make_settings(tmp_path, {self.OLD: "not json"})

        settings._migrate_resolver_patterns()

        assert list(settings.get(self.NEW)) == []
        assert settings.settings.value(self.OLD) == "not json"

    def test_none_at_all_is_the_default_left_unwritten(self, tmp_path):
        # for a default changed later to reach it
        settings = _make_settings(tmp_path, {self.OLD: "[]"})

        settings._migrate_resolver_patterns()

        assert not settings.settings.contains(self.NEW)
        assert not settings.settings.contains(self.OLD)


class TestHeldByAPlayer:
    """The file is shared by every player open: each has the settings as they
    were when it started, but for what it changed itself."""

    KEY = "playlist/pause_sync"

    @staticmethod
    def _saved_by_another(settings, **values):
        """By a process of its own, and read here as this player next saves."""

        code = (
            "import json, sys; from PyQt6.QtCore import QSettings;"
            "store = QSettings(sys.argv[1], QSettings.Format.IniFormat);"
            "[store.setValue(*item) for item in json.loads(sys.argv[2]).items()];"
            "store.sync()"
        )
        subprocess.run(
            [sys.executable, "-c", code, settings.filename, json.dumps(values)],
            check=True,
            timeout=60,
        )
        settings.sync()

    def test_not_held_another_player_s_come_in(self, tmp_path):
        """As VLC's processes have what their player saved."""

        settings = _make_settings(tmp_path, {})

        self._saved_by_another(settings, **{self.KEY: "True"})

        assert settings.get(self.KEY) is True

    def test_held_they_stay(self, tmp_path):
        settings = _make_settings(tmp_path, {"player/video_init_timeout": 50})
        settings.hold()

        self._saved_by_another(
            settings, **{self.KEY: "True", "player/video_init_timeout": "7"}
        )

        assert settings.get(self.KEY) is False
        assert settings.sync_get("player/video_init_timeout") == 50
        assert settings.get_all()[self.KEY] is False

    def test_what_is_shared_does_not(self, tmp_path):
        settings = _make_settings(tmp_path, {})
        settings.hold()

        self._saved_by_another(settings, **{"player/update_skipped": "9.9"})

        assert settings.get("player/update_skipped") == "9.9"

    def test_changed_here_they_change(self, tmp_path):
        settings = _make_settings(tmp_path, {})
        settings.hold()

        settings.set(self.KEY, True)
        settings.set("playlist/overlay_show", OverlayShow.NEVER)
        assert settings.get(self.KEY) is True
        assert settings.get("playlist/overlay_show") is OverlayShow.NEVER

        settings.reset(self.KEY)
        assert settings.get(self.KEY) is False

    def test_saving_one_leaves_the_other_player_s_in_the_file(self, tmp_path):
        settings = _make_settings(tmp_path, {})
        settings.hold()
        self._saved_by_another(settings, **{self.KEY: "True"})

        settings.set("playlist/rate_sync", True)
        settings.sync()

        saved = QSettings(settings.filename, QSettings.Format.IniFormat)
        assert saved.value(self.KEY) == "True"
        assert saved.value("playlist/rate_sync") == "True"

    def test_a_forked_process_has_the_file_s(self, tmp_path, monkeypatch):
        """Linux: a VLC process forked from the player had the player's as they
        were then, for good."""

        settings = _make_settings(tmp_path, {})
        monkeypatch.setattr(settings_module, "SETTINGS", settings)
        monkeypatch.setattr(_Settings, "_lock", threading.RLock())
        settings.hold()
        self._saved_by_another(settings, **{"player/video_init_timeout": "7"})

        _Settings.forked_in_child()

        assert settings.sync_get("player/video_init_timeout") == 7

    def test_one_that_cant_be_read_is_the_default(self, tmp_path):
        """Written by hand, or by another version: the player starts all the
        same."""

        broken = {
            "playlist/zoom_step": "",
            "playlist/overlay_timeout": "abc",
            "player/list_max_mb": "12.5",
        }
        settings = _make_settings(tmp_path, broken)

        settings.hold()

        for key in broken:
            assert settings.get(key) == _default_settings[key]

    @pytest.mark.parametrize(
        "switch",
        [
            "player/recent_list_enabled",
            "player/recent_list_max_size",
            "player/reopen_last_playlist",
            "cookies/enabled",
            "cookies/allow_update",
        ],
    )
    def test_a_switch_of_what_is_shared_is_shared(self, switch):
        """The list turned off in one player was filled by the other."""

        assert switch in SHARED_SETTINGS

    def test_the_shared_ones_are_settings(self):
        assert _default_settings.keys() >= SHARED_SETTINGS
