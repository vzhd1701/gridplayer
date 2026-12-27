"""Putting settings back to how they come out of the box: a field at a
time with the button beside it, or a page at a time with the Reset by the
page's title.

A setting at its default is not kept in the ini, so that it follows the
default if a later version changes it.
"""

from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QEvent, QSettings
from PyQt6.QtWidgets import QApplication, QDialogButtonBox, QWidget

from gridplayer.dialogs import settings as settings_dialog
from gridplayer.dialogs.settings import SettingsDialog
from gridplayer.models.keymap_overrides import KeymapOverrides
from gridplayer.models.resolver_patterns import (
    ResolverPattern,
    ResolverPatterns,
    ResolverPatternType,
)
from gridplayer.models.settings_draft import ResetValue, SettingsMode
from gridplayer.params.keymap import (
    default_keymap,
    merge_keymap,
)
from gridplayer.params.settings_fields import general as general_fields
from gridplayer.params.settings_fields.kinds import CheckboxField, When
from gridplayer.params.settings_pages import PAGES
from gridplayer.params.static import ProxyMode, VideoCellViewMode
from gridplayer.settings import _Settings, default_value
from gridplayer.utils.system.taskbar import TaskbarHidingBlocker
from gridplayer.widgets.settings_form import SettingsForm


@pytest.fixture
def settings(tmp_path, monkeypatch):
    """An ini of our own, so no test writes the one the user has."""

    store = _Settings.__new__(_Settings)
    store.settings = QSettings(
        str(tmp_path / "settings.ini"), QSettings.Format.IniFormat
    )

    monkeypatch.setattr(settings_dialog, "Settings", lambda: store)

    return store


@pytest.fixture
def confirm(monkeypatch):
    """The question before a page is reset, answered without a window."""

    answers = SimpleNamespace(asked=0, answer=True)

    def _confirm(*_args, **_kwargs):
        answers.asked += 1
        return answers.answer

    monkeypatch.setattr(
        settings_dialog.QCustomMessageBox, "confirm", staticmethod(_confirm)
    )

    return answers


@pytest.fixture
def make_dialog(settings, _no_real_cache, confirm, monkeypatch):
    monkeypatch.setattr(
        general_fields.QSystemTrayIcon,
        "isSystemTrayAvailable",
        staticmethod(lambda: True),
    )
    monkeypatch.setattr(general_fields, "taskbar_hiding_blocker", lambda: None)

    made = []

    def _make():
        dialog = SettingsDialog(None)
        made.append(dialog)

        return dialog

    yield _make

    for dialog in made:
        dialog.close()
        dialog.deleteLater()

    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture
def dialog(make_dialog):
    return make_dialog()


def _reset_button(dialog, key):
    return dialog.form_of(key)._reset_btns[key]


def _is_marked(dialog, key):
    form = dialog.form_of(key)
    return (
        form.is_modified(key)
        and form.is_marked(key)
        and not _reset_button(dialog, key).isHidden()
    )


def _choose(combo, value):
    combo.setCurrentIndex(combo.findData(value))


class TestWhatIsMarked:
    def test_out_of_the_box_nothing_is(self, dialog):
        for form in dialog.forms.values():
            assert not form.has_modified()

        assert dialog.resetPage.isHidden()

    def test_a_field_changed_from_its_default(self, dialog):
        dialog.widget("player/one_instance").setChecked(False)

        assert _is_marked(dialog, "player/one_instance")
        assert not dialog.resetPage.isHidden()

    def test_a_field_changed_back_is_not_any_more(self, dialog):
        dialog.widget("player/one_instance").setChecked(False)
        dialog.widget("player/one_instance").setChecked(True)

        assert not _is_marked(dialog, "player/one_instance")
        assert dialog.resetPage.isHidden()

    def test_a_blank_that_saves_as_the_default_is_not(self, dialog):
        dialog.widget("screenshots/filename_template").setText("  ")

        assert not _is_marked(dialog, "screenshots/filename_template")

    def test_a_saved_one_is_marked_as_it_opens(self, settings, make_dialog):
        settings.set("network/force_ipv4", True)

        dialog = make_dialog()

        assert _is_marked(dialog, "network/force_ipv4")

    def test_reset_page_goes_by_the_page_on_show(self, settings, make_dialog):
        settings.set("network/force_ipv4", True)

        dialog = make_dialog()

        dialog.show_page("player")
        assert dialog.resetPage.isHidden()

        dialog.show_page("network")
        assert not dialog.resetPage.isHidden()


