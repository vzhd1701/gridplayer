from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QRect
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QWidget

from gridplayer.params import env
from gridplayer.params.actions import ACTIONS
from gridplayer.params.menu import SECTIONS
from gridplayer.player.managers import window_state as window_state_module
from gridplayer.player.managers.window_state import WindowStateManager
from gridplayer.utils import later
from gridplayer.utils.system import displays as displays_module
from gridplayer.utils.system.displays import (
    clamp_geometry,
    geometry_on_screen,
    move_window_to_screen,
    place_window_on_screen,
    same_screen,
    screen_for_selector,
    screen_label,
    screen_selector,
)
from tests.support.managers import app_of


class FakeScreen:
    def __init__(self, name, geometry, available=None):
        self._name = name
        self._geometry = QRect(geometry)
        self._available = QRect(geometry if available is None else available)

    def name(self):
        return self._name

    def geometry(self):
        return QRect(self._geometry)

    def availableGeometry(self):
        return QRect(self._available)


S0 = FakeScreen("HDMI-1", QRect(0, 50, 1920, 1030))
S1 = FakeScreen("HDMI-2", QRect(1920, 0, 2560, 1400))


class FakeHandle:
    def __init__(self):
        self.screens = []

    def setScreen(self, screen):
        self.screens.append(screen)


class FakeWindow:
    def __init__(
        self,
        screen,
        geometry=None,
        *,
        normal=None,
        is_fullscreen=False,
        is_maximized=False,
        has_handle=True,
    ):
        self._screen = screen
        self._geometry = QRect(0, 0, 800, 600) if geometry is None else QRect(geometry)
        self._normal = QRect(geometry) if normal is None and geometry else normal
        self._is_fullscreen = is_fullscreen
        self._is_maximized = is_maximized
        self._handle = FakeHandle() if has_handle else None
        self.calls = []

    def screen(self):
        return self._screen

    def isFullScreen(self):
        return self._is_fullscreen

    def isMaximized(self):
        return self._is_maximized

    def normalGeometry(self):
        return QRect(self._normal) if self._normal is not None else QRect()

    def geometry(self):
        return QRect(self._geometry)

    def setScreen(self, screen):
        self.calls.append(("setScreen", screen))
        self._screen = screen

    def setGeometry(self, geometry):
        self.calls.append(("setGeometry", QRect(geometry)))
        self._geometry = QRect(geometry)

    def showNormal(self):
        self.calls.append("showNormal")
        self._is_fullscreen = False
        self._is_maximized = False

    def showFullScreen(self):
        self.calls.append("showFullScreen")
        self._is_fullscreen = True

    def showMaximized(self):
        self.calls.append("showMaximized")
        self._is_maximized = True

    def windowHandle(self):
        return self._handle


class TestSelectors:
    def test_round_trip(self):
        selector = screen_selector(S1, [S0, S1])

        assert screen_for_selector(selector, [S0, S1], primary=S0) is S1

    def test_name_is_tried_before_geometry(self):
        selector = screen_selector(S1, [S0, S1])
        renamed = FakeScreen("HDMI-2", QRect(10, 20, 300, 200))

        assert screen_for_selector(selector, [S0, renamed], primary=S0) is renamed

    def test_geometry_when_the_name_is_different(self):
        selector = screen_selector(S1, [S0, S1])
        same_place = FakeScreen("DP-1", S1.geometry())

        assert screen_for_selector(selector, [S0, same_place], primary=S0) is same_place

    def test_index_when_nothing_else_is_the_same(self):
        selector = screen_selector(S1, [S0, S1])
        other = [
            FakeScreen("A", QRect(0, 0, 100, 100)),
            FakeScreen("B", QRect(100, 0, 100, 100)),
        ]

        assert screen_for_selector(selector, other, primary=other[0]) is other[1]

    def test_primary_when_none_is_found(self):
        selector = screen_selector(S1, [S0, S1])
        other = [FakeScreen("A", QRect(0, 0, 100, 100))]

        assert screen_for_selector(selector, other, primary=other[0]) is other[0]

    @pytest.mark.parametrize("selector", [None, "", "not-json", "[]"])
    def test_missing_or_bad_selector_is_primary(self, selector):
        assert screen_for_selector(selector, [S0, S1], primary=S1) is S1

    def test_plain_name(self):
        assert screen_for_selector("HDMI-2", [S0, S1], primary=S0) is S1
        assert screen_for_selector("gone", [S0, S1], primary=S0) is S0

    def test_no_screens(self):
        assert screen_for_selector("whatever", [], primary=S0) is None

    def test_primary_defaults_to_qgui_application(self):
        current = QGuiApplication.primaryScreen()
        assert current is not None
        assert screen_for_selector(None, None) is current


