"""What the managers' commands are, and what names each, as one map.

A command is a name in one table (`ctx.commands`). The actions and the menus
name one with its manager, `grid.undo`, and it is of one kind, by where the
manager gives it (`does`, `asks` or `menus`): an action's `func`, a check of
its (`check_if`, `show_if`...), or a menu made as it is shown. A video block
or a part of it calls one by its bare name (`commands`). Another manager calls
the method itself: `self._app.closed_videos.remember(...)` (see player/app.py).
Put together here without making a manager, for every platform at once.
`just wiring` (scripts/wiring.py) writes it to docs/wiring/COMMANDS.md, beside the
wiring map, and a test fails while that is out of date.
"""

import ast
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from gridplayer.player.wiring import PLATFORMS, Declarations, Tagged, merged
from gridplayer.utils.command_helpers import AND, NOT, OR

# what in an action, a submenu or a menu's item names a command
ROLES = (
    "func",
    "check_if",
    "enable_if",
    "show_if",
    "inline_if",
    "toggle",
    "value_getter",
    "menu_generator",
)

DOES, ASKS, MENUS = KINDS = ("does", "asks", "menus")


def kind_for(role: str) -> str:
    """The kind of command a role takes."""

    return {"func": DOES, "menu_generator": MENUS}.get(role, ASKS)


# the methods of the table itself
_TABLE_METHODS = frozenset({"resolve", "update"})


class _Anything:
    """Whatever a manager's `commands` reads of `self`: only the names in
    the table it gives are wanted, not what they reach."""

    def __getattr__(self, _name: str) -> "_Anything":
        return self

    def __call__(self, *_args: object, **_kwargs: object) -> "_Anything":
        return self


def _names_in(manager: type, table_name: str) -> list[str]:
    table = getattr(manager, table_name, None)
    if not isinstance(table, property) or table.fget is None:
        return []
    return list(table.fget(_Anything()))


def commands_of(manager: type) -> list[str]:
    """The bare names a manager gives to code, in its order."""

    return _names_in(manager, "commands")


def named_commands_of(name: str, manager: type) -> list[tuple[str, str]]:
    """What a manager gives to the actions and the menus: each command,
    "manager.name", and its kind."""

    return [
        (f"{name}.{command}", kind)
        for kind in KINDS
        for command in _names_in(manager, kind)
    ]


def named(value: object) -> Iterator[str]:
    """The commands one role's value names: a name, a name with its
    arguments, or several joined by AND / OR / NOT."""

    if isinstance(value, AND | OR):
        for arg in value.args:
            yield from named(arg)
    elif isinstance(value, NOT):
        yield from named(value.arg)
    elif isinstance(value, tuple) and value and isinstance(value[0], str):
        yield value[0]
    elif isinstance(value, str):
        yield value


def _named_in_source(node: ast.expr) -> Iterator[str]:
    """As `named`, from the code that writes the value."""

    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        yield node.value
    elif isinstance(node, ast.Tuple) and node.elts:
        yield from _named_in_source(node.elts[0])
    elif (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in {"AND", "OR", "NOT"}
    ):
        for arg in node.args:
            yield from _named_in_source(arg)


def _is_table(node: ast.expr, aliases: set[str]) -> bool:
    if isinstance(node, ast.Attribute):
        return node.attr == "commands"
    return isinstance(node, ast.Name) and node.id in aliases


@dataclass
class Uses:
    """What names commands, by command: actions and submenus by role,
    menus made in code and calls from code by module."""

    actions: dict[str, dict[str, int]] = field(
        default_factory=lambda: defaultdict(lambda: defaultdict(int))
    )
    menus: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    # the kinds of command they are named as, and where
    kinds: dict[str, dict[str, set[str]]] = field(
        default_factory=lambda: defaultdict(lambda: defaultdict(set))
    )
    code: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    # what is called of a manager itself, `_app.manager.name`: by manager,
    # then name
    calls: dict[str, dict[str, set[str]]] = field(
        default_factory=lambda: defaultdict(lambda: defaultdict(set))
    )
    # the modules that look a command up by a name worked out as they run
    unseen: set[str] = field(default_factory=set)
    # and those that keep the managers, or one, under another name
    kept_apart: set[str] = field(default_factory=set)


def uses_in_actions(uses: Uses, entries: Mapping[str, Mapping]) -> None:
    for entry_id, entry in entries.items():
        if not isinstance(entry, Mapping):
            continue
        for role in ROLES:
            if role in entry:
                for name in named(entry[role]):
                    uses.actions[name][role] += 1
                    uses.kinds[name][kind_for(role)].add(entry_id)


def _is_app(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "_app"
        and isinstance(node.ctx, ast.Load)
    )


