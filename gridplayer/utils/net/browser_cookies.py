"""Cookies taken from a browser's own profile, through yt-dlp's reader.

What comes out goes into the one jar of utils/net/cookies, never past it: the
resolvers, Streamlink and the proxy go on reading that, and only the sites
asked for are taken. A browser holds every login its user has.

Firefox and its forks are found by their profiles.ini, wherever they keep
it. Chromium browsers are left out on Windows: their cookies there are
locked to the browser itself (app-bound encryption, Chrome 127 and up),
and their file is locked while the browser runs. In the Flatpak and the
Snap, Firefox only: a Chromium browser's key is in a keyring the sandbox
doesn't reach. Nor another sandbox's Firefox: the Flatpak sees the Flatpak
Firefox once the user allows its folder (is_flatpak_firefox_allowed), the
Snap any Firefox once the user picks its folder through the desktop's
folder chooser (utils/system/portal_folder).

Cookies are credentials: nothing here logs a value, only counts, paths and
yt-dlp's own messages, which hold none either.
"""

import configparser
import contextlib
import json
import logging
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import time
from collections.abc import Generator, Iterable
from dataclasses import dataclass
from http.cookiejar import Cookie
from pathlib import Path
from typing import Any

from gridplayer.models.browser_cookie_source import BrowserCookieSource
from gridplayer.params import env
from gridplayer.settings import Settings
from gridplayer.utils.net import cookies
from gridplayer.utils.net.cookies import CookieJar, of_sites
from gridplayer.utils.off_thread import interface_first
from gridplayer.utils.qt import translate
from gridplayer.utils.system.host_env import yt_dlp_programs_in_host_environment

FIREFOX = "firefox"
SAFARI = "safari"
CHROMIUM = "chromium"

# what a profile folder of each holds
FIREFOX_COOKIES = "cookies.sqlite"
# where SQLite keeps what was written since the database last took it in
WAL_SUFFIX = "-wal"
CHROMIUM_COOKIES = ("Network/Cookies", "Cookies")
PROFILES_INI = "profiles.ini"
LOCAL_STATE = "Local State"

# the folders the Firefox family keeps profiles.ini in, by the name they
# go by; any other folder holding one is listed under its own name
FIREFOX_NAMES = {
    "firefox": "Firefox",
    "librewolf": "LibreWolf",
    "waterfox": "Waterfox",
    "floorp": "Floorp",
    "zen": "Zen",
    "r3dfox": "r3dfox",
    "mullvad-browser": "Mullvad Browser",
}

# the Flatpak Firefox's folder, which the Flatpak sees only once the user
# allows it, and where a Flatpak finds what it's allowed
FLATPAK_FIREFOX = "~/.var/app/org.mozilla.firefox"
FLATPAK_INFO = "/.flatpak-info"

# keep a profiles.ini and a cookies.sqlite, and are no browser
NOT_BROWSERS = {"thunderbird", "betterbird", "icedove", "seamonkey"}

# yt-dlp's name, the name shown, where each keeps its profiles on macOS
# (in Application Support) and on Linux (in ~/.config), and its Flatpak
BRAVE_DIR = "BraveSoftware/Brave-Browser"
CHROMIUM_BROWSERS = (
    ("chrome", "Chrome", "Google/Chrome", "google-chrome", "com.google.Chrome"),
    ("chromium", "Chromium", "Chromium", "chromium", "org.chromium.Chromium"),
    ("edge", "Edge", "Microsoft Edge", "microsoft-edge", "com.microsoft.Edge"),
    ("brave", "Brave", BRAVE_DIR, BRAVE_DIR, "com.brave.Browser"),
    ("opera", "Opera", "com.operasoftware.Opera", "opera", None),
    ("vivaldi", "Vivaldi", "Vivaldi", "vivaldi", "com.vivaldi.Vivaldi"),
    ("whale", "Whale", "Naver/Whale", "naver-whale", None),
)

# Opera keeps one profile, in the browser's folder itself
WITHOUT_PROFILES = {"opera"}

SAFARI_COOKIES = (
    "Library/Containers/com.apple.Safari/Data/Library/Cookies/Cookies.binarycookies",
    "Library/Cookies/Cookies.binarycookies",
)

# between the browser's name and the profile's in the list
TITLE_SEPARATOR = " · "

