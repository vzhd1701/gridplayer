"""vlc.pyi, the types of the vendored vlc.py, is written by hand: that what it says
is there, by the names and with the fields and arguments it says."""

import ast
import ctypes
import inspect
from pathlib import Path

import pytest

from gridplayer.vlc_player import vlc

STUB = ast.parse(Path(vlc.__file__).with_suffix(".pyi").read_text("utf-8"))

CLASSES = {node.name: node for node in STUB.body if isinstance(node, ast.ClassDef)}
FUNCTIONS = {node.name: node for node in STUB.body if isinstance(node, ast.FunctionDef)}
NAMES = [node.target.id for node in STUB.body if isinstance(node, ast.AnnAssign)]

# what ctypes hands a field over as
FIELD_TYPES = {
    ctypes.c_int: "int",
    ctypes.c_uint: "int",
    ctypes.c_int64: "int",
    ctypes.c_uint32: "int",
    ctypes.c_float: "float",
    ctypes.c_char_p: "bytes | None",
}


def _fields_said(node: ast.ClassDef) -> dict[str, str]:
    return {
        one.target.id: ast.unparse(one.annotation)
        for one in node.body
        if isinstance(one, ast.AnnAssign)
    }


def _arguments_said(node: ast.FunctionDef) -> list[tuple[str, bool]]:
    """Each one's name, and whether it can be left out."""

    given = node.args
    needed = len(given.args) - len(given.defaults)
    said = [(one.arg, at >= needed) for at, one in enumerate(given.args)]

    return said + [(one.arg, True) for one in (given.vararg, given.kwarg) if one]


def _arguments(function) -> list[tuple[str, bool]]:
    return [
        (
            one.name,
            one.default is not one.empty
            or one.kind in {one.VAR_POSITIONAL, one.VAR_KEYWORD},
        )
        for one in inspect.signature(function).parameters.values()
    ]


def _type_name(field_type: type) -> str:
    if field_type in FIELD_TYPES:
        return FIELD_TYPES[field_type]
    if issubclass(field_type, ctypes._Pointer):
        return f"ctypes._Pointer[{field_type._type_.__name__}]"
    return field_type.__name__


def _check_structure(node: ast.ClassDef, structure: type) -> None:
    fields = {name: _type_name(kind) for name, kind, *_ in structure._fields_}
    said = _fields_said(node)

    assert said == {name: fields.get(name) for name in said}

    for inside in node.body:
        if isinstance(inside, ast.ClassDef):
            _check_structure(inside, getattr(structure, inside.name))


@pytest.mark.parametrize("name", NAMES)
def test_each_name_is_there(name):
    assert hasattr(vlc, name)


@pytest.mark.parametrize("name", FUNCTIONS)
def test_each_function_takes_what_it_says(name):
    assert _arguments_said(FUNCTIONS[name]) == _arguments(getattr(vlc, name))


@pytest.mark.parametrize("name", CLASSES)
def test_each_class_has_what_it_says(name):
    node, real = CLASSES[name], getattr(vlc, name)
    bases = {ast.unparse(base) for base in node.bases}

    if bases & {"ctypes.Structure", "ctypes.Union"}:
        _check_structure(node, real)
        return

    for value, kind in _fields_said(node).items():
        assert hasattr(real, value)
        if "_Enum" in bases:
            assert kind == f"ClassVar[{name}]"
            assert isinstance(getattr(real, value), real)

    for method in node.body:
        if not isinstance(method, ast.FunctionDef):
            continue
        # event_manager is kept for each object, by a class of vlc.py's own
        there = inspect.getattr_static(real, method.name)
        there = getattr(there, "__func__", getattr(there, "func", there))
        assert _arguments_said(method) == _arguments(there), method.name