class TestResettingAField:
    @pytest.mark.parametrize("reset_first", [False, True])
    def test_an_edit_supersedes_a_reset_before_disabling(
        self, settings, make_dialog, reset_first
    ):
        settings.set("network/proxy_mode", ProxyMode.CUSTOM)
        settings.set("network/proxy_url", "http://old:8080")
        dialog = make_dialog()

        if reset_first:
            _reset_button(dialog, "network/proxy_url").click()
        dialog.widget("network/proxy_url").setText("http://new:8080")
        _choose(dialog.widget("network/proxy_mode"), ProxyMode.SYSTEM)
        dialog.accept()

        assert settings.get("network/proxy_mode") is ProxyMode.SYSTEM
        assert settings.get("network/proxy_url") == "http://old:8080"

    def test_it_goes_back_to_the_factory_default(self, settings, make_dialog):
        settings.set("video_defaults/cell_view_mode", VideoCellViewMode.STRETCH)
        dialog = make_dialog()

        _reset_button(dialog, "video_defaults/cell_view_mode").click()

        assert dialog.value("video_defaults/cell_view_mode") is VideoCellViewMode.FILL
        assert not _is_marked(dialog, "video_defaults/cell_view_mode")

    def test_it_is_forgotten_on_save(self, settings, make_dialog):
        settings.set("video_defaults/cell_view_mode", VideoCellViewMode.STRETCH)
        dialog = make_dialog()

        _reset_button(dialog, "video_defaults/cell_view_mode").click()
        dialog.save_settings()

        assert not settings.settings.contains("video_defaults/cell_view_mode")
        assert settings.get("video_defaults/cell_view_mode") is VideoCellViewMode.FILL

    def test_cancel_keeps_what_was_saved(self, settings, make_dialog):
        settings.set("video_defaults/cell_view_mode", VideoCellViewMode.STRETCH)
        dialog = make_dialog()

        _reset_button(dialog, "video_defaults/cell_view_mode").click()
        dialog.reject()

        assert (
            settings.get("video_defaults/cell_view_mode") is VideoCellViewMode.STRETCH
        )


class TestResettingAPage:
    def test_only_the_page_on_show(self, settings, make_dialog):
        settings.set("network/force_ipv4", True)
        settings.set("player/one_instance", False)
        dialog = make_dialog()

        dialog.show_page("network")
        dialog.resetPage.click()

        assert dialog.value("network/force_ipv4") is False
        assert dialog.value("player/one_instance") is False
        assert dialog.resetPage.isHidden()

    def test_a_greyed_out_field_reset_is_saved_too(self, settings, make_dialog):
        """The address is kept while the proxy is off, and not saved over;
        reset, it goes, or the page's Reset would quietly leave it."""

        settings.set("network/proxy_mode", ProxyMode.SYSTEM)
        settings.set("network/proxy_url", "http://proxy:8080")
        dialog = make_dialog()

        dialog.show_page("network")
        dialog.resetPage.click()
        dialog.save_settings()

        assert not settings.settings.contains("network/proxy_url")

    def test_shortcuts_go_back_with_their_own_reset(self, settings, make_dialog):
        """Not the page's: Reset all is right there, under the title."""

        settings.set("player/keymap", KeymapOverrides({"playback.play_pause": ["F5"]}))
        dialog = make_dialog()

        dialog.show_page("shortcuts")
        assert dialog.forms["shortcuts"].has_modified()
        assert dialog.resetPage.isHidden()

        dialog.widget("player/keymap").reset_all()
        dialog.save_settings()

        assert settings.get("player/keymap") == KeymapOverrides({})

    def test_cookies_stay(self, dialog):
        dialog.cookiesList.import_text(
            "# Netscape HTTP Cookie File\n"
            ".example.com\tTRUE\t/\tTRUE\t2147483647\tsid\tabc\n"
        )
        dialog.widget("cookies/enabled").setChecked(False)

        dialog.show_page("cookies")
        dialog.resetPage.click()

        assert dialog.value("cookies/enabled") is True
        assert dialog.cookiesList.jar is not None

    def test_minimize_ticked_for_the_taskbar_goes_back_too(self, settings, make_dialog):
        settings.set("player/tray_icon", True)
        settings.set("player/hide_taskbar", True)
        dialog = make_dialog()

        # ticked for hiding from the taskbar, not by the user
        assert dialog.value("player/minimize_to_tray") is True

        dialog.show_page("player")
        dialog.resetPage.click()

        assert dialog.value("player/tray_icon") is False
        assert dialog.value("player/hide_taskbar") is False
        assert dialog.value("player/minimize_to_tray") is False
        assert dialog.resetPage.isHidden()

    def test_minimize_ticked_for_the_taskbar_is_forgotten_too(
        self, settings, make_dialog
    ):
        for key in ("player/tray_icon", "player/hide_taskbar"):
            settings.set(key, True)
        settings.set("player/minimize_to_tray", True)
        dialog = make_dialog()

        dialog.show_page("player")
        dialog.resetPage.click()
        dialog.save_settings()

        for key in (
            "player/tray_icon",
            "player/hide_taskbar",
            "player/minimize_to_tray",
        ):
            assert not settings.settings.contains(key), key


