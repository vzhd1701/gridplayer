"""What the seek bar marks: what each of the block's parts gives, joined."""

from unittest.mock import MagicMock

import pytest
from PyQt6.QtWidgets import QWidget

from gridplayer.models.chapter import Chapter
from gridplayer.models.overlay_rules import OverlayRules
from gridplayer.models.seek_mark import SeekMark, SeekMarkKind
from gridplayer.models.sponsor_segment import SponsorSegment
from gridplayer.models.video import Video
from gridplayer.params.static import OverlayShow, VideoInitialState
from gridplayer.player.managers.lists import MediaListsRegistry
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_frame_dummy import VideoFrameDummy
from tests.conftest import _block_parts

GOAL = SeekMark(time_ms=1000, label="Goal", kind=SeekMarkKind.BOOKMARK)


def _context():
    context = MagicMock()
    context.overlay = OverlayRules(
        show=OverlayShow.ALWAYS, timeout_s=1, is_border=False
    )
    context.is_drag_ui = False
    context.is_overlay_suppressed = False
    context.synced_view = None
    context.lists = MediaListsRegistry()

    return context


@pytest.fixture
def block(tmp_path):
    parent = QWidget()

    video_file = tmp_path / "movie.mp4"
    video_file.touch()

    block = VideoBlock(video_driver=VideoFrameDummy, context=_context(), parent=parent)
    block.set_video(Video(uri=video_file, playback_state=VideoInitialState.PAUSED))
    block.video_driver._fake_player_timer.stop()

    block.seen = []
    block.seek_marks_change.connect(block.seen.append)

    yield block

    block.cleanup()
    block.url_resolver.cleanup()
    del parent


def test_the_block_holds_every_part(block):
    assert {type(part) for part in block._parts} == set(_block_parts().values())


def test_a_part_marks_nothing_unless_it_says(block):
    assert block.still.seek_marks() == ()


def test_each_parts_marks_joined(block, monkeypatch):
    monkeypatch.setattr(block.bookmarker, "seek_marks", lambda: (GOAL,))
    block.chapters._set((Chapter(start_ms=0, name="Intro"),))
    block.sponsorblock._shown_segments = (SponsorSegment(2000, 3000, "sponsor"),)

    block.update_seek_marks()

    assert {mark.kind for mark in block.seek_marks} == {
        SeekMarkKind.BOOKMARK,
        SeekMarkKind.CHAPTER,
        SeekMarkKind.SEGMENT,
    }
    assert GOAL in block.seek_marks


def test_any_part_may_mark(block, monkeypatch):
    monkeypatch.setattr(block.still, "seek_marks", lambda: (GOAL,))

    block.update_seek_marks()

    assert block.seen[-1] == (GOAL,)


def test_told_only_when_they_change(block, monkeypatch):
    monkeypatch.setattr(block.still, "seek_marks", lambda: (GOAL,))

    block.update_seek_marks()
    block.update_seek_marks()

    assert block.seen.count((GOAL,)) == 1
