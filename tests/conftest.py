import os
import sys
import tempfile
import time
import traceback
from functools import cached_property, partial
from operator import attrgetter
from pathlib import Path
from threading import Thread
from types import MappingProxyType, SimpleNamespace

import pytest
from PyQt6.QtCore import QEvent, QLocale, QPoint, QPointF, Qt
from PyQt6.QtGui import QIcon, QWheelEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QWidget
from requests.cookies import RequestsCookieJar

from gridplayer.params import app_dir, theme
from gridplayer.params.static import ProxyMode
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.utils import cache, plugin_guard
from gridplayer.utils.net import cookies, network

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

# what a real Streamlink session starts out with, where a test cares what
# a setting cleared again leaves behind
DEFAULT_TIMEOUT_SEC = 20.0

# the network page asking for nothing, which is how it comes out of the box
DEFAULT_NETWORK_SETTINGS = MappingProxyType(
    {
        "network/proxy_mode": ProxyMode.SYSTEM,
        "network/proxy_url": "",
        "network/user_agent": "",
        "network/force_ipv4": False,
        "network/timeout": 0,
        "network/verify_tls": True,
    }
)

# what the test hosts check for before they serve anything
LOGIN_NAME = "SID"
LOGIN_VALUE = "abc"
LOGIN = f"{LOGIN_NAME}={LOGIN_VALUE}"

COOKIE_LIFETIME_SEC = 10000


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
    the real app's scenarios, which go by the time things take."""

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


def menu_item_names() -> set[str]:
    """Every action the menus offer, by name, submenus' too."""

    from gridplayer.params.menu import SECTIONS

    def items(menu):
        for item in menu:
            if isinstance(item, tuple):
                yield from items(item)
            else:
                yield item

    return {name for section in SECTIONS.values() for name in items(section)}


def is_block_command(command: str) -> bool:
    """Whether a VideoBlock command, "reload" or "chapters.next", is there:
    the block's own, or one of a part of it (see VideoBlockPart)."""

    from gridplayer.widgets.video_block import VideoBlock
    from gridplayer.widgets.video_block_parts import part_classes

    part, _, method = command.rpartition(".")
    owner = VideoBlock if not part else part_classes().get(part)

    return owner is not None and hasattr(owner, method)


def mark_for_loading(block, *commands):
    """These commands of a stand-in for a VideoBlock marked @while_loading
    where the real ones are, for ActiveBlockManager.cmd_active to go by."""

    from gridplayer.widgets.video_block import VideoBlock
    from gridplayer.widgets.video_block_guards import works_while_loading
    from gridplayer.widgets.video_block_parts import part_classes

    for command in commands:
        part, _, method = command.rpartition(".")
        owner = part_classes()[part] if part else VideoBlock
        attrgetter(command)(block).is_for_loading = works_while_loading(
            getattr(owner, method)
        )


def named_commands(manager):
    """What a manager gives the actions and the menus, as they name it."""

    return {
        f"{manager.name}.{name}": command
        for named in (manager.does, manager.asks, manager.menus)
        for name, command in named.items()
    }


def command_names(*managers):
    """The names the actions and the menus know the commands of these
    managers by, none of them made."""

    from gridplayer.player.commands_map import named_commands_of

    return {
        name
        for manager in managers
        for name, _ in named_commands_of(manager.name, manager)
    }


def app_of(**managers):
    """The other managers for one made on its own, `app=app_of(...)`: each by
    its name, with what a test has it answer, `closed_videos={"remember": f}`.
    Refused is what the real one hasn't got."""

    from gridplayer.player.app import App
    from gridplayer.player.player import MANAGERS

    classes = {manager.name: manager for manager in MANAGERS}

    app = App()
    for name, answers in managers.items():
        missing = [a for a in answers if not hasattr(classes[name], a)]
        if missing:
            raise AttributeError(f"{name} has no {missing}")
        setattr(app, name, SimpleNamespace(**answers))
    return app