class TestWhatCannotBeChangedHere:
    def test_it_has_no_reset_and_keeps_what_was_saved(
        self, settings, make_dialog, monkeypatch
    ):
        settings.set("player/tray_icon", True)
        settings.set("player/hide_taskbar", True)
        monkeypatch.setattr(
            general_fields,
            "taskbar_hiding_blocker",
            lambda: TaskbarHidingBlocker.WAYLAND,
        )
        dialog = make_dialog()

        assert _reset_button(dialog, "player/hide_taskbar").isHidden()

        dialog.show_page("player")
        dialog.resetPage.click()
        dialog.save_settings()

        assert settings.get("player/hide_taskbar") is True


class TestSaving:
    def test_a_default_is_not_kept(self, settings, dialog):
        dialog.save_settings()

        assert settings.settings.allKeys() == []

    def test_a_setting_changed_back_to_its_default_is_forgotten(
        self, settings, make_dialog
    ):
        settings.set("network/force_ipv4", True)
        dialog = make_dialog()

        dialog.widget("network/force_ipv4").setChecked(False)
        dialog.save_settings()

        assert not settings.settings.contains("network/force_ipv4")

    def test_what_differs_is_kept(self, settings, dialog):
        _choose(dialog.widget("video_defaults/cell_view_mode"), VideoCellViewMode.FIT)
        dialog.save_settings()

        assert settings.settings.allKeys() == ["video_defaults/cell_view_mode"]


def test_settings_reset_forgets_the_setting(settings):
    settings.set("network/force_ipv4", True)

    settings.reset("network/force_ipv4")

    assert not settings.settings.contains("network/force_ipv4")
    assert settings.get("network/force_ipv4") is default_value("network/force_ipv4")


