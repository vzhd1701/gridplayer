"""The guards on a video block's commands ask the block, whether the command
is the block's own or one of a part of it."""

import pytest

from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_guards import (
    VideoBlockPart,
    only_initialized,
    only_seekable,
)


class _Part(VideoBlockPart):
    @only_initialized
    @only_seekable
    def command(self):
        return "done"


class _Block:
    is_seekable = VideoBlock.is_seekable

    def __init__(self, *, is_video_initialized, is_live, is_still=False):
        self.is_video_initialized = is_video_initialized
        self.is_live = is_live
        self.is_still = is_still

    @only_initialized
    @only_seekable
    def command(self):
        return "done"


@pytest.mark.parametrize(
    ("is_video_initialized", "is_live", "is_still", "result"),
    [
        (True, False, False, "done"),
        (False, False, False, None),
        (True, True, False, None),
        # nothing to seek in a still picture
        (True, False, True, None),
    ],
)
def test_a_part_is_guarded_by_its_block(
    is_video_initialized, is_live, is_still, result
):
    block = _Block(
        is_video_initialized=is_video_initialized, is_live=is_live, is_still=is_still
    )

    assert _Part(block).command() == result


@pytest.mark.parametrize(
    ("is_video_initialized", "is_live", "is_still", "result"),
    [
        (True, False, False, "done"),
        (False, False, False, None),
        (True, True, False, None),
        # nothing to seek in a still picture
        (True, False, True, None),
    ],
)
def test_the_block_is_guarded_by_itself(
    is_video_initialized, is_live, is_still, result
):
    block = _Block(
        is_video_initialized=is_video_initialized, is_live=is_live, is_still=is_still
    )

    assert block.command() == result


def test_a_part_asks_its_block_not_itself():
    block = _Block(is_video_initialized=False, is_live=False)
    part = _Part(block)

    # what the part itself would say is not asked
    part.is_video_initialized = True

    assert part.command() is None
