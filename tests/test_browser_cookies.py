import json
import os
import sqlite3
import sys
import time
import types
from pathlib import Path

import pytest

from gridplayer.models.browser_cookie_source import BrowserCookieSource
from gridplayer.utils.net import browser_cookies, cookies
from gridplayer.utils.net.browser_cookies import (
    FIREFOX,
    BrowserCookiesError,
    BrowserProfile,
    profile_in_folder,
    read_cookies,
)
from gridplayer.utils.net.cookies import (
    CookieJar,
    of_sites,
    parse_cookies,
    site_counts,
    site_of,
    without_sites,
    ytdl_cookies,
)
from tests.support.fake_settings import FakeSettings

NETSCAPE = "# Netscape HTTP Cookie File\n"

# Firefox 142 and up: the expiry in milliseconds
FIREFOX_SCHEMA = 17

LATER = 2_000_000_000


def _firefox_profile(folder: Path, rows) -> Path:
    """A Firefox profile folder with a cookie database of these rows:
    (host, name, value)."""

    folder.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(folder / "cookies.sqlite")
    connection.execute(
        "CREATE TABLE moz_cookies (id INTEGER PRIMARY KEY, originAttributes TEXT"
        " DEFAULT '', name TEXT, value TEXT, host TEXT, path TEXT, expiry INTEGER,"
        " isSecure INTEGER)"
    )
    connection.executemany(
        "INSERT INTO moz_cookies (name, value, host, path, expiry, isSecure)"
        " VALUES (?, ?, ?, '/', ?, 1)",
        [(name, value, host, LATER * 1000) for host, name, value in rows],
    )
    connection.execute(f"PRAGMA user_version = {FIREFOX_SCHEMA}")
    connection.commit()
    connection.close()

    return folder


def _profiles_ini(root: Path, profiles, in_use=None) -> None:
    """profiles: (section name, Name, Path, is relative)."""

    lines = []

    if in_use is not None:
        lines += ["[Install4F96D1932A9F858E]", f"Default={in_use}", ""]

    for index, (name, path, is_relative) in enumerate(profiles):
        lines += [
            f"[Profile{index}]",
            f"Name={name}",
            f"IsRelative={1 if is_relative else 0}",
            f"Path={path}",
            "",
        ]

    root.mkdir(parents=True, exist_ok=True)
    (root / "profiles.ini").write_text("\n".join(lines), encoding="utf-8")


def _jar(*lines) -> CookieJar:
    return parse_cookies(NETSCAPE + "".join(lines))


def _line(domain, name, value="v"):
    subdomains = "TRUE" if domain.startswith(".") else "FALSE"
    return f"{domain}\t{subdomains}\t/\tTRUE\t{LATER}\t{name}\t{value}\n"


def _names(jar):
    return {(cookie.domain, cookie.name) for cookie in jar}


@pytest.fixture
def apps(tmp_path, monkeypatch):
    """Where apps keep their data, for the Firefox family to be found in."""

    folder = tmp_path / "apps"
    folder.mkdir()

    monkeypatch.setattr(browser_cookies, "_app_data_dirs", lambda: [folder])
    monkeypatch.setattr(browser_cookies, "_chromium_profiles", list)
    monkeypatch.setattr(browser_cookies, "_safari_profiles", list)

    return folder