class TestWithAnotherPlayerOpen:
    """The window's values are this player's; the file has the other's."""

    def test_ok_saves_only_what_was_changed_there(self, settings, make_dialog):
        settings.set("network/force_ipv4", True)
        settings.hold()
        dialog = make_dialog()

        # saved by the other: one that was set, one that was not
        settings.settings.setValue("network/force_ipv4", "False")
        settings.settings.setValue("playlist/pause_sync", "True")

        dialog.widget("playlist/rate_sync").setChecked(True)
        dialog.save_settings()

        saved = settings.settings
        assert saved.value("network/force_ipv4") == "False"
        assert saved.value("playlist/pause_sync") == "True"
        assert saved.value("playlist/rate_sync") == "True"

    def test_ok_takes_out_what_the_file_has_at_its_default(self, settings, make_dialog):
        """Once written whether changed or not, it kept a later default out."""

        settings.settings.setValue("network/force_ipv4", "False")
        settings.settings.setValue("playlist/pause_sync", "False")
        settings.hold()
        dialog = make_dialog()
        # the other player's, since
        settings.settings.setValue("playlist/pause_sync", "True")

        dialog.save_settings()

        assert not settings.settings.contains("network/force_ipv4")
        assert settings.settings.value("playlist/pause_sync") == "True"

    @staticmethod
    def _save_as_another(settings, **values):
        another = QSettings(settings.filename, QSettings.Format.IniFormat)
        for key, value in values.items():
            if value is None:
                another.remove(key)
            else:
                another.setValue(key, value.model_dump_json())
        another.sync()

    KEYMAP = "player/keymap"
    PATTERNS = "streaming/resolver_patterns"

    def test_a_shortcut_set_leaves_the_other_player_s(self, settings, make_dialog):
        """All of them are one value: made from what this player started with,
        it took the other's away."""

        settings.hold()
        self._save_as_another(
            settings, **{self.KEYMAP: KeymapOverrides({"grid.undo": ["F9"]})}
        )

        dialog = make_dialog()
        editor = dialog.widget(self.KEYMAP)
        bindings = merge_keymap(default_keymap(), editor.get_sparse_bindings())
        editor.set_bindings({**bindings, "video.reload": ["F10"]})
        dialog.save_settings()

        both = {"grid.undo": ["F9"], "video.reload": ["F10"]}
        assert settings.saved(self.KEYMAP).root == both
        assert settings.get(self.KEYMAP).root == both

    def test_a_url_pattern_added_leaves_the_other_player_s(self, settings, make_dialog):
        settings.hold()
        theirs, ours = (
            ResolverPattern(
                pattern=host,
                pattern_type=ResolverPatternType.WILDCARD_HOST,
                resolver="yt_dlp",
            )
            for host in ("a.example", "b.example")
        )
        self._save_as_another(settings, **{self.PATTERNS: ResolverPatterns([theirs])})

        dialog = make_dialog()
        table = dialog.widget(self.PATTERNS)
        table.add_row(ours)
        dialog.save_settings()

        assert list(settings.saved(self.PATTERNS)) == [theirs, ours]

    def test_shortcuts_seen_there_are_taken_on_with_ok_alone(
        self, settings, make_dialog
    ):
        settings.set(self.KEYMAP, KeymapOverrides({"video.reload": ["F10"]}))
        settings.sync()
        settings.hold()
        self._save_as_another(settings, **{self.KEYMAP: None})

        dialog = make_dialog()
        assert settings.get(self.KEYMAP).root == {"video.reload": ["F10"]}

        dialog.save_settings()
        assert settings.get(self.KEYMAP).root == {}

    def test_shortcuts_saved_with_the_window_open_are_not(self, settings, make_dialog):
        """It never showed them: OK alone would change keys unseen."""

        settings.hold()
        dialog = make_dialog()
        self._save_as_another(
            settings, **{self.KEYMAP: KeymapOverrides({"grid.undo": ["F9"]})}
        )
        # read as this one next saves
        settings.sync()

        dialog.save_settings()

        assert settings.get(self.KEYMAP).root == {}
        assert settings.saved(self.KEYMAP).root == {"grid.undo": ["F9"]}


