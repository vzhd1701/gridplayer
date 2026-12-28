"""A plugin's everything added or nothing, and one that fails switched off.
Every place it can fail in, in the real app: tests/real_app/scenarios/
plugins_fail.py."""

import ast
import re
import sys
import threading
from pathlib import Path
from types import ModuleType

import pytest
from PyQt6.QtCore import QCoreApplication, QEvent, QObject, QThreadPool, pyqtSignal
from PyQt6.QtWidgets import QLabel, QToolButton, QWidget

import gridplayer
from gridplayer import settings
from gridplayer.dialogs import excepthook as hook_module
from gridplayer.dialogs.settings import SettingsDialog
from gridplayer.main import init_plugins as init_module
from gridplayer.main.init_cli import init_cli_args
from gridplayer.main.init_plugins import init_plugins, offer_plugins
from gridplayer.params import actions, menu, settings_pages
from gridplayer.params.settings_fields import registry
from gridplayer.params.settings_fields.kinds import (
    Applies,
    CheckboxField,
    Row,
    Section,
    Slot,
)
from gridplayer.player import player
from gridplayer.player.managers import dialogs as dialogs_module
from gridplayer.player.managers.base import ManagerBase
from gridplayer.player.managers.dialogs import DialogsManager
from gridplayer.plugin_api import Plugin, in_menu, load
from gridplayer.plugins import BUNDLED
from gridplayer.utils import plugin_guard
from gridplayer.utils.plugin_guard import Guard
from gridplayer.widgets import video_block_parts
from gridplayer.widgets.settings_form import SettingsForm
from gridplayer.widgets.video_block_guards import VideoBlockPart
from tests.broken_plugins import broken

ACTION = {"title": "Go", "icon": "empty", "func": "trial.go"}


def _lists():
    """All a plugin can add to, as it is now."""

    return (
        dict(settings._default_settings),
        dict(registry.FIELDS),
        dict(actions.ACTIONS),
        {name: list(items) for name, items in menu.SECTIONS.items()},
        dict(settings_pages.PLUGINS.inner),
        list(player._registered),
        dict(video_block_parts.part_classes()),
    )


@pytest.fixture(autouse=True)
def _taken_out_again(monkeypatch):
    """What a test's plugins added, and that they failed."""

    undos = []

    def undone_later(register):
        def registered(*args, **kwargs):
            undo = register(*args, **kwargs)
            undos.append(undo)
            return undo

        return registered

    for module in (
        settings,
        registry,
        actions,
        menu,
        settings_pages,
        player,
        video_block_parts,
    ):
        monkeypatch.setattr(module, "register", undone_later(module.register))
    monkeypatch.setattr(plugin_guard, "_guards", [])
    # the Plugins page, empty
    monkeypatch.setattr(settings_pages.PLUGINS, "items", ())
    monkeypatch.setattr(settings_pages.PLUGINS, "in_menu", {})
    monkeypatch.setattr(settings_pages.PLUGINS, "inner", {})

    before = _lists()

    yield

    for undo in reversed(undos):
        # one of a plugin that couldn't be loaded has been
        try:
            undo()
        except (KeyError, ValueError):
            continue
    plugin_guard.failures.take()

    assert _lists() == before


class _Manager(ManagerBase):
    name = "trial"

    @property
    def does(self):
        return {"go": lambda: None}


def _nothing(_api):
    pass


def _some_settings(api):
    api.settings(
        {"trial/on": False}, [CheckboxField(settings_key="trial/on", label="On")]
    )
    api.page("trial/on", note="All of it")


def _module(register=_nothing, name="trial_module", **kwargs) -> ModuleType:
    module = ModuleType(name)
    kwargs = {"id": "trial", "title": "Trial", "about": "", "author": ""} | kwargs
    module.PLUGIN = Plugin(register=register, **kwargs)
    return module