# a Firefox profile's folder: eight random characters, then its name
FIREFOX_PROFILE_DIR = re.compile(r"^[a-z0-9]{8}\.(.+)$")

# what yt-dlp says when a Chromium browser's cookies came out unreadable
UNDECRYPTED = re.compile(r"\((\d+) could not be decrypted\)")
NO_SQLITE = "without sqlite3 support"
LOCKED = "Could not copy Chrome cookie database"

# the Secret Service, which GNOME's keyring serves
SECRETS_BUS = "org.freedesktop.secrets"
SECRETS_PATH = "/org/freedesktop/secrets"
SECRETS_INTERFACE = "org.freedesktop.Secret"

# what our keyring lookup says on failing, as yt-dlp's own does
KEYRING_FAILED = "failed to read from keyring"
KEYCHAIN_FAILED = "failed to read from the keychain"

# macOS's keychain is asked through it
SECURITY_FRAMEWORK = "/System/Library/Frameworks/Security.framework/Security"

# what yt-dlp says when it couldn't get a Chromium browser's key: from the
# keyring (GNOME's through secretstorage, KWallet), macOS's keychain, or
# Windows' Local State
NO_KEY = (
    "secretstorage not available",
    KEYRING_FAILED,
    KEYCHAIN_FAILED,
    "kwallet-query command not found",
    "kwallet-query failed",
    "exception running kwallet-query",
    "find-generic-password failed",
    "exception running find-generic-password",
    "no key found",
)

# what yt-dlp says of a cookie the key it has doesn't open
WRONG_KEY = "Possibly the key is wrong"

# a session signed out for good is read again no more often than this
READ_AGAIN_AFTER_S = 60

# Firefox's database copied again while it changed under the copy, at most
COPY_TRIES = 3

_log = logging.getLogger(__name__)

# one read of the browser at a time
_read_lock = threading.RLock()
# when a lost login last had the browser read (time.monotonic)
_lost_login_read_at = None
# how the last read of the source went, this run, for the Cookies page
_outcome = None


class BrowserCookiesError(Exception):
    """The cookies couldn't be read, with why, to show as it is."""


@dataclass(frozen=True)
class LastRead:
    """When a profile was last read, and why it failed if it did.

    Kept for this run alone: each start reads the browser again anyway.
    """

    browser: str
    path: str
    # time.time()
    at: float
    error: str | None = None


@dataclass(frozen=True)
class BrowserProfile:
    """One profile of one browser, as the list shows it."""

    # yt-dlp's name of the browser
    browser: str
    # "Firefox · default-release", or "Firefox" where there is one profile
    title: str
    # the profile's folder (Safari: its cookie file)
    path: Path

    def source(self, sites: Iterable[str]) -> BrowserCookieSource:
        return BrowserCookieSource(
            browser=self.browser,
            path=str(self.path),
            title=self.title,
            sites=tuple(sites),
        )


def find_browsers() -> list[BrowserProfile]:
    """The browser profiles on this computer whose cookies can be read."""

    found = [*_firefox_profiles(), *_safari_profiles()]

    if is_chromium_readable():
        found.extend(_chromium_profiles())

    return found


def is_chromium_readable() -> bool:
    """Whether Chromium browsers are read here at all (see the module's
    docstring)."""

    return not env.IS_WINDOWS and not env.IS_FLATPAK and not env.IS_SNAP


def is_flatpak_firefox_allowed() -> bool:
    """Whether the user let the Flatpak see the Flatpak Firefox's folder
    (README: Firefox in the Flatpak and the Snap)."""

    info = configparser.ConfigParser(interpolation=None, strict=False)

    try:
        info.read(FLATPAK_INFO, encoding="utf-8")
    except (OSError, configparser.Error):
        return False

    allowed = info.get("Context", "filesystems", fallback="")

    for entry in allowed.split(";"):
        # as "~/.var/app/org.mozilla.firefox:ro", or a folder in it: "home"
        # and "host" leave ~/.var/app out
        folder = entry.split(":")[0].rstrip("/")

        if folder == FLATPAK_FIREFOX or folder.startswith(f"{FLATPAK_FIREFOX}/"):
            return True

    return False


