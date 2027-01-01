import os
import subprocess
import sys
from types import SimpleNamespace

import pytest
from PyQt6.QtWidgets import QWidget

from gridplayer import __main__ as main_module
from gridplayer.main import run as run_module
from gridplayer.main.init_cli import init_cli_args
from gridplayer.params import env
from gridplayer.player.managers import instance_listener as instance_listener_module
from gridplayer.player.managers.instance_listener import InstanceListenerManager
from gridplayer.settings import Settings
from gridplayer.utils.system import launch as launch_module
from gridplayer.utils.system import single_instance
from tests.support.managers import app_of


@pytest.fixture(autouse=True)
def _clean_launch_env(monkeypatch):
    monkeypatch.setattr(env, "IS_NEW_INSTANCE", False)
    monkeypatch.setattr(env, "ON_DISPLAY", None)
    monkeypatch.setattr(env, "QT_PLATFORM", None)
    monkeypatch.setattr(env, "IS_QT_PLATFORM_PICKED", False)
    monkeypatch.setattr(env, "IS_PYINSTALLER", False)


class TestTheHiddenOptions:
    def test_new_instance_and_display_are_taken_off_the_files(self, monkeypatch):
        monkeypatch.setattr(
            sys,
            "argv",
            ["gridplayer", "--new-instance", "--on-display", "{}", "a.mp4"],
        )

        args = init_cli_args()

        assert args.new_instance is True
        assert args.on_display == "{}"
        assert env.IS_NEW_INSTANCE is True
        assert env.ON_DISPLAY == "{}"
        assert sys.argv == ["gridplayer", "a.mp4"]

    def test_ordinary_start_is_no_new_instance(self, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["gridplayer", "a.mp4"])

        init_cli_args()

        assert env.IS_NEW_INSTANCE is False
        assert env.ON_DISPLAY is None

    def test_they_are_not_in_help(self, monkeypatch, capsys):
        monkeypatch.setattr(sys, "argv", ["gridplayer", "--help"])

        with pytest.raises(SystemExit):
            init_cli_args()

        out = capsys.readouterr().out
        assert "--new-instance" not in out
        assert "--on-display" not in out


class TestLaunchingAWindow:
    def test_from_source(self):
        assert launch_module.new_window_command() == [
            sys.executable,
            "-m",
            "gridplayer",
            "--new-instance",
        ]

    def test_frozen_with_a_display_and_a_platform_chosen_by_hand(self, monkeypatch):
        monkeypatch.setattr(env, "IS_PYINSTALLER", True)
        monkeypatch.setattr(env, "IS_LINUX", True)
        monkeypatch.setattr(env, "QT_PLATFORM", "xcb")

        assert launch_module.new_window_command("selector") == [
            sys.executable,
            "--new-instance",
            "--platform",
            "xcb",
            "--on-display",
            "selector",
        ]

    def test_a_platform_picked_from_settings_is_picked_again(self, monkeypatch):
        monkeypatch.setattr(env, "IS_LINUX", True)
        monkeypatch.setattr(env, "QT_PLATFORM", "wayland")
        monkeypatch.setattr(env, "IS_QT_PLATFORM_PICKED", True)

        assert launch_module.new_window_command() == [
            sys.executable,
            "-m",
            "gridplayer",
            "--new-instance",
        ]

    def test_posix_starts_apart_from_this_process(self, monkeypatch):
        calls = []

        class FakePopen:
            def __init__(self, *args, **kwargs):
                calls.append((args, kwargs))

        monkeypatch.setattr(launch_module.subprocess, "Popen", FakePopen)
        monkeypatch.setattr(env, "IS_WINDOWS", False)

        started = launch_module.spawn_new_instance("selector")

        assert isinstance(started, FakePopen)
        [(args, kwargs)] = calls
        assert args == (launch_module.new_window_command("selector"),)
        assert kwargs["start_new_session"] is True
        assert "creationflags" not in kwargs
        assert kwargs["stdin"] is subprocess.DEVNULL
        assert kwargs["stdout"] is subprocess.DEVNULL
        assert kwargs["stderr"] is subprocess.DEVNULL
        assert kwargs["env"] == dict(os.environ)

    def test_windows_starts_detached_without_a_console(self, monkeypatch):
        calls = []

        class FakePopen:
            def __init__(self, *args, **kwargs):
                calls.append((args, kwargs))

        monkeypatch.setattr(launch_module.subprocess, "Popen", FakePopen)
        monkeypatch.setattr(env, "IS_WINDOWS", True)
        monkeypatch.setattr(
            launch_module.subprocess, "DETACHED_PROCESS", 0x8, raising=False
        )
        monkeypatch.setattr(
            launch_module.subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200, raising=False
        )

        launch_module.spawn_new_instance()

        [(args, kwargs)] = calls
        assert args == (launch_module.new_window_command(),)
        assert kwargs["creationflags"] == 0x208
        assert "start_new_session" not in kwargs


