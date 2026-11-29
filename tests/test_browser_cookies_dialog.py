import contextlib
from pathlib import Path

import pytest
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtWidgets import QApplication

from gridplayer.dialogs import browser_cookies as dialog_module
from gridplayer.dialogs import settings as settings_dialog
from gridplayer.dialogs.browser_cookies import ImportBrowserCookiesDialog
from gridplayer.dialogs.settings import SettingsDialog
from gridplayer.models.browser_cookie_source import BrowserCookieSource
from gridplayer.utils import browser_cookies
from gridplayer.utils.browser_cookies import (
    FIREFOX,
    BrowserCookiesError,
    BrowserProfile,
)
from gridplayer.utils.cookies import CookieStore, parse_cookies
from gridplayer.utils.url_resolve import resolver_yt_dlp
from gridplayer.utils.url_resolve.resolver_yt_dlp import YoutubeDLResolver
from gridplayer.utils.url_resolve.static import ResolverFailed
from gridplayer.widgets import cookie_store_list
from gridplayer.widgets.cookie_store_list import CookieStoreList

NETSCAPE = "# Netscape HTTP Cookie File\n"

LATER = 2_000_000_000

WORK = BrowserProfile(FIREFOX, "Firefox · work", Path("/profiles/work"))
HOME = BrowserProfile(FIREFOX, "Firefox · home", Path("/profiles/home"))


def _line(domain, name, value="v"):
    subdomains = "TRUE" if domain.startswith(".") else "FALSE"
    return f"{domain}\t{subdomains}\t/\tTRUE\t{LATER}\t{name}\t{value}\n"


def _jar(*lines):
    return parse_cookies(NETSCAPE + "".join(lines))


BROWSER_JAR = _jar(
    _line(".youtube.com", "SID"),
    _line(".youtube.com", "LOGIN_INFO"),
    _line("accounts.google.com", "G"),
    _line(".bank.com", "session"),
)


@pytest.fixture
def reads(monkeypatch):
    """Profiles read, each giving what the test put down for it, at once
    rather than on a thread."""

    given = {}
    asked = []

    def read(browser, path):
        asked.append(path)
        answer = given.get(path, BROWSER_JAR)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(dialog_module, "read_cookies", read)
    monkeypatch.setattr(dialog_module, "OffThread", _AtOnce)

    return given, asked


class _AtOnce:
    """OffThread, done at once rather than on a thread."""

    def __init__(self, parent=None):
        self.done = _Signal()

    def run(self, what, function, *args):
        try:
            result, error = function(*args), None
        except Exception as e:
            result, error = None, e
        self.done.emit(what, result, error)


class _Signal:
    def __init__(self):
        self._slots = []

    def connect(self, slot):
        self._slots.append(slot)

    def emit(self, *args):
        for slot in self._slots:
            slot(*args)


@pytest.fixture
def make(reads):
    made = []

    def _make(profiles=(WORK, HOME), **kwargs):
        dialog = ImportBrowserCookiesDialog(profiles=list(profiles), **kwargs)
        made.append(dialog)
        return dialog

    yield _make

    for dialog in made:
        dialog.deleteLater()

    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _sites(dialog):
    return [item.text(0) for item in dialog._site_items()]


def _tick(dialog, site, is_ticked=True):
    for item in dialog._site_items():
        if item.text(0) == site:
            item.setCheckState(
                0, Qt.CheckState.Checked if is_ticked else Qt.CheckState.Unchecked
            )