def profile_in_folder(folder: Path) -> BrowserProfile | None:
    """A profile in a folder the user picked, by what's in it."""

    if (folder / FIREFOX_COOKIES).is_file():
        return BrowserProfile(FIREFOX, _firefox_title(folder), folder)

    # a portable Firefox's Data folder, or a folder of profiles
    inner = _newest(folder.glob(f"*/{FIREFOX_COOKIES}"))
    if inner is not None:
        return BrowserProfile(FIREFOX, _firefox_title(inner.parent), inner.parent)

    if is_chromium_readable() and _chromium_cookies(folder) is not None:
        browser, title = _chromium_browser_of(folder)
        return BrowserProfile(browser, f"{title}{TITLE_SEPARATOR}{folder.name}", folder)

    return None


def _chromium_browser_of(folder: Path) -> tuple[str, str]:
    """yt-dlp's name of the browser a profile is of, and the name shown, by
    the browser's folder above it: its key in the keyring is named after
    the browser, "Chrome Safe Storage" and the like."""

    path = f"/{folder.as_posix().lower()}/"

    for browser, title, macos_dir, linux_dir, flatpak in CHROMIUM_BROWSERS:
        dirs = (macos_dir, linux_dir, *((flatpak,) if flatpak else ()))
        if any(f"/{name.lower()}/" in path for name in dirs):
            return browser, title

    return CHROMIUM, "Chromium"


def _firefox_title(profile: Path) -> str:
    """As "Firefox · default-release": the browser by a folder above it,
    where there's one to tell (a folder given by the desktop's chooser,
    /run/user/UID/doc/ID/NAME, has none), and the profile's own name."""

    browser = next(
        (
            FIREFOX_NAMES[part.lstrip(".").lower()]
            for part in reversed(profile.parent.parts)
            if part.lstrip(".").lower() in FIREFOX_NAMES
        ),
        FIREFOX_NAMES[FIREFOX],
    )
    named = FIREFOX_PROFILE_DIR.match(profile.name)

    return f"{browser}{TITLE_SEPARATOR}{named.group(1) if named else profile.name}"


def read_cookies(browser: str, path: Path) -> CookieJar:
    """Every cookie of a profile, raising BrowserCookiesError if there's
    no reading them.

    Slow: a big profile takes a second or more, and macOS may ask the user
    for the keychain first. Not on the interface thread.
    """

    # yt-dlp's reader comes with yt-dlp, which takes a while to load
    from yt_dlp.cookies import extract_cookies_from_browser
    from yt_dlp.utils import DownloadError

    from gridplayer.utils.net.percent_re import untangle_percent_re

    # yt-dlp patches urllib3 as it is imported; see utils/net/percent_re.py
    untangle_percent_re()

    _ask_keyrings_our_way()

    # macOS hides it from an app without Full Disk Access, and yt-dlp takes
    # it for missing
    if browser == SAFARI:
        try:
            path.stat()
        except PermissionError as e:
            raise BrowserCookiesError(_no_access_text()) from e
        except OSError:
            pass

    logger = _Logger()

    try:
        with _with_recent_changes(browser, path) as readable:
            read = extract_cookies_from_browser(browser, str(readable), logger)
    except PermissionError as e:
        raise BrowserCookiesError(_no_access_text()) from e
    except FileNotFoundError as e:
        raise BrowserCookiesError(_not_found_text()) from e
    except DownloadError as e:
        if LOCKED in str(e):
            raise BrowserCookiesError(_locked_text()) from e
        raise BrowserCookiesError(failed_text(e)) from e
    except Exception as e:  # sqlite, a broken file: what it says is all there is
        raise BrowserCookiesError(failed_text(e)) from e

    if logger.has_said(NO_SQLITE):
        raise BrowserCookiesError(failed_text(NO_SQLITE))

    jar = CookieJar()

    for cookie in read:
        jar.set_cookie(_tidied(cookie))

    undecrypted = logger.undecrypted

    if undecrypted:
        _log.warning(f"{undecrypted} cookie(s) of the browser could not be decrypted")

    # Without the key yt-dlp goes on with an empty one: the cookies that
    # needed it come out blank or are left out, and a site's login would go
    # from the store. Better none taken. It asks for the key only once a
    # cookie needs one, so a key not found always cost some. One cookie the
    # key doesn't open leaves the rest; most of them, and the key is wrong.
    is_key_missing = any(logger.has_said(text) for text in NO_KEY)
    is_key_wrong = logger.has_said(WRONG_KEY) and undecrypted >= len(jar)

    if is_key_missing or is_key_wrong or (undecrypted and not len(jar)):
        raise BrowserCookiesError(_locked_away_text())

    _log.debug(f"Read {len(jar)} cookie(s) from the browser")

    return jar