def tell_of_settings(*managers):
    """These managers, made on their own, told of what they declare in
    `on_settings`, as the player has them told."""

    from gridplayer.player.wiring import settings_heard

    PlaylistSettings().listen(
        [
            (frozenset(settings), getattr(manager, slot))
            for manager in managers
            for settings, (_name, slot) in settings_heard({"": type(manager)})
        ]
    )


def nothing_synced():
    """The video blocks' answers of what is synced: nothing, till a test sets
    it in the playlist's settings."""

    from gridplayer.params.static import SeekSyncMode

    off = {
        "seek_sync_mode": ("playlist/seek_sync_mode", SeekSyncMode.DISABLED),
        "is_view_sync": ("playlist/view_sync", False),
        "is_pause_sync": ("playlist/pause_sync", False),
        "is_rate_sync": ("playlist/rate_sync", False),
    }
    for key, value in off.values():
        PlaylistSettings().set(key, value)

    return {
        name: partial(PlaylistSettings().get, key) for name, (key, _) in off.items()
    }


def app_closing_quietly():
    """For the grid on its own: the videos it closes are kept nowhere, and
    nothing is told to close them. None is active, nor shown big."""

    return app_of(
        closed_videos={"remember": lambda _blocks: None},
        video_blocks={"remove_videos": lambda _video_ids: None},
        active_block={"block": None},
        single_mode={"is_on": False},
        playlist={"is_shuffle_on_load": lambda: False},
    )


def video_shown_alone(ctx, big=None):
    """Single Mode's `video_shown_alone`, of these videos: `big` gives the
    one shown big, in it."""

    from gridplayer.player.managers.single_mode import SingleModeManager

    return SingleModeManager.video_shown_alone(
        SimpleNamespace(
            _ctx=ctx, _is_on=big is not None, single_mode_video=big or (lambda: None)
        )
    )


def stand_in_dialogs(**answers):
    """`ctx.dialogs` of a video block, no window opened: what asks answers as
    given, `ask_timecode=3000`, or else as Cancel does."""

    from unittest.mock import create_autospec

    from gridplayer.dialogs.block_dialogs import BlockDialogs

    dialogs = create_autospec(BlockDialogs, instance=True)

    for name in vars(BlockDialogs):
        if name.startswith("ask_"):
            getattr(dialogs, name).return_value = answers.pop(name, None)

    assert not answers, f"BlockDialogs has no {', '.join(answers)}"

    return dialogs


class StandInCell:
    """What a stand-in for a VideoBlock says of the video and the player set on
    it, as the block does."""

    video_params = None
    video_driver = None

    @cached_property
    def load(self):
        from gridplayer.widgets.video_block_load import VideoLoad

        return VideoLoad()

    @property
    def has_video(self):
        return self.video_params is not None

    @property
    def has_driver(self):
        return self.video_driver is not None


def mock_block_parts(block):
    """Give a stand-in for a VideoBlock, Mock(spec=VideoBlock), its parts:
    the spec has only what the class has, and the block makes its parts as
    it is made."""

    from unittest.mock import Mock

    from gridplayer.widgets.video_block_load import VideoLoad
    from gridplayer.widgets.video_block_parts import part_classes

    parts = {name: Mock(spec=part) for name, part in part_classes().items()}
    for name, part in parts.items():
        setattr(block, name, part)
    block._parts = tuple(parts.values())
    block.load = VideoLoad()

    return block


def seek_part_of(block):
    """The seeking of a stand-in for a VideoBlock, a real SeekControl, kept on
    it; its timers are stand-ins too, as a real one takes no Mock as a parent."""

    from unittest.mock import Mock, patch

    from gridplayer.widgets import video_block_seek

    def _timer(_parent):
        return Mock(**{"isActive.return_value": False})

    with patch.object(video_block_seek, "QTimer", side_effect=_timer):
        block.seek = video_block_seek.SeekControl(block)

    return block.seek


def opening_part_of(block):
    """The opening of a stand-in for a VideoBlock, a real OpeningControl, kept
    on it; its link resolver is a stand-in too, for the same reason."""

    from unittest.mock import patch

    from gridplayer.widgets import video_block_opening

    with patch.object(video_block_opening, "VideoURLResolver"):
        block.opening = video_block_opening.OpeningControl(block)

    return block.opening


