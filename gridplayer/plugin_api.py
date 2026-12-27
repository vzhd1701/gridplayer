"""What a plugin adds to the app, and through what.

A plugin is a package, or a module, with a `PLUGIN` in it. Before the player is
made its `settings` is called with a `SettingsAPI`, on or off, for them to be
there to set before it is switched on; then, only if it is on, its `register`
with a `PluginAPI`, for all the rest. One that is off has its `register` called
too, each time the Settings window opens, only to tell what it would put in the
menu: it does nothing but tell the api. Everything it adds starts with its id:
settings "id/...", actions "id....", its manager's name; its part of a video
block is called by the id itself. Its settings are on a page of its own, opened
from its row on the Plugins page. One wrong name, and nothing of what that call
adds is added.
"""

import logging
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import partial
from types import MappingProxyType, ModuleType
from typing import Any

from PyQt6.QtCore import QEvent
from PyQt6.QtGui import QIcon

from gridplayer import settings
from gridplayer.models.seek_mark import SeekMark
from gridplayer.params import actions, menu, settings_pages
from gridplayer.params.keymap import merge_keymap
from gridplayer.params.settings_fields import registry
from gridplayer.params.settings_fields.kinds import (
    Indented,
    InMenu,
    Page,
    Row,
    Section,
    SettingField,
    Slot,
)
from gridplayer.player import commands_map, player, wiring
from gridplayer.player.managers.base import ManagerBase
from gridplayer.settings import Settings
from gridplayer.utils import later
from gridplayer.utils.command_helpers import AND, NOT, OR
from gridplayer.utils.later import Text
from gridplayer.utils.plugin_guard import Guard
from gridplayer.widgets import video_block_parts
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_guards import VideoBlockPart


def _is_yes_or_no(answer: Any) -> bool:
    # Qt takes nothing else
    if not isinstance(answer, bool):
        raise TypeError(f"Answered {answer!r}, neither True nor False")
    return answer


def _event_map(answer: Any) -> dict[QEvent.Type, Callable[..., object]]:
    answer = dict(answer)
    if not all(callable(function) for function in answer.values()):
        raise TypeError("What is done of an event isn't a function")
    return answer


def _seek_marks(answer: Any) -> tuple[SeekMark, ...]:
    answer = tuple(answer)
    if not all(isinstance(mark, SeekMark) for mark in answer):
        raise TypeError("What it marks on the seek bar isn't all SeekMarks")
    return answer


def _time_or_none(answer: Any) -> int | None:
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
    settings: Callable[["SettingsAPI"], None] | None = None
    # the systems it is for
    platforms: frozenset[str] = frozenset(wiring.PLATFORMS)
    # a web page of the author's, for their name to be a link to
    author_url: str = ""
    # the theme's name for the icon beside its title
    icon: str = "page-plugins"

    @property
    def switch(self) -> str:
        """The setting of whether it is on: off at first, for any of them."""

        return f"plugins/{self.id}"


class _Additions:
    """What a plugin adds, put in only once it has said all of it."""

    def __init__(self, plugin: Plugin) -> None:
        self._plugin = plugin
        self._id = plugin.id
        # each adds one thing, and gives what takes it away again
        self.additions: list[Callable[[], Callable[[], None]]] = []

    def add(self, problems: Callable[[str], Iterable[str]]) -> Callable[[], None]:
        """All of it, or nothing if it names what isn't there. Gives what
        takes it all away again."""

        undos: list[Callable[[], None]] = []

        def undo_all() -> None:
            for undo in reversed(undos):
                undo()

        try:
            for add in self.additions:
                undos.append(add())  # noqa: PERF401 - those added till one raises

            _raise_any(list(problems(self._id)))
        except Exception:
            undo_all()
            raise

        return undo_all

    def _check(self, name: str, is_right: bool) -> None:
        if not is_right:
            raise ValueError(f"{name!r} doesn't start with the plugin's id, {self._id}")


class SettingsAPI(_Additions):
    """What a plugin's `settings` is given."""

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

    def page(
        self, *items: Section | Row | Indented | str, note: str | None = None
    ) -> None:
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


class PluginAPI(_Additions):
    """What a plugin's `register` is given. This one, given to a plugin that is
    off, takes only what goes in the menu: nothing of the rest is to run."""

    def actions(self, added: Mapping[str, dict[str, Any]]) -> None:
        """What a shortcut can be set for, as in `params/actions/`."""

        for action_id in added:
            self._check(action_id, action_id.startswith(f"{self._id}."))

        self.additions.append(partial(actions.register, added))

    def menu(self, items: Sequence[str], *, after: str) -> None:
        """Actions of its in the menu, after the item or the submenu named."""

        self.additions.append(partial(menu.register, items, after=after))

    def manager(self, manager: type[ManagerBase]) -> None:
        """One more, made with the player."""

    def block_part(self, part: type[VideoBlockPart]) -> None:
        """Its part of every video block, `block.<id>`."""