@contextlib.contextmanager
def _with_recent_changes(browser: str, path: Path) -> Generator[Path]:
    """The profile to read, with what Firefox wrote last taken in.

    Firefox keeps a cookie database in WAL mode: what it set lately is in
    cookies.sqlite-wal until it folds that into the database, at quiet
    times and as it closes. yt-dlp copies the database alone, so a profile
    read while Firefox runs gives its cookies as they were then, YouTube's
    rotated ones the last to show. Copied here with its WAL and folded in,
    in a folder only the user can read, gone once read.
    """

    database = path / FIREFOX_COOKIES
    wal = path / f"{FIREFOX_COOKIES}{WAL_SUFFIX}"

    if browser != FIREFOX or not database.is_file() or not wal.is_file():
        yield path
        return

    with tempfile.TemporaryDirectory(prefix="gridplayer-cookies-") as folder:
        copy = Path(folder) / FIREFOX_COOKIES

        try:
            _copy_with_wal(database, wal, copy)
            _fold_in_wal(copy)
        except (OSError, sqlite3.Error) as e:
            # as yt-dlp would have read it: without the last changes
            _log.debug(f"Could not take in the recent cookie changes: {e}")
            yield path
            return

        yield Path(folder)


def _copy_with_wal(database: Path, wal: Path, copy: Path) -> None:
    """The database and its WAL as of one moment.

    Firefox folds the WAL into the database now and then and starts it
    anew: the WAL of after it on the database of before would fold into
    a database missing what went in. A fold writes the database, so a
    copy is taken again while the database changed under it.
    """

    for _ in range(COPY_TRIES):
        before = _stamp(database)

        shutil.copyfile(database, copy)
        shutil.copyfile(wal, Path(f"{copy}{WAL_SUFFIX}"))

        if _stamp(database) == before:
            return

    raise OSError("the database kept changing while copied")


def _stamp(path: Path) -> tuple[int, int]:
    stat = path.stat()

    return stat.st_mtime_ns, stat.st_size


def _fold_in_wal(database: Path) -> None:
    connection = sqlite3.connect(database)

    try:
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        connection.execute("PRAGMA journal_mode=DELETE")
    finally:
        connection.close()


def _ask_keyrings_our_way() -> None:
    """Have yt-dlp get the browser's key from GNOME's keyring and macOS's
    keychain our way.

    GNOME: its own walks the keyring's items in turn and fails on the first
    one listed that isn't there. Chrome makes and deletes an item of its own
    as it starts, to see the keyring works, and gnome-keyring 46 (Ubuntu
    24.04) goes on listing it: every read failed or worked by the order the
    items came in. Ours also needs no secretstorage, and so no cryptography.

    macOS: its own runs the `security` tool, which macOS names in its
    prompt, and which "Always Allow" lets read the browser's key from then
    on, for any program that runs it. Ours asks from GridPlayer itself.

    KWallet: its own runs the system's dbus-send and kwallet-query, which
    in the AppImage get its libraries: an older libdbus, which dbus-send
    refuses to load. They get the system's environment (utils/system/host_env).
    """

    import yt_dlp.cookies

    # ours in the place of its own
    yt_dlp.cookies._get_gnome_keyring_password = _gnome_keyring_password  # ty: ignore[invalid-assignment]
    yt_dlp.cookies._get_mac_keyring_password = _keychain_password  # ty: ignore[invalid-assignment]

    yt_dlp_programs_in_host_environment()


def _keychain_password(browser_keyring_name: str, logger: Any) -> bytes | None:
    """The browser's key out of the user's keychain, None where there's
    none to be had (refused, or no such item): as yt-dlp's own, what it says
    then is what read_cookies knows the failure by (NO_KEY).

    macOS may ask the user first, and this waits for their answer.
    """

    try:
        key = _generic_password(
            service=f"{browser_keyring_name} Safe Storage",
            account=browser_keyring_name,
        )
    except Exception as e:  # no Security framework: not macOS
        _log.debug(f"Could not ask the keychain: {e}")
        key = None

    if key is None:
        logger.warning(KEYCHAIN_FAILED)

    return key


