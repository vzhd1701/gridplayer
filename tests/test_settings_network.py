"""The Network page, from the widgets to the ini and back.

The keys themselves are one thing and the page another: a setting nobody
wired to a widget is stored faithfully and never edited, and a widget
nobody wired to a setting is edited and never stored.
"""

import pytest
from PyQt6.QtCore import QEvent, QSettings, Qt
from PyQt6.QtWidgets import QApplication

from gridplayer.dialogs import settings as settings_dialog
from gridplayer.dialogs.paged_dialog import SECTION_PAGE_ROLE
from gridplayer.dialogs.settings import SettingsDialog
from gridplayer.params.static import ProxyMode
from gridplayer.settings import _Settings
from gridplayer.utils.net.cookies import CookieStore
from gridplayer.utils.net.network_checkup import NetworkCheckup

PROXY_URL = "socks5h://127.0.0.1:1080"

NETWORK_KEYS = (
    "network/proxy_mode",
    "network/proxy_url",
    "network/user_agent",
    "network/force_ipv4",
    "network/timeout",
    "network/buffering_timeout",
    "network/verify_tls",
    "network/allow_http_in_playlists",
)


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
def _no_real_jar(tmp_path, monkeypatch):
    """Saving the page saves the cookies with it, so redirect those too."""

    monkeypatch.setattr(
        settings_dialog, "cookie_store", lambda: CookieStore(tmp_path / "cookies.txt")
    )


@pytest.fixture
def make_dialog(settings, _no_real_jar):
    """Build the dialog once a test has seeded the settings it wants.

    It reads them as it is constructed, so the seeding has to come first.
    """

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


def _choose(combo, value):
    combo.setCurrentIndex(combo.findData(value))


class TestThePageIsWiredUp:
    @pytest.mark.parametrize("key", NETWORK_KEYS)
    def test_every_setting_has_a_widget(self, dialog, key):
        assert dialog.form_of(key) is dialog.forms["network"]

    def test_the_section_opens_the_network_page(self, dialog):
        entry = dialog.section_index.findItems("Network", Qt.MatchFlag.MatchExactly)[0]

        assert entry.data(SECTION_PAGE_ROLE) is dialog.pages["network"]


class TestWhatIsStoredShowsUpOnThePage:
    def test_out_of_the_box_it_asks_for_nothing(self, dialog):
        assert dialog.widget("network/proxy_mode").currentData() is ProxyMode.SYSTEM
        assert dialog.widget("network/user_agent").text() == ""
        assert not dialog.widget("network/force_ipv4").isChecked()
        assert dialog.widget("network/timeout").value() == 0
        assert dialog.widget("network/verify_tls").isChecked()
        assert dialog.widget("network/allow_http_in_playlists").isChecked()

    def test_a_proxy_that_was_stored(self, settings, make_dialog):
        settings.set("network/proxy_mode", ProxyMode.CUSTOM)
        settings.set("network/proxy_url", PROXY_URL)

        dialog = make_dialog()

        assert dialog.widget("network/proxy_mode").currentData() is ProxyMode.CUSTOM
        assert dialog.widget("network/proxy_url").text() == PROXY_URL


class TestWhatIsOnThePageIsStored:
    def test_a_proxy_typed_in(self, settings, dialog):
        _choose(dialog.widget("network/proxy_mode"), ProxyMode.CUSTOM)
        dialog.widget("network/proxy_url").setText(PROXY_URL)

        dialog.save_settings()

        assert settings.get("network/proxy_mode") is ProxyMode.CUSTOM
        assert settings.get("network/proxy_url") == PROXY_URL

    def test_the_rest_of_the_page(self, settings, dialog):
        dialog.widget("network/user_agent").setText("Mozilla/5.0 (test)")
        dialog.widget("network/force_ipv4").setChecked(True)
        dialog.widget("network/timeout").setValue(30)
        dialog.widget("network/verify_tls").setChecked(False)
        dialog.widget("network/allow_http_in_playlists").setChecked(False)

        dialog.save_settings()

        assert settings.get("network/user_agent") == "Mozilla/5.0 (test)"
        assert settings.get("network/force_ipv4") is True
        assert settings.get("network/timeout") == 30
        assert settings.get("network/verify_tls") is False
        assert settings.get("network/allow_http_in_playlists") is False


