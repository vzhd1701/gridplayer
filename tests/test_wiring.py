import ast
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QEvent, QObject, pyqtSignal
from PyQt6.QtWidgets import QApplication

from gridplayer.player import wiring
from gridplayer.player.manager import ManagersManager
from gridplayer.player.managers.base import ManagerBase
from gridplayer.player.player import MANAGERS, Player, declared, made_order
from gridplayer.player.wiring import PLATFORMS, Declarations, Tagged
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_guards import VideoBlockPart

DOCS = Path(__file__).resolve().parent.parent / "docs"
MAP_FILE = DOCS / "wiring" / "MANAGERS.md"


def test_the_map_is_up_to_date():
    written = MAP_FILE.read_bytes().decode("utf-8").replace("\r\n", "\n")

    assert written == wiring.render(wiring.build(declared)), (
        "docs/wiring/MANAGERS.md is out of date: run `just wiring`"
    )


@pytest.mark.parametrize("platform", PLATFORMS)
def test_every_name_names_something(platform):
    assert wiring.problems(declared(platform), Player) == []


class _Speaker(ManagerBase):
    said = pyqtSignal()

    def heard(self): ...


def test_a_misspelt_name_is_found():
    declarations = Declarations(
        managers={"a": _Speaker, "b": _Speaker},
        connections={
            "a": [("sad", "b.heard"), ("said", "b.herd"), ("said", "c.heard")],
            "d": [],
        },
        event_filters=["a", "a"],
        global_event_filters=["e"],
    )

    assert wiring.problems(declarations, Player) == [
        "connections of d, which is no manager",
        "event filter a twice",
        "app event filter e, which is no manager",
        "a.sad is no signal of _Speaker",
        "b.herd is no slot of _Speaker",
        "c.heard: no manager c",
    ]


def test_a_connection_made_twice_is_found():
    declarations = Declarations(
        managers={"a": _Speaker, "b": _Speaker},
        connections={"a": [("said", "b.heard")], "b": [("a.said", "heard")]},
    )

    assert wiring.problems(declarations, Player) == ["a.said -> b.heard twice"]


def test_the_player_is_named_as_s():
    declarations = Declarations(
        managers={"a": _Speaker},
        connections={"a": [("s.restore_requested", "heard")]},
    )

    assert wiring.signals(declarations) == {
        ("player", "restore_requested"): [("a", "heard")]
    }
    assert wiring.problems(declarations, Player) == []


def test_platforms_merge_in_order_and_are_marked():
    merged = wiring.merged(
        {
            "windows": ["a", "b", "w", "c"],
            "linux": ["a", "b", "c", "l"],
            "macos": ["a", "m", "b", "c"],
        }
    )

    assert [t.value for t in merged] == ["a", "m", "b", "w", "c", "l"]
    assert {t.value: t.tag() for t in merged} == {
        "a": "",
        "m": "macOS",
        "b": "",
        "w": "Windows",
        "c": "",
        "l": "Linux",
    }


def test_platforms_in_another_order_cannot_merge():
    with pytest.raises(ValueError, match="another order"):
        wiring.merged({"windows": ["a", "b"], "linux": ["b", "a"]})


def test_a_tag_names_the_systems_in_one_order():
    assert Tagged("x", frozenset({"macos", "windows"})).tag() == "Windows, macOS"


class _Recorder(ManagerBase):
    said = pyqtSignal()

    calls: list

    def first(self):
        self.calls.append((self.objectName(), "first"))

    def second(self):
        self.calls.append((self.objectName(), "second"))


def test_slots_are_called_in_the_order_the_map_shows():
    connections = {
        "b": [("a.said", "second"), ("a.said", "first")],
        "a": [("said", "b.first"), ("said", "second")],
    }

    class Manager(ManagersManager):
        def __init__(self):
            super().__init__()
            self.managers = {"a": _Recorder, "b": _Recorder}
            self.connections = connections

            self.init()

    manager = Manager()
    calls = []
    for name, instance in manager._managers_inst.items():
        instance.setObjectName(name)
        instance.calls = calls

    manager._managers_inst["a"].said.emit()

    mapped = wiring.signals(Declarations(connections=connections))
    assert calls == mapped[("a", "said")]