def _generic_password(service: str, account: str) -> bytes | None:
    """A password item's secret, through the Security framework; None if
    the keychain wouldn't give it."""

    import ctypes

    security = ctypes.cdll.LoadLibrary(SECURITY_FRAMEWORK)

    find = security.SecKeychainFindGenericPassword
    find.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_char_p,
        ctypes.c_uint32,
        ctypes.c_char_p,
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_void_p,
    ]
    find.restype = ctypes.c_int32

    free = security.SecKeychainItemFreeContent
    free.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    free.restype = ctypes.c_int32

    service_name = service.encode()
    account_name = account.encode()
    length = ctypes.c_uint32()
    data = ctypes.c_void_p()

    status = find(
        None,
        len(service_name),
        service_name,
        len(account_name),
        account_name,
        ctypes.byref(length),
        ctypes.byref(data),
        None,
    )

    if status != 0:
        # -128 refused, -25293 the wrong password, -25300 no such item
        _log.debug(f"The keychain wouldn't give the key: {status}")
        return None

    try:
        return ctypes.string_at(data, length.value)
    finally:
        free(None, data)


def _gnome_keyring_password(browser_keyring_name: str, logger: Any) -> bytes:
    """The browser's key out of the default keyring, over D-Bus, b"" where
    there's none to be had: as yt-dlp's own, what it says then is what
    read_cookies knows the failure by (NO_KEY)."""

    try:
        key = _secret_labelled(f"{browser_keyring_name} Safe Storage")
    except Exception as e:  # no session bus, no keyring, jeepney missing
        _log.debug(f"Could not ask the keyring: {e}")
        key = None

    if key is None:
        logger.error(KEYRING_FAILED)
        return b""

    return key


def _secret_labelled(label: str) -> bytes | None:
    """The secret of the default keyring's item with this label, through
    the Secret Service; None where it's locked or not there.

    A plain session, as secret-tool's: the secret comes over the user's own
    session bus.
    """

    from jeepney import DBusAddress, Properties, new_method_call
    from jeepney.io.blocking import open_dbus_connection
    from jeepney.wrappers import DBusErrorResponse, unwrap_msg

    with open_dbus_connection(bus="SESSION") as connection:

        def ask(message: Any) -> Any:
            return unwrap_msg(connection.send_and_get_reply(message))

        service = DBusAddress(
            SECRETS_PATH, bus_name=SECRETS_BUS, interface=f"{SECRETS_INTERFACE}.Service"
        )

        _output, session = ask(
            new_method_call(service, "OpenSession", "sv", ("plain", ("s", "")))
        )
        (collection_path,) = ask(
            new_method_call(service, "ReadAlias", "s", ("default",))
        )

        if collection_path == "/":
            return None

        collection = DBusAddress(
            collection_path,
            bus_name=SECRETS_BUS,
            interface=f"{SECRETS_INTERFACE}.Collection",
        )
        ((_signature, item_paths),) = ask(Properties(collection).get("Items"))

        for path in item_paths:
            item = DBusAddress(
                path, bus_name=SECRETS_BUS, interface=f"{SECRETS_INTERFACE}.Item"
            )

            try:
                ((_signature, item_label),) = ask(Properties(item).get("Label"))
            except DBusErrorResponse:
                # listed, and gone
                continue

            if item_label != label:
                continue

            try:
                ((_session, _parameters, value, _content_type),) = ask(
                    new_method_call(item, "GetSecret", "o", (session,))
                )
            except DBusErrorResponse as e:
                _log.debug(f"The keyring wouldn't give the key: {e}")
                return None

            return bytes(value)

    return None


def read_again(source: BrowserCookieSource) -> CookieJar:
    """Take the source's sites from the browser again, into the store, in
    place of what it held for them. Returns the cookies it took. Raises
    BrowserCookiesError."""

    with _read_lock:
        try:
            jar = of_sites(
                read_cookies(source.browser, Path(source.path)), source.sites
            )
        except BrowserCookiesError as e:
            note_read(source, str(e))
            raise

        cookies.cookie_store().replace_sites(jar, source.sites)

        note_read(source)

    _log.info(f"Took {len(jar)} cookie(s) from {source.title} again")

    return jar