class TestTheAddressOnlyMattersForACustomProxy:
    def test_it_cannot_be_typed_into_out_of_the_box(self, dialog):
        assert not dialog.widget("network/proxy_url").isEnabled()

    def test_choosing_custom_opens_it_up(self, dialog):
        _choose(dialog.widget("network/proxy_mode"), ProxyMode.CUSTOM)

        assert dialog.widget("network/proxy_url").isEnabled()

    def test_a_stored_custom_proxy_opens_it_up_on_the_way_in(
        self, settings, make_dialog
    ):
        settings.set("network/proxy_mode", ProxyMode.CUSTOM)

        assert make_dialog().widget("network/proxy_url").isEnabled()

    def test_an_address_is_kept_while_the_proxy_is_switched_off(
        self, settings, make_dialog
    ):
        """Switching back to Custom should not mean typing it again."""

        settings.set("network/proxy_mode", ProxyMode.CUSTOM)
        settings.set("network/proxy_url", PROXY_URL)

        dialog = make_dialog()
        _choose(dialog.widget("network/proxy_mode"), ProxyMode.SYSTEM)

        dialog.save_settings()

        assert settings.get("network/proxy_mode") is ProxyMode.SYSTEM
        assert settings.get("network/proxy_url") == PROXY_URL


class TestTheUserAgentField:
    def test_it_is_left_empty_unless_somebody_says_otherwise(self, settings, dialog):
        """Empty is what leaves each tool on the one it came with."""

        dialog.save_settings()

        assert settings.get("network/user_agent") == ""


class TestTheTestButton:
    """What the checkup is handed, which is the page rather than the ini.

    Somebody who has just typed a proxy in and pressed Test means that
    proxy. They have not pressed OK yet, and nothing would be more
    confusing than a report on the one they are replacing.
    """

    def test_it_tries_what_has_been_typed_rather_than_what_is_stored(
        self, settings, dialog
    ):
        settings.set("network/proxy_url", "http://stored:8080")

        _choose(dialog.widget("network/proxy_mode"), ProxyMode.CUSTOM)
        dialog.widget("network/proxy_url").setText(PROXY_URL)

        assert dialog.network_opts_on_page.proxy == PROXY_URL

    def test_the_rest_of_the_page_comes_with_it(self, dialog):
        dialog.widget("network/user_agent").setText("Mozilla/5.0 (test)")
        dialog.widget("network/force_ipv4").setChecked(True)
        dialog.widget("network/timeout").setValue(30)
        dialog.widget("network/verify_tls").setChecked(False)
        dialog.widget("network/allow_http_in_playlists").setChecked(False)

        opts = dialog.network_opts_on_page

        assert opts.user_agent == "Mozilla/5.0 (test)"
        assert opts.force_ipv4 is True
        assert opts.timeout == 30
        assert opts.verify_tls is False

    def test_an_address_left_behind_by_another_mode_is_not_used(self, dialog):
        """The same rule the stored settings go by, on the way out too."""

        dialog.widget("network/proxy_url").setText(PROXY_URL)
        _choose(dialog.widget("network/proxy_mode"), ProxyMode.NONE)

        assert dialog.network_opts_on_page.proxy == ""

    def test_pressing_it_opens_a_checkup_of_the_page(self, dialog, monkeypatch):
        opened = []

        monkeypatch.setattr(
            settings_dialog,
            "CheckupDialog",
            lambda parent, checkup: _Opened(opened, checkup),
        )

        _choose(dialog.widget("network/proxy_mode"), ProxyMode.CUSTOM)
        dialog.widget("network/proxy_url").setText(PROXY_URL)

        dialog.networkTestButton.click()

        assert isinstance(opened[0], NetworkCheckup)
        assert opened[0]._opts.proxy == PROXY_URL


class _Opened:
    """Stands in for the dialog, which would go out to the network."""

    def __init__(self, opened, checkup):
        opened.append(checkup)

    def exec(self):
        return None


class TestTheKeysThemselves:
    """What survives a trip through settings.ini, page or no page."""

    def test_a_bare_ini_answers_with_the_defaults(self, settings):
        assert settings.get("network/proxy_mode") is ProxyMode.SYSTEM
        assert settings.get("network/proxy_url") == ""
        assert settings.get("network/user_agent") == ""
        assert settings.get("network/force_ipv4") is False
        assert settings.get("network/timeout") == 0
        assert settings.get("network/verify_tls") is True

    def test_a_user_agent_with_something_awkward_in_it_survives(self, settings):
        """They are pasted in, so they are not all going to be tidy."""

        pasted = 'Mozilla/5.0 (X11; Linux) "quoted" \\ back; semi, comma'

        settings.set("network/user_agent", pasted)

        assert settings.get("network/user_agent") == pasted

    def test_an_ini_written_before_the_page_existed_still_reads(self, settings):
        """Nothing on the page is in it, which is not the same as wrong."""

        settings.settings.setValue("player/language", "en_US")
        settings.settings.sync()

        assert settings.get("network/proxy_mode") is ProxyMode.SYSTEM
        assert settings.get("network/timeout") == 0
