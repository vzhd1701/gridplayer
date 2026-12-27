"""PyQt6's type files with their mistakes put right, into typings/ for ty:
`just typing-qt`, once, and again after PyQt6 is updated. The commit hook makes
them where they are missing or old (`--if-old`).

PyQt6 6.12 says of nearly all Qt gives by pointer that it may be None, also
where it never is, and in places the class it means is wrong. Put right here:

* what ALWAYS_THERE names is never None;
* Qt's events and painters are always there for the methods it calls with them;
* `typing.Self` is the class it stands in, as Qt never gives one of a subclass
  made in Python: `QWidget(parent)` would ask for a parent of the class made;
* a signal can be declared without naming its arguments;
* what is written wrong in MISTAKES is as it says there.

Not every "may be None" is taken out, which would be simpler: that would hide the
real ones, as an item that isn't there or a window closed.

Nothing is changed in what runs, so a wrong line hides a None that the app then
meets: a name goes into ALWAYS_THERE only where Qt's documentation or source
says so.
"""

import ast
import re
import shutil
import sys
from collections import defaultdict
from collections.abc import Iterable, Iterator
from hashlib import sha256
from importlib.metadata import version
from importlib.util import find_spec
from pathlib import Path

TYPINGS = Path(__file__).resolve().parents[2] / "typings"

# what they were made from: which PyQt6, and which text of this script
MADE_FROM_FILE = "made_from.txt"

ALWAYS_THERE = {
    # made with the widget, or as they are first asked for
    "QAbstractScrollArea": ("horizontalScrollBar", "verticalScrollBar", "viewport"),
    "QTableView": ("horizontalHeader", "verticalHeader"),
    "QTreeView": ("header",),
    "QStandardItemModel": ("invisibleRootItem",),
    "QComboBox": ("itemDelegate", "model", "view"),
    "QTextDocument": ("documentLayout",),
    "QTextEdit": ("document",),
    "QPlainTextEdit": ("document",),
    # once it has a model, which each view of ours is given as it is made
    "QAbstractItemView": ("selectionModel",),
    # made with the box
    "QAbstractSpinBox": ("lineEdit",),
    # the widget itself, where it is in no other
    "QWidget": ("addAction", "style", "window"),
    # what was just added
    "QLineEdit": ("addAction",),
    "QMenu": (
        "addMenu",
        "addSection",
        "addSeparator",
        "insertMenu",
        "insertSeparator",
        "menuAction",
    ),
    "QDialogButtonBox": ("addButton",),
    "QMessageBox": ("addButton",),
    # the application's own
    "QApplication": ("style",),
    "QGuiApplication": ("clipboard", "styleHints"),
    "QThreadPool": ("globalInstance",),
    # a drop always carries something
    "QDropEvent": ("mimeData",),
}

# what Qt hands to the methods it calls
HANDED_OVER = re.compile(r"(?:Qt\w+\.)?(?:Q\w*Event|QPainter|QStyleOption\w*)")

# passed around by pointer, as QObjects are: where it is one of these that is
# given or taken, there may be none. Anything else is a value
POINTERS = {
    "QGraphicsItem",
    "QLayoutItem",
    "QListWidgetItem",
    "QObject",
    "QRunnable",
    "QStandardItem",
    "QTableWidgetItem",
    "QTreeWidgetItem",
    "QUndoCommand",
}

SIGNAL_ARGUMENTS = "arguments: collections.abc.Sequence[str])"

# by file: what is wrong, and what goes in its place wherever it is
MISTAKES = {
    "QtCore.pyi": {
        # it is put over a class, which it gives back
        "def pyqtClassInfo(a0: str | None, a1: str | None, /) -> None": (
            "def pyqtClassInfo[C](a0: str | None, a1: str | None, /)"
            " -> collections.abc.Callable[[type[C]], type[C]]"
        ),
    },
    "QtGui.pyi": {
        # any buffer will do
        "def __init__(self, data: bytes | None, width: int": (
            "def __init__(self, data: bytes | bytearray | memoryview | None, width: int"
        ),
    },
    "QtWidgets.pyi": {
        # called by Qt, with what is in the box
        "def valueFromText(self, text: str | None": (
            "def valueFromText(self, text: str"
        ),
        "def validate(self, input: str | None": "def validate(self, input: str",
    },
    "sip.pyi": {
        # an address, and an object of the class asked for
        "def unwrapinstance(obj: simplewrapper) -> None": (
            "def unwrapinstance(obj: simplewrapper) -> int"
        ),
        "def wrapinstance(addr: int, type: wrappertype) -> simplewrapper": (
            "def wrapinstance[C](addr: int, type: type[C]) -> C"
        ),
    },
}
# the system's own message is always there, and the answer to it is a number
for _name in ("QtCore.pyi", "QtGui.pyi", "QtWidgets.pyi"):
    MISTAKES.setdefault(_name, {}).update(
        {
            "message: PyQt6.sip.voidptr | None": "message: PyQt6.sip.voidptr",
            "tuple[bool, PyQt6.sip.voidptr]": "tuple[bool, PyQt6.sip.voidptr | int]",
        }
    )

# the line, from and to where in it, and what goes there
Edit = tuple[int, int, int, str]


def made_from() -> str:
    script = sha256(Path(__file__).read_bytes()).hexdigest()
    return f"{version('PyQt6')} {script}"


def is_old() -> bool:
    try:
        return (TYPINGS / MADE_FROM_FILE).read_text("utf-8") != made_from()
    except OSError:
        return True