def note_read(source: BrowserCookieSource, error: str | None = None) -> None:
    """The source's browser was read just now, and failed if error says
    why."""

    global _outcome

    _outcome = LastRead(source.browser, source.path, time.time(), error)


def last_read(source: BrowserCookieSource) -> LastRead | None:
    """How the source's browser was last read this run, if it was."""

    outcome = _outcome

    if outcome is None or (outcome.browser, outcome.path) != (
        source.browser,
        source.path,
    ):
        return None

    return outcome


def read_again_on_start() -> None:
    """Take the cookies from the browser again as the app starts, in the
    background. Links opened meanwhile wait for it, a few seconds at most
    (see cookies.held_for_reading)."""

    source = _source()

    if source is None:
        return

    # held before the thread starts: a link opened at once waits too
    held = contextlib.ExitStack()
    held.enter_context(cookies.held_for_reading())

    def work() -> None:
        with held, interface_first():
            _read_again_quietly(source)

    threading.Thread(target=work, name="browser cookies", daemon=True).start()


def _read_again_on_lost_login() -> bool:
    """YouTube's login went from the cookies: the browser rotated them.

    Read them again, once a minute at most, so a session signed out for
    good doesn't read the browser for every video. Whether there are
    fresh ones to try: only when read just now, as a link that failed
    since the last read failed with what it gave.
    """

    global _lost_login_read_at

    source = _source()

    # YouTube's login comes from somewhere else: the browser has none of it
    if source is None or cookies.YOUTUBE_SITE not in source.sites:
        return False

    with _read_lock:
        now = time.monotonic()

        if (
            _lost_login_read_at is not None
            and now - _lost_login_read_at < READ_AGAIN_AFTER_S
        ):
            return False

        _lost_login_read_at = now

        is_read = _read_again_quietly(source)

        # before the next one waiting here asks whether it was
        if is_read:
            cookies.note_login_renewed()

        return is_read


def _read_again_quietly(source: BrowserCookieSource) -> bool:
    try:
        read_again(source)
    except BrowserCookiesError as e:
        # the jar stays as it was; nothing to ask the user while they watch
        _log.warning(f"Could not take the cookies from {source.title} again: {e}")
        return False
    except Exception:
        # the store not written, as a full disk: what plays goes on
        _log.exception(f"Could not keep the cookies from {source.title}")
        return False

    return True


def _source() -> BrowserCookieSource | None:
    if not Settings().get("cookies/enabled"):
        return None

    source = Settings().get("cookies/browser_source")

    return source if source.is_set else None


cookies.on_login_lost(_read_again_on_lost_login)


class _Logger:
    """What yt-dlp says while reading, kept to look at and logged at debug.

    None of it is a cookie: paths, counts and why a cookie couldn't be read.
    """

    def __init__(self) -> None:
        self._said = []

    @property
    def undecrypted(self) -> int:
        for message in self._said:
            found = UNDECRYPTED.search(message)
            if found:
                return int(found.group(1))

        return 0

    def has_said(self, text: str) -> bool:
        return any(text in message for message in self._said)

    def debug(self, message: str) -> None:
        _log.debug(message)

    def info(self, message: str) -> None:
        self._keep(message)

    def warning(self, message: str, only_once: bool = False) -> None:
        self._keep(message)

    def error(self, message: str, *, is_error: bool = True) -> None:
        self._keep(message)

    def stdout(self, message: str) -> None:
        _log.debug(message)

    def stderr(self, message: str) -> None:
        _log.debug(message)

    def _keep(self, message: str) -> None:
        self._said.append(message)
        _log.debug(message)


def _tidied(cookie: Cookie) -> Cookie:
    """A cookie as the jar keeps it: a whole second for its expiry (Firefox
    gives a fraction now), none for a session cookie."""

    cookie.expires = int(cookie.expires) if cookie.expires else None
    cookie.discard = cookie.expires is None

    return cookie


