from pathlib import Path

import pytest

from gridplayer.params.actions import ACTIONS
from gridplayer.params.menu import SUBMENUS
from gridplayer.player import commands_map
from gridplayer.player.managers.base import ManagerBase
from gridplayer.player.player import declared
from gridplayer.player.wiring import PLATFORMS, Declarations
from gridplayer.utils.command_helpers import AND, NOT, OR

DOCS = Path(__file__).resolve().parent.parent / "docs"
COMMANDS_FILE = DOCS / "wiring" / "COMMANDS.md"


@pytest.fixture(scope="module")
def sources():
    return commands_map.sources()


def test_the_map_is_up_to_date(sources):
    written = COMMANDS_FILE.read_bytes().decode("utf-8").replace("\r\n", "\n")
    made = commands_map.build(declared, ACTIONS, SUBMENUS, sources)

    assert written == commands_map.render(made), (
        "docs/wiring/COMMANDS.md is out of date: run `just wiring`"
    )


@pytest.mark.parametrize("platform", PLATFORMS)
def test_every_command_named_is_given(platform, sources):
    found = commands_map.problems(declared(platform), ACTIONS, SUBMENUS, sources)

    assert found == []


class _Giver(ManagerBase):
    name = "giver"

    def __init__(self):
        raise AssertionError("not to be made")

    @property
    def commands(self):
        return {
            "do_it": self.do_it,
            "is_done": lambda: self._ctx.is_done,
            "do_later": self._later.run,
        }

    def do_it(self): ...


class _Other(ManagerBase):
    name = "other"

    @property
    def commands(self):
        return {"do_it": self.do_it}

    def do_it(self): ...


def test_a_managers_commands_are_read_without_making_it():
    assert commands_map.commands_of(_Giver) == ["do_it", "is_done", "do_later"]
    assert commands_map.commands_of(ManagerBase) == []


def test_a_value_names_its_commands():
    value = AND("a", OR(("b", 1), NOT("c")))

    assert list(commands_map.named(value)) == ["a", "b", "c"]
    assert list(commands_map.named(("active", "navigation.next"))) == ["active"]


_SOURCE = """
def menu(self):
    commands = self._ctx.commands
    commands.from_alias()
    self._ctx.commands.from_call(1)
    self._ctx.commands.resolve("not_a_call")
    return [{"title": "x", "func": ("from_menu", 2), "check_if": NOT("negated")}]
"""


def test_menus_and_calls_in_code_are_found():
    uses = commands_map.Uses()
    commands_map.uses_in_source(uses, "here", _SOURCE)

    assert dict(uses.code) == {"from_alias": {"here"}, "from_call": {"here"}}
    assert dict(uses.menus) == {"from_menu": {"here"}, "negated": {"here"}}


def test_a_name_given_by_none_is_found():
    declarations = Declarations(managers={"giver": _Giver})
    actions = {"Do": {"func": "do_it", "check_if": "is_dun"}}
    sources = {"here": "self._ctx.commands.do_laterr()"}

    assert commands_map.problems(declarations, actions, {}, sources) == [
        "is_dun: named by an action, given by no manager",
        "do_laterr: named in here, given by no manager",
    ]


@pytest.mark.parametrize(
    "source",
    [
        "getattr(self._ctx.commands, name)()",
        "commands = self._ctx.commands\ngetattr(commands, name)()",
    ],
)
def test_a_command_looked_up_by_getattr_is_found(source):
    assert commands_map.problems(Declarations(), {}, {}, {"here": source}) == [
        "here: looks a command up by getattr, call it by its name"
    ]


def test_two_managers_giving_one_name_is_found():
    declarations = Declarations(managers={"giver": _Giver, "other": _Other})

    assert commands_map.problems(declarations, {}, {}, {}) == [
        "do_it: given by giver and other"
    ]


def test_the_map_marks_what_nothing_names_and_a_manager_of_one_system():
    def made(platform):
        managers = {"giver": _Giver}
        if platform == "windows":
            managers["other"] = _Other
        return Declarations(managers=managers)

    actions = {"Do": {"func": "do_it"}, "Do Too": {"func": ("do_it", 1)}}
    text = commands_map.render(
        commands_map.build(made, actions, {}, {"grid": "ctx.commands.is_done()"})
    )

    assert "## other [Windows]" in text
    assert "do_it     actions: func 2\n" in text
    assert "is_done   code: grid\n" in text
    assert "do_later  -\n" in text


def test_modules_are_named_short():
    assert commands_map.module_name("player/managers/grid.py") == "grid"
    assert commands_map.module_name("widgets/video_block.py") == "widgets/video_block"