def nodes_of(source: str) -> list[ast.AST]:
    return list(ast.walk(ast.parse(source)))


def _calls_in_source(uses: Uses, module: str, nodes: Iterable[ast.AST]) -> None:
    """What a module calls of the managers, each written in full,
    `self._app.manager.name`: one kept under another name first can't be
    told, and the module is noted for it."""

    in_full = 0
    for node in nodes:
        if (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Attribute)
            and _is_app(node.value.value)
        ):
            uses.calls[node.value.attr][node.attr].add(module)
            in_full += 1

    if in_full != sum(_is_app(node) for node in nodes):
        uses.kept_apart.add(module)


def uses_in_source(uses: Uses, module: str, source: str) -> None:
    """The menus a module makes as they are shown (a dict naming a command
    in a role) and the commands it calls (`ctx.commands.name`, or a name
    the table was given to: `commands = ctx.commands`). One it looks up by
    `getattr` can't be told: the module is noted for it."""

    nodes = nodes_of(source)

    _calls_in_source(uses, module, nodes)

    aliases = {
        target.id
        for node in nodes
        if isinstance(node, ast.Assign)
        and isinstance(node.value, ast.Attribute)
        and node.value.attr == "commands"
        for target in node.targets
        if isinstance(target, ast.Name)
    }

    for node in nodes:
        if isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values, strict=True):
                role = key.value if isinstance(key, ast.Constant) else None
                if isinstance(role, str) and role in ROLES:
                    for name in _named_in_source(value):
                        uses.menus[name].add(module)
                        uses.kinds[name][kind_for(role)].add(module)
        elif (
            isinstance(node, ast.Attribute)
            and _is_table(node.value, aliases)
            and node.attr not in _TABLE_METHODS
        ):
            uses.code[node.attr].add(module)
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "getattr"
            and node.args
            and _is_table(node.args[0], aliases)
        ):
            uses.unseen.add(module)


PACKAGE = Path(__file__).resolve().parent.parent

# read as they are, not as code; and code vendored, which names none
_NOT_READ = (
    "params/actions/",
    "params/menu.py",
    "vlc_player/vlc.py",
    "mpv_player/mpv.py",
)


def module_name(path: str) -> str:
    """How the map names a module: a manager's by its file, the others by
    their path in the package (`widgets/video_block`), and one at its top
    with the package's name, `gridplayer/settings`: there is a manager in a
    `settings` too."""

    name = path.removesuffix(".py")
    if "/" not in name:
        return f"gridplayer/{name}"
    return name.removeprefix("player/managers/")


def sources(package: Path = PACKAGE) -> dict[str, str]:
    """The package's modules that may name a command, by `module_name`."""

    found = {}
    for path in sorted(package.rglob("*.py")):
        relative = path.relative_to(package).as_posix()
        if not relative.startswith(_NOT_READ):
            found[module_name(relative)] = path.read_text("utf-8")
    return found


@dataclass(frozen=True)
class Map:
    # each manager (Tagged with the systems it is on), its commands for the
    # actions and the menus by kind, and those for code
    managers: list[
        Tagged[tuple[str, str, tuple[tuple[str, str], ...], tuple[str, ...]]]
    ]
    uses: Uses


def build(
    declared: Callable[[str], Declarations],
    actions: Mapping[str, Mapping],
    submenus: Mapping[str, Mapping],
    modules: Mapping[str, str],
) -> Map:
    each = {platform: declared(platform) for platform in PLATFORMS}

    managers = merged(
        {
            p: [
                (
                    n,
                    d.class_name(n),
                    tuple(sorted(named_commands_of(n, c))),
                    tuple(sorted(commands_of(c))),
                )
                for n, c in d.managers.items()
            ]
            for p, d in each.items()
        }
    )

    uses = Uses()
    uses_in_actions(uses, actions)
    uses_in_actions(uses, submenus)
    for module, source in modules.items():
        uses_in_source(uses, module, source)

    return Map(managers=managers, uses=uses)


def _wrong_call(manager: type | None, name: str) -> str | None:
    if manager is None:
        return "no such manager"
    if name.startswith("_"):
        return "its manager's own"
    return None if hasattr(manager, name) else "not on its class"