class TestReading:
    def test_firefox_profile_read_with_whole_seconds(self, tmp_path):
        profile = _firefox_profile(
            tmp_path / "p",
            [(".youtube.com", "SID", "a"), (".x.com", "auth_token", "b")],
        )

        jar = read_cookies(FIREFOX, profile)

        assert _names(jar) == {(".youtube.com", "SID"), (".x.com", "auth_token")}
        assert {cookie.expires for cookie in jar} == {LATER}

    def test_firefox_running_its_last_cookies_still_read(self, tmp_path):
        """What Firefox set lately is in cookies.sqlite-wal while it runs;
        yt-dlp copies the database alone."""

        profile = _firefox_profile(tmp_path / "p", [(".youtube.com", "SID", "old")])
        running = sqlite3.connect(profile / "cookies.sqlite")
        running.execute("PRAGMA journal_mode=WAL")
        running.execute("PRAGMA wal_autocheckpoint=0")
        running.execute("UPDATE moz_cookies SET value = 'rotated'")
        running.commit()

        try:
            assert (profile / "cookies.sqlite-wal").stat().st_size > 0

            jar = read_cookies(FIREFOX, profile)

            assert [cookie.value for cookie in jar] == ["rotated"]
            # Firefox's own files left as they were
            assert (profile / "cookies.sqlite-wal").stat().st_size > 0
        finally:
            running.close()

    def test_firefox_folding_its_wal_while_copied_copies_again(
        self, tmp_path, monkeypatch
    ):
        """A WAL of after a fold on the database of before would lose what
        the fold put in."""

        profile = _firefox_profile(tmp_path / "p", [(".youtube.com", "SID", "old")])
        (profile / "cookies.sqlite-wal").write_bytes(b"")
        # the database's stamp before and after each copy: Firefox folds
        # during the first
        stamps = iter([(1, 1), (2, 1), (2, 1), (2, 1)])
        taken = []

        def stamp(path):
            taken.append(path.name)
            return next(stamps)

        monkeypatch.setattr(browser_cookies, "_stamp", stamp)

        read_cookies(FIREFOX, profile)

        assert taken == ["cookies.sqlite"] * 4

    def test_no_database_says_so(self, tmp_path):
        (tmp_path / "empty").mkdir()

        with pytest.raises(BrowserCookiesError, match="no cookies"):
            read_cookies(FIREFOX, tmp_path / "empty")

    def test_locked_file_says_to_close_the_browser(self, monkeypatch, tmp_path):
        from yt_dlp.utils import DownloadError

        def locked(*args, **kwargs):
            raise DownloadError(browser_cookies.LOCKED)

        monkeypatch.setattr("yt_dlp.cookies.extract_cookies_from_browser", locked)

        with pytest.raises(BrowserCookiesError, match="Close it"):
            read_cookies("chrome", tmp_path)

    def test_nothing_decrypted_says_the_cookies_are_locked(self, monkeypatch, tmp_path):
        def undecrypted(browser, profile, logger, **kwargs):
            logger.info("Extracted 0 cookies from chrome (12 could not be decrypted)")
            return CookieJar()

        monkeypatch.setattr("yt_dlp.cookies.extract_cookies_from_browser", undecrypted)

        with pytest.raises(BrowserCookiesError, match="locked"):
            read_cookies("chrome", tmp_path)

    def test_no_key_refuses_what_came_without_it(self, monkeypatch, tmp_path):
        """Without the key, the cookies that needed it are left out: a site's
        login would go from the store."""

        def without_key(browser, profile, logger, **kwargs):
            logger.error(browser_cookies.KEYRING_FAILED)
            logger.info("Extracted 1 cookies from chrome (11 could not be decrypted)")
            return _jar(_line(".youtube.com", "PREF"))

        monkeypatch.setattr("yt_dlp.cookies.extract_cookies_from_browser", without_key)

        with pytest.raises(BrowserCookiesError, match="cookies are locked"):
            read_cookies("chrome", tmp_path)

    def test_no_key_refuses_the_blank_cookies(self, monkeypatch, tmp_path):
        """KWallet without the browser's key: yt-dlp goes on with an empty
        one, and the cookie comes out blank, not counted as failed (seen
        with Debian's Chromium and KWallet 6)."""

        def blank(browser, profile, logger, **kwargs):
            logger.error("kwallet-query failed with return code 4.")
            logger.info("Extracted 1 cookies from chrome")
            return _jar(_line(".youtube.com", "SID"))

        monkeypatch.setattr("yt_dlp.cookies.extract_cookies_from_browser", blank)

        with pytest.raises(BrowserCookiesError, match="cookies are locked"):
            read_cookies("chrome", tmp_path)

    def test_one_cookie_that_wont_open_leaves_the_rest(self, monkeypatch, tmp_path):
        def one_bad(browser, profile, logger, **kwargs):
            logger.warning(
                "failed to decrypt cookie (AES-GCM) because the MAC check failed."
                " Possibly the key is wrong?"
            )
            logger.info("Extracted 2 cookies from chrome (1 could not be decrypted)")
            return _jar(_line(".youtube.com", "SID"), _line(".x.com", "auth"))

        monkeypatch.setattr("yt_dlp.cookies.extract_cookies_from_browser", one_bad)

        assert len(read_cookies("chrome", tmp_path)) == 2

    def test_wrong_key_for_most_refuses(self, monkeypatch, tmp_path):
        """KWallet without the key gives an empty one, and says so only in
        its debug output."""

        def wrong(browser, profile, logger, **kwargs):
            logger.warning(
                "failed to decrypt cookie (AES-CBC) because UTF-8 decoding failed."
                " Possibly the key is wrong?"
            )
            logger.info("Extracted 1 cookies from chrome (9 could not be decrypted)")
            return _jar(_line(".x.com", "old"))

        monkeypatch.setattr("yt_dlp.cookies.extract_cookies_from_browser", wrong)

        with pytest.raises(BrowserCookiesError, match="cookies are locked"):
            read_cookies("chrome", tmp_path)

    def test_safari_hidden_by_macos_says_to_allow_it(self, tmp_path):
        class Hidden(type(tmp_path)):
            def stat(self, **kwargs):
                raise PermissionError(1, "Operation not permitted")

        with pytest.raises(BrowserCookiesError) as raised:
            read_cookies(browser_cookies.SAFARI, Hidden(tmp_path / "Cookies"))

        assert str(raised.value) == browser_cookies._no_access_text()

    def test_some_undecrypted_still_gives_the_rest(self, monkeypatch, tmp_path):
        def partly(browser, profile, logger, **kwargs):
            logger.info("Extracted 1 cookies from chrome (3 could not be decrypted)")
            return _jar(_line(".youtube.com", "SID"))

        monkeypatch.setattr("yt_dlp.cookies.extract_cookies_from_browser", partly)

        assert len(read_cookies("chrome", tmp_path)) == 1


