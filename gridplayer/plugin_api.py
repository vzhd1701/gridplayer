"""What a plugin adds to the app, and through what.

A plugin is a package, or a module, with a `PLUGIN` in it. Its `register` is
called with a `PluginAPI` before the player is made, only for a plugin that is
on. Everything it adds starts with its id: settings "id/...", actions "id....",
its manager's name; its part of a video block is called by the id itself. Its
settings are on a page of its own, opened from its row on the Plugins page. One wrong name, and nothing of it is added.
"""

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import partial
from types import MappingProxyType, ModuleType
from typing import Any

from PyQt6.QtGui import QIcon

from gridplayer import settings
from gridplayer.models.seek_mark import SeekMark
from gridplayer.params import actions, menu, settings_pages
from gridplayer.params.settings_fields import registry
from gridplayer.params.settings_fields.kinds import (
    Indented,
    Page,
    Row,
    Section,
    SettingField,
    Slot,
)
from gridplayer.player import commands_map, player, wiring
from gridplayer.player.managers.base import ManagerBase
from gridplayer.utils import later
from gridplayer.utils.command_helpers import AND, NOT, OR
from gridplayer.utils.later import Text
from gridplayer.utils.plugin_guard import Guard
from gridplayer.widgets import video_block_parts
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_guards import VideoBlockPart


def _is_yes_or_no(answer) -> bool:
    # Qt takes nothing else
    if not isinstance(answer, bool):
        raise TypeError(f"Answered {answer!r}, neither True nor False")
    return answer


def _event_map(answer) -> dict:
    answer = dict(answer)
    if not all(callable(function) for function in answer.values()):
        raise TypeError("What is done of an event isn't a function")
    return answer


def _seek_marks(answer) -> tuple[SeekMark, ...]:
    answer = tuple(answer)
    if not all(isinstance(mark, SeekMark) for mark in answer):
        raise TypeError("What it marks on the seek bar isn't all SeekMarks")
    return answer


def _time_or_none(answer) -> int | None:
    if answer is not None and not isinstance(answer, int):
        raise TypeError(f"Answered {answer!r}, not a time in ms")
    return answer


# what the app goes on with of a plugin's answers
_MANAGER_CHECKS = MappingProxyType(
    {
        "event": _is_yes_or_no,
        "eventFilter": _is_yes_or_no,
        "event_map": _event_map,
    }
)
_PART_CHECKS = MappingProxyType({"seek_marks": _seek_marks, "due_after": _time_or_none})


@dataclass(frozen=True, kw_only=True)
class Plugin:
    id: str
    title: Text
    about: Text
    author: str
    register: Callable[["PluginAPI"], None]
    # the systems it is for
    platforms: frozenset[str] = frozenset(wiring.PLATFORMS)
    # the theme's name for the icon beside its title
    icon: str = "page-plugins"

    @property
    def switch(self) -> str:
        """The setting of whether it is on: off at first, for any of them."""

        return f"plugins/{self.id}"


class PluginAPI:
    """What `register` is given. Nothing is added till it is done."""

    def __init__(self, plugin: Plugin, guard: Guard):
        self._plugin = plugin
        self._id = plugin.id
        self._guard = guard
        # each adds one thing, and gives what takes it away again
        self.additions: list[Callable[[], Callable[[], None]]] = []

    def settings(
        self, defaults: Mapping[str, Any], fields: Iterable[SettingField] = ()
    ) -> None:
        """Its settings, each with its default, and how each is edited, for
        those a page shows."""

        fields = tuple(fields)
        for key in (*defaults, *(field.settings_key for field in fields)):
            self._check(key, key.startswith(f"{self._id}/"))

        self.additions += [
            partial(settings.register, defaults),
            partial(registry.register, fields),
        ]

    def page(self, *items: Section | Row | str, note: str | None = None) -> None:
        """Its settings laid out, on the page its row on the Plugins page
        opens; the note at the top is about all of them."""

        page = Page(
            self._id,
            later.shown(self._plugin.title),
            *items,
            note=note,
            icon=self._plugin.icon,
        )
        self.additions.append(
            partial(settings_pages.register, page, opened_by=self._plugin.switch)
        )

    def actions(self, added: Mapping[str, dict[str, Any]]) -> None:
        """What a shortcut can be set for, as in `params/actions/`."""

        for action_id in added:
            self._check(action_id, action_id.startswith(f"{self._id}."))

        self.additions.append(partial(actions.register, added))

    def menu(self, items: Sequence[str], *, after: str) -> None:
        """Actions of its in the menu, after the item or the submenu named."""

        self.additions.append(partial(menu.register, items, after=after))

    def manager(self, manager: type[ManagerBase]) -> None:
        name = manager.name
        self._check(name, name == self._id or name.startswith(f"{self._id}_"))

        if manager.block_connections:
            raise ValueError(
                f"{name}: block_connections are only the video blocks manager's;"
                " a part of the block can connect to it"
            )

        commands = commands_map.named_commands_of(name, manager)
        tables = {
            kind: [n.removeprefix(f"{name}.") for n, k in commands if k == kind]
            for kind in commands_map.KINDS
        }
        tables["commands"] = commands_map.commands_of(manager)

        guarded = self._guard.guarded(
            manager,
            ManagerBase,
            tables,
            checks=_MANAGER_CHECKS,
            item_checks={"menus": self._checked_items},
        )
        self.additions.append(partial(player.register, guarded))

    def block_part(self, part: type[VideoBlockPart]) -> None:
        """Its part of every video block, `block.<id>`."""

        guarded = self._guard.guarded(part, VideoBlockPart, checks=_PART_CHECKS)
        self.additions.append(partial(video_block_parts.register, self._id, guarded))

    def _checked_items(self, manager: ManagerBase, items) -> list:
        """What fills a menu of its, if every item can be made."""

        items = list(items)
        commands = manager._ctx.commands
        part = video_block_parts.part_classes().get(self._id)

        problems = []
        for item in items:
            if item == "---":
                continue
            wrong = list(_item_problems("a menu's item", item))
            problems += wrong or [
                *(
                    f"{name}: given by no manager"
                    for role in commands_map.ROLES
                    for name in commands_map.named(item.get(role))
                    if name not in commands
                ),
                *_part_problems(self._id, part, item),
            ]
        _raise_any(problems)

        return items

    def _check(self, name: str, is_right: bool) -> None:
        if not is_right:
            raise ValueError(f"{name!r} doesn't start with the plugin's id, {self._id}")


