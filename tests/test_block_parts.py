"""What a VideoBlock's parts use of it and of one another, only what is public, and
the moments it tells them of."""

import ast
import inspect
import sys
from functools import partial
from unittest.mock import Mock

import pytest

from gridplayer.dialogs import (
    media_list_menus,
    media_list_reading,
    media_list_source,
    media_list_update_button,
)
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_guards import VideoBlockPart
from gridplayer.widgets.video_block_parts import part_classes
from tests.conftest import opening_part_of

# a named tuple's own, public for all its name
PUBLIC = {"_replace", "_asdict"}


def private_names_of_others(source: str) -> list[str]:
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

    assert private_names_of_others(inspect.getsource(module)) == []


@pytest.mark.parametrize(
    "module",
    [media_list_menus, media_list_reading, media_list_source, media_list_update_button],
)
def test_nor_does_a_part_of_the_list_window(module):
    assert private_names_of_others(inspect.getsource(module)) == []


@pytest.mark.parametrize(
    "line", ["self._block._title = None", "block._load()", "self._block.view._crop"]
)
def test_one_that_is_private_is_seen(line):
    assert private_names_of_others(line)


def _block_with_parts():
    block = Mock(_parts=[Mock(spec=VideoBlockPart) for _ in range(2)])
    block._is_closing = False
    block.seek.held_ms = None
    block.video_driver.length = 10_000
    block.video_params.read_as_list = None
    block.ctx.lists.is_waiting.return_value = False
    block.navigation.is_list_file_gone = False
    for name in ("tell_load_started", "tell_link_read", "tell_loaded"):
        setattr(block, name, partial(getattr(VideoBlock, name), block))

    return block


@pytest.mark.parametrize(
    ("done", "moment", "told"),
    [
        (lambda block: opening_part_of(block).start(), "load_started", ()),
        (lambda block: opening_part_of(block).finish(), "loaded", ()),
        (lambda block: VideoBlock.time_changed(block, 700), "time_reported", (700,)),
        (lambda block: opening_part_of(block).take_resolved(Mock()), "link_read", ()),
        (
            lambda block: VideoBlock.tell_seeking(block, 700, False),
            "seeking",
            (700, False),
        ),
        (lambda block: VideoBlock._destroy_video_driver(block), "player_gone", ()),
        (lambda block: VideoBlock.cleanup(block), "cleaning_up", ()),
    ],
)
def test_every_part_is_told_of_the_moment(done, moment, told):
    block = _block_with_parts()

    done(block)

    for part in block._parts:
        assert [(name, args) for name, args, _ in part.method_calls] == [(moment, told)]


def test_a_part_that_takes_the_video_elsewhere_is_the_last_told():
    first, second, third = (Mock(spec=VideoBlockPart) for _ in range(3))
    first.played_to.return_value = False
    second.played_to.return_value = True

    VideoBlock._tell_played_to(Mock(_parts=[first, second, third]))

    first.played_to.assert_called_once_with()
    second.played_to.assert_called_once_with()
    third.played_to.assert_not_called()


@pytest.mark.parametrize(
    ("due", "soonest"), [((None, None), None), ((900, None), 900), ((900, 800), 800)]
)
def test_the_soonest_a_part_is_due_is_the_blocks(due, soonest):
    parts = [Mock(spec=VideoBlockPart) for _ in due]
    for part, time_ms in zip(parts, due, strict=True):
        part.due_after.return_value = time_ms

    assert VideoBlock.due_after(Mock(_parts=parts), 700) == soonest

    for part in parts:
        part.due_after.assert_called_once_with(700)


def test_a_part_does_nothing_of_its_own():
    part = VideoBlockPart(Mock())

    assert part.played_to() is False
    assert part.due_after(700) is None
    assert part.on_settings == ()


def test_every_part_is_told_the_cell_closes():
    block = Mock(spec=VideoBlock, _is_closing=False, has_video=False, id="1")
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
    block.opening.release_driver.side_effect = lambda: done.append("player")
    block.update_seek_marks.side_effect = lambda: done.append("marks")

    VideoBlock._destroy_video_driver(block)

    assert done == ["part", "part", "player", "marks"]


def test_a_load_waiting_for_its_list_is_not_started():
    block = _block_with_parts()
    block.ctx.lists.is_waiting.return_value = True

    opening_part_of(block).start()

    for part in block._parts:
        part.load_started.assert_not_called()
