"""What the type checker is given: the type of each setting by its name, and
PyQt6's types put right; and the script that tells whether only types were
written."""

import subprocess
import sys
from typing import get_args, get_overloads, get_type_hints

import pytest

from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.plugins import BUNDLED
from gridplayer.setting_types import SettingReader
from gridplayer.settings import _default_settings
from scripts.type_safety import qt_typings, setting_types
from scripts.type_safety.same_code import difference, to_look_at


@pytest.fixture
def defaults():
    """The app's own, without the plugins' (tests/conftest.py has them loaded)."""

    ids = {module.PLUGIN.id for module in BUNDLED}

    return {
        name: default
        for name, default in _default_settings.items()
        if ids.isdisjoint(name.split("/"))
    }


class TestQtTypingsAreOld:
    @pytest.fixture(autouse=True)
    def made(self, tmp_path, monkeypatch):
        monkeypatch.setattr(qt_typings, "TYPINGS", tmp_path)
        (tmp_path / qt_typings.MADE_FROM_FILE).write_text(qt_typings.made_from())

    def test_not_as_just_made(self):
        assert not qt_typings.is_old()

    def test_where_there_are_none(self, tmp_path):
        (tmp_path / qt_typings.MADE_FROM_FILE).unlink()

        assert qt_typings.is_old()

    def test_once_pyqt_is_updated(self, monkeypatch):
        monkeypatch.setattr(qt_typings, "version", lambda _name: "7.0.0")

        assert qt_typings.is_old()

    def test_once_the_script_is_changed(self, tmp_path, monkeypatch):
        changed = tmp_path / "changed.py"
        changed.write_text("# changed")
        monkeypatch.setattr(qt_typings, "__file__", str(changed))

        assert qt_typings.is_old()


class TestSettingTypes:
    def test_as_made_from_the_defaults(self, defaults):
        made = setting_types.SETTING_TYPES.read_text("utf-8")

        assert made == setting_types.render(defaults), "just typing-settings"

    def test_made_anew_where_the_file_there_is_cannot_be_imported(self, tmp_path):
        """As once a type it names has another name."""

        made = tmp_path / "made.py"
        code = (
            "import sys; from pathlib import Path;"
            " sys.modules['gridplayer.setting_types'] = None;"
            " from scripts.type_safety import setting_types;"
            f" setting_types.SETTING_TYPES = Path({str(made)!r}); setting_types.main()"
        )

        root = setting_types.SETTING_TYPES.parents[1]
        subprocess.run([sys.executable, "-c", code], cwd=root, check=True)

        assert made.read_text("utf-8") == setting_types.SETTING_TYPES.read_text("utf-8")

    def test_each_setting_is_of_its_defaults_type(self, defaults):
        types = {
            name: hints["return"]
            for hints in map(get_type_hints, get_overloads(SettingReader.get))
            for name in get_args(hints["setting"])
        }

        assert types == {name: type(one) for name, one in defaults.items()}

    def test_a_playlists_own_value_comes_first(self):
        PlaylistSettings().set("playlist/add_mode", "its own")

        assert PlaylistSettings().get("playlist/add_mode") == "its own"
        PlaylistSettings().clear()


class TestQtTypings:
    @pytest.fixture(autouse=True)
    def _no_mistakes(self, monkeypatch):
        """None looked for: the files here are made up."""

        monkeypatch.setattr(qt_typings, "MISTAKES", {})

    def test_made_from_what_is_there_now(self):
        """They are made on each machine, so not on every one: CI has none."""

        if not qt_typings.TYPINGS.exists():
            pytest.skip("no typings/ here")

        assert not qt_typings.is_old(), "just typing-qt"

    @pytest.mark.parametrize(
        ("was", "now"),
        [
            # one not on the list
            ("def corner(self, /) -> QWidget | None: ...", None),
            # an event is handed over, a style option may be left out
            (
                "def dropEvent(self, a0: QtGui.QDropEvent | None, /) -> None: ...",
                "def dropEvent(self, a0: QtGui.QDropEvent, /) -> None: ...",
            ),
            ("def size(self, option: QStyleOption | None = ...) -> int: ...", None),
            # by pointer, so there may be none
            (
                "def add(self, /, parent: typing.Self = ...) -> None: ...",
                "def add(self, /, parent: QAbstractScrollArea | None = ...) -> None: ...",
            ),
        ],
    )
    def test_put_right(self, monkeypatch, was, now):
        listed = {"QAbstractScrollArea": ("viewport",)}
        monkeypatch.setattr(qt_typings, "ALWAYS_THERE", listed)
        may_be_none = "def viewport(self, /) -> QWidget | None: ..."
        files = {"QtCore.pyi": CORE, "QtWidgets.pyi": WIDGETS.format(may_be_none, was)}

        made = qt_typings.mended(files)["QtWidgets.pyi"]

        always_there = "def viewport(self, /) -> QWidget: ..."
        assert made == WIDGETS.format(always_there, now or was)

    def test_one_listed_for_nothing_is_told_of(self, monkeypatch):
        monkeypatch.setattr(qt_typings, "ALWAYS_THERE", {"QObject": ("gone",)})

        with pytest.raises(SystemExit, match="gone"):
            qt_typings.mended({"QtCore.pyi": CORE})

    def test_what_is_written_wrong_is_put_right(self, monkeypatch):
        mistakes = {"QtCore.pyi": {"class QObject: ...": "class QObject(int): ..."}}
        monkeypatch.setattr(qt_typings, "ALWAYS_THERE", {})
        monkeypatch.setattr(qt_typings, "MISTAKES", mistakes)

        made = qt_typings.mended({"QtCore.pyi": CORE})["QtCore.pyi"]

        assert "class QObject(int): ..." in made

    def test_a_mistake_no_longer_there_is_told_of(self, monkeypatch):
        mistakes = {"QtCore.pyi": {"class QGone: ...": "class QHere: ..."}}
        monkeypatch.setattr(qt_typings, "ALWAYS_THERE", {})
        monkeypatch.setattr(qt_typings, "MISTAKES", mistakes)

        with pytest.raises(SystemExit, match="QGone"):
            qt_typings.mended({"QtCore.pyi": CORE})

    def test_those_there_are_kept_if_it_fails(self, monkeypatch, tmp_path):
        monkeypatch.setattr(qt_typings, "TYPINGS", tmp_path)
        monkeypatch.setattr(qt_typings, "ALWAYS_THERE", {"QObject": ("gone",)})
        kept = tmp_path / "PyQt6" / "QtCore.pyi"
        kept.parent.mkdir()
        kept.touch()

        with pytest.raises(SystemExit):
            qt_typings.main()

        assert kept.exists()