class TestTheDialog:
    def test_first_profile_read_with_its_sites_and_the_usual_ones_ticked(self, make):
        dialog = make()

        assert dialog.ticked_sites == ["google.com", "youtube.com"]
        assert set(_sites(dialog)) == {"google.com", "youtube.com", "bank.com"}
        assert dialog.import_button.isEnabled()

    def test_the_profiles_folder_shown(self, make):
        dialog = make()

        assert dialog.folder.text() == str(WORK.path)
        assert dialog.browsers.itemData(0, Qt.ItemDataRole.ToolTipRole) == str(
            WORK.path
        )

        dialog.browsers.setCurrentIndex(1)
        dialog._browser_picked(1)

        assert dialog.folder.text() == str(HOME.path)

    def test_only_ticked_sites_taken(self, make):
        dialog = make()

        _tick(dialog, "google.com", is_ticked=False)

        assert {c.domain for c in dialog.picked_jar} == {".youtube.com"}
        assert dialog.picked_source == WORK.source(["youtube.com"])

    def test_nothing_ticked_imports_nothing(self, make):
        dialog = make()

        _tick(dialog, "google.com", is_ticked=False)
        _tick(dialog, "youtube.com", is_ticked=False)

        assert not dialog.import_button.isEnabled()

    def test_sites_already_stored_ticked_too(self, make):
        dialog = make(stored_sites={"bank.com"})

        assert "bank.com" in dialog.ticked_sites

    def test_opens_on_the_profile_taken_from_before(self, make, reads):
        _given, asked = reads

        make(source=HOME.source(["youtube.com"]))

        assert asked == [HOME.path]

    def test_a_read_failing_says_why(self, make, reads):
        given, _asked = reads
        given[WORK.path] = BrowserCookiesError("Close it and try again.")

        dialog = make()

        assert dialog.status.text() == "Close it and try again."
        assert _sites(dialog) == []
        assert not dialog.import_button.isEnabled()

    def test_another_profile_keeps_what_was_ticked(self, make):
        dialog = make()
        _tick(dialog, "bank.com")

        dialog.browsers.setCurrentIndex(1)
        dialog._browser_picked(1)

        assert dialog.picked_source.path == str(HOME.path)
        assert "bank.com" in dialog.ticked_sites

    def test_search(self, make):
        dialog = make()

        dialog.search.setText("ban")

        shown = [item.text(0) for item in dialog._site_items() if not item.isHidden()]
        assert shown == ["bank.com"]

    def test_no_browser_found_asks_for_nothing_by_itself(
        self, make, reads, monkeypatch
    ):
        _given, asked = reads
        monkeypatch.setattr(
            dialog_module,
            "choose_folder",
            lambda *args: pytest.fail("a folder was asked for"),
        )

        dialog = make(profiles=())

        assert asked == []
        assert "Choose a profile folder" in dialog.status.text()

    def test_nothing_to_say_where_every_browser_is_read(self, make, monkeypatch):
        monkeypatch.setattr(dialog_module, "is_chromium_readable", lambda: True)

        assert make().note is None

    @pytest.mark.parametrize(
        ("is_flatpak", "is_snap", "text"),
        [
            (True, False, "needs your permission to read the Flatpak Firefox."),
            (False, True, "To read Firefox, pick &quot;Other"),
        ],
    )
    def test_sandbox_says_how_to_read_firefox(
        self, make, monkeypatch, is_flatpak, is_snap, text
    ):
        monkeypatch.setattr(dialog_module, "is_chromium_readable", lambda: False)
        monkeypatch.setattr(dialog_module, "is_flatpak_firefox_allowed", lambda: False)
        monkeypatch.setattr(dialog_module.env, "IS_WINDOWS", False)
        monkeypatch.setattr(dialog_module.env, "IS_FLATPAK", is_flatpak)
        monkeypatch.setattr(dialog_module.env, "IS_SNAP", is_snap)

        note = make().note

        assert "Only Firefox can be read here." in note.text()
        assert text in note.text()
        assert f'href="{dialog_module.FIREFOX_FOLDER_URL}"' in note.text()
        assert note.openExternalLinks()

    def test_flatpak_allowed_says_nothing_of_it(self, make, monkeypatch):
        monkeypatch.setattr(dialog_module, "is_chromium_readable", lambda: False)
        monkeypatch.setattr(dialog_module, "is_flatpak_firefox_allowed", lambda: True)
        monkeypatch.setattr(dialog_module.env, "IS_WINDOWS", False)
        monkeypatch.setattr(dialog_module.env, "IS_FLATPAK", True)
        monkeypatch.setattr(dialog_module.env, "IS_SNAP", False)

        note = make().note

        assert "Only Firefox can be read here." in note.text()
        assert "href" not in note.text()

    def test_windows_says_nothing_of_firefox_folders(self, make, monkeypatch):
        monkeypatch.setattr(dialog_module, "is_chromium_readable", lambda: False)
        monkeypatch.setattr(dialog_module.env, "IS_WINDOWS", True)
        monkeypatch.setattr(dialog_module.env, "IS_FLATPAK", False)
        monkeypatch.setattr(dialog_module.env, "IS_SNAP", False)

        note = make().note

        assert "lock their cookies" in note.text()
        assert "href" not in note.text()

    def test_other_folder(self, make, reads, monkeypatch, tmp_path):
        _given, asked = reads
        folder = tmp_path / "custom"
        monkeypatch.setattr(dialog_module, "choose_folder", lambda *args: str(folder))
        monkeypatch.setattr(
            dialog_module,
            "profile_in_folder",
            lambda path: BrowserProfile(FIREFOX, "custom", path),
        )
        dialog = make()
        other = dialog.browsers.count() - 1

        dialog._browser_picked(other)

        assert asked[-1] == folder
        assert dialog.browsers.currentText() == "custom"
        assert dialog.browsers.itemText(dialog.browsers.count() - 1).startswith("Other")

    def test_other_folder_picked_again_listed_once(
        self, make, reads, monkeypatch, tmp_path
    ):
        folder = tmp_path / "custom"
        monkeypatch.setattr(dialog_module, "choose_folder", lambda *args: str(folder))
        monkeypatch.setattr(
            dialog_module,
            "profile_in_folder",
            lambda path: BrowserProfile(FIREFOX, "custom", path),
        )
        dialog = make()
        listed = dialog.browsers.count()

        dialog._browser_picked(dialog.browsers.count() - 1)
        dialog._browser_picked(dialog.browsers.count() - 1)

        assert dialog.browsers.count() == listed + 1
        assert dialog.browsers.currentText() == "custom"

    def test_the_profiles_cookies_go_with_the_dialog(self, monkeypatch):
        made = []
        real_init = dialog_module.ImportBrowserCookiesDialog.__init__

        def init(self, *args, **kwargs):
            real_init(self, *args, **kwargs)
            made.append(self)

        monkeypatch.setattr(dialog_module.ImportBrowserCookiesDialog, "__init__", init)
        monkeypatch.setattr(
            dialog_module.ImportBrowserCookiesDialog, "exec", lambda self: 0
        )

        assert dialog_module.ImportBrowserCookiesDialog.get() is None
        assert made[0]._jar is None

    def test_other_folder_without_a_profile(self, make, monkeypatch, tmp_path):
        monkeypatch.setattr(
            dialog_module,
            "choose_folder",
            lambda *args: str(tmp_path),
        )
        monkeypatch.setattr(dialog_module, "profile_in_folder", lambda path: None)
        dialog = make()

        dialog._browser_picked(dialog.browsers.count() - 1)

        assert "no browser profile" in dialog.status.text()
        assert dialog.browsers.currentData() == WORK