class TestLabels:
    def test_unique_name(self):
        assert screen_label(S1, 1, [S0, S1]) == "HDMI-2"

    def test_duplicate_names_numbered(self):
        first = FakeScreen("HDMI-1", QRect(0, 0, 100, 100))
        second = FakeScreen("HDMI-1", QRect(100, 0, 100, 100))

        assert screen_label(first, 0, [first, second]) == "HDMI-1 (1)"
        assert screen_label(second, 1, [first, second]) == "HDMI-1 (2)"

    def test_blank_name_numbered(self):
        blank = FakeScreen("", QRect(0, 0, 100, 100))

        assert screen_label(blank, 2, [S0, S1, blank]) == "Display 3"


class TestGeometry:
    def test_larger_than_the_screen_is_made_to_fit(self):
        area = QRect(100, 50, 800, 600)

        assert clamp_geometry(QRect(0, 0, 1000, 500), area) == QRect(100, 50, 800, 500)

    def test_off_the_screen_is_brought_inside(self):
        area = QRect(100, 50, 800, 600)

        assert clamp_geometry(QRect(900, 700, 300, 200), area) == QRect(
            600, 450, 300, 200
        )

    def test_already_inside_is_left_alone(self):
        area = QRect(100, 50, 800, 600)
        geometry = QRect(200, 200, 300, 200)

        assert clamp_geometry(geometry, area) == geometry

    def test_moved_over_to_the_target_available_area(self):
        moved = geometry_on_screen(QRect(100, 100, 800, 600), S0, S1)

        assert S0.availableGeometry() == QRect(0, 50, 1920, 1030)
        assert moved == QRect(2020, 50, 800, 600)

    def test_moved_geometry_is_clamped_to_the_target(self):
        moved = geometry_on_screen(QRect(1800, 1200, 800, 600), S0, S1)

        assert moved == QRect(3680, 800, 800, 600)

    def test_a_new_window_is_centred_on_the_screen(self):
        window = FakeWindow(S0, QRect(0, 0, 400, 300))
        target = FakeScreen("HDMI-2", QRect(1920, 0, 1000, 800))

        place_window_on_screen(window, target)

        assert window.screen() is target
        assert window.geometry() == QRect(1920 + 300, 250, 400, 300)

    def test_a_new_window_too_big_is_made_to_fit(self):
        window = FakeWindow(S0, QRect(0, 0, 1200, 900))
        target = FakeScreen("HDMI-2", QRect(1920, 0, 1000, 800))

        place_window_on_screen(window, target)

        assert window.geometry() == QRect(1920, 0, 1000, 800)


