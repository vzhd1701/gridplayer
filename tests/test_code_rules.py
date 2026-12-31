"""Rules of the app's code that neither ruff, ty nor import-linter can tell, each
read from the source: what goes against one is named with its line."""

import ast
import hashlib
import inspect
from collections import defaultdict
from collections.abc import Iterator
from functools import cache
from pathlib import Path

import pytest

import gridplayer
from gridplayer.widgets.video_block_context import BlockContext

PACKAGE = Path(gridplayer.__file__).parent

# others' code, kept as they wrote it but for our own commits to it: an update
# of one, or a fix, puts its new sum here
VENDORED = {
    "vlc_player/vlc.py": (
        "c7b4c1fa525cb095b80d3426e8e02239c7da60f8b0c46f613d159f7a8236a1c2"
    ),
    "mpv_player/mpv.py": (
        "acca297b8e2c29cab70f6717273ce0c23600e4ef23ff5f8c514e4eae729d7dec"
    ),
}

# calls that take a text from a variable, which pylupdate6 can't see: the wrappers
# themselves, and two of texts written out where the player or the block says them
TRANSLATED_BY_VARIABLE = {
    "utils/qt.py": {"text"},
    "widgets/video_block.py": {"error"},
    "widgets/video_block_status.py": {"info_text"},
}

# where the app's filters go in as it starts, before its first (utils/stale_events.py)
APP_FILTERS_AT_START = {
    "main/run.py",
    "player/managers/window_state.py",
    "utils/stale_events.py",
    "utils/theme/wayland.py",
    "utils/theme/win32_window.py",
}


@cache
def _sources() -> dict[str, str]:
    return {
        relative: path.read_text("utf-8")
        for path in sorted(PACKAGE.rglob("*.py"))
        if (relative := path.relative_to(PACKAGE).as_posix()) not in VENDORED
    }


def _found(rule, *, but=()) -> list[str]:
    return [
        f"{path}:{line}"
        for path, source in _sources().items()
        if path not in but
        for line in rule(source)
    ]


def _calls(source: str) -> Iterator[tuple[ast.Call, str | None]]:
    """Each call and the name it is made by, the last part of it."""

    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            yield node, getattr(node.func, "attr", getattr(node.func, "id", None))


def _is_text(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, str)


def _is_translation(call: ast.Call, name: str | None) -> bool:
    """`translate()` of ours or `tr()`, not a painter's or a bytes' translate()."""

    if name == "tr":
        return True
    if name != "translate":
        return False
    return isinstance(call.func, ast.Name) or (
        isinstance(call.func, ast.Attribute)
        and ast.unparse(call.func.value) in {"later", "qt", "QCoreApplication"}
    )


def _translations(source: str) -> Iterator[ast.Call]:
    return (call for call, name in _calls(source) if _is_translation(call, name))


# what pylupdate6 can't take out of the code


def _not_written_out(source: str) -> Iterator[tuple[int, str]]:
    """The arguments of a translation that aren't a text written there."""

    for call in _translations(source):
        for argument in [*call.args, *(keyword.value for keyword in call.keywords)]:
            if not _is_text(argument):
                yield call.lineno, ast.unparse(argument)


def _in_f_string(source: str) -> list[int]:
    return [
        node.lineno
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.JoinedStr)
        and any(True for _ in _translations(ast.unparse(node)))
    ]


def test_texts_to_translate_are_written_out_in_the_call():
    """One in a variable is still translated where there is an entry for it, but
    never reaches the translators."""

    assert [
        f"{path}:{line}: {argument}"
        for path, source in _sources().items()
        for line, argument in _not_written_out(source)
        if argument not in TRANSLATED_BY_VARIABLE.get(path, ())
        and path != "utils/later.py"
        and not (path == "utils/qt.py" and argument in {"context", "disambiguation"})
    ] == []


def test_none_is_translated_inside_an_f_string():
    assert _found(_in_f_string) == []


@pytest.mark.parametrize(
    "code", ["translate(CONTEXT, 'Play')", "self.tr(text)", "translate('Menu', f'{x}')"]
)
def test_one_not_written_out_is_seen(code):
    assert list(_not_written_out(code))


@pytest.mark.parametrize("code", ["painter.translate(x, y)", "tr('Play')"])
def test_a_move_or_a_text_written_out_is_let_be(code):
    assert list(_not_written_out(code)) == []


def test_one_in_an_f_string_is_seen():
    assert _in_f_string('f\'{translate("Menu", "Play")}: 1\'') == [1]


