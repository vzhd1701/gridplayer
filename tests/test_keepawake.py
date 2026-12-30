"""The system or the screen kept awake, the way each system has it done. The
module goes by the system as it is imported: imported anew here for each, with
stand-ins for what it calls."""

import ctypes
import importlib.util
import sys
from types import SimpleNamespace

import pytest

from gridplayer.params import env
from gridplayer.utils.system import keepawake

SCREENSAVER = "org.freedesktop.ScreenSaver"
KDE = "org.freedesktop.PowerManagement.Inhibit"
MATE = "org.mate.SessionManager"
GNOME = "org.gnome.SessionManager"
PORTAL = "org.freedesktop.portal.Inhibit"
REQUEST = "org.freedesktop.portal.Request"


@pytest.fixture
def as_on(monkeypatch):
    def _import(system):
        for name in ("WINDOWS", "LINUX", "MACOS"):
            monkeypatch.setattr(env, f"IS_{name}", name == system)

        spec = importlib.util.spec_from_file_location(
            "keepawake_of_a_test", keepawake.__file__
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    return _import


class TestWindows:
    @pytest.fixture
    def calls(self):
        return []

    @pytest.fixture
    def module(self, as_on, calls, monkeypatch):
        def state(flags):
            calls.append(("state", flags))

        def parameters(what, value, *_):
            calls.append(("screensaver", value))
            return 1

        # a name by its handle, less one, till that is closed
        held = []

        def create(_security, _is_owner, name):
            held.append(name)
            return len(held)

        def open_there(_access, _is_inherited, name):
            return create(None, False, name) if any(held) else None

        def close(handle):
            held[handle.value - 1] = None

        monkeypatch.setattr(
            ctypes,
            "windll",
            SimpleNamespace(
                kernel32=SimpleNamespace(
                    SetThreadExecutionState=state,
                    CreateMutexW=create,
                    OpenMutexW=open_there,
                    CloseHandle=close,
                ),
                user32=SimpleNamespace(SystemParametersInfoW=parameters),
            ),
            raising=False,
        )
        return as_on("WINDOWS")

    def test_the_screen_is_kept_on_and_its_saver_off(self, module, calls):
        awake = module.KeepAwake()

        awake.set_mode(module.KeepAwakeMode.SCREEN)

        assert calls == [("state", 0x80000003), ("screensaver", 0)]

        calls.clear()
        awake.set_mode(module.KeepAwakeMode.NONE)

        assert calls == [("state", 0x80000000), ("screensaver", 1)]

    def test_for_sound_alone_the_screen_saver_is_left_be(self, module, calls):
        awake = module.KeepAwake()

        awake.set_mode(module.KeepAwakeMode.SLEEP)
        awake.set_mode(module.KeepAwakeMode.NONE)

        assert calls == [("state", 0x80000001), ("state", 0x80000000)]

    def test_the_saver_comes_back_as_only_sound_is_left(self, module, calls):
        awake = module.KeepAwake()
        awake.set_mode(module.KeepAwakeMode.SCREEN)
        calls.clear()

        awake.set_mode(module.KeepAwakeMode.SLEEP)

        assert calls == [("state", 0x80000001), ("screensaver", 1)]

    def test_the_saver_stays_off_for_another_player_that_plays(self, module, calls):
        """One switch for them all: one closed had it come over the other's video."""

        one, another = module.KeepAwake(), module.KeepAwake()
        one.set_mode(module.KeepAwakeMode.SCREEN)
        another.set_mode(module.KeepAwakeMode.SCREEN)
        calls.clear()

        one.set_mode(module.KeepAwakeMode.NONE)

        assert ("screensaver", 1) not in calls

        another.set_mode(module.KeepAwakeMode.NONE)

        assert ("screensaver", 1) in calls

    @pytest.mark.skipif(sys.platform != "win32", reason="Windows' own names")
    def test_another_player_is_known_by_the_name_it_holds(self):
        one, another = (keepawake.HeldName("GridPlayer.OfATest") for _ in range(2))
        one.hold()
        another.hold()

        one.let_go()
        assert one.is_held_by_another()

        another.let_go()
        assert not one.is_held_by_another()

    def test_nothing_is_said_twice(self, module, calls):
        awake = module.KeepAwake()

        awake.set_mode(module.KeepAwakeMode.NONE)
        assert calls == []

        awake.set_mode(module.KeepAwakeMode.SCREEN)
        calls.clear()
        awake.set_mode(module.KeepAwakeMode.SCREEN)
        assert calls == []


class _Bus:
    """The desktop's services: those there, and what each was called with."""

    def __init__(self):
        self.is_there = True
        self.services = set()
        self.portal_request = "/request/1"
        # services that are there and refuse
        self.refusing = set()
        self.calls = []

    def called(self):
        return [(name, method) for name, method, *_ in self.calls]


@pytest.fixture
def bus():
    return _Bus()


@pytest.fixture
def linux(as_on, bus, monkeypatch):
    QtDBus = pytest.importorskip("PyQt6.QtDBus")

    class Interface:
        def __init__(self, _service, path, name, _bus):
            self._path, self._name = path, name

        def isValid(self):
            return self._name in bus.services

        def call(self, method, *args):
            bus.calls.append((self._name, method, self._path, *args))
            is_refused = self._name in bus.refusing
            cookie = bus.portal_request if self._name == PORTAL else 7
            return SimpleNamespace(
                errorName=lambda: "Refused" if is_refused else "",
                errorMessage=lambda: "",
                arguments=lambda: [cookie],
            )

    module = as_on("LINUX")
    monkeypatch.setattr(module, "QDBusInterface", Interface)
    monkeypatch.setattr(
        module,
        "QDBusConnection",
        SimpleNamespace(
            sessionBus=lambda: SimpleNamespace(isConnected=lambda: bus.is_there)
        ),
    )
    # to be read back: Qt's own can't be
    assert isinstance(module._uint(7), QtDBus.QDBusArgument)
    monkeypatch.setattr(module, "_uint", lambda value: ("uint", value))
    return module


class TestLinuxScreen:
    @pytest.mark.parametrize(
        ("services", "used"),
        [
            ({SCREENSAVER, KDE, GNOME}, SCREENSAVER),
            ({KDE, MATE}, KDE),
            ({MATE, GNOME}, MATE),
            ({GNOME}, GNOME),
        ],
    )
    def test_held_by_the_first_there_and_let_go(self, linux, bus, services, used):
        bus.services = services
        awake = linux.KeepAwake()

        awake.set_mode(linux.KeepAwakeMode.SCREEN)
        assert bus.called() == [(used, "Inhibit")]

        awake.set_mode(linux.KeepAwakeMode.NONE)
        assert bus.called() == [(used, "Inhibit"), (used, "UnInhibit")]
        assert bus.calls[-1][-1] == ("uint", 7)

    def test_one_that_refused_is_not_let_go(self, linux, bus):
        bus.services = bus.refusing = {SCREENSAVER}
        awake = linux.KeepAwake()

        awake.set_mode(linux.KeepAwakeMode.SCREEN)
        awake.set_mode(linux.KeepAwakeMode.NONE)

        assert bus.called() == [(SCREENSAVER, "Inhibit")]


class TestLinuxSleep:
    @pytest.mark.parametrize(
        ("services", "refusing", "used", "let_go"),
        [
            ({KDE, GNOME, PORTAL}, set(), KDE, (KDE, "UnInhibit")),
            ({GNOME, PORTAL}, set(), GNOME, (GNOME, "Uninhibit")),
            ({PORTAL}, set(), PORTAL, (REQUEST, "Close")),
            ({KDE, GNOME}, {KDE}, GNOME, (GNOME, "Uninhibit")),
            ({GNOME, PORTAL}, {GNOME}, PORTAL, (REQUEST, "Close")),
        ],
    )
    def test_held_by_the_first_that_takes_it_and_let_go(
        self, linux, bus, services, refusing, used, let_go
    ):
        bus.services, bus.refusing = services, refusing
        awake = linux.KeepAwake()

        awake.set_mode(linux.KeepAwakeMode.SLEEP)
        assert bus.called()[-1] == (used, "Inhibit")

        awake.set_mode(linux.KeepAwakeMode.NONE)
        assert bus.called()[-1] == let_go

    @pytest.mark.parametrize("is_object_path", [False, True])
    def test_the_portal_s_request_is_the_one_closed(self, linux, bus, is_object_path):
        bus.services = {PORTAL}
        if is_object_path:
            bus.portal_request = linux.QDBusObjectPath("/request/1")
        awake = linux.KeepAwake()

        awake.set_mode(linux.KeepAwakeMode.SLEEP)
        awake.set_mode(linux.KeepAwakeMode.NONE)

        assert bus.calls[-1] == (REQUEST, "Close", "/request/1")

    def test_only_sleep_is_held_off(self, linux, bus):
        """4 is suspending, of GNOME's flags and the portal's."""

        bus.services = {GNOME}

        linux.KeepAwake().set_mode(linux.KeepAwakeMode.SLEEP)

        assert bus.calls[-1][-1] == ("uint", 4)

    def test_nothing_to_hold_it_with_is_only_said(self, linux, bus, caplog):
        awake = linux.KeepAwake()

        awake.set_mode(linux.KeepAwakeMode.SLEEP)
        awake.set_mode(linux.KeepAwakeMode.NONE)

        assert "Nothing to keep the system awake with" in caplog.text
        assert bus.calls == []


def test_linux_leaves_no_gap_from_one_to_the_other(linux, bus):
    bus.services = {SCREENSAVER, GNOME}
    awake = linux.KeepAwake()
    awake.set_mode(linux.KeepAwakeMode.SLEEP)
    bus.calls.clear()

    awake.set_mode(linux.KeepAwakeMode.SCREEN)

    assert bus.called() == [(SCREENSAVER, "Inhibit"), (GNOME, "Uninhibit")]


def test_linux_with_no_bus_plays_on(linux, bus):
    bus.is_there = False
    awake = linux.KeepAwake()

    for mode in (
        linux.KeepAwakeMode.SCREEN,
        linux.KeepAwakeMode.SLEEP,
        linux.KeepAwakeMode.NONE,
    ):
        awake.set_mode(mode)

    assert awake.mode == linux.KeepAwakeMode.NONE
    assert bus.calls == []


@pytest.fixture
def macos(as_on, monkeypatch):
    """`macos.calls`: what was held, by its number, and let go."""

    calls = []

    def hold(_reason, kind):
        number = len(calls) + 1
        calls.append(("held", kind, number))
        return number

    stand_in = SimpleNamespace(
        ASSERTION_NO_DISPLAY_SLEEP="screen",
        ASSERTION_NO_IDLE_SLEEP="sleep",
        assertNoIdleSleep=hold,
        removeNoIdleSleepAssertion=lambda number: calls.append(("let go", number)),
    )
    monkeypatch.setitem(
        sys.modules, "gridplayer.utils.system.keepawake_macos", stand_in
    )
    module = as_on("MACOS")
    module.calls = calls
    return module


def test_macos_holds_the_new_one_before_the_old_goes(macos):
    awake = macos.KeepAwake()

    awake.set_mode(macos.KeepAwakeMode.SLEEP)
    macos.calls.clear()
    awake.set_mode(macos.KeepAwakeMode.SCREEN)

    assert macos.calls == [("held", "screen", 1), ("let go", 1)]

    macos.calls.clear()
    awake.set_mode(macos.KeepAwakeMode.NONE)

    assert macos.calls == [("let go", 1)]


def test_a_system_with_no_way_to_it_plays_on(as_on):
    module = as_on("NONE")
    awake = module.KeepAwake()

    awake.set_mode(module.KeepAwakeMode.SCREEN)

    assert awake.mode == module.KeepAwakeMode.SCREEN