class _Logger:
    def __init__(self):
        self.errors = []

    def error(self, message):
        self.errors.append(message)

    def warning(self, message, only_once=False):
        self.errors.append(message)


@pytest.fixture
def keyring(monkeypatch):
    """The Secret Service as jeepney reaches it: items by path, some listed
    but gone (Chrome's own probe stays listed), the collection maybe locked."""

    class DBusErrorResponse(Exception):
        pass

    state = {"listed": [], "items": {}, "locked": False, "alias": "/c/login"}

    INTERFACES = {
        "OpenSession": "Service",
        "ReadAlias": "Service",
        "Items": "Collection",
        "Label": "Item",
        "GetSecret": "Item",
    }

    class DBusAddress:
        def __init__(self, path, bus_name=None, interface=None):
            assert bus_name == "org.freedesktop.secrets"
            self.path = path
            self.interface = interface

    class Properties:
        def __init__(self, address):
            self.address = address

        def get(self, name):
            return (self.address.interface, self.address.path, name)

    def new_method_call(address, method, signature=None, body=()):
        return (address.interface, address.path, method, body)

    def answer(message):
        interface, path, what, *_body = message

        # where each is asked, as the Secret Service has them
        assert interface == "org.freedesktop.Secret." + INTERFACES[what], message

        if what == "OpenSession":
            return (("s", ""), "/s/1")
        if what == "ReadAlias":
            return (state["alias"],)
        if what == "Items":
            return (("ao", state["listed"]),)
        if path not in state["items"]:
            raise DBusErrorResponse("No such object")
        if what == "Label":
            return (("s", state["items"][path]),)
        if what == "GetSecret":
            if state["locked"]:
                raise DBusErrorResponse("IsLocked")
            return (("/s/1", b"", b"key of " + path.encode(), "text/plain"),)

        raise AssertionError(message)

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def send_and_get_reply(self, message):
            return message

    jeepney = types.SimpleNamespace(
        DBusAddress=DBusAddress, Properties=Properties, new_method_call=new_method_call
    )
    monkeypatch.setitem(sys.modules, "jeepney", jeepney)
    monkeypatch.setitem(
        sys.modules,
        "jeepney.io.blocking",
        types.SimpleNamespace(open_dbus_connection=lambda bus: Connection()),
    )
    monkeypatch.setitem(
        sys.modules,
        "jeepney.wrappers",
        types.SimpleNamespace(DBusErrorResponse=DBusErrorResponse, unwrap_msg=answer),
    )

    return state


