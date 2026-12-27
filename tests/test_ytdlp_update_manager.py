from datetime import UTC, datetime, timedelta

import pytest
from PyQt6.QtCore import QSettings

from gridplayer.dialogs import settings as settings_dialog
from gridplayer.params.static import UpdateInterval, YtdlpChannel
from gridplayer.player.managers import ytdlp_update as manager_module
from gridplayer.player.managers.ytdlp_update import YtdlpUpdateManager
from gridplayer.settings import _Settings
from gridplayer.utils import qt as qt_module
from gridplayer.utils.ytdlp import ytdlp_runtime, ytdlp_update
from gridplayer.utils.ytdlp.ytdlp_update import Outcome, Result
from tests.conftest import AtOnce


@pytest.fixture
def settings(tmp_path, monkeypatch):
    """An ini of our own, so no test writes the one the user has."""

    store = _Settings.__new__(_Settings)
    store.settings = QSettings(
        str(tmp_path / "settings.ini"), QSettings.Format.IniFormat
    )

    monkeypatch.setattr(manager_module, "Settings", lambda: store)
    monkeypatch.setattr(settings_dialog, "Settings", lambda: store)

    return store


@pytest.fixture
def store(monkeypatch):
    """What the manager asks of utils/ytdlp/ytdlp_update, as it asks it."""

    class Store:
        looked_over = 0
        asked = []
        result = Result(Outcome.UP_TO_DATE, "2026.11.23")
        made_ready = None

        def housekeeping(self):
            self.looked_over += 1
            return self.made_ready

        def update(self, include_nightly, by_hand=False):
            self.asked.append(include_nightly)
            self.by_hand.append(by_hand)
            if isinstance(self.result, Exception):
                raise self.result
            return self.result

    fake = Store()
    fake.asked = []
    fake.by_hand = []

    monkeypatch.setenv(ytdlp_update.ENV_UPDATE, "1")
    monkeypatch.setattr(ytdlp_update, "housekeeping", fake.housekeeping)
    monkeypatch.setattr(ytdlp_update, "update", fake.update)

    return fake


@pytest.fixture
def manager(settings, store, monkeypatch):
    shown = []
    monkeypatch.setattr(
        manager_module, "show_ytdlp_ready", lambda parent, v: shown.append(v)
    )
    monkeypatch.setattr(manager_module, "OffThread", AtOnce)
    monkeypatch.setattr(qt_module, "is_modal_open", lambda: False)
    monkeypatch.setattr(ytdlp_runtime, "is_loaded", lambda: True)

    manager = YtdlpUpdateManager(context=None)
    manager.shown = shown

    return manager


def _choose(dialog, key, value):
    switch = dialog.widget(key)
    switch.setCurrentIndex(switch.findData(value))


class TestManager:
    def test_looked_over_with_updates_off(self, settings, store, manager):
        manager.check_if_due()

        assert store.looked_over == 1
        assert store.asked == []
        assert settings.get("streaming/ytdlp_update_last_check") == 0

    def test_nothing_at_all_where_turned_off(self, store, manager, monkeypatch):
        monkeypatch.setenv(ytdlp_update.ENV_UPDATE, "0")

        manager.check_if_due()

        assert store.looked_over == 0
        assert manager._off_thread.ran == []

    def test_asks_pypi_once_on(self, settings, store, manager):
        settings.set("streaming/ytdlp_update", True)

        manager.check_if_due()

        assert store.asked == [False]
        assert store.by_hand == [False]
        assert settings.get("streaming/ytdlp_update_last_check") > 0
        assert manager.shown == []

    def test_nightly_if_chosen(self, settings, store, manager):
        settings.set("streaming/ytdlp_update", True)
        settings.set("streaming/ytdlp_channel", YtdlpChannel.NIGHTLY)

        manager.check_if_due()

        assert store.asked == [True]

    def test_not_again_before_its_time(self, settings, store, manager):
        settings.set("streaming/ytdlp_update", True)
        settings.set("streaming/ytdlp_update_interval", UpdateInterval.WEEKLY)
        settings.set(
            "streaming/ytdlp_update_last_check",
            (datetime.now(UTC) - timedelta(days=2)).timestamp(),
        )

        manager.check_if_due()

        assert store.looked_over == 1
        assert store.asked == []

    def test_told_once_ready(self, settings, store, manager):
        settings.set("streaming/ytdlp_update", True)
        store.result = Result(Outcome.UPDATED, "2026.12.6")

        manager.check_if_due()

        assert manager.shown == ["2026.12.6"]

    def test_told_of_one_tried_again_at_the_start(self, settings, store, manager):
        """Downloaded under an older GridPlayer: tried again a few seconds in,
        after a playlist opened may have loaded the bundled one."""

        store.made_ready = "2026.12.6"

        manager.check_if_due()

        assert manager.shown == ["2026.12.6"]

    def test_told_once_of_both(self, settings, store, manager):
        settings.set("streaming/ytdlp_update", True)
        store.made_ready = "2026.12.6"
        store.result = Result(Outcome.UPDATED, "2026.12.8")

        manager.check_if_due()

        assert manager.shown == ["2026.12.8"]

    def test_not_told_if_not_loaded_yet(self, settings, store, manager, monkeypatch):
        """The next import takes it: nothing to restart for."""

        monkeypatch.setattr(ytdlp_runtime, "is_loaded", lambda: False)
        settings.set("streaming/ytdlp_update", True)
        store.result = Result(Outcome.UPDATED, "2026.12.6")

        store.made_ready = "2026.12.6"

        manager.check_if_due()

        assert manager.shown == []

    def test_a_failure_tried_on_next_start(self, settings, store, manager):
        settings.set("streaming/ytdlp_update", True)
        store.result = OSError("no network")

        manager.check_if_due()

        assert settings.get("streaming/ytdlp_update_last_check") == 0

    @pytest.mark.parametrize(
        "outcome", [Outcome.NEEDS_GRIDPLAYER, Outcome.FAILED_TRIAL]
    )
    def test_an_answer_counts_as_a_look(self, settings, store, manager, outcome):
        settings.set("streaming/ytdlp_update", True)
        store.result = Result(outcome, "2026.12.6")

        manager.check_if_due()

        assert settings.get("streaming/ytdlp_update_last_check") > 0
        assert manager.shown == []

    def test_a_failed_look_over_still_asks(self, settings, store, manager, monkeypatch):
        def broken():
            raise OSError("disk")

        monkeypatch.setattr(ytdlp_update, "housekeeping", broken)
        settings.set("streaming/ytdlp_update", True)

        manager.check_if_due()

        assert store.asked == [False]


