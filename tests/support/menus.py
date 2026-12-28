"""The menus in tests: what is in the app's, an action as the menu makes it,
and the rows a manager fills one with."""

from functools import partial
from unittest.mock import Mock

from gridplayer.params.actions import ACTIONS
from gridplayer.params.menu import SECTIONS
from gridplayer.player.manager import Commands
from gridplayer.player.managers.actions import ActionsManager
from gridplayer.player.managers.active_block import ActiveBlockManager


def submenu(section, *path):
    """The submenu at the end of a path of submenu names: its name, then its
    rows."""

    branch = SECTIONS[section]

    for name in path:
        branch = next(
            item for item in branch if isinstance(item, tuple) and item[0] == name
        )

    return branch


def submenu_rows(section, *path):
    return list(submenu(section, *path)[1:])


def make_action(name, **commands):
    """The action of this name as the menu makes it, `commands` answering for
    the active block's: `has_audio=lambda: True`."""

    named = Commands()
    named.update({f"active_block.{key}": answer for key, answer in commands.items()})

    manager = Mock(spec=ActionsManager)
    manager._ctx = Mock()
    manager._ctx.commands = named
    manager.parent = Mock(return_value=None)
    manager._map_dynamic_functions = partial(
        ActionsManager._map_dynamic_functions, manager
    )

    return ActionsManager._make_action(manager, ACTIONS[name])


class ActiveBlockMenus(ActiveBlockManager):
    """The manager's menu methods, without the rest of the player behind them."""

    def __init__(self, block):
        self._block = block


def titles_of(menu):
    return [item if item == "---" else item["title"] for item in menu]


def row_titled(menu, title):
    return next(item for item in menu if item != "---" and item["title"] == title)


def marked_playing(menu):
    """The rows carrying the play mark, by title."""

    return [
        item["title"] for item in menu if item != "---" and item.get("icon") == "play"
    ]
