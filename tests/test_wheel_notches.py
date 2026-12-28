"""A wheel fires its shortcut once a notch, however finely it reports a turn.

A touchpad or a smooth scrolling wheel reports one notch as many small
turns; fired on each of them, one stroke would seek or zoom many times over.
"""

from functools import partial
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QMouseEvent, QWheelEvent

from gridplayer.player.managers.actions import ActionsManager
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.utils.keymap import WHEEL_NOTCH, WHEEL_PAUSE_MS, WheelNotches
from tests.support.managers import app_of


class _Wheel(QWheelEvent):
    """A turn of the wheel at a time given: Qt 6's events can't be told one."""

    def __init__(self, ms, *args):
        super().__init__(*args)
        self._ms = ms

    def timestamp(self) -> int:
        return self._ms


def _wheel(dy=0, dx=0, ms=0, modifiers=Qt.KeyboardModifier.NoModifier):
    return _Wheel(
        ms,
        QPointF(0, 0),
        QPointF(0, 0),
        QPoint(0, 0),
        QPoint(dx, dy),
        Qt.MouseButton.NoButton,
        modifiers,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )


def _turned(notches, *turns):
    return [notches.notches(turn) for turn in turns]


class TestCountingNotches:
    def test_a_mouse_wheel_fires_each_notch(self):
        notches = WheelNotches()

        assert _turned(notches, _wheel(dy=120), _wheel(dy=120)) == [1, 1]

    def test_small_turns_add_up_to_a_notch(self):
        notches = WheelNotches()

        turns = [_wheel(dy=15, ms=ms) for ms in range(0, 160, 10)]

        # 16 turns of an eighth of a notch: two notches, on the 8th and 16th
        assert _turned(notches, *turns) == [0] * 7 + [1] + [0] * 7 + [1]

    def test_down_counts_as_well_as_up(self):
        notches = WheelNotches()

        assert _turned(notches, _wheel(dy=-60), _wheel(dy=-60)) == [0, 1]

    def test_a_turn_of_several_notches_fires_them_all(self):
        notches = WheelNotches()

        assert _turned(notches, _wheel(dy=360)) == [3]

    def test_the_rest_of_a_turn_carries_over(self):
        notches = WheelNotches()

        assert _turned(notches, _wheel(dy=200), _wheel(dy=40)) == [1, 1]

    def test_turned_back_it_starts_over(self):
        notches = WheelNotches()

        assert _turned(notches, _wheel(dy=100), _wheel(dy=-100)) == [0, 0]
        assert _turned(notches, _wheel(dy=-20)) == [1]

    def test_on_the_other_axis_it_starts_over(self):
        notches = WheelNotches()

        assert _turned(notches, _wheel(dy=100), _wheel(dx=100)) == [0, 0]

    def test_with_other_keys_held_it_starts_over(self):
        notches = WheelNotches()

        assert _turned(
            notches,
            _wheel(dy=100),
            _wheel(dy=100, modifiers=Qt.KeyboardModifier.ControlModifier),
        ) == [0, 0]

    def test_a_turn_left_a_while_is_let_go(self):
        notches = WheelNotches()

        assert _turned(
            notches, _wheel(dy=100, ms=1000), _wheel(dy=100, ms=1001 + WHEEL_PAUSE_MS)
        ) == [0, 0]

    def test_a_turn_kept_going_is_not(self):
        notches = WheelNotches()

        assert _turned(
            notches, _wheel(dy=100, ms=1000), _wheel(dy=100, ms=1000 + WHEEL_PAUSE_MS)
        ) == [0, 1]


class TestFiringShortcuts:
    @pytest.fixture
    def manager(self):
        manager = Mock()
        manager._ctx = SimpleNamespace()
        manager._app = app_of(
            drag_n_drop={"handle_fake_drag_click": lambda event: False},
            video_blocks={
                "is_mouse_click_off": lambda: False,
                "is_mouse_wheel_off": partial(
                    PlaylistSettings().get, "playlist/disable_mouse_wheel_events"
                ),
            },
        )
        PlaylistSettings().set("playlist/disable_mouse_wheel_events", False)
        manager._mouse_index = {
            "Wheel-Down": "seek.forward_percent.1",
            "Ctrl+Wheel-Up": "view.zoom.in",
            "Click": "playback.play_pause",
        }
        manager._shared_mouse_index = {}
        manager._mouse_action = lambda sequence: ActionsManager._mouse_action(
            manager, sequence
        )
        manager._wheel_notches = WheelNotches()
        manager.trigger.return_value = True
        return manager

    def _handle(self, manager, event):
        return ActionsManager.handle_mouse_event(manager, event)

    def test_a_notch_fires_its_shortcut_once(self, manager):
        assert self._handle(manager, _wheel(dy=-WHEEL_NOTCH))

        manager.trigger.assert_called_once_with("seek.forward_percent.1")

    def test_a_stroke_of_small_turns_fires_once_a_notch(self, manager):
        for ms in range(0, 240, 10):
            assert self._handle(manager, _wheel(dy=-10, ms=ms))

        assert manager.trigger.call_count == 2

    def test_held_keys_pick_the_shortcut(self, manager):
        self._handle(
            manager,
            _wheel(dy=WHEEL_NOTCH, modifiers=Qt.KeyboardModifier.ControlModifier),
        )

        manager.trigger.assert_called_once_with("view.zoom.in")

    def test_short_of_a_notch_the_turn_is_still_taken(self, manager):
        """Let go, it would go on to the player window and count twice."""

        assert self._handle(manager, _wheel(dy=-30))

        manager.trigger.assert_not_called()

    def test_a_turn_with_no_shortcut_is_left_alone(self, manager):
        assert not self._handle(manager, _wheel(dy=WHEEL_NOTCH))

        manager.trigger.assert_not_called()

    def test_with_the_wheel_off_nothing_is_counted(self, manager):
        PlaylistSettings().set("playlist/disable_mouse_wheel_events", True)

        assert not self._handle(manager, _wheel(dy=-WHEEL_NOTCH))

        manager.trigger.assert_not_called()

    def test_clicks_still_fire_as_they_did(self, manager):
        release = QMouseEvent(
            QEvent.Type.MouseButtonRelease,
            QPointF(0, 0),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )

        assert self._handle(manager, release)

        manager.trigger.assert_called_once_with("playback.play_pause")
