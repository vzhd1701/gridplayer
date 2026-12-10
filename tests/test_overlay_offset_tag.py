"""A cell's offset in seeks synced by the time: a small tag over the
picture, right above the time on the bar."""

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication

from gridplayer.models.seek_mark import SeekMark, SeekMarkKind
from gridplayer.widgets.video_overlay import OverlayBlock, OverlayMode
from gridplayer.widgets.video_overlay_elements import BOOKMARK_STRIP_HEIGHT

LENGTH = 60000


@pytest.fixture
def overlay():
    overlay = OverlayBlock()
    overlay.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    overlay.resize(800, 200)
    overlay.set_color("#ffffff")
    overlay.set_position(1000, LENGTH)
    overlay.show()

    yield overlay

    overlay.close()


def _tag(overlay):
    return overlay.offset_tag


class TestTheTag:
    def test_none_without_an_offset(self, overlay):
        assert not _tag(overlay).isVisible()

    def test_right_above_the_time(self, overlay):
        overlay.set_offset_tag("-0:03")
        tag, time_label = _tag(overlay), overlay.label_progress

        assert tag.isVisible()
        assert tag.x() == time_label.x()
        assert tag.geometry().bottom() < time_label.y()
        # clear of the bar's own strip, not reaching over the bar
        assert tag.geometry().right() < overlay.progress_bar.x()
        assert time_label.y() - tag.geometry().bottom() <= tag.GAP + 1

    def test_it_doesn_t_widen_the_time(self, overlay):
        width = overlay.label_progress.width()

        overlay.set_offset_tag("+1:02:05.250")
        QApplication.processEvents()

        assert overlay.label_progress.width() == width

    def test_on_a_small_cell_right_above_the_bar(self, overlay):
        overlay.set_offset_tag("-0:03")
        overlay.resize(220, 160)
        QApplication.processEvents()
        tag, bar = _tag(overlay), overlay.progress_bar

        assert overlay.label_progress.isHidden()
        assert tag.x() == bar.x()
        assert bar.y() - tag.geometry().bottom() <= tag.GAP + 1

    def test_above_the_bookmarks_strip_where_it_reaches_over_it(self, overlay):
        overlay.set_offset_tag("-0:03")
        overlay.resize(220, 160)
        QApplication.processEvents()
        tag, bar = _tag(overlay), overlay.progress_bar

        overlay.set_seek_marks((SeekMark(30000, "Goal", SeekMarkKind.BOOKMARK),))

        assert tag.geometry().bottom() < bar.y() - BOOKMARK_STRIP_HEIGHT

        overlay.set_seek_marks(())

        assert bar.y() - tag.geometry().bottom() <= tag.GAP + 1

    def test_it_follows_the_bar(self, overlay):
        overlay.set_offset_tag("-0:03")

        overlay.resize(600, 300)
        QApplication.processEvents()

        assert _tag(overlay).x() == overlay.label_progress.x()
        assert _tag(overlay).geometry().bottom() < overlay.label_progress.y()

    def test_gone_with_the_bar(self, overlay):
        overlay.set_offset_tag("-0:03")

        overlay.set_mode(OverlayMode.STOPPED)
        assert not _tag(overlay).isVisible()

        overlay.set_mode(OverlayMode.VIDEO)
        assert _tag(overlay).isVisible()

    def test_taken_away(self, overlay):
        overlay.set_offset_tag("-0:03")
        overlay.set_offset_tag("")

        assert not _tag(overlay).isVisible()
