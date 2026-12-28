"""A command may name a method of a part of the video block, "part.method",
as well as one of the block itself."""

import ast
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

import pytest

import gridplayer
from gridplayer.player.managers.active_block import (
    QUIETLY_DROPPED_COMMANDS,
    ActiveBlockManager,
)
from gridplayer.player.managers.video_blocks import VideoBlocksManager
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_guards import (
    only_initialized,
    while_loading,
    works_while_loading,
)
from tests.support.blocks import is_block_command, mark_for_loading

PACKAGE = Path(gridplayer.__file__).parent

# these run another command of the block, named in their first argument
FORWARDING = frozenset({"manual_seek", "manual_view", "manual_rate"})


def _sources():
    for path in sorted(PACKAGE.rglob("*.py")):
        # compiled resources, nothing in them names a command
        if "resources" in path.relative_to(PACKAGE).parts:
            continue

        yield path.relative_to(PACKAGE), ast.parse(path.read_text("utf-8"))


def _literal_str(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value

    return None


def _named_commands():
    """Each command a menu, a key or a dialog names for a video block, as
    ("active_block.do", name) or .ask, ("video_blocks.do", name), block.manual_seek(name) or
    VideoBlocksManager._to_each(name), with where it was named.

    A misspelt one is no error until it is chosen, and then it is only a
    menu item doing nothing.
    """

    active, everyone = defaultdict(list), defaultdict(list)

    for path, tree in _sources():
        for node in ast.walk(tree):
            if isinstance(node, ast.Tuple) and len(node.elts) >= 2:
                kind, name = map(_literal_str, node.elts[:2])

                if name is None:
                    continue

                if kind in {"active_block.do", "active_block.ask"}:
                    active[name].append(f"{path}:{node.lineno}")

                    forwarded = node.elts[2:3]
                    target = _literal_str(forwarded[0]) if forwarded else None
                    if name in FORWARDING and target is not None:
                        active[target].append(f"{path}:{node.lineno}")

                elif kind == "video_blocks.do":
                    everyone[name].append(f"{path}:{node.lineno}")

            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in FORWARDING
                and node.args
            ):
                target = _literal_str(node.args[0])
                if target is not None:
                    active[target].append(f"{path}:{node.lineno}")

            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "_to_each"
                and node.args
            ):
                target = _literal_str(node.args[0])
                if target is not None:
                    everyone[target].append(f"{path}:{node.lineno}")

    return dict(sorted(active.items())), dict(sorted(everyone.items()))


ACTIVE_COMMANDS, ALL_COMMANDS = _named_commands()


def test_the_named_commands_are_found_at_all():
    # a walk that finds nothing passes every test below
    assert len(ACTIVE_COMMANDS) > 50
    assert len(ALL_COMMANDS) > 30


@pytest.mark.parametrize("command", ACTIVE_COMMANDS)
def test_a_command_named_for_the_active_block_is_there(command):
    assert is_block_command(command), f"named at {ACTIVE_COMMANDS[command]}"


@pytest.mark.parametrize("command", sorted(QUIETLY_DROPPED_COMMANDS))
def test_a_command_dropped_quietly_is_there(command):
    assert is_block_command(command)


@pytest.mark.parametrize("command", ALL_COMMANDS)
def test_a_command_named_for_all_blocks_is_there(command):
    assert is_block_command(command), f"named at {ALL_COMMANDS[command]}"


def _active_manager(block):
    manager = ActiveBlockManager(context=SimpleNamespace())
    manager._block = block
    return manager


def _playing_block(mocker):
    block = mocker.Mock()
    block.is_video_initialized = True
    block.is_playable = True
    block.is_live = False
    block.position = 0.5
    block.video_driver.length = 10_000
    block.video_params.rate = 1.5
    return block


def test_cmd_active_reaches_a_part_of_the_block(mocker):
    block = _playing_block(mocker)
    block.bookmarker.seek.return_value = "sought"

    result = _active_manager(block).cmd_active("bookmarker.seek", 3)

    block.bookmarker.seek.assert_called_once_with(3)
    assert result == "sought"