class TestKeyring:
    def test_past_an_item_listed_but_gone(self, keyring):
        keyring["items"]["/i/1"] = "Chrome Safe Storage"
        keyring["listed"] = ["/i/2", "/i/1"]

        key = browser_cookies._gnome_keyring_password("Chrome", _Logger())

        assert key == b"key of /i/1"

    def test_the_browsers_own_item(self, keyring):
        keyring["items"].update(
            {"/i/1": "Brave Safe Storage", "/i/2": "Chrome Safe Storage"}
        )
        keyring["listed"] = ["/i/1", "/i/2"]

        assert (
            browser_cookies._gnome_keyring_password("Chrome", _Logger())
            == b"key of /i/2"
        )

    @pytest.mark.parametrize(
        "trouble", ["locked", "none for the browser", "no keyring"]
    )
    def test_failing_says_so_as_yt_dlp_does(self, keyring, trouble):
        keyring["items"]["/i/1"] = "Chrome Safe Storage"
        keyring["listed"] = ["/i/1"]
        if trouble == "locked":
            keyring["locked"] = True
        elif trouble == "none for the browser":
            keyring["items"]["/i/1"] = "Brave Safe Storage"
        else:
            keyring["alias"] = "/"
        logger = _Logger()

        assert browser_cookies._gnome_keyring_password("Chrome", logger) == b""
        assert any(text in logger.errors[0] for text in browser_cookies.NO_KEY)

    def test_no_session_bus(self, monkeypatch):
        def no_bus(bus):
            raise KeyError("DBUS_SESSION_BUS_ADDRESS")

        monkeypatch.setitem(
            sys.modules,
            "jeepney.io.blocking",
            types.SimpleNamespace(open_dbus_connection=no_bus),
        )
        logger = _Logger()

        assert browser_cookies._gnome_keyring_password("Chrome", logger) == b""
        assert any(text in logger.errors[0] for text in browser_cookies.NO_KEY)

    def test_in_place_of_yt_dlps_while_reading(self, tmp_path):
        import yt_dlp.cookies

        _firefox_profile(tmp_path / "p", [(".a.com", "x", "1")])
        read_cookies(FIREFOX, tmp_path / "p")

        assert (
            yt_dlp.cookies._get_gnome_keyring_password
            is browser_cookies._gnome_keyring_password
        )
        assert (
            yt_dlp.cookies._get_mac_keyring_password
            is browser_cookies._keychain_password
        )

    def test_kwallets_programs_started_with_the_systems_environment(self, monkeypatch):
        """In the AppImage, dbus-send refuses the AppImage's libdbus."""

        asked = []
        monkeypatch.setattr(
            browser_cookies,
            "yt_dlp_programs_in_host_environment",
            lambda: asked.append(1),
        )

        browser_cookies._ask_keyrings_our_way()

        assert asked == [1]


class TestKeychain:
    def test_the_browsers_own_item(self, monkeypatch):
        asked = []

        def item(service, account):
            asked.append((service, account))
            return b"key"

        monkeypatch.setattr(browser_cookies, "_generic_password", item)

        assert browser_cookies._keychain_password("Chrome", _Logger()) == b"key"
        assert asked == [("Chrome Safe Storage", "Chrome")]

    @pytest.mark.parametrize("trouble", ["refused", "no framework"])
    def test_failing_says_so_as_yt_dlp_does(self, monkeypatch, trouble):
        def item(service, account):
            if trouble == "refused":
                return None
            raise OSError("no Security framework")

        monkeypatch.setattr(browser_cookies, "_generic_password", item)
        logger = _Logger()

        assert browser_cookies._keychain_password("Chrome", logger) is None
        assert any(text in logger.errors[0] for text in browser_cookies.NO_KEY)

    @pytest.mark.skipif(sys.platform != "darwin", reason="macOS's keychain")
    def test_no_such_item(self):
        assert (
            browser_cookies._generic_password(
                service="GridPlayer test, no such item", account="none"
            )
            is None
        )