@pytest.fixture
def page():
    page = CookieStoreList()

    yield page

    page.deleteLater()


class TestTheCookiesPage:
    def _picked(self, monkeypatch, jar, source):
        monkeypatch.setattr(
            ImportBrowserCookiesDialog,
            "get",
            classmethod(lambda cls, **kw: (jar, source)),
        )

    def test_import_takes_the_place_of_those_sites(self, page, monkeypatch):
        page.set_jar(_jar(_line(".youtube.com", "OLD"), _line(".x.com", "auth")))
        self._picked(
            monkeypatch,
            _jar(_line(".youtube.com", "SID")),
            WORK.source(["youtube.com"]),
        )

        page.import_from_browser()

        assert {(c.domain, c.name) for c in page.jar} == {
            (".youtube.com", "SID"),
            (".x.com", "auth"),
        }
        assert page.source == WORK.source(["youtube.com"])

    def test_imports_read_the_last_one_only_once_accepted(self, page, monkeypatch):
        monkeypatch.setattr(browser_cookies, "_outcome", None)
        self._picked(
            monkeypatch,
            _jar(_line(".youtube.com", "SID")),
            WORK.source(["youtube.com"]),
        )

        page.import_from_browser()

        assert browser_cookies.last_read(page.source) is None

        page.keep_reads()

        assert browser_cookies.last_read(page.source).error is None

    def test_cancelled_changes_nothing(self, page, monkeypatch):
        page.set_jar(_jar(_line(".x.com", "auth")))
        monkeypatch.setattr(
            ImportBrowserCookiesDialog, "get", classmethod(lambda cls, **kw: None)
        )

        page.import_from_browser()

        assert {c.name for c in page.jar} == {"auth"}
        assert not page.source.is_set

    def test_removing_cookies_leaves_the_browser_as_it_was(self, page):
        page.set_jar(_jar(_line(".youtube.com", "SID"), _line(".x.com", "auth")))
        page.set_source(WORK.source(["youtube.com", "x.com"]))

        page.table.selectAll()
        page.remove_selected()

        assert page.jar is None or not len(page.jar)
        assert page.source == WORK.source(["youtube.com", "x.com"])

    def test_clear_all_leaves_the_browser_as_it_was(self, page):
        page.set_jar(_jar(_line(".youtube.com", "SID")))
        page.set_source(WORK.source(["youtube.com"]))

        page.clear()

        assert page.jar is None
        assert page.source == WORK.source(["youtube.com"])