class TestMovingAWindow:
    def test_normal_window_moves_to_the_same_place_on_the_target(self):
        window = FakeWindow(S0, QRect(100, 100, 800, 600))

        assert move_window_to_screen(window, S1) is True

        assert window.screen() is S1
        assert window.geometry() == QRect(2020, 50, 800, 600)
        assert window.windowHandle().screens == [S1]
        assert window.calls == [
            ("setScreen", S1),
            ("setGeometry", QRect(2020, 50, 800, 600)),
        ]

    def test_maximized_stays_maximized(self):
        window = FakeWindow(S0, QRect(100, 100, 800, 600), is_maximized=True)

        assert move_window_to_screen(window, S1) is True

        assert window.isMaximized()
        assert not window.isFullScreen()
        assert window.calls[0] == "showNormal"
        assert window.calls[-1] == "showMaximized"

    def test_fullscreen_stays_fullscreen(self):
        window = FakeWindow(S0, QRect(100, 100, 800, 600), is_fullscreen=True)

        assert move_window_to_screen(window, S1) is True

        assert window.isFullScreen()
        assert not window.isMaximized()
        assert window.calls[0] == "showNormal"
        assert window.calls[-1] == "showFullScreen"

    def test_same_screen_is_left_alone(self):
        window = FakeWindow(S0, QRect(100, 100, 800, 600))

        assert move_window_to_screen(window, S0) is False
        assert window.calls == []

    def test_no_normal_geometry_uses_the_current_one(self):
        window = FakeWindow(
            S0, QRect(100, 100, 800, 600), normal=QRect(), is_maximized=True
        )

        assert move_window_to_screen(window, S1) is True
        assert window.geometry() == QRect(2020, 50, 800, 600)

    def test_no_window_handle(self):
        window = FakeWindow(S0, QRect(100, 100, 800, 600), has_handle=False)

        assert move_window_to_screen(window, S1) is True
        assert window.screen() is S1

    def test_same_screen_compares_name_and_geometry(self):
        copy = FakeScreen(S0.name(), S0.geometry())
        other = FakeScreen("other", S0.geometry())

        assert same_screen(S0, copy)
        assert not same_screen(S0, other)
        assert not same_screen(None, S0)


@pytest.fixture
def window():
    window = QWidget()
    yield window
    window.deleteLater()


def _manager(window):
    return WindowStateManager(context=SimpleNamespace(), app=app_of(), parent=window)


class TestTheDisplayMenu:
    @pytest.fixture
    def screens(self, monkeypatch):
        screens = [S0, S1]
        monkeypatch.setattr(displays_module, "all_screens", lambda: screens)
        monkeypatch.setattr(window_state_module, "all_screens", lambda: screens)
        return screens

    def test_there_are_not_two_displays_to_move_between(
        self, monkeypatch, window, screens
    ):
        monkeypatch.setattr(window_state_module, "current_screen", lambda _w: S0)
        monkeypatch.setattr(window_state_module, "all_screens", lambda: screens[:1])
        manager = _manager(window)

        assert manager.asks["has_multiple_displays"]() is False
        assert manager.menus["displays_menu"]() == []

        monkeypatch.setattr(window_state_module, "all_screens", lambda: screens)
        assert manager.asks["has_multiple_displays"]() is True

    def test_every_display_is_listed(self, monkeypatch, window, screens):
        monkeypatch.setattr(window_state_module, "current_screen", lambda _w: S0)

        items = _manager(window).menus["displays_menu"]()

        assert [item["title"] for item in items] == ["HDMI-1", "HDMI-2"]
        assert [item["func"][0] for item in items] == [
            "window_state.move_to_display",
            "window_state.move_to_display",
        ]
        assert [item["check_if"][0] for item in items] == [
            "window_state.is_on_display",
            "window_state.is_on_display",
        ]
        assert all(item["is_choice"] is True for item in items)
        assert all(item["icon"] == "empty" for item in items)

    def test_the_current_display_is_ticked(self, monkeypatch, window, screens):
        manager = _manager(window)
        items = manager.menus["displays_menu"]()
        first, second = (item["func"][1] for item in items)

        monkeypatch.setattr(window_state_module, "current_screen", lambda _w: S0)
        assert manager.asks["is_on_display"](first) is True
        assert manager.asks["is_on_display"](second) is False

        monkeypatch.setattr(window_state_module, "current_screen", lambda _w: S1)
        assert manager.asks["is_on_display"](first) is False
        assert manager.asks["is_on_display"](second) is True


