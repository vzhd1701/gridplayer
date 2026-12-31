"""The window for a video's subtitle delay: seen on the video as it is set, or
a plain number where it is for several."""

from types import SimpleNamespace

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QPushButton

from gridplayer.dialogs.subtitle_delay import SetSubtitleDelayDialog
from gridplayer.params.static import MAX_SUBTITLE_DELAY_MS, MIN_SUBTITLE_DELAY_MS
from tests.support.blocks import StandInCell

OK, CANCEL = QDialogButtonBox.StandardButton.Ok, QDialogButtonBox.StandardButton.Cancel


class _Block(StandInCell):
    """A video's delay, and each time it was set: to what, and if quietly."""

    def __init__(self, delay_ms):
        self.video_params = SimpleNamespace(subtitle_delay_ms=delay_ms)
        self.subtitles = self
        self.told = []

    def set_delay(self, delay_ms, is_silent=False):
        self.video_params.subtitle_delay_ms = delay_ms
        self.told.append((delay_ms, is_silent))


def _press(dialog, button):
    box = dialog.findChild(QDialogButtonBox)
    QTest.mouseClick(box.button(button), Qt.MouseButton.LeftButton)


class TestOfOneVideo:
    @pytest.fixture
    def block(self):
        return _Block(100)

    @pytest.fixture
    def dialog(self, block, delete_after):
        return delete_after(SetSubtitleDelayDialog.for_video_block(block))

    def test_a_change_is_seen_at_once(self, dialog, block):
        assert dialog.spinbox.value() == 100

        dialog.spinbox.setValue(250)

        assert block.told == [(250, True)]

    def test_ok_says_it_out_loud(self, dialog, block):
        dialog.spinbox.setValue(250)
        _press(dialog, OK)

        assert block.told[-1] == (250, False)

    def test_cancel_puts_back_what_it_was(self, dialog, block):
        dialog.spinbox.setValue(250)
        _press(dialog, CANCEL)

        assert block.told[-1] == (100, True)

    def test_cancelled_untouched_it_sets_nothing(self, dialog, block):
        _press(dialog, CANCEL)

        assert block.told == []

    def test_reset_is_no_delay(self, dialog, block):
        (reset,) = (
            button
            for button in dialog.findChildren(QPushButton)
            if button.text() == "Reset"
        )

        QTest.mouseClick(reset, Qt.MouseButton.LeftButton)

        assert block.told == [(0, True)]

    @pytest.mark.parametrize("limit", [MIN_SUBTITLE_DELAY_MS, MAX_SUBTITLE_DELAY_MS])
    def test_no_further_than_a_video_takes(self, dialog, block, limit):
        dialog.spinbox.setValue(limit * 2)

        assert block.told == [(limit, True)]


# zero is a delay somebody may well have meant, so not what Cancel gives
@pytest.mark.parametrize(("is_ok", "given"), [(True, 0), (False, None)])
def test_with_no_video_it_gives_the_number(mocker, is_ok, given):
    mocker.patch.object(QDialog, "exec", return_value=int(is_ok))

    assert SetSubtitleDelayDialog.get_delay_ms() == given