@pytest.fixture
def linked(monkeypatch):
    """A Cookies page taking youtube.com from WORK, with Read now done at
    once by what the test puts in `answer`."""

    monkeypatch.setattr(browser_cookies, "_outcome", None)
    monkeypatch.setattr(cookie_store_list, "OffThread", _AtOnce)

    answer = {"jar": _jar(_line(".youtube.com", "FRESH"))}
    asked = []

    def read_again(source):
        asked.append(source)
        if "error" in answer:
            browser_cookies.note_read(source, answer["error"])
            raise BrowserCookiesError(answer["error"])
        browser_cookies.note_read(source)
        return answer["jar"]

    monkeypatch.setattr(cookie_store_list, "read_again", read_again)

    page = CookieStoreList()
    page.set_jar(
        _jar(
            _line(".youtube.com", "SID"),
            _line(".youtube.com", "LOGIN_INFO"),
            _line(".x.com", "auth"),
        )
    )
    page.set_source(WORK.source(["youtube.com"]))

    yield page, answer, asked

    page.deleteLater()


class TestTheBrowserCard:
    def test_nothing_taken_yet_offers_the_import(self, page):
        card = page.browser_card

        assert not card.import_button.isHidden()
        assert card.sites_row.isHidden()
        assert card.read_row.isHidden()

    def test_what_is_taken_and_from_where(self, linked):
        card = linked[0].browser_card

        assert card.import_button.isHidden()
        assert card.title.text() == "Firefox · work"
        assert card.title.toolTip() == str(WORK.path)
        assert card.sites.text() == "youtube.com"
        assert card.count.text() == "Cookies: 2"
        assert card.when.text() == "Not since GridPlayer started"
        assert card.error.isHidden()

    def test_read_now_puts_in_what_the_browser_has(self, linked):
        page, _answer, asked = linked

        page.browser_card.read_button.click()

        assert asked == [WORK.source(["youtube.com"])]
        assert {(c.domain, c.name) for c in page.jar} == {
            (".youtube.com", "FRESH"),
            (".x.com", "auth"),
        }
        assert page.browser_card.count.text() == "Cookies: 1"
        assert page.browser_card.when.text().startswith("Today, ")
        assert page.browser_card.read_button.isEnabled()

    def test_a_failed_read_says_why_and_keeps_the_cookies(self, linked):
        page, answer, _asked = linked
        answer["error"] = "The browser's cookies are locked."

        page.read_now()

        assert {c.name for c in page.jar} == {"SID", "LOGIN_INFO", "auth"}
        assert page.browser_card.when.text().endswith(", failed")
        assert page.browser_card.error.text() == "The browser's cookies are locked."
        assert not page.browser_card.error.isHidden()

    def test_a_read_of_another_profile_isnt_shown(self, linked):
        page = linked[0]
        page.read_now()

        page.set_source(HOME.source(["youtube.com"]))

        assert page.browser_card.when.text() == "Not since GridPlayer started"

    def test_an_import_counts_as_a_read(self, page, monkeypatch):
        monkeypatch.setattr(browser_cookies, "_outcome", None)
        monkeypatch.setattr(
            ImportBrowserCookiesDialog,
            "get",
            classmethod(
                lambda cls, **kw: (
                    _jar(_line(".youtube.com", "SID")),
                    WORK.source(["youtube.com"]),
                )
            ),
        )

        page.browser_card.import_button.click()

        assert page.browser_card.when.text().startswith("Today, ")

    def test_cleared_cookies_read_back(self, linked):
        page = linked[0]
        page.clear()

        page.browser_card.read_button.click()

        assert {(c.domain, c.name) for c in page.jar} == {(".youtube.com", "FRESH")}
        assert page.browser_card.count.text() == "Cookies: 1"

    def test_stop_keeps_the_cookies(self, linked):
        page = linked[0]

        page.browser_card.stop_button.click()

        assert not page.source.is_set
        assert {c.name for c in page.jar} == {"SID", "LOGIN_INFO", "auth"}
        assert not page.browser_card.import_button.isHidden()

    def test_many_sites_counted_past_the_first_few(self, linked):
        page = linked[0]
        sites = ["a.com", "b.com", "c.com", "d.com", "e.com"]

        page.set_source(WORK.source(sites))

        assert page.browser_card.sites.text() == "a.com, b.com, c.com + 2 more"
        assert page.browser_card.sites.toolTip() == ", ".join(sites)