class _WholeAPI(PluginAPI):
    """For one that is on."""

    def __init__(self, plugin: Plugin, guard: Guard) -> None:
        super().__init__(plugin)
        self._guard = guard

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
            last="stop",
        )
        self.additions.append(partial(player.register, guarded))

    def block_part(self, part: type[VideoBlockPart]) -> None:
        guarded = self._guard.guarded(part, VideoBlockPart, checks=_PART_CHECKS)
        self.additions.append(partial(video_block_parts.register, self._id, guarded))

    def _checked_items(self, manager: ManagerBase, items: Iterable[Any]) -> list[Any]:
        """What fills a menu of its, if every item can be made."""

        items = list(items)
        commands = manager._ctx.commands
        part = video_block_parts.part_classes().get(self._id)

        problems: list[str] = []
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


def in_menu(plugin: Plugin, is_on: bool) -> list[InMenu]:
    """What a plugin has in the menu, or would have. One that is off is asked,
    and what it says is taken out again before anything can see it."""

    try:
        if is_on:
            return _in_menu(plugin.id)

        api = PluginAPI(plugin)
        plugin.register(api)
        undo = api.add(lambda _id: ())
        try:
            return _in_menu(plugin.id)
        finally:
            undo()
    except Exception:
        # the Settings window opens without it
        logging.getLogger("Plugins").exception(
            f"{plugin.id}: can't tell what it adds to the menu"
        )
        return []


def _in_menu(plugin_id: str) -> list[InMenu]:
    places = list(menu.places(lambda name: name.startswith(f"{plugin_id}.")))
    if not places:
        return []

    shortcuts = merge_keymap(overrides=Settings().get("player/keymap"))

    items = []
    for action_id, submenus in places:
        action = actions.ACTIONS[action_id]
        keys = shortcuts.get(action_id)
        icon = actions.icon_of(action)
        items.append(
            InMenu(
                path=" › ".join((*submenus, actions.title_of(action))),  # noqa: RUF001
                icon=icon if isinstance(icon, str) else None,
                shortcuts=None if keys is None else tuple(keys),
            )
        )
    return items


def load(module: ModuleType, is_on: bool = True) -> bool:
    """A plugin's settings, and the rest of it if it is on. False if it
    couldn't be, which the viewer is told of one that is on."""

    plugin: Plugin = module.PLUGIN
    guard = Guard(plugin.id, plugin.title, module.__name__)

    try:
        if plugin.settings is not None:
            settings_api = SettingsAPI(plugin)
            plugin.settings(settings_api)
            settings_api.add(_settings_problems)

        if is_on:
            api = _WholeAPI(plugin, guard)
            plugin.register(api)
            api.add(_problems)
    except Exception as e:
        if is_on:
            guard.fail(e)
        else:
            logging.getLogger("Plugins").exception(
                f"{plugin.id} is off, and has no settings to show"
            )
        return False

    return True


# nothing added names what isn't there: found as the plugin is loaded, or the
# player, or its page, couldn't be made


def _settings_problems(plugin_id: str) -> Iterator[str]:
    for key in registry.FIELDS:
        if key.startswith(f"{plugin_id}/") and not settings.has_default(key):
            yield f"{key}: a field with no default"

    for page in settings_pages.all_pages():
        if page.id == plugin_id:
            yield from _page_problems(page.items)


def _problems(plugin_id: str) -> Iterator[str]:
    declarations = player.declared(wiring.current_platform())
    part = declarations.block_parts.get(plugin_id)

    yield from wiring.problems(declarations, player.Player)
    yield from wiring.block_problems(declarations.managers, VideoBlock)
    yield from commands_map.problems(declarations, actions.ACTIONS, menu.SUBMENUS, {})

    for action_id, action in actions.ACTIONS.items():
        if action_id.startswith(f"{plugin_id}."):
            yield from _item_problems(action_id, action)
            yield from _part_problems(plugin_id, part, action)


def _raise_any(problems: Sequence[str]) -> None:
    if problems:
        raise ValueError("; ".join(problems))


def _item_problems(name: str, item: Any) -> Iterator[str]:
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


def _is_title(value: object) -> bool:
    return isinstance(value, str) or callable(value)


def _is_icon(value: object) -> bool:
    return value is None or isinstance(value, str | QIcon)


def _part_problems(plugin_id: str, part: type | None, item: Any) -> list[str]:
    return [
        f"{command}: no method of its part of a video block"
        for role in commands_map.ROLES
        for command in _named_of_part(plugin_id, item.get(role))
        if not hasattr(part, command.removeprefix(f"{plugin_id}."))
    ]


def _page_problems(items: Iterable[Any]) -> Iterator[str]:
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


def _named_of_part(plugin_id: str, value: object) -> Iterator[str]:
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