class TestFinding:
    def test_firefox_profiles_by_their_names_the_one_in_use_first(self, apps):
        root = apps / "Mozilla" / "Firefox"
        _firefox_profile(root / "Profiles" / "a.default", [(".a.com", "x", "1")])
        _firefox_profile(root / "Profiles" / "b.work", [(".b.com", "x", "1")])
        _profiles_ini(
            root,
            [
                ("default", "Profiles/a.default", True),
                ("work", "Profiles/b.work", True),
            ],
            in_use="Profiles/b.work",
        )

        found = browser_cookies.find_browsers()

        assert [profile.title for profile in found] == [
            "Firefox · work",
            "Firefox · default",
        ]
        assert {profile.browser for profile in found} == {FIREFOX}

    def test_one_profile_goes_by_the_browser_alone(self, apps):
        root = apps / "librewolf"
        _firefox_profile(root / "x.default", [(".a.com", "x", "1")])
        _profiles_ini(root, [("default", "x.default", True)])

        assert [p.title for p in browser_cookies.find_browsers()] == ["LibreWolf"]

    def test_profile_kept_elsewhere(self, apps, tmp_path):
        elsewhere = _firefox_profile(tmp_path / "D" / "ff", [(".a.com", "x", "1")])
        _profiles_ini(apps / "r3dfox", [("main", str(elsewhere), False)])

        (found,) = browser_cookies.find_browsers()

        assert found.path == elsewhere
        assert found.title == "r3dfox"

    def test_profiles_without_cookies_and_mail_left_out(self, apps):
        _profiles_ini(apps / "Firefox", [("empty", "nothing", True)])
        mail = apps / "Thunderbird"
        _firefox_profile(mail / "m", [(".a.com", "x", "1")])
        _profiles_ini(mail, [("mail", "m", True)])

        assert browser_cookies.find_browsers() == []

    def test_firefox_folder_picked_by_hand(self, tmp_path):
        profile = _firefox_profile(tmp_path / "custom", [(".a.com", "x", "1")])

        assert profile_in_folder(profile) == BrowserProfile(
            FIREFOX, "Firefox · custom", profile
        )

    @pytest.mark.parametrize(
        ("folder", "title"),
        [
            # as the desktop's chooser hands it to the Snap
            ("doc/c7894a0b/qwid4aly.default-release", "Firefox · default-release"),
            (".librewolf/ab12cd34.default", "LibreWolf · default"),
            ("Floorp/Profiles/ab12cd34.work", "Floorp · work"),
        ],
    )
    def test_picked_profile_named_as_found_ones(self, tmp_path, folder, title):
        profile = _firefox_profile(tmp_path / folder, [(".a.com", "x", "1")])

        assert profile_in_folder(profile).title == title

    def test_folder_of_profiles_picked_gives_the_newest(self, tmp_path):
        root = tmp_path / "doc" / "e5f6" / "firefox"
        old = _firefox_profile(root / "aaaaaaaa.old", [(".a.com", "x", "1")])
        newest = _firefox_profile(
            root / "bbbbbbbb.default-release", [(".a.com", "x", "1")]
        )
        long_ago = time.time() - 3600
        os.utime(old / "cookies.sqlite", (long_ago, long_ago))

        found = profile_in_folder(root)

        assert found.path == newest
        assert found.title == "Firefox · default-release"

    def test_portable_firefox_data_folder(self, tmp_path):
        data = tmp_path / "FirefoxPortable" / "Data"
        profile = _firefox_profile(data / "profile", [(".a.com", "x", "1")])

        assert profile_in_folder(data).path == profile

    def test_folder_with_no_profile(self, tmp_path):
        assert profile_in_folder(tmp_path) is None

    @pytest.mark.parametrize(
        ("folder", "browser", "title"),
        [
            (".config/google-chrome/Default", "chrome", "Chrome · Default"),
            (
                "Library/Application Support/Google/Chrome/Profile 1",
                "chrome",
                "Chrome · Profile 1",
            ),
            (
                ".config/BraveSoftware/Brave-Browser/Default",
                "brave",
                "Brave · Default",
            ),
            (
                ".var/app/com.microsoft.Edge/config/microsoft-edge/Default",
                "edge",
                "Edge · Default",
            ),
            (".config/naver-whale/Default", "whale", "Whale · Default"),
            (".config/chromium/Default", "chromium", "Chromium · Default"),
            ("elsewhere/Default", "chromium", "Chromium · Default"),
        ],
    )
    def test_chromium_folder_picked_by_hand_is_of_its_browser(
        self, tmp_path, monkeypatch, folder, browser, title
    ):
        """Its key in the keyring is named after the browser."""

        monkeypatch.setattr(browser_cookies, "is_chromium_readable", lambda: True)
        profile = tmp_path / folder
        (profile / "Network").mkdir(parents=True)
        (profile / "Network" / "Cookies").write_bytes(b"")

        assert profile_in_folder(profile) == BrowserProfile(browser, title, profile)

    def test_chromium_profiles_by_the_names_the_browser_shows(
        self, tmp_path, monkeypatch
    ):
        browser_dir = tmp_path / "google-chrome"
        for profile_dir in ("Default", "Profile 1"):
            (browser_dir / profile_dir / "Network").mkdir(parents=True)
            (browser_dir / profile_dir / "Network" / "Cookies").write_bytes(b"")
        (browser_dir / "Local State").write_text(
            json.dumps(
                {
                    "profile": {
                        "last_used": "Profile 1",
                        "info_cache": {
                            "Default": {"name": "Person 1"},
                            "Profile 1": {"name": "Work"},
                        },
                    }
                }
            ),
            encoding="utf-8",
        )
        monkeypatch.setattr(
            browser_cookies,
            "_chromium_dirs",
            lambda: [("chrome", "Chrome", browser_dir)],
        )

        found = browser_cookies._chromium_profiles()

        assert [(p.title, p.path.name) for p in found] == [
            ("Chrome · Work", "Profile 1"),
            ("Chrome · Person 1", "Default"),
        ]


