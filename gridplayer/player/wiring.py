"""What the managers connect and filter, as one map.

player.py once showed it at a glance: what is connected to what, and in what
order. Spread over the managers, it is put together here from what they
declare, without making one, for every platform at once. `just wiring`
(scripts/wiring.py) writes it to docs/wiring/MANAGERS.md, and a test fails while
that is out of date.
"""

import inspect
import sys
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from functools import partial
from typing import TYPE_CHECKING, Generic, TypeVar

from PyQt6.QtCore import QObject, pyqtSignal

from gridplayer.settings import default_value

if TYPE_CHECKING:
    from gridplayer.player.managers.base import ManagerBase


PLATFORMS = ("windows", "linux", "macos")
_PLATFORM_NAMES = {"windows": "Windows", "linux": "Linux", "macos": "macOS"}

# the player itself, which a connection names as "s."
PLAYER = "player"
_PLAYER_PREFIX = "s"

# a video block, in what a manager connects to each
BLOCK = "block"
# after the name of a slot told which block it is
_WITH_BLOCK = "(block)"

Endpoint = tuple[str, str]
# the settings, and the slot called when any of them changes
Heard = tuple[tuple[str, ...], Endpoint]

_T = TypeVar("_T")
_T_co = TypeVar("_T_co", covariant=True)


@dataclass(frozen=True)
class Declarations:
    """What a player is made of: its managers by name, in the order made,
    the connections each declares, its two lists of event filters, and the
    parts of its video blocks."""

    managers: Mapping[str, "type[ManagerBase]"] = field(default_factory=dict)
    connections: dict[str, list[tuple[str, str]]] = field(default_factory=dict)
    event_filters: list[str] = field(default_factory=list)
    global_event_filters: list[str] = field(default_factory=list)
    # the parts of every video block, by the name it keeps each under
    block_parts: Mapping[str, type] = field(default_factory=dict)
    # the names of the managers that plugins added
    of_plugins: frozenset[str] = frozenset()

    def class_name(self, manager: str) -> str:
        """A manager's class as the maps have it, a plugin's marked."""

        name = self.managers[manager].__name__
        return f"{name} (plugin)" if manager in self.of_plugins else name


def current_platform() -> str:
    if sys.platform == "win32":
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def endpoint(manager: str, name: str) -> Endpoint:
    """The manager and the attribute a name in `manager`'s connections
    stands for: "warning" is its own, "dialogs.warning" another's."""

    if "." in name:
        manager, name = name.split(".")

    if manager == _PLAYER_PREFIX:
        manager = PLAYER

    return manager, name


def in_order(
    connections: dict[str, list[tuple[str, str]]],
) -> Iterator[tuple[Endpoint, Endpoint]]:
    """Each connection's signal and slot, in the order they are connected:
    the order Qt calls a signal's slots in."""

    for manager, pairs in connections.items():
        for signal, slot in pairs:
            yield endpoint(manager, signal), endpoint(manager, slot)


def signals(declarations: Declarations) -> dict[Endpoint, list[Endpoint]]:
    """Each signal and the slots it calls, in the order called."""

    slots: dict[Endpoint, list[Endpoint]] = {}
    for signal, slot in in_order(declarations.connections):
        slots.setdefault(signal, []).append(slot)
    return slots


@dataclass(frozen=True)
class BlockConnection:
    signal: Endpoint
    slot: Endpoint
    # whether the slot is given the block first
    is_told_which: bool


def block_connections(managers: Mapping[str, type]) -> list[BlockConnection]:
    """What each video block is connected to as it is made, in that order."""

    return [
        BlockConnection(
            endpoint(name, signal),
            endpoint(name, slot.removesuffix(_WITH_BLOCK)),
            slot.endswith(_WITH_BLOCK),
        )
        for name, manager in managers.items()
        for signal, slot in getattr(manager, "block_connections", ())
    ]


def connect_block(manager: "ManagerBase", block: QObject) -> None:
    """A new video block connected as its manager declares."""

    owners = {manager.name: manager, BLOCK: block}

    for connection in block_connections({manager.name: type(manager)}):
        signal, slot = (
            getattr(owners[owner], name)
            for owner, name in (connection.signal, connection.slot)
        )
        signal.connect(partial(slot, block) if connection.is_told_which else slot)