def main() -> None:
    spec = find_spec("PyQt6")
    if spec is None or spec.origin is None:
        raise SystemExit("PyQt6 isn't installed")

    source = Path(spec.origin).parent
    files = {path.name: path.read_text("utf-8") for path in source.glob("*.pyi")}

    # the ones there are kept if these can't be made
    made = mended(files)

    if TYPINGS.exists():
        shutil.rmtree(TYPINGS)
    package = TYPINGS / "PyQt6"
    package.mkdir(parents=True)

    for name, text in made.items():
        (package / name).write_bytes(text.encode("utf-8"))

    # the modules with no types of their own are looked for here too
    (package / "__init__.pyi").touch()
    (package / "py.typed").touch()
    # last: there only once all the rest is
    (TYPINGS / MADE_FROM_FILE).write_bytes(made_from().encode("utf-8"))

    print(f"{len(files)} files into {TYPINGS}")


def mended(files: dict[str, str]) -> dict[str, str]:
    """The type files by name, put right. Fails where one has nothing to be put
    right any more, as after an update of PyQt6."""

    trees = {name: ast.parse(text) for name, text in files.items()}
    pointers = _with_subclasses(POINTERS, trees.values())
    used: set[tuple[str, str]] = set()

    result = {}
    for name, tree in trees.items():
        edits = [
            edit
            for path, function in _methods(tree)
            for edit in _edits_of(path, function, pointers, used)
        ]
        result[name] = _without_mistakes(name, _edited(files[name], edits))

    listed = {(name, one) for name, those in ALWAYS_THERE.items() for one in those}
    if unused := listed - used:
        raise SystemExit(f"PyQt6 no longer says these may be None: {sorted(unused)}")

    core = result["QtCore.pyi"]
    if core.count(SIGNAL_ARGUMENTS) != 1:
        raise SystemExit("PyQt6's pyqtSignal is declared in another way")
    result["QtCore.pyi"] = core.replace(
        SIGNAL_ARGUMENTS, SIGNAL_ARGUMENTS.replace("])", "] = ...)")
    )

    return result


def _without_mistakes(name: str, text: str) -> str:
    for wrong, right in MISTAKES.get(name, {}).items():
        if wrong not in text:
            raise SystemExit(f"PyQt6 no longer says in {name}: {wrong}")
        text = text.replace(wrong, right)

    return text


def _with_subclasses(names: set[str], trees: Iterable[ast.Module]) -> set[str]:
    bases = defaultdict(set)
    for tree in trees:
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                bases[node.name].update(
                    ast.unparse(base).rpartition(".")[2] for base in node.bases
                )

    found = set(names)
    while more := {name for name, of in bases.items() if of & found} - found:
        found |= more

    return found


def _methods(
    node: ast.Module | ast.ClassDef, path: tuple[str, ...] = ()
) -> Iterator[tuple[tuple[str, ...], ast.FunctionDef]]:
    """Each method, with the names of the classes it is in."""

    for child in node.body:
        if isinstance(child, ast.ClassDef):
            yield from _methods(child, (*path, child.name))
        elif isinstance(child, ast.FunctionDef) and path:
            yield path, child


def _edits_of(
    path: tuple[str, ...],
    function: ast.FunctionDef,
    pointers: set[str],
    used: set[tuple[str, str]],
) -> Iterator[Edit]:
    own = ".".join(path)
    may_be_none = f"{own} | None" if path[-1] in pointers else own

    def put_right(annotation: ast.expr) -> str:
        text = ast.unparse(annotation)
        # (pyqtSignal and the like are made for Python, and mean it)
        if not path[0].startswith("Q"):
            return text
        if text == "typing.Self":
            return may_be_none
        return text.replace("typing.Self", own)

    arguments = function.args
    in_order = [*arguments.posonlyargs, *arguments.args]
    # one that can be left out is None then
    optional = in_order[len(in_order) - len(arguments.defaults) :]

    for argument in (*in_order, *arguments.kwonlyargs):
        if argument.annotation is None:
            continue

        text = put_right(argument.annotation)
        given = text.removesuffix(" | None")
        if argument not in optional and HANDED_OVER.fullmatch(given):
            text = given

        yield from _edit(argument.annotation, text)

    if function.returns is not None:
        text = put_right(function.returns)
        # some of one name give nothing, or never said that they might
        if function.name in ALWAYS_THERE.get(own, ()) and text.endswith(" | None"):
            used.add((own, function.name))
            text = text.removesuffix(" | None")

        yield from _edit(function.returns, text)


def _edit(annotation: ast.expr, text: str) -> Iterator[Edit]:
    if text == ast.unparse(annotation):
        return

    # the files have each on one line, and nothing but ASCII before it
    if annotation.lineno != annotation.end_lineno or annotation.end_col_offset is None:
        raise SystemExit(f"Line {annotation.lineno} is written in another way")

    yield (
        annotation.lineno - 1,
        annotation.col_offset,
        annotation.end_col_offset,
        text,
    )


def _edited(text: str, edits: list[Edit]) -> str:
    lines = text.split("\n")

    # the last of a line first, so the others stay where they were
    for line, start, end, new in sorted(edits, reverse=True):
        lines[line] = lines[line][:start] + new + lines[line][end:]

    return "\n".join(lines)


if __name__ == "__main__" and ("--if-old" not in sys.argv[1:] or is_old()):
    main()