class TestSettingsRow:
    @pytest.fixture
    def dialog(self, settings, store, monkeypatch):
        told = []
        monkeypatch.setattr(
            settings_dialog,
            "show_ytdlp_result",
            lambda parent, result, error: told.append((result, error)),
        )
        monkeypatch.setattr(settings_dialog, "OffThread", AtOnce)
        monkeypatch.setattr(
            ytdlp_update,
            "which_in_use",
            lambda: ytdlp_update.InUse("2026.11.23", False, "2026.11.23"),
        )

        dialog = settings_dialog.SettingsDialog(None)
        dialog.told = told

        yield dialog

        dialog.deleteLater()

    def test_names_the_version(self, dialog):
        head = dialog.ytdlpInUse

        assert head.version.text() == "yt-dlp 2026.11.23"
        assert head.tag.text() == "Bundled"
        assert head.restart.isHidden()
        assert dialog.pages["ytdlp"].isAncestorOf(head)

    def test_no_bundled_row_with_nothing_downloaded(self, dialog):
        assert dialog.ytdlpBundled.parentWidget().isHidden()

    def test_the_bundled_row_with_a_download(self, dialog, monkeypatch):
        in_use = ytdlp_update.InUse("2026.12.6", True, "2026.11.23", has_downloads=True)
        monkeypatch.setattr(ytdlp_update, "which_in_use", lambda: in_use)

        dialog._show_ytdlp()

        assert dialog.ytdlpInUse.version.text() == "yt-dlp 2026.12.6"
        assert dialog.ytdlpInUse.tag.text() == "Updated"
        assert not dialog.ytdlpBundled.parentWidget().isHidden()
        assert dialog.ytdlpBundled.version.text() == "Bundled: 2026.11.23"

    def test_the_bundled_row_held_back_through_a_search(self, dialog):
        dialog.search("yt-dlp")
        dialog.search("")

        assert dialog.ytdlpBundled.parentWidget().isHidden()

    def test_a_search_finds_nothing_hidden(self, dialog):
        """Nothing downloaded: the bundled row is away, Reset to Bundled with
        it; the restart note has nothing to say."""

        from gridplayer.utils.text_search import Query

        form = dialog.forms["ytdlp"]

        assert form.find_rows(Query("reset")) == []
        assert form.find_rows(Query("restart")) == []
        assert form.find_rows(Query("update now"))

    def test_says_what_a_restart_takes(self, dialog, monkeypatch):
        in_use = ytdlp_update.InUse(
            "2026.12.6", True, "2026.11.23", after_restart="2026.11.23"
        )
        monkeypatch.setattr(ytdlp_update, "which_in_use", lambda: in_use)

        dialog._show_ytdlp()

        assert not dialog.ytdlpInUse.restart.isHidden()
        assert dialog.ytdlpInUse.restart.text.text() == (
            "Restart GridPlayer to use 2026.11.23."
        )

    def test_opens_the_downloads_folder(self, dialog, monkeypatch, tmp_path):
        opened = []
        monkeypatch.setattr(settings_dialog, "open_folder", opened.append)
        monkeypatch.setattr(ytdlp_update, "root_dir", lambda: tmp_path / "yt-dlp")

        dialog.ytdlpBundled.folder_button.click()

        assert opened == [tmp_path / "yt-dlp"]

    def test_update_now(self, dialog, store):
        dialog.ytdlpInUse.update_button.click()

        assert store.asked == [False]
        assert store.by_hand == [True]
        assert dialog.told == [(store.result, None)]
        assert dialog.ytdlpInUse.update_button.isEnabled()

    def test_nightly_as_chosen_now(self, dialog, store):
        _choose(dialog, "streaming/ytdlp_channel", YtdlpChannel.NIGHTLY)

        dialog.ytdlpInUse.update_button.click()

        assert store.asked == [True]

    def test_nightly_with_updating_by_itself_off(self, dialog, store):
        """The builds are a choice of their own, for Update Now as well."""

        dialog.widget("streaming/ytdlp_update").setChecked(False)
        _choose(dialog, "streaming/ytdlp_channel", YtdlpChannel.NIGHTLY)

        assert dialog.widget("streaming/ytdlp_channel").isEnabled()

        dialog.ytdlpInUse.update_button.click()

        assert store.asked == [True]

    def test_stable_by_default(self, dialog, store):
        dialog.ytdlpInUse.update_button.click()

        assert store.asked == [False]

    def test_failed(self, dialog, store):
        store.result = OSError("no network")

        dialog.ytdlpInUse.update_button.click()

        assert dialog.told == [(None, store.result)]

    def test_reset_to_bundled(self, dialog, monkeypatch):
        went_back = []
        monkeypatch.setattr(
            ytdlp_update, "reset_to_bundled", lambda: went_back.append(1)
        )
        in_use = ytdlp_update.InUse("2026.12.6", True, "2026.11.23", has_downloads=True)
        monkeypatch.setattr(ytdlp_update, "which_in_use", lambda: in_use)
        dialog._show_ytdlp()

        assert dialog.ytdlpBundled.reset_button.isEnabled()

        dialog.ytdlpBundled.reset_button.click()

        assert went_back == [1]

    def test_reset_failing_says_so(self, dialog, monkeypatch):
        """Another GridPlayer changing what was downloaded for too long."""

        def held():
            raise ytdlp_update.Busy(
                "Another GridPlayer is changing the yt-dlp downloaded"
            )

        warned = []
        monkeypatch.setattr(ytdlp_update, "reset_to_bundled", held)
        monkeypatch.setattr(
            settings_dialog.QCustomMessageBox,
            "warning",
            lambda parent, title, text, info="": warned.append((text, info)),
        )

        dialog.ytdlpBundled.reset_button.click()

        assert warned[0][0] == "Couldn't reset yt-dlp"
        assert "Another GridPlayer" in warned[0][1]
        assert dialog.ytdlpBundled.reset_button.isEnabled()

    def test_the_bundled_row_goes_once_reset(self, dialog, monkeypatch):
        downloads = [True]
        monkeypatch.setattr(ytdlp_update, "reset_to_bundled", downloads.clear)
        monkeypatch.setattr(
            ytdlp_update,
            "which_in_use",
            lambda: ytdlp_update.InUse(
                "2026.12.6", True, "2026.11.23", has_downloads=bool(downloads)
            ),
        )
        dialog._show_ytdlp()

        dialog.ytdlpBundled.reset_button.click()

        assert dialog.ytdlpBundled.parentWidget().isHidden()


