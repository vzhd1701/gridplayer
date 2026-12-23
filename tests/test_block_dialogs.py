"""What a video block and its parts ask in windows of their own: what each gives
back, and that Cancel changes nothing."""

import inspect
from unittest.mock import MagicMock

import pytest
from PyQt6.QtWidgets import QApplication, QDialog, QFileDialog, QSpinBox

from gridplayer.dialogs.block_dialogs import BlockDialogs
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_parts import part_classes
from tests.conftest import stand_in_dialogs

# what each question is asked with, past the parent
ASKED = {
    "ask_number": ("Number", 5, 1, 9),
    "ask_text": ("Text", "en"),
    "ask_files": ("Files", "folder", "All (*)"),
    "ask_timecode": (),
    "ask_auto_reload": (0,),
    "ask_fail_wait": (2,),
    "ask_picture_time": (5,),
    "ask_video_name": ("Name", "file.mp4", (1, 2, 3)),
    "ask_bookmark_name": ("Goal", "Bookmark 1", None),
    "ask_subtitle_encoding": ("KOI8-R",),
    "ask_translation": ([("de", "German")], "de"),
    "ask_sync_offset": (1000,),
}

# a part's method that asks, and what it does with the answer
CANCELLED = [
    ("audio", "languages_dialog", "set_languages"),
    ("audio", "add_external_dialog", "add_external"),
    ("subtitles", "languages_dialog", "set_languages"),
    ("subtitles", "add_external_dialog", "add_external"),
    ("subtitles", "encoding_dialog", "set_encoding"),
    ("subtitles", "translations_dialog", "show_site"),
    ("recovery", "retry_times_dialog", "set_retry_times"),
    ("recovery", "fail_wait_dialog", "set_fail_wait"),
    ("stream", "adapt_delay_dialog", "set_adapt_delay"),
    ("stream", "reload_timer_dialog", "set_reload_timer"),
    ("still", "time_dialog", "set_time"),
    ("sync", "offset_dialog", "set_offset"),
]


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    return QApplication.instance() or QApplication([])


def test_every_question_is_here():
    asks = {name for name in vars(BlockDialogs) if name.startswith("ask_")}

    assert asks == set(ASKED)


@pytest.mark.parametrize("name", ASKED)
def test_cancel_gives_none(name, monkeypatch):
    monkeypatch.setattr(QDialog, "exec", lambda _dialog: 0)
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *_args: ([], ""))

    assert getattr(BlockDialogs(), name)(None, *ASKED[name]) is None


@pytest.mark.parametrize(
    "name", ["ask_auto_reload", "ask_fail_wait", "ask_picture_time"]
)
def test_a_number_starts_at_the_one_given_and_0_has_a_name(name, monkeypatch):
    seen = []

    def accepted(dialog):
        box = dialog.findChild(QSpinBox)
        seen.append(box.value())
        box.setValue(0)
        # "Disabled", "At once"
        seen.append(box.text())
        return 1

    monkeypatch.setattr(QDialog, "exec", accepted)

    assert getattr(BlockDialogs(), name)(None, 7) == 0
    assert seen[0] == 7
    assert not seen[1].isdigit()


def _called(part_name, method):
    """The method of a part, its guards taken for passed, run on a stand-in for
    the part whose windows are all cancelled."""

    part_class = part_classes()[part_name]
    part = MagicMock(spec=part_class)
    part._block = MagicMock()
    part._block.ctx.dialogs = stand_in_dialogs()

    inspect.unwrap(getattr(part_class, method))(part)

    return part


@pytest.mark.parametrize(("part_name", "method", "sets"), CANCELLED)
def test_a_window_cancelled_changes_nothing(part_name, method, sets):
    part = _called(part_name, method)

    asked = [
        name
        for name, *_ in part._block.ctx.dialogs.method_calls
        if name.startswith("ask_")
    ]

    assert len(asked) == 1
    getattr(part, sets).assert_not_called()


def test_every_part_s_window_is_checked_for_cancel():
    """Those that ask, by what they call."""

    asking = {
        (name, method)
        for name, part_class in part_classes().items()
        for method, function in vars(part_class).items()
        if inspect.isfunction(function)
        and "ctx.dialogs.ask_" in inspect.getsource(inspect.unwrap(function))
    }

    # tried on a real video: see test_video_block_bookmarks.py
    assert asking - {("bookmarker", "rename")} == {
        (part, method) for part, method, _ in CANCELLED
    }


def test_the_block_s_own_windows_cancelled_change_nothing():
    block = MagicMock()
    block.ctx.dialogs = stand_in_dialogs()
    block.title = "Name"

    inspect.unwrap(VideoBlock.seek_timecode)(block)
    VideoBlock.rename(block)

    block.manual_seek.assert_not_called()
    assert block.title == "Name"
