"""Cookies taken from a browser, for the screenshots run: the Import from
Browser dialog on made-up Firefox profiles, each way reading one can fail,
and the card on the Settings dialog's Cookies page once a browser is set.

No browser of this computer is looked for or read: the profiles, their
cookies and the reads are stand-ins.
"""

from datetime import datetime, timezone
from http.cookiejar import Cookie
from pathlib import Path, PureWindowsPath

from scripts.translations.screenshots.list_window import _first
from scripts.translations.screenshots.prompts import _flipped, _set

# made up, as no path of this computer may show
STAND_IN_PROFILES = PureWindowsPath(
    r"C:\Users\Name\AppData\Roaming\Mozilla\Firefox\Profiles"
)
STAND_IN_FOLDER = PureWindowsPath(r"C:\Users\Name\Documents")
# the profiles' folders, and their names as the list has them
PROFILES = (
    ("abcd1234.default-release", "Firefox · default-release"),
    ("efgh5678.work", "Firefox · work"),
)
# the sites a profile has cookies of, and how many; youtube.com and
# google.com are ticked as the dialog opens
SITES = (
    ("youtube.com", 12),
    ("google.com", 20),
    ("x.com", 6),
    ("example.com", 3),
    ("wikipedia.org", 4),
    ("vimeo.com", 2),
    ("dailymotion.com", 5),
)
# the cookies still good run out then, the expired ones ran out then
GOOD_UNTIL = int(datetime(2027, 6, 15, tzinfo=timezone.utc).timestamp())
EXPIRED_AT = int(datetime(2024, 1, 15, tzinfo=timezone.utc).timestamp())
# of the sites, one whose cookies are all expired, one whose last as long as
# the browser is open
EXPIRED_SITE = "vimeo.com"
SESSION_SITE = "dailymotion.com"
# when a read failed, a day before the run (said as a date)
FAILED_AT = int(datetime(2026, 6, 15, 14, 2, tzinfo=timezone.utc).timestamp())
# the time of today's read, as said in "Today, 14:02"
READ_TODAY = (14, 2)
# a read error as SQLite gives it, in English
SQLITE_ERROR = "database disk image is malformed"


def browser_cookies(d, window, capture, tips, block):
    """The Import from Browser dialog in each of its states, and the
    Settings dialog's Cookies page with a browser set."""
    _import_dialog(d, window, capture)
    _notes(d, window)
    _settings_card(d, window, capture, tips, block)


def _profiles():
    from gridplayer.utils.net.browser_cookies import BrowserProfile

    return [
        BrowserProfile("firefox", title, Path(str(STAND_IN_PROFILES / folder)))
        for folder, title in PROFILES
    ]


def _jar():
    """Made-up cookies of the sites, none with a value worth anything."""
    from gridplayer.utils.net.cookies import CookieJar

    jar = CookieJar()
    for site, count in SITES:
        for n in range(count):
            if site == EXPIRED_SITE:
                expires = EXPIRED_AT
            elif site == SESSION_SITE:
                expires = None
            else:
                expires = GOOD_UNTIL
            jar.set_cookie(_cookie(site, f"cookie{n}", expires))
    return jar


def _cookie(site, name, expires):
    return Cookie(
        version=0,
        name=name,
        value="x",
        port=None,
        port_specified=False,
        domain=f".{site}",
        domain_specified=True,
        domain_initial_dot=True,
        path="/",
        path_specified=True,
        secure=True,
        expires=expires,
        discard=expires is None,
        comment=None,
        comment_url=None,
        rest={},
    )


def _stand_ins(jar=None):
    """The dialog's module reading made-up profiles: what it finds, what a
    read gives, Chromium never readable, no folder of this computer
    picked."""
    from contextlib import ExitStack

    from gridplayer.dialogs import browser_cookies as dialog_module

    stack = ExitStack()
    stack.enter_context(_set(dialog_module, "find_browsers", _profiles))
    stack.enter_context(
        _set(dialog_module, "read_cookies", lambda _browser, _path: jar or _jar())
    )
    stack.enter_context(_set(dialog_module, "is_chromium_readable", lambda: False))
    stack.enter_context(
        _set(dialog_module, "choose_folder", lambda *_: str(STAND_IN_FOLDER))
    )
    # the folder picked has no profile, and isn't looked into
    stack.enter_context(_set(dialog_module, "profile_in_folder", lambda _folder: None))
    return stack


def _opened(d, profiles=None):
    """Opens the dialog over the player, waiting, on profiles (the
    made-up ones by default)."""
    from gridplayer.dialogs.browser_cookies import ImportBrowserCookiesDialog

    def open_it():
        profiles_listed = _profiles() if profiles is None else profiles
        dialog = ImportBrowserCookiesDialog(profiles=profiles_listed, parent=d.player)
        dialog.exec()
        dialog.deleteLater()

    return open_it