class _Listener(ManagerBase):
    calls: list

    def shown(self):
        self.calls.append((self.objectName(), "shown"))

    def timed(self):
        self.calls.append((self.objectName(), "timed"))

    def asks_for_more(self, value): ...


_SHOW, _TIMEOUT = "playlist/overlay_show", "playlist/overlay_timeout"


def _listening(*on_settings):
    return type("L", (_Listener,), {"on_settings": on_settings})


def test_a_change_is_told_in_the_order_the_map_shows():
    managers = {
        "a": _listening((_TIMEOUT, "timed"), ((_SHOW, _TIMEOUT), "shown")),
        "b": _listening((_TIMEOUT, "timed"), (_SHOW, "shown")),
    }

    class Manager(ManagersManager):
        def __init__(self):
            super().__init__()
            self.managers = managers

            self.init()

    manager = Manager()
    calls = []
    for name, instance in manager._managers_inst.items():
        instance.setObjectName(name)
        instance.calls = calls

    PlaylistSettings().set(_TIMEOUT, 12)

    mapped = wiring.settings_heard(managers)
    assert calls == [slot for settings, slot in mapped if _TIMEOUT in settings]
    assert calls == [("a", "timed"), ("a", "shown"), ("b", "timed")]


def test_a_wrong_name_in_on_settings_is_found():
    declarations = Declarations(
        managers={
            "a": _listening(
                ("playlist/overlay_shown", "shown"),
                (_SHOW, "timid"),
                (_SHOW, "asks_for_more"),
                (_TIMEOUT, "shown"),
            )
        }
    )

    assert wiring.problems(declarations, Player) == [
        "a.shown hears of no setting playlist/overlay_shown",
        "a.timid is no method of L",
        "a.asks_for_more is called with nothing, but asks for more",
        "a.shown in on_settings twice",
    ]


class _PartListening(VideoBlockPart):
    on_settings = ((_SHOW, "shown"), (_TIMEOUT, "timed"), ("no/such", "gone"))

    def shown(self): ...

    def timed(self): ...


def test_a_part_is_told_in_every_block_after_the_managers():
    calls = []
    blocks = [
        SimpleNamespace(
            loop=SimpleNamespace(
                shown=partial(calls.append, (i, "shown")),
                timed=partial(calls.append, (i, "timed")),
            )
        )
        for i in range(2)
    ]
    part = type("P", (_PartListening,), {"on_settings": _PartListening.on_settings[:2]})

    class Manager(ManagersManager):
        def __init__(self):
            super().__init__()
            self.managers = {"a": _listening((_TIMEOUT, "timed"))}
            self.block_parts = {"loop": part}
            self._context.video_blocks = blocks

            self.init()

    manager = Manager()
    listener = manager._managers_inst["a"]
    listener.setObjectName("a")
    listener.calls = calls

    PlaylistSettings().set(_TIMEOUT, 12)

    assert calls == [("a", "timed"), (0, "timed"), (1, "timed")]


def test_a_wrong_name_in_a_parts_on_settings_is_found():
    declarations = Declarations(block_parts={"loop": _PartListening})

    assert wiring.problems(declarations, Player) == [
        "block.loop.gone is no method of _PartListening",
        "block.loop.gone hears of no setting no/such",
    ]


class _Filter(ManagerBase):
    asked: list

    def eventFilter(self, event_object, event):
        if event.type() == QEvent.Type.User:
            self.asked.append(self.objectName())
        return False


def _filtering(names):
    class Manager(ManagersManager):
        def __init__(self):
            super().__init__()
            self.managers = dict.fromkeys(names, _Filter)
            self.event_filters = list(names)

            self.init()

    manager = Manager()
    asked = []
    for name, instance in manager._managers_inst.items():
        instance.setObjectName(name)
        instance.asked = asked
    return manager, asked