class TestNoDelegation:
    def test_a_new_window_is_never_handed_to_another(self, monkeypatch):
        monkeypatch.setattr(env, "IS_NEW_INSTANCE", True)
        called = []
        monkeypatch.setattr(
            single_instance,
            "is_other_instance_running",
            lambda: called.append("checked") or True,
        )
        monkeypatch.setattr(
            single_instance, "_send_data", lambda data: called.append(data)
        )

        assert single_instance.is_delegated_to_primary(["gridplayer"]) is False
        assert called == []

    def test_main_does_not_ask_to_delegate(self, monkeypatch):
        monkeypatch.setattr(env, "IS_NEW_INSTANCE", True)
        Settings().set("player/one_instance", True)
        monkeypatch.setattr(
            main_module,
            "is_delegated_to_primary",
            lambda _argv: pytest.fail("should not delegate"),
        )

        main_module.exit_if_delegated()

    def test_a_new_window_does_not_listen_for_others(self, monkeypatch):
        monkeypatch.setattr(env, "IS_NEW_INSTANCE", True)
        Settings().set("player/one_instance", True)
        scheduled = []

        class FakeTimer:
            @staticmethod
            def singleShot(ms, callback):
                scheduled.append((ms, callback))

        monkeypatch.setattr(instance_listener_module, "QTimer", FakeTimer)
        parent = QWidget()
        try:
            manager = InstanceListenerManager(
                context=SimpleNamespace(), app=app_of(), parent=parent
            )
            manager.start()

            assert scheduled == []
        finally:
            parent.deleteLater()

    def test_an_ordinary_player_does_listen(self, monkeypatch):
        Settings().set("player/one_instance", True)
        scheduled = []

        class FakeTimer:
            @staticmethod
            def singleShot(ms, callback):
                scheduled.append((ms, callback))

        monkeypatch.setattr(instance_listener_module, "QTimer", FakeTimer)
        parent = QWidget()
        try:
            manager = InstanceListenerManager(
                context=SimpleNamespace(), app=app_of(), parent=parent
            )
            manager.start()

            assert scheduled == [(0, manager._instance_listener.start)]
        finally:
            parent.deleteLater()


class FakeApp:
    def __init__(self):
        self.filters = []

    def installEventFilter(self, obj):
        self.filters.append(obj)

    def exec(self):
        return 0


class FakePlayer:
    def __init__(self):
        self.events = []

    def process_arguments(self, argv):
        self.events.append(("arguments", argv))

    def restore_last_playlist(self):
        self.events.append("restore")

    def check_for_updates(self):
        self.events.append("updates")

    def showFullScreen(self):
        self.events.append("fullscreen")

    def showMaximized(self):
        self.events.append("maximized")

    def show(self):
        self.events.append("show")


@pytest.fixture
def run_app_setup(monkeypatch):
    from gridplayer import player as player_module
    from gridplayer.main import init_plugins as init_plugins_module
    from gridplayer.utils.net import browser_cookies as browser_cookies_module

    monkeypatch.setattr(sys, "argv", ["gridplayer"])
    monkeypatch.setattr(env, "MPV_GL_OUTPUT", False)
    monkeypatch.setattr(run_module, "init_app", FakeApp)
    monkeypatch.setattr(run_module, "prepare_video_libs", lambda _driver: True)
    monkeypatch.setattr(run_module, "install_tooltips", lambda _app: None)
    monkeypatch.setattr(run_module, "init_icon", lambda _app: None)
    monkeypatch.setattr(init_plugins_module, "init_plugins", lambda _with: None)
    monkeypatch.setattr(browser_cookies_module, "read_again_on_start", lambda: None)

    scheduled = []
    players = []

    class FakeTimer:
        @staticmethod
        def singleShot(ms, callback):
            scheduled.append((ms, callback))

    def make_player():
        player = FakePlayer()
        players.append(player)
        return player

    monkeypatch.setattr(run_module, "QTimer", FakeTimer)
    monkeypatch.setattr(player_module, "Player", make_player)

    return SimpleNamespace(scheduled=scheduled, players=players)


class TestWhatStarts:
    def test_a_normal_player_restores_and_checks(self, run_app_setup):
        assert run_module.run_app() == 0

        assert [fn.__name__ for _, fn in run_app_setup.scheduled] == [
            "restore_last_playlist",
            "check_for_updates",
        ]
        assert run_app_setup.players[0].events == ["show"]

    def test_a_new_window_starts_empty_and_quiet(self, monkeypatch, run_app_setup):
        monkeypatch.setattr(env, "IS_NEW_INSTANCE", True)

        assert run_module.run_app() == 0

        assert run_app_setup.scheduled == []
        assert run_app_setup.players[0].events == ["show"]