def _import_dialog(d, window, capture):
    """A profile read; the other folder offered; each way a read fails."""
    from gridplayer.params import env
    from gridplayer.utils.net import browser_cookies as cookies_module
    from gridplayer.utils.net.browser_cookies import BrowserCookiesError
    from gridplayer.utils.net.cookies import CookieJar

    def look(dialog):
        # read off the interface thread
        for _ in range(50):
            if dialog.status.isHidden():
                break
            d.pump(0.1)
        said = _first(capture, dialog, "cookies-import")

        browsers = dialog.browsers
        browsers.setCurrentIndex(browsers.count() - 1)
        said("other-folder")
        browsers.setCurrentIndex(0)

        def failed(error):
            dialog._read(str(dialog._reads), None, error)

        def text_of(make, **flags):
            saved = {name: getattr(env, name) for name in flags}
            for name, value in flags.items():
                setattr(env, name, value)
            try:
                return make()
            finally:
                for name, value in saved.items():
                    setattr(env, name, value)

        for name, make, flags in (
            ("browser-open", cookies_module._locked_text, {}),
            ("no-cookies-folder", cookies_module._not_found_text, {}),
            ("cant-open", cookies_module._no_access_text, {"IS_MACOS": False}),
            ("no-access-macos", cookies_module._no_access_text, {"IS_MACOS": True}),
            ("keyring", cookies_module._locked_away_text, {"IS_MACOS": False}),
            ("keychain-macos", cookies_module._locked_away_text, {"IS_MACOS": True}),
        ):
            failed(BrowserCookiesError(text_of(make, **flags)))
            said(name)

        failed(ValueError(SQLITE_ERROR))
        said("failed")

        dialog._read(str(dialog._reads), CookieJar(), None)
        said("no-cookies-profile")

        # a folder picked with no profile in it
        dialog._pick_folder()
        said("no-profile")

    with _stand_ins():
        window("cookies-import", _opened(d), inspect=look)
        window("cookies-import-no-browser", _opened(d, profiles=[]))


def _notes(d, window):
    """What the dialog says of the browsers it can't read: on Windows, on
    Linux and macOS, in the Flatpak (with Firefox not allowed) and the
    Snap."""
    from gridplayer.dialogs import browser_cookies as dialog_module

    with (
        _stand_ins(),
        _set(dialog_module, "is_flatpak_firefox_allowed", lambda: False),
    ):
        for name, flags in (
            ("windows", {"IS_WINDOWS": True}),
            ("other", {"IS_WINDOWS": False}),
            ("flatpak", {"IS_WINDOWS": False, "IS_FLATPAK": True}),
            ("snap", {"IS_WINDOWS": False, "IS_SNAP": True}),
        ):
            window(f"cookies-import-note-{name}", _flipped(_opened(d), **flags))


def _settings_card(d, window, capture, tips, block):
    """The Cookies page with a browser set: never read since the start,
    reading, read today, failed; and the help of its card."""
    from PyQt6.QtCore import QDate, QDateTime, QTime

    from gridplayer.models.browser_cookie_source import BrowserCookieSource
    from gridplayer.utils.net import browser_cookies as cookies_module
    from gridplayer.utils.net.browser_cookies import LastRead

    profile = _profiles()[0]
    source = profile.source([site for site, _count in SITES])
    today = QDateTime(QDate.currentDate(), QTime(*READ_TODAY)).toSecsSinceEpoch()

    def look(dialog):
        dialog.show_page("cookies")
        d.pump(0.3)
        store = dialog.cookiesList

        store.set_jar(_jar())
        store.set_source(source)
        d.pump(0.3)
        said = _first(capture, dialog, "settings-cookies-browser")
        tips("settings-cookies-browser", dialog)

        with _set(store, "_reading", source):
            store.refresh_card()
            said("reading")

        for name, read in (
            ("read-today", LastRead(source.browser, source.path, today)),
            (
                "read-failed",
                LastRead(
                    source.browser,
                    source.path,
                    FAILED_AT,
                    cookies_module._locked_text(),
                ),
            ),
        ):
            with _set(store, "_imported", read):
                store.refresh_card()
                said(name)

        window("settings-help-browser-cookies", dialog.show_browser_cookies_help)
        window(
            "settings-help-browser-cookies-macos",
            _flipped(dialog.show_browser_cookies_help, IS_MACOS=True),
        )

        store.set_source(BrowserCookieSource())
        store.set_jar(None)

    window(
        "settings-cookies-browser",
        lambda: d.act(block, "program.settings"),
        inspect=look,
    )