def load(module: ModuleType) -> bool:
    """A plugin's everything added, or nothing of it, and the viewer told."""

    plugin: Plugin = module.PLUGIN
    guard = Guard(plugin.id, plugin.title, module.__name__)
    undos = []

    try:
        api = PluginAPI(plugin, guard)
        plugin.register(api)

        for add in api.additions:
            undos.append(add())  # noqa: PERF401 - those added till one raises

        _check_names(plugin.id)
    except Exception as e:
        for undo in reversed(undos):
            undo()
        guard.fail(e)
        return False

    return True


def _check_names(plugin_id: str) -> None:
    """Nothing added names what isn't there: found as the plugin is loaded,
    or the player couldn't be made."""

    declarations = player.declared(wiring.current_platform())
    part = declarations.block_parts.get(plugin_id)

    found = [
        *wiring.problems(declarations, player.Player),
        *wiring.block_problems(declarations.managers, VideoBlock),
        *commands_map.problems(declarations, actions.ACTIONS, menu.SUBMENUS, {}),
        *(
            problem
            for action_id, action in actions.ACTIONS.items()
            if action_id.startswith(f"{plugin_id}.")
            for problem in (
                *_item_problems(action_id, action),
                *_part_problems(plugin_id, part, action),
            )
        ),
        *(
            f"{key}: a field with no default"
            for key in registry.FIELDS
            if key.startswith(f"{plugin_id}/") and not settings.has_default(key)
        ),
        *(
            problem
            for page in settings_pages.all_pages()
            if page.id == plugin_id
            for problem in _page_problems(page.items)
        ),
    ]
    _raise_any(found)


def _raise_any(problems: Sequence[str]) -> None:
    if problems:
        raise ValueError("; ".join(problems))


def _item_problems(name: str, item) -> Iterator[str]:
    """Why an action, or an item of a menu made in code, couldn't be made."""

    if not isinstance(item, Mapping):
        yield f"{name}: {item!r} is no action"
        return

    if not item.get("func") and not item.get("menu_generator"):
        yield f"{name}: does nothing, no func or menu_generator"

    for key, is_right in (("title", _is_title), ("icon", _is_icon)):
        value = item.get(key)
        # one for off and one for on
        is_pair = isinstance(value, tuple) and len(value) == 2 and item.get("toggle")
        if not all(is_right(one) for one in (value if is_pair else (value,))):
            yield f"{name}: {value!r} is no {key}"

    for role in commands_map.ROLES:
        value = item.get(role)
        if value and not list(commands_map.named(value)):
            yield f"{name}: its {role} is no command's name"


def _is_title(value) -> bool:
    return isinstance(value, str) or callable(value)


def _is_icon(value) -> bool:
    return value is None or isinstance(value, str | QIcon)


def _part_problems(plugin_id: str, part: type | None, item) -> list[str]:
    return [
        f"{command}: no method of its part of a video block"
        for role in commands_map.ROLES
        for command in _named_of_part(plugin_id, item.get(role))
        if not hasattr(part, command.removeprefix(f"{plugin_id}."))
    ]


def _page_problems(items) -> Iterator[str]:
    """What a page shows that isn't there, found before it is opened."""

    for item in items:
        if isinstance(item, SettingField):
            if not settings.has_default(item.settings_key):
                yield f"{item.settings_key}: a field with no default"
        elif isinstance(item, str):
            if item not in registry.FIELDS:
                yield f"{item}: on its page, with no field"
        elif isinstance(item, Slot):
            yield f"{item.name}: a slot, which only the Settings window fills"
        elif isinstance(item, Section | Row | Indented):
            yield from _page_problems(item.items)


def _named_of_part(plugin_id: str, value) -> Iterator[str]:
    """The methods of its part an action names, which come as arguments:
    ("active_block.do", "id.method")."""

    if isinstance(value, AND | OR):
        for arg in value.args:
            yield from _named_of_part(plugin_id, arg)
    elif isinstance(value, NOT):
        yield from _named_of_part(plugin_id, value.arg)
    elif isinstance(value, tuple):
        for arg in value[1:]:
            if isinstance(arg, str) and arg.startswith(f"{plugin_id}."):
                yield arg