def _notes(source: str) -> Iterator[tuple[tuple[str, ...], str, int]]:
    """Each text with the translator's note above it (`#:`), none being ""."""

    lines = source.splitlines()

    for call in _translations(source):
        if not all(map(_is_text, call.args)):
            continue

        above, note = call.lineno - 2, []
        while above >= 0 and lines[above].strip().startswith("#:"):
            note.insert(0, lines[above].strip().removeprefix("#:").strip())
            above -= 1

        yield tuple(argument.value for argument in call.args), " ".join(note), above


def test_a_text_has_the_same_note_wherever_it_is():
    """Two wordings make two entries of one text in the .ts file."""

    notes = defaultdict(set)
    for source in _sources().values():
        for text, note, _line in _notes(source):
            notes[text].add(note)

    assert {text: said for text, said in notes.items() if len(said) > 1} == {}


def test_a_note_is_read_with_its_text():
    code = "#: a verb,\n#: on a button\ntranslate('Menu', 'Check')"

    assert [found[:2] for found in _notes(code)] == [
        (("Menu", "Check"), "a verb, on a button")
    ]


# Qt


def _emit_put_off(source: str) -> list[int]:
    return [
        call.lineno
        for call, name in _calls(source)
        if name == "singleShot"
        and any(
            isinstance(arg, ast.Attribute) and arg.attr == "emit" for arg in call.args
        )
    ]


def test_a_timer_is_given_the_signal_not_its_emit():
    """`singleShot(0, obj.signal.emit)` crashes the process if obj is deleted
    first; `obj.signal` itself is dropped with it."""

    assert _found(_emit_put_off) == []


def test_an_emit_put_off_is_seen():
    assert _emit_put_off("QTimer.singleShot(0, self.closed.emit)") == [1]
    assert _emit_put_off("QTimer.singleShot(0, self.closed)") == []


def _app_filters(source: str) -> list[int]:
    return [
        call.lineno
        for call, name in _calls(source)
        if name == "installEventFilter"
        and ast.unparse(call.func.value)
        in {"app", "self._app", "qApp", "running_app()", "QApplication.instance()"}
    ]


def test_filters_for_the_whole_app_stay_behind_its_first():
    """One put in once the app runs goes in with filter_app_events()."""

    assert _found(_app_filters, but=APP_FILTERS_AT_START) == []


def test_a_filter_for_the_whole_app_is_seen():
    assert _app_filters("running_app().installEventFilter(self)") == [1]
    assert _app_filters("self.search_box.installEventFilter(self)") == []


# the player


def _others_called_in_init(source: str) -> list[int]:
    return [
        node.lineno
        for function in ast.walk(ast.parse(source))
        if isinstance(function, ast.FunctionDef) and function.name == "__init__"
        for node in ast.walk(function)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Attribute)
        and node.value.attr == "_app"
    ]


def test_no_manager_calls_another_before_all_are_made():
    """They are all there from start() on."""

    assert _found(_others_called_in_init) == []


def test_a_call_in_init_is_seen():
    code = "class A:\n def __init__(self):\n  self._app.grid.reload()"

    assert _others_called_in_init(code) == [3]


def test_the_context_has_only_what_video_blocks_read():
    """What managers alone share is a property of the one that keeps it, read
    through `self._app`. ty lets none set what BlockContext doesn't have."""

    given = {
        *inspect.get_annotations(BlockContext),
        *(name for name in vars(BlockContext) if not name.startswith("_")),
    }
    read = {
        node.attr
        for path, source in _sources().items()
        if path.startswith("widgets/")
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Attribute)
        and getattr(node.value, "attr", getattr(node.value, "id", None))
        in {"ctx", "_ctx"}
    }

    assert given - read == set()


# others' code


@pytest.mark.parametrize("path", VENDORED)
def test_vendored_code_is_as_it_was(path):
    kept = (PACKAGE / path).read_bytes().replace(b"\r\n", b"\n")

    assert hashlib.sha256(kept).hexdigest() == VENDORED[path], (
        f"{path} is vendored: put what you need in a module of the app's own. If"
        " it was updated on purpose, put its new sum in VENDORED"
    )


# where what the viewer wants is taken apart from whether the video stands still
WANTED_PAUSED = {"widgets/video_block.py"}


def _wanted_paused(source: str) -> list[int]:
    return [
        node.lineno
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Attribute)
        and node.attr == "is_paused"
        and isinstance(node.value, ast.Attribute)
        and node.value.attr == "video_params"
    ]


def test_whether_a_video_stands_still_is_asked_of_its_cell():
    """`block.is_paused`: its `video_params` say only what the viewer wants of it,
    also while the app holds it paused (VideoBlock.hold)."""

    assert _found(_wanted_paused, but=WANTED_PAUSED) == []


def test_one_asked_of_the_params_is_seen():
    assert _wanted_paused("x = self._block.video_params.is_paused") == [1]
    assert _wanted_paused("x = block.is_paused") == []