class _Settings:
    def __init__(self, source):
        self.values = {"cookies/browser_source": source}
        self.reset_keys = []

    def get(self, key):
        return self.values[key]

    def set(self, key, value):
        self.values[key] = value

    def reset(self, key):
        self.reset_keys.append(key)
        self.values[key] = BrowserCookieSource()


@pytest.fixture
def settings_window(tmp_path, monkeypatch):
    store = CookieStore(tmp_path / "cookies.txt")
    monkeypatch.setattr(settings_dialog, "cookie_store", lambda: store)

    dialog = SettingsDialog(None)

    yield dialog

    dialog.close()
    dialog.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


class TestSavedOnOk:
    def test_the_source_saved_with_the_cookies(self, settings_window, monkeypatch):
        settings = _Settings(BrowserCookieSource())
        monkeypatch.setattr(settings_dialog, "Settings", lambda: settings)
        settings_window.cookiesList.set_jar(_jar(_line(".youtube.com", "SID")))
        settings_window.cookiesList.set_source(WORK.source(["youtube.com"]))

        settings_window.save_cookies()

        assert settings.values["cookies/browser_source"] == WORK.source(["youtube.com"])

    def test_the_browsers_read_of_meanwhile_kept_over_an_edit(
        self, settings_window, monkeypatch
    ):
        """Read from the browser again while the dialog was open, and another
        site removed on the page."""

        source = WORK.source(["youtube.com"])
        settings = _Settings(source)
        monkeypatch.setattr(settings_dialog, "Settings", lambda: settings)
        store = settings_dialog.cookie_store()
        loaded = _jar(_line(".youtube.com", "OLD"), _line(".bank.com", "s"))
        store.save(loaded)
        settings_window._cookies_as_loaded = loaded
        settings_window.cookiesList.set_jar(loaded)
        settings_window.cookiesList.set_source(source)
        store.replace_sites(_jar(_line(".youtube.com", "FRESH")), ["youtube.com"])

        settings_window.cookiesList.set_jar(_jar(_line(".youtube.com", "OLD")))
        settings_window.save_cookies()

        assert {(c.domain, c.name) for c in store.jar} == {(".youtube.com", "FRESH")}

    def test_cleared_source_reset(self, settings_window, monkeypatch):
        settings = _Settings(WORK.source(["youtube.com"]))
        monkeypatch.setattr(settings_dialog, "Settings", lambda: settings)
        settings_window.cookiesList.set_source(BrowserCookieSource())

        settings_window.save_cookies()

        assert settings.reset_keys == ["cookies/browser_source"]


class TestOnTheSettingsPage:
    def test_the_card_above_the_list_is_the_lists_own(self, settings_window):
        card = settings_window.cookiesList.browser_card

        assert card.window() is settings_window

    def test_how_it_works(self, settings_window, mocker):
        shown = mocker.patch.object(settings_dialog.QCustomMessageBox, "information")

        settings_window.cookiesList.browser_card.help_button.click()

        assert "Read now" in shown.call_args.kwargs["info"]

    @pytest.mark.parametrize("is_macos", [True, False])
    def test_always_allow_advised_on_macos_only(
        self, settings_window, mocker, monkeypatch, is_macos
    ):
        monkeypatch.setattr(settings_dialog.env, "IS_MACOS", is_macos)
        shown = mocker.patch.object(settings_dialog.QCustomMessageBox, "information")

        settings_window.show_browser_cookies_help()

        assert ("Always Allow" in shown.call_args.kwargs["info"]) is is_macos


class TestResolvedAgain:
    @pytest.fixture
    def resolver(self, mocker):
        mocker.patch.object(
            resolver_yt_dlp, "ytdl_cookies", return_value=contextlib.nullcontext({})
        )
        return YoutubeDLResolver("https://www.youtube.com/watch?v=a")

    def test_once_more_when_the_login_was_got_back(self, resolver, mocker):
        attempts = mocker.patch.object(
            YoutubeDLResolver, "_read_info", side_effect=[ResolverFailed(), {"id": "a"}]
        )
        mocker.patch.object(
            resolver_yt_dlp, "is_login_renewed_since", return_value=True
        )

        assert resolver._video_info == {"id": "a"}
        assert attempts.call_count == 2

    def test_failure_stands_otherwise(self, resolver, mocker):
        mocker.patch.object(
            YoutubeDLResolver, "_read_info", side_effect=ResolverFailed()
        )
        mocker.patch.object(
            resolver_yt_dlp, "is_login_renewed_since", return_value=False
        )

        with pytest.raises(ResolverFailed):
            _ = resolver._video_info
