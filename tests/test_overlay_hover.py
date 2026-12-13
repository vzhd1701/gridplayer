"""When the pointer brings a cell's overlay up, and takes it away (see
video_block_hover.py); and what a cell does by itself, which brings none."""

from types import SimpleNamespace

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QWidget

from gridplayer.models.overlay_rules import OverlayRules
from gridplayer.params.static import OverlayShow
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_hover import LEAVE_HIDE_MS, WATCH_MS, OverlayHover


class _Cell(QWidget):
    """As much of a cell as the part asks of it."""

    def __init__(self, rules: OverlayRules):
        super().__init__()

        self._ctx = SimpleNamespace(overlay=rules)
        self.is_overlay_up = False
        self.is_pointer_on = True
        self.shown = 0
        self.hidden = 0

    def show_overlay(self) -> bool:
        if self._ctx.overlay.is_never:
            return False
        self.shown += 1
        self.is_overlay_up = True
        return True

    def hide_overlay(self):
        self.hidden += 1
        self.is_overlay_up = False

    def is_pointed_at(self) -> bool:
        return self.is_pointer_on

    def isVisible(self) -> bool:
        return True


@pytest.fixture
def no_buttons(mocker):
    return mocker.patch(
        "gridplayer.widgets.video_block_hover.QApplication.mouseButtons",
        return_value=Qt.MouseButton.NoButton,
    )


def _hover(**rules) -> tuple[_Cell, OverlayHover]:
    cell = _Cell(OverlayRules(**rules))
    return cell, OverlayHover(cell)


def _watch_for(hover: OverlayHover, ms: int):
    for _ in range(ms // WATCH_MS):
        hover._watch()


class TestShownOnceThePointerStops:
    def test_not_at_once(self, no_buttons):
        cell, hover = _hover(delay_ms=300)

        hover.pointer_moved()

        assert cell.shown == 0
        assert hover.is_waiting

    def test_once_it_has_been_there_a_moment(self, no_buttons):
        cell, hover = _hover(delay_ms=300)

        hover.pointer_moved()
        hover.pointer_moved()
        hover._rested()

        assert cell.shown == 1

    def test_crossing_the_cell_shows_nothing(self, no_buttons):
        cell, hover = _hover(delay_ms=300)

        hover.pointer_moved()
        cell.is_pointer_on = False
        hover._watch()

        assert not hover.is_waiting
        assert cell.shown == 0

    def test_with_no_wait_at_once(self, no_buttons):
        cell, hover = _hover(delay_ms=0)

        hover.pointer_moved()

        assert cell.shown == 1

    def test_up_already_it_stays_up_longer(self, no_buttons):
        cell, hover = _hover(delay_ms=300)
        cell.is_overlay_up = True

        hover.pointer_moved()

        assert cell.shown == 1
        assert not hover.is_waiting

    @pytest.mark.parametrize("show", [OverlayShow.ALWAYS, OverlayShow.NEVER])
    def test_not_waited_for_unless_shown_for_the_pointer(self, no_buttons, show):
        cell, hover = _hover(show=show, delay_ms=300)

        hover.pointer_moved()

        assert not hover.is_waiting
        assert cell.shown == (1 if show is OverlayShow.ALWAYS else 0)


class TestGoneOnceThePointerLeaves:
    def test_half_a_second_after(self, no_buttons):
        cell, hover = _hover(delay_ms=0)
        hover.pointer_moved()

        cell.is_pointer_on = False
        _watch_for(hover, LEAVE_HIDE_MS - WATCH_MS)

        assert cell.hidden == 0

        hover._watch()

        assert cell.hidden == 1

    def test_not_when_it_comes_back_in_time(self, no_buttons):
        cell, hover = _hover(delay_ms=0)
        hover.pointer_moved()

        cell.is_pointer_on = False
        _watch_for(hover, LEAVE_HIDE_MS - WATCH_MS)
        cell.is_pointer_on = True
        hover._watch()
        cell.is_pointer_on = False
        _watch_for(hover, LEAVE_HIDE_MS - WATCH_MS)

        assert cell.hidden == 0

    def test_not_while_a_button_is_held(self, no_buttons):
        cell, hover = _hover(delay_ms=0)
        hover.pointer_moved()

        # its bar dragged past the cell's edge
        no_buttons.return_value = Qt.MouseButton.LeftButton
        cell.is_pointer_on = False
        _watch_for(hover, 2 * LEAVE_HIDE_MS)

        assert cell.hidden == 0

    def test_nothing_looked_for_once_it_is_gone(self, no_buttons):
        cell, hover = _hover(delay_ms=0)
        hover.pointer_moved()

        cell.is_pointer_on = False
        _watch_for(hover, LEAVE_HIDE_MS)

        assert not hover._watch_timer.isActive()

    def test_nothing_looked_for_while_it_rests_there_with_none_up(self, no_buttons):
        cell, hover = _hover(delay_ms=0)
        hover.pointer_moved()

        # gone after Hide after, the pointer still on it
        cell.hide_overlay()
        _watch_for(hover, WATCH_MS)

        assert not hover._watch_timer.isActive()

    def test_looked_for_again_at_its_next_move(self, no_buttons):
        _cell, hover = _hover(delay_ms=300)
        hover.pointer_moved()
        hover.stop()

        hover.pointer_moved()

        assert hover._watch_timer.isActive()
        assert hover.is_waiting

    def test_stopped_with_the_cell(self, no_buttons):
        _cell, hover = _hover(delay_ms=300)
        hover.pointer_moved()

        hover.stop()

        assert not hover.is_waiting
        assert not hover._watch_timer.isActive()


def _offering_block(mocker, *, is_pointed_at=False, **rules):
    block = mocker.Mock()
    block._ctx.overlay = OverlayRules(**rules)
    block.is_pointed_at.return_value = is_pointed_at
    block.is_overlay_up = False
    return block


class TestWhatACellDoesByItself:
    """Loaded, moved on along its list, paused with the others: every
    cell's overlay up at once was what opening a playlist did."""

    def test_brings_no_overlay(self, mocker):
        block = _offering_block(mocker)

        assert VideoBlock.offer_overlay(block) is False

        block.show_overlay.assert_not_called()
        # kept in step, and what stays of it
        block.status.sync_overlay_mode.assert_called_once_with()
        block.keep_overlay_marks.assert_called_once_with()

    def test_but_under_the_pointer(self, mocker):
        block = _offering_block(mocker, is_pointed_at=True)

        VideoBlock.offer_overlay(block)

        block.show_overlay.assert_called_once_with()

    def test_or_where_it_is_to_show_when_a_video_loads(self, mocker):
        block = _offering_block(mocker, is_on_load=True)

        VideoBlock.offer_overlay(block)

        block.show_overlay.assert_called_once_with()

    def test_or_where_it_is_always_up(self, mocker):
        block = _offering_block(mocker, show=OverlayShow.ALWAYS)

        VideoBlock.offer_overlay(block)

        block.show_overlay.assert_called_once_with()