class TestFlatpakFirefoxAllowed:
    @pytest.fixture
    def allow(self, tmp_path, monkeypatch):
        """In the Flatpak, allowed what the test writes."""

        info = tmp_path / "flatpak-info"
        monkeypatch.setattr(browser_cookies, "FLATPAK_INFO", str(info))

        def write(filesystems):
            info.write_text(
                f"[Application]\nname=x\n\n[Context]\nfilesystems={filesystems}\n",
                encoding="utf-8",
            )

        return write

    @pytest.mark.parametrize(
        ("filesystems", "is_allowed"),
        [
            ("host;xdg-run/gvfs;", False),
            ("host;~/.var/app/org.mozilla.firefox:ro;", True),
            ("~/.var/app/org.mozilla.firefox/config/mozilla/firefox;", True),
            ("~;home;", False),
            ("~/.var/app/org.mozilla.firefox-esr:ro;", False),
        ],
    )
    def test_once_its_folder_is_allowed(self, allow, filesystems, is_allowed):
        allow(filesystems)

        assert browser_cookies.is_flatpak_firefox_allowed() is is_allowed

    def test_flatpak_info_missing(self, allow):
        assert not browser_cookies.is_flatpak_firefox_allowed()


class TestSites:
    @pytest.mark.parametrize(
        ("domain", "site"),
        [
            (".youtube.com", "youtube.com"),
            ("accounts.google.com", "google.com"),
            ("www.bbc.co.uk", "bbc.co.uk"),
            ("x.com", "x.com"),
            ("127.0.0.1", "127.0.0.1"),
            ("[::1]", "[::1]"),
            ("localhost", "localhost"),
        ],
    )
    def test_site_of(self, domain, site):
        assert site_of(domain) == site

    def test_counts_fold_hosts_into_their_site(self):
        jar = _jar(
            _line(".google.com", "a"),
            _line("accounts.google.com", "b"),
            _line(".x.com", "c"),
        )

        assert site_counts(jar) == [("google.com", 2), ("x.com", 1)]

    def test_of_and_without_sites(self):
        jar = _jar(
            _line(".youtube.com", "a"),
            _line("m.youtube.com", "b"),
            _line(".notyoutube.com", "c"),
        )

        assert _names(of_sites(jar, ["youtube.com"])) == {
            (".youtube.com", "a"),
            ("m.youtube.com", "b"),
        }
        assert _names(without_sites(jar, ["youtube.com"])) == {(".notyoutube.com", "c")}


@pytest.fixture
def store(_no_real_cookies):
    """The jar the app would use, one of the test's own."""

    return _no_real_cookies