def settings_heard(managers: Mapping[str, type]) -> list[Heard]:
    """What the managers want to hear of, in the order they are told."""

    return [
        ((settings,) if isinstance(settings, str) else settings, (name, slot))
        for name, manager in managers.items()
        for settings, slot in getattr(manager, "on_settings", ())
    ]


def settings_heard_in_blocks(parts: Mapping[str, type]) -> list[Heard]:
    """What the parts of a video block want to hear of, told after the
    managers, each part in every block."""

    return settings_heard({f"{BLOCK}.{name}": part for name, part in parts.items()})


def _settings_problems(owners: Mapping[str, type], heard_of: list[Heard]) -> list[str]:
    found = []
    slots: set[Endpoint] = set()

    for settings, slot in heard_of:
        # told once of all it hears of, not once by each entry
        if slot in slots:
            found.append(f"{_name(slot)} in on_settings twice")
        slots.add(slot)

        owner = owners[slot[0]]
        method = getattr(owner, slot[1], None)
        if not callable(method) or isinstance(method, pyqtSignal):
            found.append(f"{_name(slot)} is no method of {owner.__name__}")
        elif not _takes_nothing(method):
            found.append(f"{_name(slot)} is called with nothing, but asks for more")

        for setting in settings:
            try:
                default_value(setting)
            except KeyError:
                found.append(f"{_name(slot)} hears of no setting {setting}")

    return found


def _takes_nothing(method: Callable) -> bool:
    """Called on its manager with no arguments."""

    try:
        inspect.signature(method).bind(None)
    except TypeError:
        return False
    return True


def _end_problem(end: Endpoint, owner: type, *, is_signal: bool) -> str | None:
    """What is wrong with one end of a connection, None if nothing is."""

    attr = getattr(owner, end[1], None)
    if is_signal and not isinstance(attr, pyqtSignal):
        return f"{_name(end)} is no signal of {owner.__name__}"
    if not is_signal and not (callable(attr) or isinstance(attr, pyqtSignal)):
        return f"{_name(end)} is no slot of {owner.__name__}"
    return None


def block_problems(managers: Mapping[str, type], block: type) -> list[str]:
    """The same as `problems`, of what is connected to each video block."""

    found = []
    seen = set()

    for connection in block_connections(managers):
        signal, slot = connection.signal, connection.slot
        line = f"{_name(signal)} -> {_name(slot)}"

        if (signal, slot) in seen:
            found.append(f"{line} twice")
        seen.add((signal, slot))

        # one of the two is the block's, the other the manager's own
        if (signal[0] == BLOCK) is (slot[0] == BLOCK):
            found.append(f"{line} is not between a manager and a block")
            continue
        if connection.is_told_which and slot[0] == BLOCK:
            found.append(f"{line}: a block is not told which it is")

        for end, is_signal in ((signal, True), (slot, False)):
            owner = block if end[0] == BLOCK else managers.get(end[0])
            if owner is None:
                found.append(f"{_name(end)}: no manager {end[0]}")
            elif problem := _end_problem(end, owner, is_signal=is_signal):
                found.append(problem)

    return found


def problems(declarations: Declarations, player: type) -> list[str]:
    """What names nothing, or is there twice: found here rather than when
    the player is made."""

    managers = declarations.managers

    found = [
        f"connections of {manager}, which is no manager"
        for manager in declarations.connections
        if manager not in managers
    ]

    for kind, names in (
        ("event filter", declarations.event_filters),
        ("app event filter", declarations.global_event_filters),
    ):
        found += [
            f"{kind} {n}, which is no manager" for n in names if n not in managers
        ]
        found += [f"{kind} {n} twice" for n in sorted(set(names)) if names.count(n) > 1]

    def owner_of(manager: str) -> type | None:
        return player if manager == PLAYER else managers.get(manager)

    seen = set()
    for signal, slot in in_order(declarations.connections):
        if (signal, slot) in seen:
            found.append(f"{_name(signal)} -> {_name(slot)} twice")
        seen.add((signal, slot))

        for end, is_signal in ((signal, True), (slot, False)):
            owner = owner_of(end[0])
            if owner is None:
                found.append(f"{_name(end)}: no manager {end[0]}")
                continue

            if problem := _end_problem(end, owner, is_signal=is_signal):
                found.append(problem)

    parts = declarations.block_parts

    return [
        *found,
        *_settings_problems(managers, settings_heard(managers)),
        *_settings_problems(
            {f"{BLOCK}.{name}": part for name, part in parts.items()},
            settings_heard_in_blocks(parts),
        ),
    ]


