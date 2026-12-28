"""When the pointer brings a cell's overlay up, and takes it away (see
video_block_hover.py); and what a cell does by itself, which brings none."""

from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QPoint, Qt, QTimer
from PyQt6.QtWidgets import QWidget

from gridplayer.models.overlay_rules import OverlayRules
from gridplayer.params.static import OverlayShow
from gridplayer.widgets.video_block_hover import LEAVE_HIDE_MS, WATCH_MS, OverlayHover
from tests.support.blocks import overlay_part_of


class _OverlayControl:
    """As much of how the cell's overlay comes and goes."""

    def __init__(self, cell):
        self._cell = cell
        self.hide_timer = QTimer(cell)
        self.hide_timer.setInterval(3000)
        self.is_up = False
        self.shown = 0
        self.hidden = 0

    def show(self) -> bool:
        if self._cell.ctx.overlay.is_never:
            return False
        self.shown += 1
        self.is_up = True
        return True

    def hide(self):
        self.hidden += 1
        self.is_up = False


class _Cell(QWidget):
    """As much of a cell as the part asks of it."""

    def __init__(self, rules: OverlayRules):
        super().__init__()

        self.ctx = SimpleNamespace(overlay=rules)
        self.overlay = SimpleNamespace(
            is_on_controls=lambda pos: self.is_on_controls, window=lambda: self
        )
        self.is_on_controls = True
        self.overlay_control = _OverlayControl(self)
        self.is_pointer_on = True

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
    def test_not_shown_at_once_as_the_pointer_moves(self, no_buttons):
        cell, hover = _hover(delay_ms=300)

        hover.pointer_moved()

        assert cell.overlay_control.shown == 0
        assert hover.is_waiting

    def test_once_it_has_been_there_a_moment(self, no_buttons):
        cell, hover = _hover(delay_ms=300)

        hover.pointer_moved()
        hover.pointer_moved()
        hover._rested()

        assert cell.overlay_control.shown == 1

    def test_crossing_the_cell_shows_nothing(self, no_buttons):
        cell, hover = _hover(delay_ms=300)

        hover.pointer_moved()
        cell.is_pointer_on = False
        hover._watch()

        assert not hover.is_waiting
        assert cell.overlay_control.shown == 0

    def test_with_no_wait_at_once(self, no_buttons):
        cell, hover = _hover(delay_ms=0)

        hover.pointer_moved()

        assert cell.overlay_control.shown == 1

    def test_up_already_it_stays_up_longer(self, no_buttons):
        cell, hover = _hover(delay_ms=300)
        cell.overlay_control.is_up = True

        hover.pointer_moved()

        assert cell.overlay_control.shown == 1
        assert not hover.is_waiting

    @pytest.mark.parametrize("show", [OverlayShow.ALWAYS, OverlayShow.NEVER])
    def test_not_waited_for_unless_shown_for_the_pointer(self, no_buttons, show):
        cell, hover = _hover(show=show, delay_ms=300)

        hover.pointer_moved()

        assert not hover.is_waiting
        assert cell.overlay_control.shown == (1 if show is OverlayShow.ALWAYS else 0)


class TestGoneOnceThePointerLeaves:
    def test_half_a_second_after(self, no_buttons):
        cell, hover = _hover(delay_ms=0)
        hover.pointer_moved()

        cell.is_pointer_on = False
        _watch_for(hover, LEAVE_HIDE_MS - WATCH_MS)

        assert cell.overlay_control.hidden == 0

        hover._watch()

        assert cell.overlay_control.hidden == 1

    def test_not_when_it_comes_back_in_time(self, no_buttons):
        cell, hover = _hover(delay_ms=0)
        hover.pointer_moved()

        cell.is_pointer_on = False
        _watch_for(hover, LEAVE_HIDE_MS - WATCH_MS)
        cell.is_pointer_on = True
        hover._watch()
        cell.is_pointer_on = False
        _watch_for(hover, LEAVE_HIDE_MS - WATCH_MS)

        assert cell.overlay_control.hidden == 0

    def test_not_while_a_button_is_held(self, no_buttons):
        cell, hover = _hover(delay_ms=0)
        hover.pointer_moved()

        # its bar dragged past the cell's edge
        no_buttons.return_value = Qt.MouseButton.LeftButton
        cell.is_pointer_on = False
        _watch_for(hover, 2 * LEAVE_HIDE_MS)

        assert cell.overlay_control.hidden == 0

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
        cell.overlay_control.hide()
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
    block.ctx.overlay = OverlayRules(**rules)
    block.is_pointed_at.return_value = is_pointed_at
    block.overlay.is_shown = False
    overlay_part_of(block, show=True, keep_marks=None)
    return block


class TestWhatACellDoesByItself:
    """Loaded, moved on along its list, paused with the others: every
    cell's overlay up at once was what opening a playlist did."""

    def test_brings_no_overlay(self, mocker):
        block = _offering_block(mocker)

        assert block.overlay_control.offer() is False

        block.overlay_control.show.assert_not_called()
        # kept in step, and what stays of it
        block.status.sync_overlay_mode.assert_called_once_with()
        block.overlay_control.keep_marks.assert_called_once_with()

    def test_brings_the_overlay_under_the_pointer(self, mocker):
        block = _offering_block(mocker, is_pointed_at=True)

        block.overlay_control.offer()

        block.overlay_control.show.assert_called_once_with()

    def test_brings_the_overlay_where_it_is_to_show_when_a_video_loads(self, mocker):
        block = _offering_block(mocker, is_on_load=True)

        block.overlay_control.offer()

        block.overlay_control.show.assert_called_once_with()

    def test_brings_the_overlay_where_it_is_always_up(self, mocker):
        block = _offering_block(mocker, show=OverlayShow.ALWAYS)

        block.overlay_control.offer()

        block.overlay_control.show.assert_called_once_with()


