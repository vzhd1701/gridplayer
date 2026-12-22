"""Nothing may be translated before the app has a translator to do it.

gridplayer/__main__.py imports a good part of the app before main() gets to
init_translator(). A module among those that calls translate() while it is
being imported gets the English text back and keeps it for good, which is
how every menu entry once came out in English whatever the language: the
settings pulled in the shortcuts code, and that pulled in the actions table.
"""

import ast
import subprocess
import sys
from pathlib import Path

TRANSLATE_NAMES = {"translate", "_translate", "tr"}


def _modules_loaded_before_translator() -> list[Path]:
    probe = (
        "import sys\n"
        "import gridplayer.__main__\n"
        "for name, module in sorted(sys.modules.items()):\n"
        "    path = getattr(module, '__file__', None)\n"
        "    if name.startswith('gridplayer') and path:\n"
        "        print(path)\n"
    )
    out = subprocess.run(
        [sys.executable, "-c", probe],
        capture_output=True,
        text=True,
        check=True,
    ).stdout

    return [Path(line) for line in out.splitlines() if line.endswith(".py")]


def _import_time_translations(path: Path) -> list[int]:
    """Lines where translate() runs as the module is imported."""

    tree = ast.parse(path.read_text(encoding="utf-8"))
    lines = []

    def visit(node, in_function):
        for child in ast.iter_child_nodes(node):
            deferred = in_function or isinstance(
                child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
            )
            if not deferred and isinstance(child, ast.Call):
                func = child.func
                name = getattr(func, "id", getattr(func, "attr", None))
                # later.translate() keeps the text for when it is shown
                is_later = getattr(getattr(func, "value", None), "id", None) == "later"
                if name in TRANSLATE_NAMES and not is_later:
                    lines.append(child.lineno)
            visit(child, deferred)

    visit(tree, False)
    return lines


def test_nothing_loaded_before_the_translator_translates_on_import():
    offenders = {
        path.name: lines
        for path in _modules_loaded_before_translator()
        if (lines := _import_time_translations(path))
    }

    assert offenders == {}


def test_the_actions_and_menu_tables_translate_nothing_on_import():
    """By running it: a call through another function, a setting's choices
    say, doesn't show in the modules' own code."""

    probe = (
        "from gridplayer.utils import qt\n"
        "qt.translate = lambda *args: print(*args)\n"
        "import gridplayer.params.actions\n"
        "import gridplayer.params.menu\n"
    )
    out = subprocess.run(
        [sys.executable, "-B", "-c", probe], capture_output=True, text=True, check=True
    ).stdout

    assert out == ""


def test_playlist_persistence_does_not_import_settings_presentation():
    probe = (
        "import sys\n"
        "import gridplayer.models.playlist\n"
        "import gridplayer.playlist_settings\n"
        "for name in sorted(sys.modules):\n"
        "    if name.startswith(('gridplayer.params.settings_fields', "
        "'gridplayer.params.settings_pages', 'gridplayer.widgets.settings_')):\n"
        "        print(name)\n"
    )
    run = subprocess.run(
        [sys.executable, "-B", "-c", probe],
        capture_output=True,
        text=True,
        check=True,
    )

    assert run.stdout.strip() == ""