class TestLoading:
    def test_all_of_it_is_added(self):
        def register(api):
            api.manager(_Manager)
            api.actions({"trial.go": ACTION})
            api.menu(["trial.go"], after="playback.stop")

        assert load(_module(register, settings=_some_settings))

        assert settings.default_value("trial/on") is False
        assert "trial/on" in registry.FIELDS
        assert "trial.go" in actions.ACTIONS
        assert "trial.go" in menu.SECTIONS["video_active"]
        assert "trial" in player.declared("windows").managers

        page = settings_pages.PLUGINS.inner["plugins/trial"]
        assert (page.id, page.title, page.icon) == ("trial", "Trial", "page-plugins")
        assert (page.items, page.note) == (("trial/on",), "All of it")

    @pytest.mark.parametrize(
        ("last", "said"),
        [
            (lambda api: api.actions({"other.go": ACTION}), "other.go"),
            (lambda api: api.actions({"trial.x": {"func": "trial.x"}}), "no manager"),
            (
                lambda api: api.actions(
                    {"trial.x": {"func": ("active_block.do", "trial.x")}}
                ),
                "no method of its part",
            ),
            (lambda api: api.menu(["trial.x"], after="playback.stop"), "trial.x"),
            (lambda api: api.manager(type("M", (_Manager,), {"name": "grid"})), "grid"),
            (
                lambda api: api.manager(
                    type(
                        "M",
                        (_Manager,),
                        {
                            "name": "trial_next",
                            "connections": (("grid.nothing", "stop"),),
                        },
                    )
                ),
                "grid.nothing",
            ),
            (
                lambda api: api.manager(
                    type("M", (_Manager,), {"block_connections": (("a", "b"),)})
                ),
                "block_connections",
            ),
            (
                lambda api: api.actions({"trial.x": {"func": "trial.go"}}),
                "None is no title",
            ),
            (
                lambda api: api.actions({"trial.x": {"title": ("Off", "On")}}),
                "does nothing",
            ),
            (
                lambda api: api.actions({"trial.x": ACTION | {"title": ("Off", "On")}}),
                "is no title",
            ),
            (
                lambda api: api.actions({"trial.x": ACTION | {"check_if": api.menu}}),
                "check_if is no command's name",
            ),
            (lambda _api: 1 / 0, "ZeroDivisionError"),
        ],
    )
    def test_with_one_thing_wrong_none_of_it_is_added(self, last, said):
        before = _lists()

        def register(api):
            api.manager(_Manager)
            api.actions({"trial.go": ACTION})
            api.menu(["trial.go"], after="playback.stop")
            last(api)

        assert not load(_module(register))

        assert _lists() == before
        [guard] = plugin_guard.failures.take()
        assert said in guard.error

    @pytest.mark.parametrize(
        ("last", "said"),
        [
            (lambda api: api.settings({"other/on": False}), "other/on"),
            (lambda api: api.settings({"trial/on": False}), "already"),
            (lambda api: [api.page(), api.page()], "already"),
            (
                lambda api: api.settings(
                    {}, [CheckboxField(settings_key="trial/off", label="Off")]
                ),
                "trial/off: a field with no default",
            ),
            (
                lambda api: api.page(Section("", Row("trial/onn"))),
                "trial/onn: on its page, with no field",
            ),
            (lambda api: api.page(Slot("x")), "x: a slot"),
            (lambda _api: 1 / 0, "ZeroDivisionError"),
        ],
    )
    def test_with_its_settings_wrong_none_of_it_is_added(self, last, said):
        before = _lists()

        def wrong_settings(api):
            api.settings({"trial/on": False})
            last(api)

        module = _module(lambda api: api.manager(_Manager), settings=wrong_settings)

        assert not load(module)
        assert _lists() == before
        [guard] = plugin_guard.failures.take()
        assert said in guard.error

        # off, it's only written in the log
        assert not load(module, is_on=False)
        assert _lists() == before
        assert plugin_guard.failures.take() == []

    def test_of_one_that_is_off_only_the_settings(self):
        assert load(_module(lambda _api: 1 / 0, settings=_some_settings), is_on=False)

        assert settings.default_value("trial/on") is False
        assert "plugins/trial" in settings_pages.PLUGINS.inner

    def test_one_that_fails_keeps_its_settings(self):
        assert not load(_module(lambda _api: 1 / 0, settings=_some_settings))

        assert "plugins/trial" in settings_pages.PLUGINS.inner
        plugin_guard.failures.take()