def test_what_is_sent_to_the_player_window_is_asked_in_the_lists_order():
    names = ["a", "b", "c"]
    manager, asked = _filtering(names)

    QApplication.sendEvent(manager, QEvent(QEvent.Type.User))

    assert asked == names


def test_what_an_overlay_passes_on_is_asked_in_the_lists_order():
    names = ["a", "b", "c"]
    manager, asked = _filtering(names)

    manager.filter_event(QEvent(QEvent.Type.User))

    assert asked == names


def test_a_slot_connected_in_code_is_found():
    declarations = Declarations(
        managers={"a": _Speaker, "b": _Speaker},
        connections={"a": [("said", "b.heard")]},
    )

    class Manager(ManagersManager):
        def __init__(self):
            super().__init__()
            self.managers = declarations.managers
            self.connections = declarations.connections

            self.init()

    manager = Manager()
    owners = manager._managers_inst
    assert wiring.undeclared_slots(owners, declarations) == []

    owners["a"].said.connect(owners["b"].heard)
    owners["b"].said.connect(owners["a"].heard)

    assert wiring.undeclared_slots(owners, declarations) == [
        "a.said: 2 slots, 1 declared",
        "b.said: 1 slots, 0 declared",
    ]


class _Block(QObject):
    moved = pyqtSignal(int)

    def __init__(self):
        super().__init__()
        self.heard = []

    def pause(self, is_paused):
        self.heard.append(is_paused)


class _Leader(ManagerBase):
    name = "leader"
    paused = pyqtSignal(bool)

    block_connections = (
        ("block.moved", "follow(block)"),
        ("block.moved", "count"),
        ("paused", "block.pause"),
    )

    def __init__(self):
        super().__init__(context=None)
        self.calls = []

    def follow(self, block, to):
        self.calls.append((block, to))

    def count(self, to):
        self.calls.append(to)


def test_a_block_is_connected_as_its_manager_declares():
    leader, first, second = _Leader(), _Block(), _Block()
    for block in (first, second):
        wiring.connect_block(leader, block)

    second.moved.emit(5)
    leader.paused.emit(True)

    assert leader.calls == [(second, 5), 5]
    assert first.heard == second.heard == [True]


def test_blocks_open_are_counted_in_what_is_declared():
    leader = _Leader()
    declarations = Declarations(managers={"leader": _Leader})
    owners = {"leader": leader}

    blocks = [_Block(), _Block()]
    for block in blocks:
        wiring.connect_block(leader, block)

    assert wiring.undeclared_slots(owners, declarations, len(blocks)) == []
    assert wiring.undeclared_slots(owners, declarations, 1) == [
        "leader.paused: 2 slots, 1 declared"
    ]


@pytest.mark.parametrize("platform", PLATFORMS)
def test_every_name_of_the_blocks_connections_names_something(platform):
    managers = declared(platform).managers

    assert wiring.block_connections(managers)
    assert wiring.block_problems(managers, VideoBlock) == []


@pytest.mark.parametrize("platform", PLATFORMS)
def test_only_the_video_blocks_manager_is_connected_to_the_blocks(platform):
    """It makes them, and connects itself alone: another's would be on the map
    and never made."""

    connected = wiring.block_connections(declared(platform).managers)

    assert {
        end[0]
        for c in connected
        for end in (c.signal, c.slot)
        if end[0] != wiring.BLOCK
    } == {"video_blocks"}


def test_a_wrong_name_in_a_blocks_connections_is_found():
    wrong = (
        ("block.moved", "follow(block)"),
        ("block.moved", "follow"),
        ("block.mooved", "count"),
        ("paused", "block.paws"),
        ("paused", "count"),
        ("paused", "block.pause(block)"),
        ("other.paused", "block.pause"),
    )
    managers = {"leader": type("L", (_Leader,), {"block_connections": wrong})}

    assert wiring.block_problems(managers, _Block) == [
        "block.moved -> leader.follow twice",
        "block.mooved is no signal of _Block",
        "block.paws is no slot of _Block",
        "leader.paused -> leader.count is not between a manager and a block",
        "leader.paused -> block.pause: a block is not told which it is",
        "other.paused: no manager other",
    ]