def problems(
    declarations: Declarations,
    actions: Mapping[str, Mapping],
    submenus: Mapping[str, Mapping],
    modules: Mapping[str, str],
) -> list[str]:
    """What names a command no manager gives on this system: an action or
    a submenu, which fails as the menu is made, or a menu made in code or a
    call, which fails as it is reached. One named as what it isn't, a
    question chosen or a command asked for a tick, fails nowhere, so it is
    said here. Two managers giving one name fail as the player is made; it
    is said here too, as is a command looked up by `getattr`, whose name
    can't be checked. What is called of a manager itself has to be on its
    class, and not its own (`_name`)."""

    found = []
    # by the actions and the menus, with its kind, and by code
    kinds: dict[str, str] = {}
    given: dict[str, str] = {}
    for manager, cls in declarations.managers.items():
        for name, kind in named_commands_of(manager, cls):
            if name in kinds:
                found.append(f"{name}: given twice, in {kinds[name]} and {kind}")
            kinds.setdefault(name, kind)
        for name in commands_of(cls):
            if name in given:
                found.append(f"{name}: given by {given[name]} and {manager}")
            given.setdefault(name, manager)

    uses = Uses()
    uses_in_actions(uses, actions)
    uses_in_actions(uses, submenus)
    found += [
        f"{name}: named by an action, given by no manager"
        for name in sorted(uses.actions)
        if name not in kinds
    ]

    in_code = Uses()
    for module, source in modules.items():
        uses_in_source(in_code, module, source)
    found += [
        f"{name}: named in {', '.join(sorted(where))}, given by no manager"
        for names, known in ((in_code.menus, kinds), (in_code.code, given))
        for name, where in sorted(names.items())
        if name not in known
    ]
    found += [
        f"{name}: in {kinds[name]}, named as one of {kind} by {', '.join(sorted(where))}"
        for named_as in (uses.kinds, in_code.kinds)
        for name, by_kind in sorted(named_as.items())
        for kind, where in sorted(by_kind.items())
        if name in kinds and kinds[name] != kind
    ]
    found += [
        f"{module}: looks a command up by getattr, call it by its name"
        for module in sorted(in_code.unseen)
    ]
    found += [
        f"{manager}.{name}: called by {', '.join(sorted(where))}, {wrong}"
        for manager, names in sorted(in_code.calls.items())
        for name, where in sorted(names.items())
        if (wrong := _wrong_call(declarations.managers.get(manager), name))
    ]
    found += [
        f"{module}: keeps a manager under another name, write _app.manager.name"
        for module in sorted(in_code.kept_apart)
    ]

    return found


# written out

_HEAD = """\
# Commands

What each manager gives `ctx.commands`, and what names it. Made by `just
wiring`: don't edit it by hand. A test fails while it is out of date.

A command with its manager's name is for actions (`params/actions/`) and
submenus (`params/menu.py`), counted by the role it has in them, and for the
menus a module makes as they are shown. Before it is its kind: `does` for
what is chosen, `asks` for a tick, a value or whether an item is there,
`menus` for what fills a menu. One without is for the video blocks and their
parts, through `ctx.commands`. After `calls` is what other managers call of the
manager itself, through `self._app`. One that nothing names is marked `-`.
A manager marked with a system is there only on it.
"""

_ROLE_ORDER = {role: n for n, role in enumerate(ROLES)}


def _uses_line(name: str, uses: Uses) -> str:
    parts = []
    if name in uses.actions:
        roles = sorted(uses.actions[name].items(), key=lambda r: _ROLE_ORDER[r[0]])
        parts.append("actions: " + ", ".join(f"{r} {n}" for r, n in roles))
    if name in uses.menus:
        parts.append("menus: " + ", ".join(sorted(uses.menus[name])))
    if name in uses.code:
        parts.append("code: " + ", ".join(sorted(uses.code[name])))
    return " · ".join(parts) or "-"


def render(commands_map: Map) -> str:
    out = [_HEAD]

    for tagged in commands_map.managers:
        manager, class_name, named_commands, bare = tagged.value
        called = commands_map.uses.calls.get(manager, {})
        if not named_commands and not bare and not called:
            continue

        tag = tagged.tag()
        heading = f"## {manager}"
        out += [f"{heading} [{tag}]" if tag else heading, "", f"`{class_name}`", ""]

        kind_width = max(len(kind) for kind in KINDS)
        rows = [
            (
                f"{kind.ljust(kind_width)}  {name}",
                _uses_line(name, commands_map.uses),
            )
            for name, kind in sorted(named_commands, key=lambda c: KINDS.index(c[1]))
        ]
        rows += [(name, _uses_line(name, commands_map.uses)) for name in bare]
        rows += [
            (f"{'calls'.ljust(kind_width)}  {name}", ", ".join(sorted(where)))
            for name, where in sorted(called.items())
        ]

        width = max(len(shown) for shown, _ in rows)
        out += [
            "```text",
            *(f"{shown.ljust(width)}  {used}" for shown, used in rows),
            "```",
            "",
        ]

    return "\n".join(out).rstrip("\n") + "\n"
