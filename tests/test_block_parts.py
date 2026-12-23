"""What a VideoBlock's parts use of it, and of one another: only what is public."""

import ast
import inspect
import sys

import pytest

from gridplayer.widgets.video_block_parts import part_classes

# a named tuple's own, public for all its name
PUBLIC = {"_replace", "_asdict"}


def _private_names_of_others(source: str) -> list[str]:
    return [
        f"line {node.lineno}: {ast.unparse(node)}"
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Attribute)
        and node.attr.startswith("_")
        and not node.attr.startswith("__")
        and node.attr not in PUBLIC
        and not (isinstance(node.value, ast.Name) and node.value.id in {"self", "cls"})
    ]


@pytest.mark.parametrize("name", part_classes())
def test_a_part_uses_no_private_name_but_its_own(name):
    module = sys.modules[part_classes()[name].__module__]

    assert _private_names_of_others(inspect.getsource(module)) == []


@pytest.mark.parametrize(
    "line", ["self._block._title = None", "block._load()", "self._block.view._crop"]
)
def test_one_that_is_private_is_seen(line):
    assert _private_names_of_others(line)