@pytest.fixture
def pointer(mocker):
    """Where the pointer is, moved by setting it."""

    # the window there: None for another program's, as Qt has it
    at = SimpleNamespace(pos=QPoint(10, 10), window=None)
    mocker.patch(
        "gridplayer.widgets.video_block_hover.QCursor.pos",
        side_effect=lambda: at.pos,
    )
    mocker.patch(
        "gridplayer.widgets.video_block_hover.QApplication.topLevelAt",
        side_effect=lambda pos: at.window,
    )
    return at


def _hover_under(pointer) -> tuple[_Cell, OverlayHover]:
    """The pointer on the cell's own window."""

    cell, hover = _hover()
    pointer.window = cell
    return cell, hover


class TestKeptOnTheControls:
    """Resting on its controls, the overlay stays past Hide after, until
    they are clicked."""

    def test_resting_on_them(self, no_buttons, pointer):
        _cell, hover = _hover_under(pointer)
        hover.pointer_moved()

        assert hover.is_resting_on_controls

    def test_not_with_a_window_over_them(self, no_buttons, pointer):
        _cell, hover = _hover_under(pointer)
        hover.pointer_moved()

        pointer.window = QWidget()

        assert not hover.is_resting_on_controls

    def test_not_with_another_programs_window_over_them(self, no_buttons, pointer):
        _cell, hover = _hover_under(pointer)
        hover.pointer_moved()

        pointer.window = None

        assert not hover.is_resting_on_controls

    def test_not_kept_on_the_picture(self, no_buttons, pointer):
        cell, hover = _hover_under(pointer)
        cell.is_on_controls = False
        hover.pointer_moved()

        assert not hover.is_resting_on_controls

    def test_done_with_once_clicked(self, no_buttons, pointer):
        _cell, hover = _hover_under(pointer)
        hover.pointer_moved()

        hover.pressed()

        assert not hover.is_resting_on_controls

    def test_resting_again_once_moved(self, no_buttons, pointer):
        _cell, hover = _hover_under(pointer)
        hover.pointer_moved()
        hover.pressed()

        pointer.pos = QPoint(12, 10)
        hover.pointer_moved()

        assert hover.is_resting_on_controls

    def test_not_moved_as_what_is_under_it_changes(self, no_buttons, pointer):
        _cell, hover = _hover_under(pointer)
        hover.pointer_moved()
        hover.pressed()

        # told it moved, the pointer where it was
        hover.pointer_moved()

        assert not hover.is_resting_on_controls

    def test_not_kept_by_dragging_the_bar(self, no_buttons, pointer):
        _cell, hover = _hover_under(pointer)
        hover.pointer_moved()
        hover.pressed()

        no_buttons.return_value = Qt.MouseButton.LeftButton
        pointer.pos = QPoint(40, 10)
        hover.pointer_moved()

        assert not hover.is_resting_on_controls

    def test_a_click_starts_its_time_afresh(self, no_buttons, pointer, mocker):
        cell, hover = _hover_under(pointer)
        cell.overlay_control.hide_timer = mocker.Mock()
        cell.overlay_control.hide_timer.isActive.return_value = True

        hover.pressed()

        cell.overlay_control.hide_timer.start.assert_called_once_with()

    def test_a_click_starts_no_time_where_there_is_none(self, no_buttons, pointer):
        cell, hover = _hover_under(pointer)

        hover.pressed()

        assert not cell.overlay_control.hide_timer.isActive()


def _timed_out_block(mocker, *, is_up=True, is_resting=True, **rules):
    block = mocker.Mock()
    block.ctx.overlay = OverlayRules(**rules)
    block.overlay.is_shown = is_up
    block.hover.is_resting_on_controls = is_resting
    overlay_part_of(block, hide=None)
    return block


class TestHideAfterWithThePointerOnTheControls:
    def test_kept_and_looked_at_again(self, mocker):
        block = _timed_out_block(mocker)

        block.overlay_control._timed_out()

        block.overlay_control.hide.assert_not_called()
        block.overlay_control.hide_timer.start.assert_called_once_with()

    def test_hidden_with_the_pointer_elsewhere(self, mocker):
        block = _timed_out_block(mocker, is_resting=False)

        block.overlay_control._timed_out()

        block.overlay_control.hide.assert_called_once_with()

    def test_hidden_where_the_playlist_says_so(self, mocker):
        block = _timed_out_block(mocker, is_kept_pointed=False)

        block.overlay_control._timed_out()

        block.overlay_control.hide.assert_called_once_with()

    @pytest.mark.parametrize(
        ("rules", "is_up"),
        [
            ({}, False),
            ({"show": OverlayShow.ALWAYS}, True),
            ({"show": OverlayShow.NEVER}, True),
        ],
    )
    def test_kept_only_when_up_for_the_pointer(self, mocker, rules, is_up):
        block = _timed_out_block(mocker, is_up=is_up, **rules)

        assert not block.overlay_control.is_kept_by_pointer()
