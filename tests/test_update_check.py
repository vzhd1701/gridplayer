from datetime import UTC, datetime, timedelta

import pytest
from PyQt6.QtCore import QSettings

from gridplayer.dialogs import settings as settings_dialog
from gridplayer.params.static import UpdateInterval
from gridplayer.player.managers import update_check as manager_module
from gridplayer.player.managers.update_check import UpdateCheckManager
from gridplayer.settings import _Settings
from gridplayer.utils import qt as qt_module
from gridplayer.utils.net import update_check
from gridplayer.utils.net.update_check import (
    Release,
    is_due,
    is_newer,
    newest,
    parse_release,
    parse_version,
)
from gridplayer.version import __version__
from tests.conftest import AtOnce

NOW = datetime(2026, 12, 9, 12, tzinfo=UTC)


def _release(version):
    return Release(version=parse_version(version), url=f"https://example.com/{version}")


class TestVersions:
    def test_a_release(self):
        assert parse_version("v0.7.0").numbers == (0, 7, 0)
        assert not parse_version("v0.7.0").is_dev

    def test_a_dev_build(self):
        version = parse_version("Development build (0.6.0.dev.1a2b3c4)")

        assert version.numbers == (0, 6, 0)
        assert version.commit == "1a2b3c4"

    def test_said_as_it_was_read(self):
        assert str(parse_version("v0.7.0")) == "0.7.0"
        assert str(parse_version("0.6.0.dev.1a2b3c4")) == "0.6.0.dev.1a2b3c4"

    def test_not_a_version(self):
        assert parse_version("continuous") is None


class TestIsNewer:
    @pytest.mark.parametrize(
        ("theirs", "ours", "expected"),
        [
            ("0.7.0", "0.6.0", True),
            ("0.6.0", "0.6.0", False),
            ("0.5.5", "0.6.0", False),
            ("0.10.0", "0.9.0", True),
            # a dev build comes after its release, before the next
            ("0.6.0.dev.abc1234", "0.7.0", False),
            ("0.7.0", "0.6.0.dev.abc1234", True),
            ("0.6.0", "0.6.0.dev.abc1234", False),
            ("0.6.0.dev.abc1234", "0.6.0.dev.abc1234", False),
        ],
    )
    def test_by_version(self, theirs, ours, expected):
        assert is_newer(_release(theirs), ours, compare=_never) is expected

    @pytest.mark.parametrize(
        ("status", "expected"),
        [
            ("ahead", True),
            ("behind", False),
            ("identical", False),
            ("diverged", False),
            # a commit GitHub doesn't know
            (None, False),
        ],
    )
    def test_another_dev_build_by_its_commit(self, status, expected):
        asked = []

        def compare(base, head):
            asked.append((base, head))
            return status

        found = is_newer(_release("0.6.0.dev.bbbbbbb"), "0.6.0.dev.aaaaaaa", compare)

        assert found is expected
        assert asked == [("aaaaaaa", "bbbbbbb")]

    @pytest.mark.parametrize(
        ("status", "expected"),
        [
            ("ahead", True),
            # built from the release's own commit
            ("identical", False),
        ],
    )
    def test_a_dev_build_of_the_release(self, status, expected):
        asked = []

        def compare(base, head):
            asked.append((base, head))
            return status

        assert is_newer(_release("0.6.0.dev.bbbbbbb"), "0.6.0", compare) is expected
        assert asked == [("v0.6.0", "bbbbbbb")]


def _never(base, head):
    raise AssertionError("asked GitHub")


class TestIsDue:
    def test_never_checked(self):
        assert is_due(0, UpdateInterval.MONTHLY, NOW)

    @pytest.mark.parametrize(
        ("interval", "days", "expected"),
        [
            (UpdateInterval.DAILY, 1, True),
            (UpdateInterval.DAILY, 0.5, False),
            (UpdateInterval.WEEKLY, 6, False),
            (UpdateInterval.WEEKLY, 7, True),
            (UpdateInterval.MONTHLY, 29, False),
            (UpdateInterval.MONTHLY, 30, True),
        ],
    )
    def test_after_the_interval(self, interval, days, expected):
        last = (NOW - timedelta(days=days)).timestamp()

        assert is_due(last, interval, NOW) is expected

    def test_a_clock_set_back(self):
        last = (NOW + timedelta(days=3)).timestamp()

        assert is_due(last, UpdateInterval.MONTHLY, NOW)

    @pytest.mark.parametrize("last", [1e30, -1e30, float("nan")])
    def test_a_time_that_makes_no_sense(self, last):
        assert is_due(last, UpdateInterval.MONTHLY, NOW)