class TestReplaceSites:
    def test_the_browser_has_the_last_word_for_its_sites(self, store):
        store.save(
            _jar(
                _line(".youtube.com", "OLD"),
                _line(".youtube.com", "SID", "stale"),
                _line(".x.com", "auth"),
            )
        )

        store.replace_sites(
            _jar(_line(".youtube.com", "SID", "fresh")), ["youtube.com"]
        )

        assert {(c.domain, c.name, c.value) for c in store.jar} == {
            (".youtube.com", "SID", "fresh"),
            (".x.com", "auth", "v"),
        }


@pytest.fixture
def settings(monkeypatch):
    values = {
        "cookies/enabled": True,
        "cookies/allow_update": True,
        "cookies/browser_source": BrowserCookieSource(),
    }

    fake = FakeSettings(values)
    monkeypatch.setattr(cookies, "Settings", lambda: fake)
    monkeypatch.setattr(browser_cookies, "Settings", lambda: fake)

    return values


class TestLoginLost:
    def _hand_back(self, cookie_opts, text):
        buffer = cookie_opts["cookiefile"]
        buffer.truncate(0)
        buffer.write(text)

    def test_noticed_when_youtube_clears_the_login(self, settings, store, monkeypatch):
        store.save(_jar(_line(".youtube.com", "LOGIN_INFO")))
        calls = []
        monkeypatch.setattr(
            cookies,
            "_login_lost_handler",
            lambda: calls.append(1) or cookies.note_login_renewed(),
        )
        started = time.monotonic()

        with ytdl_cookies() as cookie_opts:
            self._hand_back(cookie_opts, NETSCAPE + _line(".youtube.com", "SID"))

        assert calls == [1]
        assert cookies.is_login_renewed_since(started)

    def test_a_failed_read_leaves_the_resolve_alone(self, settings, store, monkeypatch):
        """On the way out of a resolve: what it got stays."""

        store.save(
            _jar(_line(".youtube.com", "LOGIN_INFO"), _line(".youtube.com", "SID"))
        )

        def fails():
            raise OSError("disk full")

        monkeypatch.setattr(cookies, "_login_lost_handler", fails)

        with ytdl_cookies() as cookie_opts:
            self._hand_back(
                cookie_opts, NETSCAPE + _line(".youtube.com", "SID", "fresh")
            )

        assert {(cookie.name, cookie.value) for cookie in store.jar} == {
            ("LOGIN_INFO", "v"),
            ("SID", "fresh"),
        }

    def test_renewal_told_before_the_next_one_asks(self, settings, monkeypatch):
        settings["cookies/browser_source"] = BrowserCookieSource(
            browser=FIREFOX, path="p", title="Firefox", sites=("youtube.com",)
        )
        monkeypatch.setattr(browser_cookies, "read_again", lambda source: None)
        monkeypatch.setattr(browser_cookies, "_lost_login_read_at", None)
        started = time.monotonic()

        with browser_cookies._read_lock:
            assert browser_cookies._read_again_on_lost_login()
            assert cookies.is_login_renewed_since(started)

    def test_store_not_written_keeps_playing(self, settings, monkeypatch):
        source = BrowserCookieSource(
            browser=FIREFOX, path="p", title="Firefox", sites=("youtube.com",)
        )

        def unwritable(source):
            raise OSError("read-only")

        monkeypatch.setattr(browser_cookies, "read_again", unwritable)

        assert not browser_cookies._read_again_quietly(source)

    def test_not_while_the_login_stays(self, settings, store, monkeypatch):
        store.save(_jar(_line(".youtube.com", "LOGIN_INFO")))
        calls = []
        monkeypatch.setattr(cookies, "_login_lost_handler", lambda: calls.append(1))

        with ytdl_cookies():
            pass

        assert calls == []

    def test_read_again_from_the_browser_once_a_minute(
        self, settings, store, monkeypatch
    ):
        settings["cookies/browser_source"] = BrowserCookieSource(
            browser=FIREFOX, path="p", title="Firefox", sites=("youtube.com",)
        )
        reads = []
        monkeypatch.setattr(browser_cookies, "read_again", reads.append)
        monkeypatch.setattr(browser_cookies, "_lost_login_read_at", None)

        assert browser_cookies._read_again_on_lost_login()
        # nothing new to try: the link failed with what the read gave
        assert not browser_cookies._read_again_on_lost_login()

        assert len(reads) == 1

    def test_a_read_for_another_reason_doesnt_count(self, settings, monkeypatch):
        """Read on start a moment ago, and the login lost since: what it gave
        is what failed."""

        source = BrowserCookieSource(
            browser=FIREFOX, path="p", title="Firefox", sites=("youtube.com",)
        )
        settings["cookies/browser_source"] = source
        reads = []
        monkeypatch.setattr(browser_cookies, "read_again", reads.append)
        monkeypatch.setattr(browser_cookies, "_lost_login_read_at", None)
        browser_cookies.note_read(source)

        assert browser_cookies._read_again_on_lost_login()
        assert reads == [source]

    def test_nothing_to_read_without_a_source(self, settings, monkeypatch):
        monkeypatch.setattr(browser_cookies, "_lost_login_read_at", None)

        assert not browser_cookies._read_again_on_lost_login()

    def test_nothing_to_read_where_the_browser_gives_no_youtube(
        self, settings, monkeypatch
    ):
        settings["cookies/browser_source"] = BrowserCookieSource(
            browser=FIREFOX, path="p", title="Firefox", sites=("x.com",)
        )
        reads = []
        monkeypatch.setattr(browser_cookies, "read_again", reads.append)
        monkeypatch.setattr(browser_cookies, "_lost_login_read_at", None)

        assert not browser_cookies._read_again_on_lost_login()
        assert reads == []

    def test_failed_read_keeps_the_jar(self, settings, monkeypatch):
        settings["cookies/browser_source"] = BrowserCookieSource(
            browser=FIREFOX, path="p", title="Firefox", sites=("youtube.com",)
        )
        monkeypatch.setattr(browser_cookies, "_lost_login_read_at", None)

        def fails(source):
            raise BrowserCookiesError("closed")

        monkeypatch.setattr(browser_cookies, "read_again", fails)

        assert not browser_cookies._read_again_on_lost_login()


