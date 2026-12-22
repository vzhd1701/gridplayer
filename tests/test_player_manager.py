import pytest
from PyQt6.QtCore import QEvent, QObject

from gridplayer.player.app import App
from gridplayer.player.manager import Commands, Context, ManagersManager
from gridplayer.player.managers.base import ManagerBase
from gridplayer.player.player import MANAGERS
from gridplayer.player.wiring import PLATFORMS


def test_context_returns_stored_value():
    ctx = Context()

    ctx.answer = 42

    assert ctx.answer == 42


def test_context_calls_callable_hooks():
    ctx = Context()
    calls = []

    def hook():
        calls.append(True)
        return "live"

    ctx.grid_state = hook

    assert ctx.grid_state == "live"
    assert calls == [True]


def test_context_missing_attribute_raises_attribute_error():
    ctx = Context()

    assert getattr(ctx, "missing", None) is None
    assert not hasattr(ctx, "missing")

    with pytest.raises(AttributeError):
        _ = ctx.missing


def test_commands_unknown_command_raises_key_error():
    commands = Commands()

    with pytest.raises(KeyError):
        _ = commands.unknown


class _Listener(ManagerBase):
    seen: list

    @property
    def event_map(self):
        return {QEvent.Type.MouseMove: lambda: self.seen.append("move")}

    def eventFilter(self, event_object, event):
        self.seen.append(event.type())
        return super().eventFilter(event_object, event)


def _app_wide_listener():
    class Manager(ManagersManager):
        def __init__(self):
            super().__init__()
            self.managers = {"listener": _Listener}
            self.global_event_filters = ["listener"]
            self.init()

    manager = Manager()
    listener = manager._managers_inst["listener"]
    listener.seen = []
    return manager, listener


def test_a_global_filter_hears_what_it_answers_to():
    manager, listener = _app_wide_listener()

    manager.eventFilter(QObject(), QEvent(QEvent.Type.MouseMove))

    assert listener.seen == [QEvent.Type.MouseMove, "move"]


def test_a_global_filter_is_not_asked_about_anything_else():
    """Every event of the application comes by: a dialog being made sends
    tens of thousands, and asking each filter took half its opening time."""

    manager, listener = _app_wide_listener()

    for kind in (QEvent.Type.ChildAdded, QEvent.Type.Polish, QEvent.Type.LayoutRequest):
        assert manager.eventFilter(QObject(), QEvent(kind)) is False

    assert listener.seen == []


class _Lifecycle(ManagerBase):
    said: list

    def start(self):
        self.said.append(("start", self.objectName()))

    def stop(self):
        self.said.append(("stop", self.objectName()))


def test_managers_start_in_the_order_made_and_stop_the_other_way_round(monkeypatch):
    said = []
    monkeypatch.setattr(_Lifecycle, "said", said, raising=False)

    class Manager(ManagersManager):
        def __init__(self):
            super().__init__()
            self.managers = {"a": _Lifecycle, "b": _Lifecycle, "c": _Lifecycle}

        def _init_managers_instances(self):
            super()._init_managers_instances()
            for name, manager in self._managers_inst.items():
                manager.setObjectName(name)

    manager = Manager()
    manager.init()
    manager.stop_managers()

    assert said == [
        ("start", "a"),
        ("start", "b"),
        ("start", "c"),
        ("stop", "c"),
        ("stop", "b"),
        ("stop", "a"),
    ]


def test_a_manager_need_not_start_or_stop():
    class Manager(ManagersManager):
        def __init__(self):
            super().__init__()
            self.managers = {"plain": ManagerBase}

    manager = Manager()
    manager.init()
    manager.stop_managers()


def _player_of(**managers):
    class Manager(ManagersManager):
        def __init__(self):
            super().__init__()
            self.managers = managers
            self.init()

    return Manager()


class _Grid(ManagerBase):
    name = "grid"

    @property
    def does(self):
        return {"undo": lambda: "undone"}

    @property
    def asks(self):
        return {"is_mode": lambda mode: mode == "free"}

    @property
    def menus(self):
        return {"sizes_menu": lambda: ["2 x 2"]}

    @property
    def commands(self):
        return {"layout_order": lambda: ["a"]}


def test_the_app_lists_the_managers_every_system_has():
    """Under their names, with their classes, for ty: a new one goes there
    too. One of some systems is left out, no other can count on it."""

    everywhere = {m.name: m.__name__ for m in MANAGERS if m.platforms == set(PLATFORMS)}

    assert App.__annotations__ == everywhere


def test_managers_reach_each_other_once_made():
    seen = []

    class First(ManagerBase):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            seen.append(hasattr(self._app, "grid"))

        def start(self):
            seen.append(self._app.grid)

    player = _player_of(first=First, grid=_Grid)

    assert seen == [False, player._managers_inst["grid"]]
    assert player.app.grid is player._managers_inst["grid"]


def test_commands_are_named_with_their_manager_but_for_code():
    commands = _player_of(grid=_Grid)._context.commands

    assert commands.resolve("grid.undo")() == "undone"
    assert commands.resolve(("grid.is_mode", "free"))()
    assert commands.resolve("grid.sizes_menu")() == ["2 x 2"]
    assert commands.layout_order() == ["a"]
    assert set(commands) == {
        "grid.undo",
        "grid.is_mode",
        "grid.sizes_menu",
        "layout_order",
    }


def test_a_bare_name_two_managers_give_is_refused():
    with pytest.raises(ValueError, match="other has conflicting commands"):
        _player_of(grid=_Grid, other=_Grid)


def test_a_name_a_manager_gives_as_two_kinds_is_refused():
    class Twice(ManagerBase):
        @property
        def does(self):
            return {"it": print}

        @property
        def asks(self):
            return {"it": print}

    with pytest.raises(ValueError, match=r"twice\.it"):
        _player_of(twice=Twice)
