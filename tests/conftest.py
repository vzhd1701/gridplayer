import os
import sys
import tempfile
import time
import traceback
from pathlib import Path
from threading import Thread

import pytest
from PyQt6.QtCore import QEvent, QLocale, QSettings, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QWidget

from gridplayer.params import app_dir, theme
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.utils import cache, plugin_guard
from gridplayer.utils.net import cookies
from tests.support.blocks import block_context, dummy_frame
from tests.support.net import COOKIE_LIFETIME_SEC, LOGIN_NAME, LOGIN_VALUE

# Draw nowhere. A widget a test shows is a real window on this desktop
# otherwise, and since the application is held open for the whole run,
# one shown and not closed sits there blank until the run ends -- it is
# never painted, because a test does not spin an event loop for it.
#
# Set to windows, cocoa or xcb to watch a test draw.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# Talk to no desktop either. On Linux the dark mode check asks the desktop
# portal over the session bus, and where there is a bus with no portal
# answering on it (a login over ssh) every ask waits out the 25 second
# D-Bus timeout, twice. A bus that is not there is given up on at once.
os.environ["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=/nonexistent/gridplayer-tests"


# the settings, the log and whatever else a test lets the app save: a folder of
# this process's own, never the one of the person running the tests, nor of
# another worker of a parallel run
_data_dir = tempfile.TemporaryDirectory(
    prefix="gridplayer-tests-", ignore_cleanup_errors=True
)


def pytest_configure():
    os.environ[app_dir.ENV_USER_DATA_DIR] = _data_dir.name


# files named on the command line that are run without workers: these take
# longer to start than a few files do to run
FEW_FILES = 3


def pytest_xdist_auto_num_workers(config):
    """How many workers `-n auto` is, None for one a core. None are started for
    the real app's scenarios, which go by the time things take: CI's machines are
    slow as it is, and `just test-real-app` says how many itself."""

    if config.option.markexpr == "real_app":
        return 0

    named = {Path(arg.partition("::")[0]) for arg in config.args}
    if len(named) <= FEW_FILES and all(path.suffix == ".py" for path in named):
        return 0

    return None


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_teardown():
    """What a test left posted, a queued signal for one, sent before any of its
    fixtures is undone, so that it meets what the test patched.

    No event loop is run to send it. Left to pile up over the tests, it is gone
    through again for each widget deleted, and a window that goes in 15 ms takes
    half a second."""

    QApplication.sendPostedEvents()


def pytest_sessionstart():
    """The app's own plugins are there, as in the app: before any test is
    collected, as some are made from what there is."""

    from gridplayer.main.init_plugins import offer_plugins
    from gridplayer.plugin_api import load
    from gridplayer.plugins import BUNDLED

    offer_plugins(BUNDLED)
    for module in BUNDLED:
        assert load(module), plugin_guard.failures.take()[0].error


@pytest.fixture(scope="session", autouse=True)
def _qapp_session():
    """One QApplication, there for the whole run: no test makes its own.

    Destroying a QApplication destroys every QObject alive at the time,
    and the settings singleton keeps a QSettings among them.
    """

    app = QApplication.instance() or QApplication([])

    # Numbers as the tests write them (1,200), whatever the machine's
    # language is. Qt 6's C locale, which a container or CI runner often
    # has, writes them without the comma.
    QLocale.setDefault(QLocale("en_US"))

    return app


@pytest.fixture(autouse=True)
def _no_error_in_qt(_no_plugin_failed):
    """What a slot or an event handler raises, Qt having called it, fails the
    test it was in. PyQt ends the whole process over one otherwise, on Windows
    without a word of what it was.

    Round the fixtures that put things back, and not by monkeypatch, which is
    undone before them: they set off handlers too. What a plugin raises there
    is looked for after this."""

    raised = []

    def _keep(kind, error, trace):
        raised.append("".join(traceback.format_exception(kind, error, trace)))

    kept, sys.excepthook = sys.excepthook, _keep

    yield

    sys.excepthook = kept

    assert not raised, "raised in a slot or an event handler:\n" + "\n".join(raised)


@pytest.fixture(autouse=True)
def _app_as_it_was(_qapp_session, _no_error_in_qt):
    """What a test changes of the one application put back after it: the theme,
    the names, and the keys and buttons QTest left held. The tests after it
    would go by them, each differently by which ran before."""

    app = _qapp_session
    sheet, palette, style = app.styleSheet(), app.palette(), app.style().name()
    icons, icon_paths = QIcon.themeName(), QIcon.themeSearchPaths()
    scheme, is_styled = list(theme._told_scheme), theme._dialog_button_style_installed
    names = app.applicationName(), app.organizationName()

    yield

    # again, for what went to deleteLater() since (see _windows_deleted)
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    if theme._dialog_button_style_installed != is_styled:
        theme._dialog_button_style_installed = is_styled
        app.setStyleSheet("")
        app.setStyle(style)
    # each only where it was changed: it goes round every widget there is
    if app.styleSheet() != sheet:
        app.setStyleSheet(sheet)
    if app.palette() != palette:
        app.setPalette(palette)
    if theme._told_scheme != scheme:
        theme._told_scheme[:] = scheme
        app.styleHints().unsetColorScheme()
    if QIcon.themeSearchPaths() != icon_paths:
        QIcon.setThemeSearchPaths(icon_paths)
    if QIcon.themeName() != icons:
        QIcon.setThemeName(icons)
    app.setApplicationName(names[0])
    app.setOrganizationName(names[1])
    _let_go_of_input()


@pytest.fixture(autouse=True)
def _windows_deleted(_app_as_it_was, monkeypatch, mocker):
    """What a test gave to deleteLater() deleted after it. With no event loop
    run nothing else does it, processEvents() neither, and a window living on
    takes part in the tests after it: each theme change is a restyle of it.

    Before monkeypatch's and mocker's patches are undone, for what goes on in
    it; a fixture of the test's own is undone by then."""

    yield

    # what the test's fixtures posted as they ended (see pytest_runtest_teardown)
    QApplication.sendPostedEvents()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture
def delete_after(_windows_deleted):
    """`window = delete_after(SettingsDialog(None))`: it, and what is in it,
    deleted once the test is done."""

    windows = []

    def _delete_after(window):
        windows.append(window)
        return window

    yield _delete_after

    for window in windows:
        window.deleteLater()


@pytest.fixture
def settings():
    """The settings, for a test to set: nothing is set in them yet (see
    _settings_of_its_own)."""

    return Settings()


@pytest.fixture
def make_settings_dialog(_no_real_cookies, delete_after, monkeypatch):
    """Makes the Settings window, once a test has set what it wants: they are
    read as it is made. Saved, it saves the cookies too, in a jar of the
    test's own."""

    from gridplayer.dialogs import settings as settings_dialog

    monkeypatch.setattr(settings_dialog, "cookie_store", lambda: _no_real_cookies)

    made = []

    def _make():
        made.append(delete_after(settings_dialog.SettingsDialog(None)))
        return made[-1]

    yield _make

    for dialog in made:
        dialog.close()


@pytest.fixture
def tray_there(monkeypatch):
    """A system with a tray, and nothing against hiding to it."""

    from gridplayer.params.settings_fields import general

    monkeypatch.setattr(
        general.QSystemTrayIcon, "isSystemTrayAvailable", staticmethod(lambda: True)
    )
    monkeypatch.setattr(general, "taskbar_hiding_blocker", lambda: None)


def _let_go_of_input():
    """Qt goes by the last event for what is held, a QTest one as well."""

    is_key_held = QApplication.keyboardModifiers() != Qt.KeyboardModifier.NoModifier
    held = [
        button
        for button in (
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.RightButton,
            Qt.MouseButton.MiddleButton,
        )
        if QApplication.mouseButtons() & button
    ]
    if not is_key_held and not held:
        return

    nowhere = QWidget()
    for button in held:
        QTest.mouseRelease(nowhere, button)
    if is_key_held:
        QTest.keyRelease(nowhere, Qt.Key.Key_Shift)


@pytest.fixture(autouse=True)
def _settings_of_its_own(tmp_path):
    """Nothing set in the settings as a test starts, and what it sets, or
    holds, is gone after it."""

    settings = Settings()
    kept = settings.settings
    settings.settings = QSettings(
        str(tmp_path / "own-settings.ini"), QSettings.Format.IniFormat
    )

    yield

    settings.settings = kept
    settings._held = None


@pytest.fixture(autouse=True)
def _clear_playlist_settings(_settings_of_its_own):
    # nor told to the managers of the test before, gone by now
    PlaylistSettings().listen([])
    PlaylistSettings().clear()
    yield
    PlaylistSettings().listen([])
    PlaylistSettings().clear()


@pytest.fixture(autouse=True)
def _no_plugin_failed():
    """What a plugin raises goes no further than its guard, not even here."""

    yield

    assert [guard.error for guard in plugin_guard.failures.take()] == []


@pytest.fixture(autouse=True)
def _no_wrong_step(monkeypatch):
    """A cell gone where it can't from where it was: the app only logs it."""

    from gridplayer.widgets.video_block import VideoBlock

    wrong = []
    monkeypatch.setattr(
        VideoBlock,
        "_tell_wrong_step",
        lambda _block, before, phase: wrong.append(f"{before.name} to {phase.name}"),
    )

    yield

    assert wrong == []


@pytest.fixture(autouse=True)
def _no_real_cookies(tmp_path, monkeypatch):
    """Keep every test away from the jar the user actually has.

    The resolvers ask the store whether a URL needs a cookie before they
    decide who fetches it, and the store answers out of the app data
    directory unless it is pointed somewhere else. A test that found a
    login there would resolve differently on the machine that has one.
    """

    store = cookies.CookieStore(tmp_path / "cookies.txt")

    monkeypatch.setattr(cookies, "cookie_store", lambda: store)

    return store


@pytest.fixture(autouse=True)
def _no_real_ytdlp_downloads(tmp_path, monkeypatch):
    """And away from the yt-dlp the user had GridPlayer download: the
    Settings dialog and the Checkup ask which one is in use."""

    from gridplayer.utils.ytdlp import ytdlp_update

    root = tmp_path / "yt-dlp"

    monkeypatch.setattr(ytdlp_update, "root_dir", lambda: root)

    return root


@pytest.fixture(autouse=True)
def _no_real_cache(tmp_path, monkeypatch):
    """And away from the cache the user has: the Settings dialog measures
    it as it opens, and its Clear button empties it."""

    root = tmp_path / "cache"

    monkeypatch.setattr(cache, "cache_root", lambda: root)

    return root


# how often a serving thread looks up to see whether it has been asked
# to stop. Shutting one down waits for it to notice, so this is what a
# test pays to put its server away, and the default of half a second is
# most of what a suite of them costs.
SHUTDOWN_POLL_SEC = 0.01


@pytest.fixture
def serving():
    """Run servers on their own threads for the length of a test.

    Every proxy test needs at least two of them up at once, and a test
    that leaves one running leaks a thread into the next.
    """

    running = []

    def _serve(server):
        thread = Thread(
            target=server.serve_forever,
            kwargs={"poll_interval": SHUTDOWN_POLL_SEC},
            daemon=True,
        )
        thread.start()

        running.append((server, thread))

        return server

    yield _serve

    for server, thread in running:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.fixture
def local_login(_no_real_cookies, settings):
    """A stored login for 127.0.0.1, where the test hosts live, sent and never
    updated."""

    settings.set("cookies/enabled", True)
    settings.set("cookies/allow_update", False)

    expires = int(time.time()) + COOKIE_LIFETIME_SEC

    _no_real_cookies.save(
        cookies.parse_cookies(
            "# Netscape HTTP Cookie File\n"
            f"127.0.0.1\tFALSE\t/\tFALSE\t{expires}\t{LOGIN_NAME}\t{LOGIN_VALUE}\n"
        )
    )


@pytest.fixture
def make_video_block():
    """A real video block with nothing in it yet, over the player of no video
    unless given another, cleaned up after the test."""

    from gridplayer.widgets.cell_phase import CellPhase
    from gridplayer.widgets.video_block import VideoBlock

    made = []

    def _make(frame=None, context=None):
        # held on to: a parent collected out from under it takes the block
        parent = QWidget()
        block = VideoBlock(
            video_driver=frame or dummy_frame(),
            context=context or block_context(),
            parent=parent,
        )
        made.append((block, parent))
        return block

    yield _make

    for block, _parent in made:
        # closed: what it counts down to is not for the tests after it
        if not block.is_closing:
            block.enter(CellPhase.CLOSING)
        block.cleanup()
        block.opening.url_resolver.cleanup()


@pytest.fixture
def show_overlay():
    """A video's overlay on its own, white, this wide, its bar at a time of the
    video's length. Closed after the test."""

    from gridplayer.widgets.video_overlay import OverlayBlock

    shown = []

    def _show(width, time_ms, length):
        overlay = OverlayBlock()
        overlay.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        overlay.resize(width, 200)
        overlay.set_color("#ffffff")
        overlay.set_position(time_ms, length)
        overlay.show()
        shown.append(overlay)
        return overlay

    yield _show

    for overlay in shown:
        overlay.close()