class TestWhichAreLoaded:
    @pytest.fixture
    def loaded(self, monkeypatch):
        loaded = []
        monkeypatch.setattr(
            init_module,
            "load",
            lambda module, is_on: loaded.append((module.PLUGIN.id, is_on)),
        )
        return loaded

    def test_whole_only_once_it_is_on(self, loaded):
        modules = [_module(None), _module(None, id="other")]
        # as saved by a run before, no plugin being known of yet in this one
        settings.Settings().settings.setValue("plugins/trial", True)

        init_plugins(plugins=modules)

        assert loaded == [("trial", True), ("other", False)]
        assert settings.default_value("plugins/trial") is False
        assert settings.default_value("plugins/other") is False

    def test_without_plugins_none_is(self, loaded):
        settings.Settings().settings.setValue("plugins/trial", True)

        init_plugins(is_with_plugins=False, plugins=[_module(None)])

        assert loaded == []

    def test_not_on_another_system(self, loaded):
        init_plugins(plugins=[_module(None, platforms=frozenset())])

        assert loaded == []
        assert not settings.has_default("plugins/trial")

    def test_the_page_has_a_switch_for_each(self):
        offer_plugins([_module(None, about="Tries things", author="Someone")])

        page = settings_pages.PLUGINS
        assert page.items == ("plugins/trial",)
        field = registry.FIELDS["plugins/trial"]
        assert field.label == "Trial"
        assert field.note == "Tries things"
        assert field.byline == "by Someone"

        form = SettingsForm(page.items, reset_to=settings.default_value)
        assert form._rows["plugins/trial"].note.text() == field.note

    def test_the_settings_window_says_to_restart_for_one(self):
        offer_plugins([_module(None)])

        assert "plugins/trial" in registry.settings_applied(Applies.RESTART)

    @pytest.mark.parametrize(
        ("author", "url", "shown"),
        [
            ("", "https://example.com", None),
            ("A <b>", "", "by A &lt;b&gt;"),
            (
                "Someone",
                "https://example.com/a?b&c",
                'by <a href="https://example.com/a?b&amp;c">Someone</a>',
            ),
            ("Someone", "file:///C:/", "by Someone"),
        ],
    )
    def test_the_authors_name_is_a_link(self, author, url, shown):
        offer_plugins([_module(None, author=author, author_url=url)])

        assert registry.FIELDS["plugins/trial"].byline == shown

    def test_it_says_when_they_are_left_out(self):
        offer_plugins([_module(None)], is_with_plugins=False)

        assert "--no-plugins" in settings_pages.PLUGINS.items[-1].text

    def test_the_option(self):
        assert init_cli_args(["--no-plugins"]).no_plugins
        assert not init_cli_args([]).no_plugins


def _adds_to_menu(*names, after="playlist.add.recent"):
    def register(api):
        api.manager(_Manager)
        api.block_part(VideoBlockPart)
        api.actions(
            {f"trial.{name}": ACTION | {"title": name.title()} for name in names}
        )
        api.menu([f"trial.{name}" for name in names], after=after)

    return register


class TestWhatItAddsToTheMenu:
    @pytest.mark.parametrize("is_on", [True, False])
    def test_is_told_on_or_off(self, is_on):
        module = _module(_adds_to_menu("go"))
        if is_on:
            assert load(module)
        before = _lists()

        [item] = in_menu(module.PLUGIN, is_on)

        assert (item.path, item.icon) == ("Add › Go", "empty")  # noqa: RUF001
        assert item.shortcuts == ()
        assert _lists() == before

    def test_with_its_shortcuts(self):
        def register(api):
            api.actions(
                {
                    "trial.go": ACTION | {"key": "Ctrl+Alt+F9"},
                    "trial.list": {"title": "List", "menu_generator": "trial.menu"},
                }
            )
            api.menu(["trial.go", "trial.list"], after="playback.stop")

        go, listed = in_menu(_module(register).PLUGIN, is_on=False)

        assert (go.path, go.shortcuts) == ("Go", ("Ctrl+Alt+F9",))
        # a submenu made as it opens can't have one
        assert listed.shortcuts is None

    @pytest.mark.parametrize(
        "register",
        [
            lambda _api: 1 / 0,
            _adds_to_menu("go", after="nothing.there"),
            lambda api: (
                api.actions({"trial.go": {"func": "trial.go"}}),
                api.menu(["trial.go"], after="playback.stop"),
            ),
        ],
    )
    def test_one_that_cannot_tell_says_nothing(self, register):
        before = _lists()

        assert in_menu(_module(register).PLUGIN, is_on=False) == []

        assert _lists() == before
        # nothing to tell the viewer of: it is off
        assert plugin_guard.failures.take() == []