class TestThePlaylistSettings:
    """There a reset goes back to the global settings, not out of the box."""

    @pytest.mark.parametrize("overridden", [False, True])
    def test_rounding_does_not_change_an_untouched_value(
        self, settings, monkeypatch, overridden
    ):
        from gridplayer.dialogs import playlist_settings
        from gridplayer.models.grid_state import GridState

        key = "video_defaults/scale"
        settings.set(key, 1.05)
        monkeypatch.setattr(playlist_settings, "Settings", lambda: settings)
        overrides = {key: 1.15} if overridden else {}
        dialog = playlist_settings.PlaylistSettingsDialog(overrides, GridState())

        result = dialog.result_overrides()

        if overridden:
            assert result[key] == 1.15
        else:
            assert key not in result

    @pytest.mark.parametrize("global_scale", [1.05, 1.15, 1.25, 1.35])
    def test_reset_restores_inheritance_despite_rounding(
        self, settings, monkeypatch, global_scale
    ):
        from gridplayer.dialogs import playlist_settings
        from gridplayer.models.grid_state import GridState

        key = "video_defaults/scale"
        settings.set(key, global_scale)
        monkeypatch.setattr(playlist_settings, "Settings", lambda: settings)
        dialog = playlist_settings.PlaylistSettingsDialog({key: 2.0}, GridState())

        dialog._video_form.reset(key)

        assert not dialog._video_form.is_modified(key)
        assert key not in dialog.result_overrides()

    def test_editing_back_to_the_displayed_value_creates_an_override(
        self, settings, monkeypatch
    ):
        from gridplayer.dialogs import playlist_settings
        from gridplayer.models.grid_state import GridState

        key = "video_defaults/scale"
        settings.set(key, 1.05)
        monkeypatch.setattr(playlist_settings, "Settings", lambda: settings)
        dialog = playlist_settings.PlaylistSettingsDialog({}, GridState())
        spin = dialog._video_form.widget(key)
        shown = spin.value()
        spin.setValue(2.0)
        spin.setValue(shown)

        assert dialog.result_overrides()[key] == shown

    def test_a_field_goes_back_to_the_global_setting(self, settings, monkeypatch):
        from gridplayer.dialogs import playlist_settings
        from gridplayer.models.grid_state import GridState

        settings.set("video_defaults/cell_view_mode", VideoCellViewMode.STRETCH)
        monkeypatch.setattr(playlist_settings, "Settings", lambda: settings)

        dialog = playlist_settings.PlaylistSettingsDialog(
            {"video_defaults/cell_view_mode": VideoCellViewMode.FIT}, GridState()
        )
        form = dialog._video_form

        form._reset_btns["video_defaults/cell_view_mode"].click()

        assert form.value("video_defaults/cell_view_mode") is VideoCellViewMode.STRETCH
        assert "video_defaults/cell_view_mode" not in dialog.result_overrides()


class TestALanguageNoLongerShipped:
    def test_shows_the_default_and_is_forgotten_on_save(self, settings, make_dialog):
        settings.settings.setValue("player/language", "xx_YY")
        dialog = make_dialog()

        assert dialog.value("player/language") == default_value("player/language")

        dialog.save_settings()

        assert not settings.settings.contains("player/language")


class TestPreservingValues:
    @pytest.mark.parametrize(
        ("key", "stored"),
        [
            ("video_defaults/subtitle_font", "GridPlayer Missing Test Font"),
            ("video_defaults/stream_quality", "540p"),
            ("video_defaults/scale", 1.05),
        ],
    )
    def test_an_untouched_projection_preserves_the_stored_value(
        self, settings, make_dialog, key, stored
    ):
        settings.set(key, stored)
        dialog = make_dialog()

        dialog.accept()

        assert settings.get(key) == stored

    @pytest.mark.parametrize(
        ("key", "stored"),
        [
            ("video_defaults/subtitle_font", "GridPlayer Missing Test Font"),
            ("video_defaults/stream_quality", "540p"),
            ("video_defaults/scale", 1.05),
        ],
    )
    def test_a_projection_can_be_explicitly_reset(
        self, settings, make_dialog, key, stored
    ):
        settings.set(key, stored)
        dialog = make_dialog()

        dialog.form_of(key).reset(key)
        dialog.accept()

        assert not settings.settings.contains(key)

    def test_an_edit_replaces_an_unavailable_quality(self, settings, make_dialog):
        key = "video_defaults/stream_quality"
        settings.set(key, "540p")
        dialog = make_dialog()
        combo = dialog.widget(key)
        _choose(combo, "best")
        _choose(combo, "auto")

        dialog.accept()

        assert settings.get(key) == "auto"


def _forcing_form():
    return SettingsForm(
        (
            CheckboxField(settings_key="a/driver", label="Driver"),
            CheckboxField(
                settings_key="a/forced", label="Forced", forced_when=When("a/driver")
            ),
        ),
        reset_to=lambda key: False,
        mode=SettingsMode.DEFAULTS,
    )


def test_what_can_be_changed_is_the_forms_own_not_the_widgets():
    """Saved or not by the rules, whatever greys the page out around it."""

    form = _forcing_form()
    form.set_values({"a/driver": False, "a/forced": False})

    form.setEnabled(False)

    assert form.is_enabled("a/driver")
    assert form.is_enabled("a/forced")