def _firefox_profiles() -> list[BrowserProfile]:
    found = []

    for root in _firefox_roots():
        name = root.name.lstrip(".").lower()

        if name in NOT_BROWSERS:
            continue

        title = FIREFOX_NAMES.get(name, root.name.lstrip(".")) + _packaged_as(root)
        found.extend(_titled(FIREFOX, title, _firefox_root_profiles(root)))

    return found


def _firefox_roots() -> list[Path]:
    """The folders holding a profiles.ini, one or two below where apps keep
    their data."""

    roots = []

    for base in _app_data_dirs():
        for folder in _subfolders(base):
            for candidate in (folder, *_subfolders(folder)):
                if (candidate / PROFILES_INI).is_file() and candidate not in roots:
                    roots.append(candidate)

    return roots


def _firefox_root_profiles(root: Path) -> list[tuple[str, Path]]:
    """A profiles.ini's profiles that have cookies, the one in use first."""

    ini = configparser.ConfigParser(interpolation=None, strict=False)

    try:
        ini.read(root / PROFILES_INI, encoding="utf-8")
    except (OSError, configparser.Error) as e:
        _log.debug(f"Could not read {root / PROFILES_INI}: {e}")
        return []

    # what each install opens with; the older Default=1 stands in without
    in_use = {
        ini[section].get("default")
        for section in ini.sections()
        if section.startswith("Install")
    }

    profiles = []

    for section in ini.sections():
        if not section.startswith("Profile"):
            continue

        entry = ini[section]
        path = entry.get("path")

        if not path:
            continue

        is_relative = entry.get("isrelative", "1") == "1"
        folder = root / path if is_relative else Path(path)

        if not (folder / FIREFOX_COOKIES).is_file():
            continue

        is_in_use = path in in_use or (not in_use and entry.get("default") == "1")
        profiles.append((not is_in_use, entry.get("name") or folder.name, folder))

    return [(name, folder) for _, name, folder in sorted(profiles)]


def _chromium_profiles() -> list[BrowserProfile]:
    found = []

    for browser, title, folder in _chromium_dirs():
        if browser in WITHOUT_PROFILES:
            if _chromium_cookies(folder) is not None:
                found.append(BrowserProfile(browser, title, folder))
            continue

        found.extend(_titled(browser, title, _chromium_dir_profiles(folder)))

    return found


def _chromium_dirs() -> list[tuple[str, str, Path]]:
    home = _home()
    dirs = []

    for browser, title, macos_dir, linux_dir, flatpak in CHROMIUM_BROWSERS:
        if env.IS_MACOS:
            dirs.append(
                (browser, title, home / "Library/Application Support" / macos_dir)
            )
            continue

        dirs.append((browser, title, _config_home() / linux_dir))

        if flatpak:
            flatpak_dir = home / ".var/app" / flatpak / "config" / linux_dir
            dirs.append((browser, f"{title} (Flatpak)", flatpak_dir))

    if env.IS_LINUX:
        dirs.append(
            (CHROMIUM, "Chromium (Snap)", home / "snap/chromium/common/chromium")
        )

    return [entry for entry in dirs if entry[2].is_dir()]


def _chromium_dir_profiles(folder: Path) -> list[tuple[str, Path]]:
    """A Chromium browser's profiles that have cookies, the last used first,
    by the names the browser shows."""

    try:
        state = json.loads((folder / LOCAL_STATE).read_text(encoding="utf-8"))
        profile_state = state.get("profile", {})
        names = profile_state.get("info_cache", {})
        last_used = profile_state.get("last_used")
    except (OSError, ValueError, AttributeError):
        names, last_used = {}, None

    if not isinstance(names, dict) or not names:
        names = {"Default": {}}

    profiles = []

    for profile_dir, info in names.items():
        profile_folder = folder / profile_dir

        if _chromium_cookies(profile_folder) is None:
            continue

        name = info.get("name") if isinstance(info, dict) else None
        profiles.append((profile_dir != last_used, name or profile_dir, profile_folder))

    return [(name, path) for _, name, path in sorted(profiles)]


def _chromium_cookies(folder: Path) -> Path | None:
    for name in CHROMIUM_COOKIES:
        if (folder / name).is_file():
            return folder / name

    return None