class TestItsRow:
    @pytest.fixture
    def opened(self):
        made = []

        def opened(register, **kwargs):
            module = _module(register, **kwargs)
            offer_plugins([module])
            load(module, is_on=False)
            made.append(SettingsDialog(None))
            return made[-1]

        yield opened

        for dialog in made:
            dialog.close()
            dialog.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    @staticmethod
    def _texts(widget):
        return [label.text() for label in widget.findChildren(QLabel)]

    def test_a_few_items_are_all_there(self, opened):
        dialog = opened(_adds_to_menu("go", "b<b>"))

        assert any(
            text.endswith("Add › Go, Add › B&lt;B&gt;")  # noqa: RUF001
            for text in self._texts(dialog.forms["plugins"])
        )
        assert set(dialog._opened_from) & {"trial", "plugins/trial_in_menu"} == set()

    def test_nothing_is_said_of_none(self, opened):
        dialog = opened(_nothing)

        assert "In the menu:" not in self._texts(dialog.forms["plugins"])

    @pytest.mark.parametrize("has_settings", [True, False])
    def test_more_of_them_are_listed_on_its_page(self, opened, has_settings):
        dialog = opened(
            _adds_to_menu("go", "stop", "back"),
            settings=_some_settings if has_settings else None,
        )
        page_id = "trial" if has_settings else "plugins/trial_in_menu"

        [line] = [
            label
            for label in dialog.forms["plugins"].findChildren(QLabel)
            if "1 more" in label.text()
        ]
        line.linkActivated.emit("#more")

        assert dialog.section_page.currentWidget() is dialog.pages[page_id]
        texts = self._texts(dialog.forms[page_id])
        assert [t for t in texts if t.startswith("Add")] == [
            "Add › Go",  # noqa: RUF001
            "Add › Stop",  # noqa: RUF001
            "Add › Back",  # noqa: RUF001
        ]
        # the gear is for settings, there or not
        gear = dialog.findChild(QToolButton, f"open_{page_id}")
        assert (gear is not None) == has_settings

    def test_a_search_finds_it_by_them(self, opened):
        dialog = opened(_adds_to_menu("zigzag"))

        dialog.search("zigzag")

        assert [f.row.keys for f in dialog._found_on["plugins"]] == [["plugins/trial"]]

    def test_not_asked_without_plugins(self):
        offer_plugins([_module(_adds_to_menu("go"))], is_with_plugins=False)

        assert settings_pages.PLUGINS.in_menu == {}


def _guard(package=__name__):
    return Guard("trial", "Trial", package)


class _Base:
    def __init__(self, block):
        self.block = block

    def marks(self):
        return ()