class TestNewWindowCommand:
    def test_starts_on_the_display_the_window_is_on(self, monkeypatch, window):
        screens = [S0, S1]
        monkeypatch.setattr(displays_module, "all_screens", lambda: screens)
        monkeypatch.setattr(window_state_module, "current_screen", lambda _w: S1)
        spawned = []
        monkeypatch.setattr(window_state_module, "spawn_new_instance", spawned.append)

        _manager(window).does["new_window"]()

        assert spawned == [screen_selector(S1, screens)]

    def test_failure_is_logged(self, monkeypatch, window, caplog):
        monkeypatch.setattr(
            window_state_module,
            "spawn_new_instance",
            lambda _selector: (_ for _ in ()).throw(OSError("no process")),
        )

        _manager(window).does["new_window"]()

        assert "Could not open a new window" in caplog.text

    def test_move_to_display_moves_the_window(self, monkeypatch, window):
        screens = [S0, S1]
        monkeypatch.setattr(displays_module, "all_screens", lambda: screens)
        moved = []
        monkeypatch.setattr(
            window_state_module,
            "move_window_to_screen",
            lambda w, target: moved.append((w, target)) or True,
        )
        manager = _manager(window)
        selector = screen_selector(S1, screens)

        manager.does["move_to_display"](selector)

        assert moved == [(window, S1)]

    def test_move_to_display_ignores_an_unknown_display(self, monkeypatch, window):
        monkeypatch.setattr(
            window_state_module, "screen_for_selector", lambda _selector: None
        )
        moved = []
        monkeypatch.setattr(
            window_state_module,
            "move_window_to_screen",
            lambda w, target: moved.append((w, target)) or True,
        )

        _manager(window).does["move_to_display"](screen_selector(S1, [S0, S1]))

        assert moved == []


class TestStartingOnADisplay:
    def test_a_new_instance_opens_on_the_display_asked_for(self, monkeypatch, window):
        monkeypatch.setattr(env, "IS_NEW_INSTANCE", True)
        monkeypatch.setattr(env, "ON_DISPLAY", "selector")
        monkeypatch.setattr(
            window_state_module, "screen_for_selector", lambda selector: S1
        )
        placed = []
        monkeypatch.setattr(
            window_state_module,
            "place_window_on_screen",
            lambda w, screen: placed.append((w, screen)),
        )

        _manager(window).start()

        assert placed == [(window, S1)]

    def test_a_normal_start_keeps_its_place(self, monkeypatch, window):
        monkeypatch.setattr(env, "IS_NEW_INSTANCE", False)
        placed = []
        monkeypatch.setattr(
            window_state_module,
            "place_window_on_screen",
            lambda w, screen: placed.append((w, screen)),
        )

        _manager(window).start()

        assert placed == []


class TestProgramActions:
    def test_new_window_is_always_offered_with_ctrl_n(self):
        action = ACTIONS["program.new_window"]

        assert later.shown(action["title"]) == "New Window"
        assert action["key"] == "Ctrl+N"
        assert "show_if" not in action

    def test_move_to_display_needs_a_second_display(self):
        action = ACTIONS["program.move_to_display"]

        assert later.shown(action["title"]) == "Move to Display"
        assert action["show_if"] == "window_state.has_multiple_displays"
        assert action["menu_generator"] == "window_state.displays_menu"

    def test_they_are_in_the_program_menu(self):
        program = SECTIONS["program"]

        assert program.index("program.new_window") < program.index("program.fullscreen")
        assert program.index("program.new_window") < program.index(
            "program.move_to_display"
        )
        assert program.index("program.move_to_display") < program.index(
            "program.fullscreen"
        )
