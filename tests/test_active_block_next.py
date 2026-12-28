"""The next and the previous video made the active one, by the keys, and the
one something is dragged over."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QPoint, QPointF
from PyQt6.QtWidgets import QWidget

from gridplayer.player.managers import active_block
from gridplayer.player.managers.active_block import ActiveBlockManager
from tests.support.managers import app_of

VIDEOS = ["a", "b", "c"]


@pytest.fixture
def shown():
    """The videos as they are on the grid."""

    return list(VIDEOS)


@pytest.fixture
def manager(mocker, shown):
    # it says a VideoBlock, which these stand-ins aren't
    mocker.patch.object(ActiveBlockManager, "active_block_change")
    blocks = {name: Mock(name=name) for name in VIDEOS}
    manager = ActiveBlockManager(
        context=SimpleNamespace(
            video_blocks=SimpleNamespace(
                blocks_for_ids=lambda ids: [blocks[name] for name in ids]
            )
        ),
        app=app_of(
            grid={"layout_order": lambda: shown},
            single_mode={"video_shown_alone": lambda: None},
        ),
    )
    manager.blocks = blocks
    manager.commands_sent = mocker.patch.object(manager, "cmd_active")
    return manager


def _active(manager):
    return next(
        (name for name, block in manager.blocks.items() if block is manager.block),
        None,
    )


def test_next_goes_round_in_the_order_on_the_grid(manager, shown):
    shown[:] = ["b", "a", "c"]
    seen = []

    for _ in range(4):
        manager.next_active()
        seen.append(_active(manager))

    assert seen == ["b", "a", "c", "b"]
    manager.commands_sent.assert_called_with("overlay_control.show")


def test_previous_goes_the_other_way(manager):
    seen = []

    for _ in range(4):
        manager.previous_active()
        seen.append(_active(manager))

    assert seen == ["c", "b", "a", "c"]


@pytest.mark.parametrize("step", ["next_active", "previous_active"])
def test_with_no_videos_there_is_none(manager, shown, step):
    shown.clear()

    getattr(manager, step)()

    assert _active(manager) is None
    manager.commands_sent.assert_not_called()


class TestDraggedOver:
    @pytest.fixture
    def window(self, delete_after):
        window = delete_after(QWidget())
        window.move(100, 50)
        return window

    @pytest.fixture
    def under(self, manager, mocker):
        """What is asked for by place, "b" wherever it is."""

        return mocker.patch.object(
            manager, "get_video_block_at", return_value=manager.blocks["b"]
        )

    def _drag(self, manager, over, x=5, y=7):
        manager.update_active_from_drag(
            SimpleNamespace(position=lambda: QPointF(x, y)), over
        )

    def test_the_video_under_it_is_active(self, manager, window, under):
        self._drag(manager, window)

        # where the drag says it is, the pointer's own place being out of date
        under.assert_called_once_with(window.mapToGlobal(QPoint(5, 7)))
        assert _active(manager) == "b"
        manager.commands_sent.assert_called_once_with("overlay_control.show")

    def test_over_no_video_none_is(self, manager, window, under):
        self._drag(manager, window)
        manager.commands_sent.reset_mock()
        under.return_value = None

        self._drag(manager, window)

        assert _active(manager) is None
        manager.commands_sent.assert_not_called()

    def test_nothing_changes_under_a_dialog(self, manager, window, under, mocker):
        mocker.patch.object(active_block, "is_modal_open", return_value=True)

        self._drag(manager, window)

        assert _active(manager) is None

    def test_nothing_changes_for_what_has_no_place(self, manager, under):
        self._drag(manager, None)

        under.assert_not_called()