def undeclared_slots(
    owners: dict[str, QObject], declarations: Declarations, block_count: int = 0
) -> list[str]:
    """Each public signal of a running player's managers (and of the player,
    as `PLAYER`) holding other slots than it declares: one connected in
    code, which the map doesn't show. A signal whose name starts with "_"
    is its manager's own business (a hop to the GUI thread, say).

    block_count: how many video blocks were made, each connected as declared.
    One closed since counts too: PyQt keeps what called its slot, which does
    nothing by then.

    Asked of the player as it stands: a connection made later, as a window
    opens, is seen only once made."""

    declared_slots = signals(declarations)
    for connection in block_connections(declarations.managers):
        declared_slots.setdefault(connection.signal, []).extend(
            [connection.slot] * block_count
        )
    found = []

    for name, owner in owners.items():
        for attr in sorted(dir(type(owner))):
            if attr.startswith("_") or hasattr(QObject, attr):
                continue
            if not isinstance(getattr(type(owner), attr, None), pyqtSignal):
                continue

            held = owner.receivers(getattr(owner, attr))
            wanted = len(declared_slots.get((name, attr), []))
            if held != wanted:
                found.append(f"{name}.{attr}: {held} slots, {wanted} declared")

    return found


# put together from every platform


@dataclass(frozen=True)
class Tagged(Generic[_T_co]):
    value: _T_co
    platforms: frozenset[str]

    def tag(self) -> str:
        if self.platforms == frozenset(PLATFORMS):
            return ""
        return ", ".join(_PLATFORM_NAMES[p] for p in PLATFORMS if p in self.platforms)


def merged(lists: dict[str, Sequence[_T]]) -> list[Tagged[_T]]:
    """One list from each platform's: an item some lack goes after the one
    it follows. Two platforms giving their common items in different orders
    is an error: no one list would say either."""

    order: list[_T] = []
    for platform, items in lists.items():
        last = -1
        for item in items:
            if item in order:
                index = order.index(item)
                if index < last:
                    raise ValueError(f"{item} comes in another order on {platform}")
                last = index
            else:
                last += 1
                order.insert(last, item)

    return [
        Tagged(item, frozenset(p for p, items in lists.items() if item in items))
        for item in order
    ]


@dataclass(frozen=True)
class Map:
    managers: list[Tagged[tuple[str, str, str]]]
    signals: dict[Endpoint, list[Tagged[Endpoint]]]
    signal_platforms: dict[Endpoint, Tagged[Endpoint]]
    block_connections: list[Tagged[BlockConnection]]
    settings: list[Tagged[Heard]]
    global_event_filters: list[Tagged[str]]
    event_filters: list[Tagged[str]]


def build(declared: Callable[[str], Declarations]) -> Map:
    """The map of every platform's declarations."""

    each = {platform: declared(platform) for platform in PLATFORMS}

    managers = merged(
        {
            p: [
                (n, d.class_name(n), ", ".join(getattr(c, "after", ())))
                for n, c in d.managers.items()
            ]
            for p, d in each.items()
        }
    )

    each_signals = {p: signals(d) for p, d in each.items()}
    signal_names = sorted({s for slots in each_signals.values() for s in slots})

    return Map(
        managers=managers,
        signals={
            signal: merged(
                {
                    p: slots[signal]
                    for p, slots in each_signals.items()
                    if signal in slots
                }
            )
            for signal in signal_names
        },
        signal_platforms={
            signal: Tagged(
                signal,
                frozenset(p for p, slots in each_signals.items() if signal in slots),
            )
            for signal in signal_names
        },
        block_connections=merged(
            {p: block_connections(d.managers) for p, d in each.items()}
        ),
        settings=merged(
            {
                p: [
                    *settings_heard(d.managers),
                    *settings_heard_in_blocks(d.block_parts),
                ]
                for p, d in each.items()
            }
        ),
        global_event_filters=merged(
            {p: d.global_event_filters for p, d in each.items()}
        ),
        event_filters=merged({p: d.event_filters for p, d in each.items()}),
    )


# written out

