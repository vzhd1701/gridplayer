"""What the managers' commands are, and what names each, as one map.

A command is a name in one table (`ctx.commands`) that the menu, the keys
and the managers themselves reach by: an action's `func`, a check of its
(`check_if`, `show_if`...), a menu made as it is shown, or a call from code.
Put together here without making a manager, for every platform at once.
`just wiring` (scripts/wiring.py) writes it to docs/wiring/COMMANDS.md, beside the
wiring map, and a test fails while that is out of date.
"""

import ast
from collections import defaultdict
from collections.abc import Callable, Iterator, Mapping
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

# the methods of the table itself
_TABLE_METHODS = frozenset({"resolve", "update"})


class _Anything:
    """Whatever a manager's `commands` reads of `self`: only the names in
    the table it gives are wanted, not what they reach."""

    def __getattr__(self, _name):
        return self

    def __call__(self, *_args, **_kwargs):
        return self


def commands_of(manager: type) -> list[str]:
    """The names of the commands a manager gives, in its order."""

    table = getattr(manager, "commands", None)
    if not isinstance(table, property) or table.fget is None:
        return []
    return list(table.fget(_Anything()))


def named(value) -> Iterator[str]:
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
    code: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    # the modules that look a command up by a name worked out as they run
    unseen: set[str] = field(default_factory=set)


def uses_in_actions(uses: Uses, entries: Mapping[str, Mapping]) -> None:
    for entry in entries.values():
        if not isinstance(entry, Mapping):
            continue
        for role in ROLES:
            if role in entry:
                for name in named(entry[role]):
                    uses.actions[name][role] += 1


def uses_in_source(uses: Uses, module: str, source: str) -> None:
    """The menus a module makes as they are shown (a dict naming a command
    in a role) and the commands it calls (`ctx.commands.name`, or a name
    the table was given to: `commands = ctx.commands`). One it looks up by
    `getattr` can't be told: the module is noted for it."""

    tree = ast.parse(source)

    aliases = {
        target.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and isinstance(node.value, ast.Attribute)
        and node.value.attr == "commands"
        for target in node.targets
        if isinstance(target, ast.Name)
    }

    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values, strict=True):
                if isinstance(key, ast.Constant) and key.value in ROLES:
                    for name in _named_in_source(value):
                        uses.menus[name].add(module)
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
    their path in the package (`widgets/video_block`)."""

    name = path.removesuffix(".py")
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
    # each manager (Tagged with the systems it is on) and its commands
    managers: list[Tagged[tuple[str, str, tuple[str, ...]]]]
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
                (n, c.__name__, tuple(sorted(commands_of(c))))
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


def problems(
    declarations: Declarations,
    actions: Mapping[str, Mapping],
    submenus: Mapping[str, Mapping],
    modules: Mapping[str, str],
) -> list[str]:
    """What names a command no manager gives on this system: an action or
    a submenu, which fails as the menu is made, or a menu made in code or a
    call, which fails as it is reached. Two managers giving one name fail
    as the player is made; it is said here too, as is a command looked up
    by `getattr`, whose name can't be checked."""

    found = []
    given: dict[str, str] = {}
    for manager, cls in declarations.managers.items():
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
        if name not in given
    ]

    in_code = Uses()
    for module, source in modules.items():
        uses_in_source(in_code, module, source)
    found += [
        f"{name}: named in {', '.join(sorted(where))}, given by no manager"
        for kind in (in_code.menus, in_code.code)
        for name, where in sorted(kind.items())
        if name not in given
    ]
    found += [
        f"{module}: looks a command up by getattr, call it by its name"
        for module in sorted(in_code.unseen)
    ]

    return found


# written out

_HEAD = """\
# Commands

What each manager gives `ctx.commands`, and what names it. Made by `just
wiring`: don't edit it by hand. A test fails while it is out of date.

A command is named by actions (`params/actions/`) and submenus
(`params/menu.py`), counted by the role it has in them; by the menus a
module makes as they are shown; and by the code that calls it, through
`ctx.commands`. One that nothing names is marked `-`: a slot, or
nothing. A manager marked with a system is there only on it.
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
        manager, class_name, names = tagged.value
        if not names:
            continue

        tag = tagged.tag()
        heading = f"## {manager}"
        out += [f"{heading} [{tag}]" if tag else heading, "", f"`{class_name}`", ""]

        width = max(len(n) for n in names)
        out += [
            "```text",
            *(f"{n.ljust(width)}  {_uses_line(n, commands_map.uses)}" for n in names),
            "```",
            "",
        ]

    return "\n".join(out).rstrip("\n") + "\n"
