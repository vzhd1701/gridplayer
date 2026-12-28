from functools import cache
from pathlib import Path

import pytest

from gridplayer.params.actions import ACTIONS
from gridplayer.params.menu import SUBMENUS
from gridplayer.player import commands_map
from gridplayer.player.managers.base import ManagerBase
from gridplayer.player.player import declared
from gridplayer.player.wiring import PLATFORMS, Declarations
from gridplayer.utils.command_helpers import AND, NOT, OR
from gridplayer.widgets.video_block_context import BlockCommands

DOCS = Path(__file__).resolve().parent.parent / "docs"
COMMANDS_FILE = DOCS / "wiring" / "COMMANDS.md"


@pytest.fixture(scope="module")
def sources():
    return commands_map.sources()


@pytest.fixture(scope="module", autouse=True)
def _each_module_parsed_once():
    """The whole app's source is gone through by several tests, and parsing it
    is most of what each of them takes."""

    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(commands_map, "nodes_of", cache(commands_map.nodes_of))
        yield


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


def test_only_video_blocks_call_by_a_bare_name(sources):
    """A manager calls another's method, through `_app`: ty can check it."""

    uses = commands_map.Uses()
    for module, source in sources.items():
        commands_map.uses_in_source(uses, module, source)

    callers = {module for modules in uses.code.values() for module in modules}
    assert {c for c in callers if not c.startswith("widgets/video_block")} == set()


def test_what_blocks_call_is_what_their_type_says(sources):
    """The type of `ctx.commands` is written by hand: a name in it nobody calls,
    or no manager gives, is one left behind."""

    uses = commands_map.Uses()
    for module, source in sources.items():
        commands_map.uses_in_source(uses, module, source)

    said = {name for name in vars(BlockCommands) if not name.startswith("_")}

    assert said == set(uses.code)


class _Giver(ManagerBase):
    name = "giver"

    def __init__(self):
        raise AssertionError("not to be made")

    @property
    def does(self):
        return {"it": self.do_it, "later": self._later.run}

    @property
    def asks(self):
        return {"is_done": lambda: self._ctx.is_done}

    @property
    def menus(self):
        return {"menu": self.menu}

    @property
    def commands(self):
        return {"do_it": self.do_it, "is_done": lambda: self._ctx.is_done}

    def do_it(self): ...


class _Other(ManagerBase):
    name = "other"

    @property
    def commands(self):
        return {"do_it": self.do_it}

    def do_it(self): ...


def test_a_managers_commands_are_read_without_making_it():
    assert commands_map.commands_of(_Giver) == ["do_it", "is_done"]
    assert commands_map.commands_of(ManagerBase) == []
    assert commands_map.named_commands_of("giver", _Giver) == [
        ("giver.it", "does"),
        ("giver.later", "does"),
        ("giver.is_done", "asks"),
        ("giver.menu", "menus"),
    ]
    assert commands_map.named_commands_of("base", ManagerBase) == []


def test_a_value_names_its_commands():
    value = AND("a", OR(("b", 1), NOT("c")))

    assert list(commands_map.named(value)) == ["a", "b", "c"]
    assert list(commands_map.named(("a.do", "navigation.next"))) == ["a.do"]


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
    actions = {"Do": {"func": "giver.it", "check_if": "giver.is_dun"}}
    sources = {"here": "self._ctx.commands.do_laterr()"}

    assert commands_map.problems(declarations, actions, {}, sources) == [
        "giver.is_dun: named by an action, given by no manager",
        "do_laterr: named in here, given by no manager",
    ]


def test_a_bare_name_is_only_for_code():
    declarations = Declarations(managers={"giver": _Giver})
    sources = {"here": 'x = {"func": "do_it"}'}

    assert commands_map.problems(
        declarations, {"Do": {"func": "do_it"}}, {}, sources
    ) == [
        "do_it: named by an action, given by no manager",
        "do_it: named in here, given by no manager",
    ]


def test_a_command_named_as_what_it_is_not_is_found():
    declarations = Declarations(managers={"giver": _Giver})
    actions = {
        "fine": {"func": "giver.it", "check_if": "giver.is_done"},
        "asked": {"func": "giver.it", "show_if": NOT("giver.later")},
        "chosen": {"func": "giver.is_done"},
    }
    sources = {"here": 'x = {"menu_generator": ("giver.it", 1)}'}

    assert commands_map.problems(declarations, actions, {}, sources) == [
        "giver.is_done: in asks, named as one of does by chosen",
        "giver.later: in does, named as one of asks by asked",
        "giver.it: in does, named as one of menus by here",
    ]


def test_a_name_given_as_two_kinds_is_found():
    class _Twice(ManagerBase):
        @property
        def does(self):
            return {"it": self.do_it}

        @property
        def asks(self):
            return {"it": self.do_it}

    declarations = Declarations(managers={"twice": _Twice})

    assert commands_map.problems(declarations, {}, {}, {}) == [
        "twice.it: given twice, in does and asks"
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


def test_calls_of_a_manager_itself_are_found():
    source = """
def go(self):
    self._app.giver.do_it([self._app.other.do_it])
    Editor(can_do=self._app.giver.do_it)
"""
    uses = commands_map.Uses()
    commands_map.uses_in_source(uses, "here", source)

    assert uses.calls == {"giver": {"do_it": {"here"}}, "other": {"do_it": {"here"}}}
    assert not uses.kept_apart

    made = commands_map.build(
        lambda _: Declarations(managers={"giver": _Giver}), {}, {}, {"here": source}
    )
    assert "calls  do_it          here\n" in commands_map.render(made)


def test_a_wrong_call_of_a_manager_is_found():
    """By ty as well, but it is not run in CI."""

    declarations = Declarations(managers={"giver": _Giver})
    source = """
self._app.giver.do_it()
self._app.giver.do_itt()
self._app.giver._own()
self._app.gone.do_it()
"""

    assert commands_map.problems(declarations, {}, {}, {"here": source}) == [
        "giver._own: called by here, its manager's own",
        "giver.do_itt: called by here, not on its class",
        "gone.do_it: called by here, no such manager",
    ]


@pytest.mark.parametrize(
    "source",
    ["app = self._app", "giver = self._app.giver", "getattr(self._app.giver, name)()"],
)
def test_a_manager_kept_under_another_name_is_found(source):
    declarations = Declarations(managers={"giver": _Giver})

    assert commands_map.problems(declarations, {}, {}, {"here": source}) == [
        "here: keeps a manager under another name, write _app.manager.name"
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

    actions = {"Do": {"func": "giver.it"}, "Do Too": {"func": ("giver.it", 1)}}
    text = commands_map.render(
        commands_map.build(made, actions, {}, {"grid": "ctx.commands.is_done()"})
    )

    assert "## other [Windows]" in text
    assert "does   giver.it       actions: func 2\n" in text
    assert "does   giver.later    -\n" in text
    assert "asks   giver.is_done  -\n" in text
    assert "is_done               code: grid\n" in text


def test_modules_are_named_short():
    assert commands_map.module_name("player/managers/grid.py") == "grid"
    assert commands_map.module_name("widgets/video_block.py") == "widgets/video_block"


def test_no_module_is_read_in_place_of_another(sources):
    """The settings manager and the app's settings are both a settings.py."""

    assert "class SettingsManager" in sources["settings"]
    assert "class SettingsManager" not in sources["gridplayer/settings"]