_HEAD = """\
# Managers

What the managers connect, hear of and filter, put together from what they
declare. Made by `just wiring`: don't edit it by hand. A test fails while it is
out of date.

An entry marked with a system is there only on it, a plugin's only while it is
on.
"""


def _name(end: Endpoint) -> str:
    return f"{end[0]}.{end[1]}"


def _line(text: str, tagged: Tagged[object], width: int) -> str:
    tag = tagged.tag()
    if not tag:
        return text
    return f"{text.ljust(width)}  [{tag}]"


def _numbered(
    entries: Sequence[tuple[str, Tagged[object]]], indent: str = ""
) -> list[str]:
    digits = len(str(len(entries)))
    texts = [
        f"{indent}{str(n).rjust(digits)}. {text}"
        for n, (text, _) in enumerate(entries, start=1)
    ]
    width = max((len(t) for t in texts), default=0)
    return [
        _line(t, tagged, width) for t, (_, tagged) in zip(texts, entries, strict=True)
    ]


def _block(lines: list[str]) -> list[str]:
    return ["```text", *lines, "```", ""]


def _manager_line(
    manager: tuple[str, str, str], name_width: int, class_width: int
) -> str:
    name, class_name, after = manager
    line = f"{name.ljust(name_width)}  {class_name}"
    if after:
        line = f"{line.ljust(name_width + 2 + class_width)}  after {after}"
    return line


def _block_lines(
    connections: Sequence[Tagged[BlockConnection]],
) -> list[tuple[str, Tagged[object]]]:
    width = max((len(_name(t.value.signal)) for t in connections), default=0)
    lines: list[tuple[str, Tagged[object]]] = []
    for tagged in connections:
        connection = tagged.value
        slot = _name(connection.slot)
        if connection.is_told_which:
            slot += _WITH_BLOCK
        lines.append((f"{_name(connection.signal).ljust(width)}  -> {slot}", tagged))
    return lines


def render(wiring_map: Map) -> str:
    out = [
        _HEAD,
        "## Order",
        "",
        "In the order they are made and started, after those each names;",
        "stopped the other way round as the player closes.",
        "",
    ]

    name_width = max(len(t.value[0]) for t in wiring_map.managers)
    class_width = max(len(t.value[1]) for t in wiring_map.managers)
    out += _block(
        _numbered(
            [
                (_manager_line(t.value, name_width, class_width), t)
                for t in wiring_map.managers
            ]
        )
    )

    out += [
        "## Signals",
        "",
        "Each signal and the slots it calls, in the order called: the order they",
        "are connected in. A signal of `player` is the player window's own.",
        "",
    ]
    lines: list[str] = []
    for signal, slots in wiring_map.signals.items():
        if lines:
            lines.append("")
        heading = wiring_map.signal_platforms[signal]
        lines.append(_line(_name(signal), heading, 0))
        # a slot is marked only where it is not on every system its signal is
        lines += _numbered(
            [
                (_name(t.value), Tagged(t.value, frozenset(PLATFORMS)))
                if t.platforms == heading.platforms
                else (_name(t.value), t)
                for t in slots
            ],
            indent="    ",
        )
    out += _block(lines)

    out += [
        "## Video blocks",
        "",
        "What each video block is connected to as it is made, in that order. A slot",
        "marked `(block)` is told which block it is.",
        "",
    ]
    out += _block(_numbered(_block_lines(wiring_map.block_connections)))

    out += [
        "## Settings",
        "",
        "Each slot called when the value in effect of a setting under it has",
        "changed, in the order called. One of `block` is called on that part of",
        "every video block.",
        "",
    ]
    lines = []
    told = _numbered([(_name(t.value[1]), t) for t in wiring_map.settings])
    for line, heard in zip(told, wiring_map.settings, strict=True):
        lines += [line, *(f"    {setting}" for setting in heard.value[0])]
    out += _block(lines)

    out += [
        "## Event filters",
        "",
        "Every event of the application, in the order asked: the first to take",
        "one keeps it from the rest.",
        "",
    ]
    out += _block(_numbered([(t.value, t) for t in wiring_map.global_event_filters]))
    out += [
        "The player window's, in the order asked: what is sent to the window,",
        "and a drag or a drop a video's overlay passes on (`filter_event`).",
        "",
    ]
    out += _block(_numbered([(t.value, t) for t in wiring_map.event_filters]))

    return "\n".join(out).rstrip("\n") + "\n"