class TestTheGuard:
    def _part(self, guard, body):
        """A plugin's class, its code in a module of its own."""

        module = ModuleType("trial_module")
        module.__dict__["Base"] = _Base
        source = "class Part(Base):\n" + body
        exec(compile(source, "<trial>", "exec"), module.__dict__)
        return guard.guarded(module.Part, _Base)

    def test_what_it_raises_stops_there_and_it_is_not_called_again(self):
        guard = _guard("trial_module")
        part = self._part(
            guard,
            "    calls = 0\n"
            "    def marks(self):\n"
            "        self.calls += 1\n"
            "        raise ValueError('no')\n",
        )("block")

        # as the app's own would
        assert part.marks() == ()
        assert part.marks() == ()

        assert part.calls == 1
        assert guard.is_off
        assert "ValueError: no" in guard.error
        assert plugin_guard.failures.take() == [guard]

    def test_what_it_raises_and_takes_care_of_itself_is_its_own(self):
        guard = _guard("trial_module")
        part = self._part(
            guard,
            "    def marks(self):\n"
            "        try:\n"
            "            return self.read()\n"
            "        except ValueError:\n"
            "            return ('fine',)\n"
            "    def read(self):\n"
            "        raise ValueError\n",
        )("block")

        assert part.marks() == ("fine",)
        assert not guard.is_off

    def test_one_that_could_not_be_made_is_made_as_the_apps_own(self):
        part = self._part(
            _guard("trial_module"),
            "    def __init__(self, block):\n        raise ValueError\n",
        )("block")

        assert part.block == "block"
        assert part.marks() == ()

    def test_a_slot_can_take_fewer_than_its_signal_gives(self):
        class Speaker(QObject):
            said = pyqtSignal(int, str)

        guard = _guard("trial_module")
        part = self._part(
            guard, "    heard = 0\n    def hear(self):\n        self.heard += 1\n"
        )("block")
        speaker = Speaker()
        speaker.said.connect(part.hear)

        speaker.said.emit(1, "a")

        assert part.heard == 1
        assert not guard.is_off

    def test_a_slot_that_asks_for_more_is_the_plugins_fault(self):
        guard = _guard("trial_module")
        part = self._part(guard, "    def hear(self, one, two):\n        pass\n")("b")

        # as if by a signal of its own, which nothing guards
        monkey = guard.is_own
        guard.is_own = lambda _frame: True
        with pytest.raises(TypeError) as raised:
            part.hear(1)
        guard.is_own = monkey

        assert plugin_guard.blame(raised.value, raised.tb)
        assert guard.is_off

    def test_a_wrong_answer_is_a_failure(self):
        guard = _guard("trial_module")

        def check(answer):
            raise TypeError(answer)

        answer = guard.wrap(lambda: "wrong", lambda: "the app's", check)

        assert answer() == "the app's"
        assert "TypeError: wrong" in guard.error

    def test_with_no_python_around_it_it_is_called_too(self):
        """As by one of Qt's own threads."""

        guard = _guard("trial_module")
        called = []
        pool = QThreadPool()

        pool.start(guard.wrap(lambda: called.append(1)))
        pool.waitForDone()

        assert called == [1]
        assert not guard.is_off

    def test_what_qt_sends_as_the_plugins_code_runs_is_guarded(self):
        module = ModuleType("trial_module")
        module.__dict__.update(QObject=QObject)
        source = (
            "class Part(QObject):\n"
            "    def event(self, event):\n"
            "        raise ValueError('no')\n"
            "    def go(self):\n"
            "        return QObject(self)\n"
        )
        exec(source, module.__dict__)
        guard = _guard("trial_module")
        part = guard.guarded(module.Part, QObject)()

        # tells of the child it makes at once
        part.go()

        assert "ValueError: no" in guard.error
        # as Qt's own would, which it takes no None for
        assert part.event(QEvent(QEvent.Type.User)) is True

    def test_only_its_own_code_is_its_own(self):
        guard = _guard("a.trial")
        frame = sys._getframe()

        def is_own(name):
            code = compile("import sys; frame = sys._getframe()", "", "exec")
            scope = {"__name__": name}
            exec(code, scope)
            return guard.is_own(scope["frame"])

        assert not guard.is_own(frame)
        assert is_own("a.trial")
        assert is_own("a.trial.manager")
        assert not is_own("a.trials")


class TestWhatNothingGuards:
    def _raised_in(self, name):
        scope = {"__name__": name}
        exec("def go():\n    raise ValueError('no')", scope)
        try:
            scope["go"]()
        except ValueError as e:
            return type(e), e, e.__traceback__

    def test_a_plugins_does_not_end_the_app(self, mocker):
        told = mocker.patch.object(hook_module, "_tell_and_quit")
        guard = _guard("trial_module")

        hook_module.excepthook(*self._raised_in("trial_module.dialog"))

        told.assert_not_called()
        assert guard.is_off
        assert "ValueError: no" in guard.error

    def test_the_apps_own_does(self, mocker):
        told = mocker.patch.object(hook_module, "_tell_and_quit")
        guard = _guard("trial_module")

        hook_module.excepthook(*self._raised_in("gridplayer.something"))

        told.assert_called_once()
        assert not guard.is_off


def test_the_viewer_is_told_of_each_once(mocker):
    box = mocker.patch.object(dialogs_module, "QCustomMessageBox")
    guards = [_guard(), Guard("other", lambda: "Other One", "other")]
    for guard in guards:
        guard.fail(ValueError())
        guard.fail(ValueError())
    manager = DialogsManager(context=None, parent=None)

    manager._tell_plugin_failures()
    manager._tell_plugin_failures()

    texts = [call.args[2] for call in box.warning.call_args_list]
    assert texts == [
        "The plugin Trial stopped working",
        "The plugin Other One stopped working",
    ]