class TestParseRelease:
    def test_a_release(self):
        release = parse_release(
            {
                "tag_name": "v0.7.0",
                "name": "v0.7.0",
                "html_url": "https://github.com/x/releases/tag/v0.7.0",
                "published_at": "2026-12-20T10:00:00Z",
            },
            is_dev=False,
        )

        assert release == Release(
            version=parse_version("0.7.0"),
            url="https://github.com/x/releases/tag/v0.7.0",
        )

    def test_a_dev_build_by_its_name(self):
        release = parse_release(
            {
                "tag_name": "continuous",
                "name": "Development build (0.7.0.dev.1a2b3c4)",
                "html_url": "https://github.com/x/releases/tag/continuous",
                "published_at": "2026-12-20T10:00:00Z",
            },
            is_dev=True,
        )

        assert str(release.version) == "0.7.0.dev.1a2b3c4"

    def test_a_draft(self):
        assert parse_release({"tag_name": "v0.7.0", "draft": True}, False) is None

    def test_a_dev_build_named_otherwise(self):
        assert parse_release({"name": "Something"}, is_dev=True) is None


class TestNewest:
    def test_the_dev_build_after_the_release(self):
        dev = _release("0.6.0.dev.abc1234")

        assert newest([_release("0.6.0"), dev]) is dev

    def test_the_release_after_an_old_dev_build(self):
        stable = _release("0.7.0")

        assert newest([stable, _release("0.6.0.dev.abc1234")]) is stable

    def test_no_dev_build_out(self):
        stable = _release("0.7.0")

        assert newest([stable, None]) is stable

    def test_nothing(self):
        assert newest([None]) is None


class TestNewerRelease:
    @pytest.fixture
    def asked(self, monkeypatch):
        asked = []

        def fetch(url, is_dev):
            asked.append(is_dev)
            return _release("9.0.0.dev.abc1234" if is_dev else "9.0.0")

        monkeypatch.setattr(update_check, "_fetch_release", fetch)

        return asked

    def test_only_releases_unless_asked(self, asked):
        assert str(update_check.newer_release(include_dev=False).version) == "9.0.0"
        assert asked == [False]

    def test_dev_builds_if_asked(self, asked):
        found = update_check.newer_release(include_dev=True)

        assert str(found.version) == "9.0.0.dev.abc1234"
        assert asked == [False, True]

    def test_none_if_not_newer(self, monkeypatch):
        monkeypatch.setattr(
            update_check, "_fetch_release", lambda url, is_dev: _release(__version__)
        )

        assert update_check.newer_release(include_dev=False) is None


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


def _found(monkeypatch, module, release):
    monkeypatch.setattr(module, "newer_release", lambda include_dev: release)