def test_hidden_where_turned_off(settings, monkeypatch):
    monkeypatch.setenv(ytdlp_update.ENV_UPDATE, "0")

    dialog = settings_dialog.SettingsDialog(None)

    assert dialog.ytdlpInUse.update_button.isHidden()
    assert dialog.ytdlpBundled.parentWidget().isHidden()
    assert dialog.ytdlpInUse.version.text().startswith("yt-dlp ")

    dialog.deleteLater()


@pytest.mark.parametrize(
    ("is_own_package", "says"),
    [(True, "a newer GridPlayer"), (False, "a newer Python or newer packages")],
)
def test_what_a_yt_dlp_too_new_needs(monkeypatch, is_own_package, says):
    """In a package its Python and packages are GridPlayer's; from source,
    the environment's."""

    from gridplayer.dialogs import update_notice

    told = []
    monkeypatch.setattr(
        update_notice.QCustomMessageBox,
        "information",
        lambda parent, title, text, info="": told.append((text, info)),
    )
    monkeypatch.setattr(ytdlp_update, "is_own_package", lambda: is_own_package)

    result = Result(Outcome.NEEDS_GRIDPLAYER, details="urllib3>=2.5 (2.0.7 here)")
    update_notice.show_ytdlp_result(None, result, None)

    assert len(told) == 1
    assert says in told[0][0]
    assert told[0][1] == "urllib3>=2.5 (2.0.7 here)"