def test_not_told_in_the_middle_of_a_drag(mocker):
    """The box couldn't be clicked, the system holding the mouse."""

    box = mocker.patch.object(dialogs_module, "QCustomMessageBox")
    manager = DialogsManager(context=None, parent=None)
    manager.start()

    with hook_module.dragging():
        _guard().fail(ValueError())
        QCoreApplication.processEvents()
        box.warning.assert_not_called()

    QCoreApplication.processEvents()
    box.warning.assert_called_once()


@pytest.mark.parametrize("place", ["stop", None])
def test_a_manager_that_fails_as_the_player_closes(place):
    from gridplayer.player.manager import ManagersManager

    module = broken(place)
    assert load(module)
    manager = next(m for m in player._registered if m.name == f"broken_{place}")
    working = type("Working", (ManagerBase,), {"said": []})
    working.stop = lambda self: self.said.append("stopped")

    class Player(ManagersManager):
        def __init__(self):
            super().__init__()
            self.managers = {"working": working, manager.name: manager}
            self.init()

    Player().stop_managers()

    assert working.said == ["stopped"]
    assert bool(plugin_guard.failures.take()) is (place == "stop")


@pytest.mark.parametrize("does_stop_fail", [False, True])
def test_a_manager_that_failed_lets_go_at_once(does_stop_fail):
    """What it holds, a file other players look at say, not only at the close:
    on the player's thread, whichever it failed on."""

    from gridplayer.player.manager import ManagersManager

    said = []
    threads = []

    class Holding(_Manager):
        def fail(self):
            raise ValueError

        def stop(self):
            said.append("stopped")
            threads.append(threading.current_thread())
            if does_stop_fail:
                raise ValueError

    assert load(_module(lambda api: api.manager(Holding)))
    [guarded] = [m for m in player._registered if m.name == "trial"]

    # as the app's player is
    class Player(QWidget, ManagersManager):
        def __init__(self):
            super().__init__()
            self.managers = {"trial": guarded}
            self.init()

    made = Player()
    failing = threading.Thread(target=made.app.trial.fail)
    failing.start()
    failing.join()
    # not in the middle of the call
    assert said == []

    QCoreApplication.processEvents()
    assert said == ["stopped"]

    made.stop_managers()
    assert said == ["stopped"]
    assert threads == [threading.current_thread()]
    assert len(plugin_guard.failures.take()) == 1


def test_one_that_could_not_be_made_has_nothing_to_let_go_of():
    from gridplayer.player.manager import ManagersManager

    said = []

    class Unmade(_Manager):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            raise ValueError

        def stop(self):
            said.append("stopped")

    assert load(_module(lambda api: api.manager(Unmade)))
    [guarded] = [m for m in player._registered if m.name == "trial"]

    class Player(ManagersManager):
        def __init__(self):
            super().__init__()
            self.managers = {"trial": guarded}
            self.init()

    made = Player()
    QCoreApplication.processEvents()
    made.stop_managers()

    assert said == []
    assert len(plugin_guard.failures.take()) == 1


def _names_in(source: str, plugin_id: str) -> list[str]:
    """Where code names a plugin: `block.sponsorblock`, "sponsorblock/sponsor".
    A setting from before it was a plugin is let be, where it's renamed."""

    tree = ast.parse(source)
    renames = {
        node
        for function in ast.walk(tree)
        if isinstance(function, ast.FunctionDef)
        and function.name == "_migrate_legacy_keys"
        for node in ast.walk(function)
    }

    found = []
    for node in ast.walk(tree):
        if node in renames:
            continue
        if isinstance(node, ast.Attribute):
            name = node.attr
        elif isinstance(node, ast.Name):
            name = node.id
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            name = re.split(r"[./]", node.value)[0]
        else:
            continue
        if name == plugin_id:
            found.append(f"line {node.lineno}")
    return found


@pytest.mark.parametrize("plugin_id", [module.PLUGIN.id for module in BUNDLED])
def test_the_app_names_no_plugin(plugin_id):
    """What it needs of the app is there for any plugin."""

    package = Path(gridplayer.__file__).parent

    assert {
        path.relative_to(package).as_posix(): names
        for path in package.rglob("*.py")
        if not path.is_relative_to(package / "plugins")
        if (names := _names_in(path.read_text("utf-8"), plugin_id))
    } == {}


@pytest.mark.parametrize(
    "code", ["block.trial.look_up()", 'do("trial.next")', 'get("trial/on")']
)
def test_one_that_is_named_is_seen(code):
    assert _names_in(code, "trial")