def test_cmd_active_still_takes_a_plain_name(mocker):
    block = _playing_block(mocker)

    _active_manager(block).cmd_active("reload")

    block.reload.assert_called_once_with()


def test_cmd_active_drops_a_dotted_command_while_loading(mocker):
    block = _playing_block(mocker)
    block.is_playable = False
    mark_for_loading(block, "bookmarker.next")

    _active_manager(block).cmd_active("bookmarker.next")

    block.bookmarker.next.assert_not_called()


def test_cmd_active_runs_one_marked_while_loading():
    @while_loading
    def stop(when):
        return f"stopped {when}"

    block = SimpleNamespace(is_playable=False, stop=stop)

    assert _active_manager(block).cmd_active("stop", "now") == "stopped now"


def test_a_guard_keeps_the_mark_whichever_goes_first():
    @while_loading
    @only_initialized
    def marked_last(block):
        """Nothing."""

    @only_initialized
    @while_loading
    def marked_first(block):
        """Nothing."""

    @only_initialized
    def unmarked(block):
        """Nothing."""

    assert works_while_loading(marked_last)
    assert works_while_loading(marked_first)
    assert not works_while_loading(unmarked)


def test_manual_seek_reaches_a_part_and_syncs_the_others(mocker):
    block = _playing_block(mocker)

    VideoBlock.manual_seek(block, "bookmarker.seek", 3)

    block.bookmarker.seek.assert_called_once_with(3)
    block.sync_percent.emit.assert_called_once_with(0.5)
    block.sync_time.emit.assert_called_once_with(5000)


def test_manual_seek_of_a_part_that_went_nowhere_syncs_nothing(mocker):
    block = _playing_block(mocker)
    block.bookmarker.seek.return_value = False

    VideoBlock.manual_seek(block, "bookmarker.seek", 3)

    block.sync_percent.emit.assert_not_called()
    block.sync_time.emit.assert_not_called()


def test_manual_view_reaches_a_part_and_gives_back_its_result(mocker):
    block = _playing_block(mocker)
    block.view.pan_by.return_value = (1.0, 2.0)
    block.view.synced.return_value = "synced"

    result = VideoBlock.manual_view(block, "view.pan_by", 3, 4)

    block.view.pan_by.assert_called_once_with(3, 4)
    block.sync_view.emit.assert_called_once_with("synced")
    assert result == (1.0, 2.0)


def test_manual_rate_reaches_a_part_and_syncs_the_others(mocker):
    block = _playing_block(mocker)

    VideoBlock.manual_rate(block, "rate.increase")

    block.rate.increase.assert_called_once_with()
    block.sync_rate.emit.assert_called_once_with(1.5)


def _all_manager(*blocks):
    return SimpleNamespace(_ctx=SimpleNamespace(video_blocks=list(blocks)))


def test_cmd_all_reaches_a_part_of_every_block(mocker):
    first, second = _playing_block(mocker), _playing_block(mocker)

    VideoBlocksManager._to_each(_all_manager(first, second), "chapters.next")

    first.chapters.next.assert_called_once_with()
    second.chapters.next.assert_called_once_with()


def test_cmd_all_goes_in_the_order_the_videos_were_added(mocker):
    calls = []
    blocks = [_playing_block(mocker) for _ in range(3)]
    for index, block in enumerate(blocks):
        block.audio.set_delay.side_effect = lambda ms, i=index: calls.append((i, ms))

    VideoBlocksManager._to_each(_all_manager(*blocks), "audio.set_delay", 150)

    assert calls == [(0, 150), (1, 150), (2, 150)]


def test_cmd_all_leaves_out_one_closed_on_the_way(mocker):
    first, second = _playing_block(mocker), _playing_block(mocker)
    manager = _all_manager(first, second)
    # the first going on to the next file closes the second
    first.navigation.next.side_effect = lambda: manager._ctx.video_blocks.remove(second)

    VideoBlocksManager._to_each(manager, "navigation.next")

    first.navigation.next.assert_called_once_with()
    second.navigation.next.assert_not_called()