def _safari_profiles() -> list[BrowserProfile]:
    if not env.IS_MACOS:
        return []

    home = _home()

    for path in SAFARI_COOKIES:
        try:
            if (home / path).is_file():
                return [BrowserProfile(SAFARI, "Safari", home / path)]
        except OSError:
            continue

    # macOS hides it from an app without Full Disk Access; it's there all
    # the same, and reading it says what to do
    return [BrowserProfile(SAFARI, "Safari", home / SAFARI_COOKIES[0])]


def _titled(
    browser: str, title: str, profiles: list[tuple[str, Path]]
) -> list[BrowserProfile]:
    if len(profiles) == 1:
        return [BrowserProfile(browser, title, profiles[0][1])]

    return [
        BrowserProfile(browser, f"{title}{TITLE_SEPARATOR}{name}", path)
        for name, path in profiles
    ]


def _app_data_dirs() -> list[Path]:
    """Where apps keep their data, for the Firefox family to be found in."""

    if env.IS_WINDOWS:
        dirs = [Path(os.environ.get("APPDATA", ""))]
        local = os.environ.get("LOCALAPPDATA")
        if local:
            # Firefox from the Microsoft Store
            dirs.extend(
                Path(local, "Packages").glob("Mozilla.Firefox_*/LocalCache/Roaming")
            )
        return [path for path in dirs if str(path) not in {"", "."}]

    home = _home()

    if env.IS_MACOS:
        return [home / "Library/Application Support"]

    flatpaks = _subfolders(home / ".var/app")

    return [
        home,
        _config_home(),
        *flatpaks,
        *(folder / "config" for folder in flatpaks),
        *(folder / "common" for folder in _subfolders(home / "snap")),
    ]


def _packaged_as(root: Path) -> str:
    parts = root.parts

    if ".var" in parts:
        return " (Flatpak)"

    if "snap" in parts:
        return " (Snap)"

    if any(part.startswith("Mozilla.Firefox_") for part in parts):
        return " (Store)"

    return ""


def _home() -> Path:
    # the Snap's HOME is a folder of its own; the user's is beside it
    return Path(os.environ.get("SNAP_REAL_HOME") or Path.home())


def _config_home() -> Path:
    # in a sandbox it's the sandbox's own; the browsers keep theirs in the
    # user's
    if not env.IS_SNAP and not env.IS_FLATPAK and os.environ.get("XDG_CONFIG_HOME"):
        return Path(os.environ["XDG_CONFIG_HOME"])

    return _home() / ".config"


def _subfolders(folder: Path) -> list[Path]:
    try:
        with os.scandir(folder) as entries:
            return [Path(entry.path) for entry in entries if _is_dir(entry)]
    except OSError:
        return []


def _is_dir(entry: os.DirEntry[str]) -> bool:
    try:
        return entry.is_dir(follow_symlinks=False)
    except OSError:
        return False


def _newest(paths: Iterable[Path]) -> Path | None:
    stamped = []

    for path in paths:
        try:
            stamped.append((path.stat().st_mtime, path))
        except OSError:
            continue

    return max(stamped)[1] if stamped else None


def _no_access_text() -> str:
    if env.IS_MACOS:
        return translate(
            "SettingsDialog - Cookies",
            "macOS keeps these cookies private. Allow GridPlayer under Full"
            " Disk Access in System Settings, in Privacy & Security.",
        )

    return translate(
        "SettingsDialog - Cookies",
        "The browser's cookies can't be opened. Close the browser and try again.",
    )


def _locked_text() -> str:
    return translate(
        "SettingsDialog - Cookies",
        "The browser is open, so its cookies can't be read. Close it and try again.",
    )


def _not_found_text() -> str:
    return translate("SettingsDialog - Cookies", "There are no cookies in this folder.")


def _locked_away_text() -> str:
    if env.IS_MACOS:
        return translate(
            "SettingsDialog - Cookies",
            "The browser's cookies are locked. Allow it when macOS asks for the"
            " keychain, then try again.",
        )

    return translate(
        "SettingsDialog - Cookies",
        "The browser's cookies are locked in your desktop's keyring. Unlock it"
        " and try again.",
    )


def failed_text(error: object) -> str:
    #: ERROR is the reason, in English, as "database disk image is malformed"
    return translate(
        "SettingsDialog - Cookies", "Couldn't read the browser's cookies: {ERROR}"
    ).format(ERROR=error)