class TestReadOnStart:
    def test_links_wait_from_before_the_thread_runs(self, settings, monkeypatch):
        settings["cookies/browser_source"] = BrowserCookieSource(
            browser=FIREFOX, path="p", title="Firefox", sites=("youtube.com",)
        )
        started = []
        monkeypatch.setattr(
            browser_cookies.threading,
            "Thread",
            lambda target, **kwargs: types.SimpleNamespace(
                start=lambda: started.append(target)
            ),
        )
        monkeypatch.setattr(browser_cookies, "_read_again_quietly", lambda s: True)

        browser_cookies.read_again_on_start()

        assert not cookies._reads_done.is_set()

        (work,) = started
        work()

        assert cookies._reads_done.is_set()


class TestReadAgain:
    def test_only_the_sources_sites_go_in(self, tmp_path, store):
        profile = _firefox_profile(
            tmp_path / "p",
            [(".youtube.com", "SID", "new"), (".bank.com", "s", "secret")],
        )
        store.save(_jar(_line(".x.com", "auth")))
        source = BrowserCookieSource(
            browser=FIREFOX, path=str(profile), title="Firefox", sites=("youtube.com",)
        )

        assert len(browser_cookies.read_again(source)) == 1

        assert _names(store.jar) == {
            (".youtube.com", "SID"),
            (".x.com", "auth"),
        }

    def test_on_start_links_wait_for_it(self, settings, store, monkeypatch):
        settings["cookies/browser_source"] = BrowserCookieSource(
            browser=FIREFOX, path="p", title="Firefox", sites=("youtube.com",)
        )

        def slow(source):
            time.sleep(0.2)
            store.save(_jar(_line(".youtube.com", "SID")))

        monkeypatch.setattr(browser_cookies, "read_again", slow)

        browser_cookies.read_again_on_start()

        with ytdl_cookies() as cookie_opts:
            assert "SID" in cookie_opts["cookiefile"].getvalue()

    def test_not_on_start_when_cookies_are_off(self, settings, monkeypatch):
        settings["cookies/enabled"] = False
        settings["cookies/browser_source"] = BrowserCookieSource(
            browser=FIREFOX, path="p", title="Firefox", sites=("youtube.com",)
        )
        monkeypatch.setattr(
            browser_cookies, "read_again", lambda source: pytest.fail("read")
        )

        browser_cookies.read_again_on_start()