class TestAForcedField:
    def test_it_shows_the_forced_value_and_keeps_its_own(self):
        form = _forcing_form()
        form.set_values({"a/driver": False, "a/forced": False})

        form.widget("a/driver").setChecked(True)

        assert form.value("a/forced") is True
        assert not form.is_enabled("a/forced")
        assert not form.is_modified("a/forced")
        assert "a/forced" not in form.persistence_result()

        form.widget("a/driver").setChecked(False)

        assert form.value("a/forced") is False
        assert form.is_enabled("a/forced")

    def test_a_reset_while_forced_resets_its_own(self):
        form = _forcing_form()
        form.set_values({"a/driver": True, "a/forced": True})
        assert form.value("a/forced") is True

        form.reset_all()

        assert form.value("a/driver") is False
        assert form.value("a/forced") is False
        assert isinstance(form.persistence_result()["a/forced"], ResetValue)

    def test_values_set_without_it_keep_its_own(self):
        form = _forcing_form()
        form.set_values({"a/driver": True, "a/forced": False})

        form.set_values({"a/driver": True})
        form.widget("a/driver").setChecked(False)

        assert form.value("a/forced") is False


def test_a_default_of_none_is_looked_up_once():
    looked_up = []
    form = SettingsForm(
        (CheckboxField(settings_key="a/plain", label="Plain"),),
        reset_to=looked_up.append,
        mode=SettingsMode.DEFAULTS,
    )
    form.set_values({"a/plain": True})
    looked_up.clear()

    form.persistence_result()

    assert looked_up == ["a/plain"]


class TestWhatAnEditReads:
    def test_only_the_field_edited(self, dialog, monkeypatch):
        patterns = dialog.widget("streaming/resolver_patterns")
        reads = []
        rows_data = patterns.rows_data
        monkeypatch.setattr(
            patterns, "rows_data", lambda: reads.append(1) or rows_data()
        )

        dialog.widget("streaming/hls_via_streamlink").click()

        assert dialog.forms["resolution"].is_modified("streaming/hls_via_streamlink")
        assert reads == []

    def test_a_page_built_reads_nothing_before_its_values(self, monkeypatch):
        page = next(p for g in PAGES for p in g.pages if p.id == "ytdlp")
        reads = []
        monkeypatch.setattr(
            SettingsForm, "_is_modified", lambda _self, key: reads.append(key)
        )

        SettingsForm(
            page.items,
            reset_to=default_value,
            mode=SettingsMode.DEFAULTS,
            slots=dict.fromkeys(
                ("youtube_test", "ytdlp_in_use", "ytdlp_bundled"), QWidget
            ),
        )

        assert reads == []


class TestWhereResetIs:
    def test_in_the_title_of_the_page_shown(self, dialog):
        for page_id in ("player", "network"):
            dialog.show_page(page_id)

            assert dialog.resetPage.parent() is dialog._titles[dialog.pages[page_id]]

    def test_at_the_right_of_the_window_as_cancel_is(self, dialog):
        dialog.show_page("player")
        dialog.widget("player/one_instance").setChecked(False)
        dialog.show()
        QApplication.processEvents()

        cancel = dialog.buttonBox.button(QDialogButtonBox.StandardButton.Cancel)

        def right(widget):
            return widget.mapTo(dialog, widget.rect().topRight()).x()

        assert right(dialog.resetPage) == right(cancel)

    def test_no_wider_than_its_icon_and_word(self, dialog):
        """Qt left room for a space either side of the word, all of it on
        the right."""

        button = dialog.resetPage
        words = button.fontMetrics().horizontalAdvance(button.text())

        assert button.sizeHint().width() <= button.iconSize().width() + words + 10


class TestAskingFirst:
    def test_it_asks(self, dialog, confirm):
        dialog.widget("player/one_instance").setChecked(False)

        dialog.show_page("player")
        dialog.resetPage.click()

        assert confirm.asked == 1
        assert dialog.value("player/one_instance") is True

    def test_said_no_it_leaves_the_page_as_it_is(self, dialog, confirm):
        confirm.answer = False
        dialog.widget("player/one_instance").setChecked(False)

        dialog.show_page("player")
        dialog.resetPage.click()

        assert dialog.value("player/one_instance") is False
        assert not dialog.resetPage.isHidden()