CORE = """\
class pyqtSignal:
    def __init__(self, *types, arguments: collections.abc.Sequence[str]) -> None: ...
class QObject: ...
"""

WIDGETS = """\
class QAbstractScrollArea(QObject):
    {}
    {}
"""


class TestSameCode:
    BEFORE = '''\
import os

if TYPE_CHECKING:
    import types
else:
    slow = 1

class Cell:
    size = 1
    title: str

    def place(self, x, *rest):
        """Where."""
        import json
        found = make(x)
        return found
'''

    def _after(self, was, now):
        assert was in self.BEFORE
        return self.BEFORE.replace(was, now)

    @pytest.mark.parametrize(
        ("was", "now"),
        [
            ("(self, x, *rest):", "(self, x: int, *rest: str) -> str | None:"),
            ("found = make(x)", "found: str = make(x)"),
            ("found = make(x)", 'found = cast("str", make(x))'),
            ("        found =", "        found: str\n        found ="),
            ("import os\n", "import os\nfrom typing import Any\n"),
            (
                "import os\n",
                "import os\nif TYPE_CHECKING:\n    from a import B\n",
            ),
            ("class Cell:\n", 'T = TypeVar("T")\nclass Cell:\n'),
            (
                "class Cell:\n",
                "class Named(Protocol):\n    def name(self): ...\nclass Cell:\n",
            ),
            (
                "    def place",
                "    @overload\n    def place(self, x: int) -> int: ...\n    def place",
            ),
        ],
    )
    def test_types_added_leave_the_code_the_same(self, was, now):
        after = self._after(was, now)

        assert difference(self.BEFORE, after) is None
        assert to_look_at(self.BEFORE, after) == []

    @pytest.mark.parametrize(
        ("was", "now", "place"),
        [
            ("make(x)", "make(x, 1)", "line 15"),
            ("x, *rest", "x=None, *rest", "line 12"),
            ('"""Where."""', '"""There."""', "line 13"),
            ("        return found\n", "", "no longer has return found"),
            ("return found\n", "return found\n        stop()\n", "line 17"),
            ("import os\n", "from __future__ import annotations\n", "line 1"),
            # one the app can ask about
            (
                "class Cell:\n",
                "@runtime_checkable\nclass Named(Protocol): ...\nclass Cell:\n",
                "line 9",
            ),
            # what runs where types aren't checked
            ("slow = 1", "slow = 2", "line 6"),
            # imported as a module is, or no longer
            ("        import json\n", "", "line 14: found = make(x)"),
        ],
    )
    def test_anything_else(self, was, now, place):
        assert place in difference(self.BEFORE, self._after(was, now))

    @pytest.mark.parametrize(
        ("was", "now", "told"),
        [
            ("import os\n", "import os\nfrom a import B\n", ["imports a.B"]),
            ("import os\n", "\n", ["no longer imports os"]),
            (
                "import os\n",
                "import os as there\n",
                ["no longer imports os", "imports os as there"],
            ),
            ("    title: str\n", "", ["no longer has the field Cell.title: str"]),
            (
                "title: str",
                "title: int",
                [
                    "no longer has the field Cell.title: str",
                    "has the field Cell.title: int",
                ],
            ),
            ("size = 1", "size: int = 1", ["has the field Cell.size: int"]),
        ],
    )
    def test_told_to_be_looked_at(self, was, now, told):
        after = self._after(was, now)

        assert difference(self.BEFORE, after) is None
        assert to_look_at(self.BEFORE, after) == told