def overlay_part_of(block, **stood_in):
    """The coming and going of a stand-in's overlay, a real OverlayControl,
    kept on it; its timer is a stand-in, for the same reason. `stood_in`: the
    methods of it that are not to run, by name, with what each gives."""

    from unittest.mock import Mock, patch

    from gridplayer.widgets import video_block_overlay

    with patch.object(video_block_overlay, "QTimer"):
        part = block.overlay_control = video_block_overlay.OverlayControl(block)

    for name, value in stood_in.items():
        setattr(part, name, Mock(return_value=value))

    return part


class FakeSettings:
    """A page of settings, answering for itself.

    Stands in for the app-wide singleton, which reads the ini the person
    running the tests actually has.
    """

    def __init__(self, values):
        self._values = values

    def get(self, key):
        return self._values[key]

    def sync_get(self, key):
        return self._values[key]


class AtOnce:
    """OffThread, done at once rather than on a thread: patched in as the
    class. What it was asked to run with is in ran."""

    def __init__(self, parent=None, mostly_waits=False):
        self.done = _Signal()
        self.ran = []

    def run(self, what, function, *args):
        self.ran.append(args)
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


class FakeStreamlinkSession:
    """Enough of a Streamlink session for the settings to land on.

    And for a stream to be built against, which asks it to vet the
    arguments the request will be made with. What it starts out holding
    is what a real one does, so a test can tell a setting being applied
    from a setting being cleared again.
    """

    def __init__(self, headers=None):
        # a urllib3 global on the real thing, so what it was last told is
        # kept here where a test can see it rather than being applied
        self.address_family = None

        self.http = SimpleNamespace(
            headers=dict(headers or {}),
            cookies=RequestsCookieJar(),
            proxies={},
            trust_env=True,
            verify=True,
            timeout=DEFAULT_TIMEOUT_SEC,
            valid_request_args=dict,
            set_address_family=self._set_address_family,
        )

        self.options = {}

    def set_option(self, key, value):
        self.options[key] = value

    def _set_address_family(self, family=None):
        self.address_family = family


@pytest.fixture(scope="session", autouse=True)
def _qapp_session():
    """Hold one QApplication open for the whole run.

    Destroying a QApplication destroys every QObject alive at the time,
    and the settings singleton keeps a QSettings among them. Modules that
    make their own only ever get this one back, so nothing outlives its
    application.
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
def _clear_playlist_settings():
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
def _no_real_network_settings(monkeypatch):
    """And away from the proxy the user actually has set.

    The same resolvers ask the network page whether VLC can be left to
    fetch a URL, so a proxy configured on this machine would have them
    resolve differently here than on one without.
    """

    monkeypatch.setattr(
        network, "Settings", lambda: FakeSettings(DEFAULT_NETWORK_SETTINGS)
    )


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
def local_login(_no_real_cookies, monkeypatch):
    """A stored login for 127.0.0.1, where the test hosts live.

    The switches come with it, so a test is not at the mercy of whatever
    the person running it has cookies set to.
    """

    values = {"cookies/enabled": True, "cookies/allow_update": False}

    monkeypatch.setattr(cookies, "Settings", lambda: FakeSettings(values))

    expires = int(time.time()) + COOKIE_LIFETIME_SEC

    _no_real_cookies.save(
        cookies.parse_cookies(
            "# Netscape HTTP Cookie File\n"
            f"127.0.0.1\tFALSE\t/\tFALSE\t{expires}\t{LOGIN_NAME}\t{LOGIN_VALUE}\n"
        )
    )

    return values


def wheel_over(widget, turn: int, pos: QPointF | None = None) -> QWheelEvent:
    """The wheel turned over a widget, in its middle or at pos, as Qt gives
    it: its filters first. The event, to see whether it was taken."""

    if pos is None:
        pos = QPointF(widget.rect().center())
    wheel = QWheelEvent(
        pos,
        QPointF(widget.mapToGlobal(pos)),
        QPoint(),
        QPoint(0, turn),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(widget, wheel)
    return wheel