class TestManager:
    @pytest.fixture
    def manager(self, settings, monkeypatch):
        settings.set("player/update_check", True)

        shown = []
        monkeypatch.setattr(
            manager_module, "show_update", lambda parent, release: shown.append(release)
        )
        monkeypatch.setattr(manager_module, "OffThread", AtOnce)

        manager = UpdateCheckManager(context=None)
        manager.shown = shown

        return manager

    def test_off_by_default(self, settings, manager, monkeypatch):
        settings.reset("player/update_check")
        _found(monkeypatch, manager_module, _release("9.0.0"))

        manager.check_if_due()

        assert manager._off_thread.ran == []
        assert manager.shown == []

    def test_a_newer_version_shown(self, settings, manager, monkeypatch):
        _found(monkeypatch, manager_module, _release("9.0.0"))

        manager.check_if_due()

        assert [str(r.version) for r in manager.shown] == ["9.0.0"]
        assert settings.get("player/update_last_check") > 0

    def test_asks_for_dev_builds_if_ticked(self, settings, manager, monkeypatch):
        settings.set("player/update_check_dev", True)
        _found(monkeypatch, manager_module, None)

        manager.check_if_due()

        assert manager._off_thread.ran == [(True,)]

    def test_not_again_before_its_time(self, settings, manager, monkeypatch):
        settings.set("player/update_check_interval", UpdateInterval.WEEKLY)
        settings.set(
            "player/update_last_check",
            (datetime.now(UTC) - timedelta(days=2)).timestamp(),
        )
        _found(monkeypatch, manager_module, _release("9.0.0"))

        manager.check_if_due()

        assert manager._off_thread.ran == []

    def test_nothing_newer_noted(self, settings, manager, monkeypatch):
        _found(monkeypatch, manager_module, None)

        manager.check_if_due()

        assert manager.shown == []
        assert settings.get("player/update_last_check") > 0

    def test_not_noted_until_shown(self, settings, manager, monkeypatch):
        # a dialog open, and the app closed before it is
        monkeypatch.setattr(qt_module, "is_modal_open", lambda: True)
        monkeypatch.setattr(qt_module.QTimer, "singleShot", lambda *args: None)
        _found(monkeypatch, manager_module, _release("9.0.0"))

        manager.check_if_due()

        assert manager.shown == []
        assert settings.get("player/update_last_check") == 0

    def test_skipped_version_not_shown(self, settings, manager, monkeypatch):
        settings.set("player/update_skipped", "9.0.0")
        _found(monkeypatch, manager_module, _release("9.0.0"))

        manager.check_if_due()

        assert manager.shown == []

    def test_failed_check_tried_on_next_start(self, settings, manager, monkeypatch):
        def fail(include_dev):
            raise OSError("no network")

        monkeypatch.setattr(manager_module, "newer_release", fail)

        manager.check_if_due()

        assert manager.shown == []
        assert settings.get("player/update_last_check") == 0


class TestCheckNow:
    @pytest.fixture
    def dialog(self, settings, monkeypatch):
        told = []
        for name in ("show_update", "show_up_to_date", "show_check_failed"):
            monkeypatch.setattr(
                settings_dialog,
                name,
                lambda parent, *args, name=name: told.append((name, *args)),
            )
        monkeypatch.setattr(settings_dialog, "OffThread", AtOnce)

        dialog = settings_dialog.SettingsDialog(None)
        dialog.told = told

        yield dialog

        dialog.deleteLater()

    def test_a_newer_version(self, dialog, monkeypatch):
        release = _release("9.0.0")
        _found(monkeypatch, settings_dialog, release)

        dialog.updateCheckButton.click()

        assert dialog.told == [("show_update", release)]
        assert dialog.updateCheckButton.isEnabled()

    def test_up_to_date(self, dialog, monkeypatch):
        _found(monkeypatch, settings_dialog, None)

        dialog.updateCheckButton.click()

        assert dialog.told == [("show_up_to_date",)]

    def test_failed(self, dialog, monkeypatch):
        error = OSError("no network")

        def fail(include_dev):
            raise error

        monkeypatch.setattr(settings_dialog, "newer_release", fail)

        dialog.updateCheckButton.click()

        assert dialog.told == [("show_check_failed", error)]

    def test_asks_for_dev_builds_as_ticked_now(self, dialog, monkeypatch):
        _found(monkeypatch, settings_dialog, None)
        dialog.widget("player/update_check").setChecked(True)
        dialog.widget("player/update_check_dev").setChecked(True)

        dialog.updateCheckButton.click()

        assert dialog._update_check.ran == [(True,)]

    def test_no_dev_builds_while_greyed_out(self, dialog, monkeypatch):
        _found(monkeypatch, settings_dialog, None)
        dialog.widget("player/update_check").setChecked(True)
        dialog.widget("player/update_check_dev").setChecked(True)
        dialog.widget("player/update_check").setChecked(False)

        dialog.updateCheckButton.click()

        assert dialog._update_check.ran == [(False,)]