def _connected_in_code(source: str, signals: set[str]) -> list[str]:
    """The signals of a block connected in a manager's code: `x.sync_view.connect`,
    or `(x.sync_view, slot)` for qt_connect. One of the manager's own, on `self`,
    is not a block's."""

    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Attribute) and node.attr == "connect":
            signal = node.value
        elif isinstance(node, ast.Tuple) and len(node.elts) == 2:
            signal = node.elts[0]
        else:
            continue

        if (
            isinstance(signal, ast.Attribute)
            and signal.attr in signals
            and not (isinstance(signal.value, ast.Name) and signal.value.id == "self")
        ):
            found.append(f"{signal.attr}, line {signal.lineno}")
    return found


def test_a_block_s_signal_connected_in_code_is_found():
    source = """
vb.sync_view.connect(self.sync_view)
qt_connect((block.sync_rate, self.sync_rate), (self.sync_time, block.seek))
self.sync_view.connect(vb.follow)
"""

    assert sorted(_connected_in_code(source, {"sync_view", "sync_rate"})) == [
        "sync_rate, line 3",
        "sync_view, line 2",
    ]


def test_no_manager_connects_a_block_s_signal_in_code():
    signals = {
        name
        for name, value in vars(VideoBlock).items()
        if isinstance(value, pyqtSignal)
    }
    player = Path(wiring.__file__).parent

    found = {
        path.name: connected
        for path in player.rglob("*.py")
        if (connected := _connected_in_code(path.read_text(encoding="utf-8"), signals))
    }

    assert found == {}


def _named(name, after=(), platforms=PLATFORMS):
    return type(
        name,
        (ManagerBase,),
        {"name": name, "after": after, "platforms": frozenset(platforms)},
    )


def test_a_manager_is_made_after_those_it_names():
    a, b, c = _named("a", after=("c",)), _named("b"), _named("c")

    assert made_order([a, b, c], [a, b, c]) == [b, c, a]


def test_the_order_given_holds_where_nothing_says_otherwise():
    managers = [_named(n) for n in "dcba"]

    assert made_order(managers, managers) == managers


def test_after_one_missing_on_this_system_is_passed_over():
    windows_only = _named("w", platforms=("windows",))
    a = _named("a", after=("w",))

    assert made_order([a], [a, windows_only]) == [a]


@pytest.mark.parametrize(
    ("managers", "error"),
    [
        ([_named("a", after=("nope",))], "no manager"),
        ([_named("a", after=("b",)), _named("b", after=("a",))], "each other"),
        ([_named("a"), _named("a")], "twice"),
        ([_named("")], "not at all"),
    ],
)
def test_a_wrong_order_is_refused(managers, error):
    with pytest.raises(ValueError, match=error):
        made_order(managers, managers)


def test_every_manager_of_the_player_has_a_name_of_its_own():
    names = [m.name for m in MANAGERS]

    assert all(names)
    assert len(set(names)) == len(names)


def test_filters_go_by_place_a_tie_to_the_manager_made_first():
    from gridplayer.player.managers.base import EventFilter, FilterScope
    from gridplayer.player.player import _filters

    def manager(*filters):
        return type("M", (ManagerBase,), {"event_filters": filters})

    app, window = FilterScope.APP, FilterScope.PLAYER
    managers = {
        "late": manager(EventFilter(app, 30)),
        "both": manager(EventFilter(app, 10), EventFilter(window, 20)),
        "tie_made_first": manager(EventFilter(window, 5)),
        "tie_made_next": manager(EventFilter(window, 5)),
        "none": manager(),
    }

    assert _filters(managers, app) == ["both", "late"]
    assert _filters(managers, window) == ["tie_made_first", "tie_made_next", "both"]
