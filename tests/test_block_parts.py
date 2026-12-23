"""What a VideoBlock's parts use of it and of one another, only what is public, and
the moments it tells them of."""

import ast
import inspect
import sys
from unittest.mock import Mock

import pytest

from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_guards import VideoBlockPart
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


def _block_with_parts():
    block = Mock(_parts=[Mock(spec=VideoBlockPart) for _ in range(2)])
    block._is_closing = False
    block._held_seek = None
    block.video_params.read_as_list = None
    block.ctx.lists.is_waiting.return_value = False
    block.navigation.is_list_file_gone = False
    # a link, resolved first
    block.is_resolved_first = True

    return block


@pytest.mark.parametrize(
    ("done", "moment", "told"),
    [
        (lambda block: VideoBlock.start_load(block), "load_started", ()),
        (lambda block: VideoBlock.load_video_finish(block), "loaded", ()),
        (lambda block: VideoBlock.time_changed(block, 700), "time_reported", (700,)),
        (lambda block: VideoBlock._destroy_video_driver(block), "player_gone", ()),
        (lambda block: VideoBlock.cleanup(block), "cleaning_up", ()),
    ],
)
def test_every_part_is_told_of_the_moment(done, moment, told):
    block = _block_with_parts()

    done(block)

    for part in block._parts:
        assert [(name, args) for name, args, _ in part.method_calls] == [(moment, told)]


def test_every_part_is_told_the_cell_closes():
    block = Mock(spec=VideoBlock, _is_closing=False, video_params=None, id="1")
    block.log = Mock()
    block._parts = [Mock(spec=VideoBlockPart) for _ in range(2)]
    block.isVisible.return_value = False

    # past the parts, QWidget's own close takes no stand-in
    with pytest.raises(TypeError):
        VideoBlock.close(block)

    for part in block._parts:
        assert [name for name, *_ in part.method_calls] == ["closing"]


def test_the_seek_bar_is_told_once_every_part_has_let_go():
    block = _block_with_parts()
    done = []
    for part in block._parts:
        part.player_gone.side_effect = lambda: done.append("part")
    block._release_video_driver.side_effect = lambda: done.append("player")
    block.update_seek_marks.side_effect = lambda: done.append("marks")

    VideoBlock._destroy_video_driver(block)

    assert done == ["part", "part", "player", "marks"]


def test_a_load_waiting_for_its_list_is_not_started():
    block = _block_with_parts()
    block.ctx.lists.is_waiting.return_value = True

    VideoBlock.start_load(block)

    for part in block._parts:
        part.load_started.assert_not_called()
