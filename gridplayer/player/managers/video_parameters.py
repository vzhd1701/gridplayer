"""The Video Parameters window: opened for the video under the mouse, as
every action on a video is, then for whichever the viewer picks on its map.

It is told the map and the values of the videos picked a few times a
second, as long as it is open: cells move, open and close, and the window
follows without anything having to say so. The cells are marked meanwhile:
each with its number, the ones picked ringed (see video_block_marks.py).

What is changed in it, and Reset Picture [ALL], can be undone in it: a
slider's move as one change.
"""

import time

from PyQt6.QtCore import QPoint, QRect, QTimer
from PyQt6.QtGui import QGuiApplication

from gridplayer.dialogs.video_parameters import PickedState, VideoParametersWindow
from gridplayer.models.video_picture import (
    ADJUST_FIELDS,
    EFFECT_AMOUNTS,
    EFFECT_FIELDS,
    VideoPicture,
)
from gridplayer.player.managers.base import ManagerBase
from gridplayer.player.managers.single_mode import video_name
from gridplayer.utils.cell_map import CellPlace, map_boxes
from gridplayer.utils.qt import stacking_order, translate

REFRESH_MS = 250

# every value the window shows
SHOWN_FIELDS = (
    *ADJUST_FIELDS,
    *EFFECT_FIELDS,
    *(amount for amount, _low, _high in EFFECT_AMOUNTS.values()),
)

# between the player and the window put beside it
WINDOW_GAP = 8

# how many changes can be undone
UNDO_LIMIT = 50
# one value set again to the same videos this soon after is the same change:
# a slider being moved
SAME_CHANGE_S = 1.0


class VideoParametersManager(ManagerBase):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self._window: VideoParametersWindow | None = None
        # where it was, for the next time it opens in this run
        self._place: QRect | None = None

        # the videos it is for, by id, in the order picked
        self._picked: list = []
        self._pointed = None

        # a picture copied, to paste onto others
        self._copied: VideoPicture | None = None

        # before each change, the pictures it changed, by video id
        self._undo: list[dict[str, VideoPicture]] = []
        self._redo: list[dict[str, VideoPicture]] = []
        # what the last change set and when, to tell a slider's moves
        self._last_change: tuple | None = None
        self._last_change_at = 0.0

        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(REFRESH_MS)
        self._refresh_timer.timeout.connect(self._refresh)

    @property
    def commands(self):
        return {
            "open_video_parameters": self.open_for_active,
            "open_video_parameters_all": self.open_for_all,
            "open_video_parameters_for": self.open_for,
            "is_video_parameters_open": self.is_open,
            "is_active_picture_changed": self.is_active_picture_changed,
            "is_any_picture_changed": self.is_any_picture_changed,
            "is_active_effect_on": self.is_active_effect_on,
            "is_active_effect_possible": self.is_active_effect_possible,
            "reset_all_pictures": self.reset_all,
        }

    def is_open(self) -> bool:
        return self._window is not None and self._window.isVisible()

    def is_active_picture_changed(self) -> bool:
        block = self._ctx.active_block
        return block is not None and block.marks.is_picture_changed

    def is_active_effect_on(self, effect: str) -> bool:
        block = self._ctx.active_block
        return block is not None and block.picture.is_effect_on(effect)

    def is_active_effect_possible(self, effect: str) -> bool:
        block = self._ctx.active_block
        return block is not None and effect not in block.picture.unavailable()

    def is_any_picture_changed(self) -> bool:
        return any(block.marks.is_picture_changed for block in self._ctx.video_blocks)

    def reset_all(self):
        self._change(dict.fromkeys(self._ctx.video_blocks, VideoPicture()))

        self._refresh()

    def open_for_active(self):
        block = self._ctx.active_block
        self.open([] if block is None else [block.video_id])

    def open_for(self, video_id):
        self.open([video_id])

    def open_for_all(self):
        self.open([block.video_id for block in self._cells()])

    def open(self, picked: list):
        if self._window is None:
            self._window = self._make_window()

        self._picked = list(picked)

        window = self._window

        if not window.isVisible():
            # its size, with the map as it is now, for where it goes
            self._refresh()
            self._place_window(window)
            window.show()
            self._refresh_timer.start()

        # and the cells marked, now it is shown
        self._refresh()

        window.raise_()
        window.activateWindow()

    def _make_window(self) -> VideoParametersWindow:
        window = VideoParametersWindow(parent=self.parent())

        window.map_clicked.connect(self._on_map_clicked)
        window.map_pointed.connect(self._on_map_pointed)
        window.pick_all_asked.connect(self._pick_all)
        window.value_set.connect(self._set_value)
        window.effect_set.connect(self._set_value)
        window.copy_asked.connect(self._copy)
        window.paste_asked.connect(self._paste)
        window.apply_to_all_asked.connect(self._apply_to_all)
        window.reset_asked.connect(self._reset)
        window.undo_asked.connect(self.undo)
        window.redo_asked.connect(self.redo)
        window.closed.connect(self._on_closed)

        return window

    def _place_window(self, window: VideoParametersWindow):
        """Where it was; the first time, beside the player, on the side
        with room, or over its right edge with none."""

        if self._place is not None:
            window.move(self._place.topLeft())
            return

        window.adjustSize()
        player = self.parent().window()
        frame = player.frameGeometry()
        size = window.frameGeometry().size()

        screen = player.screen() or QGuiApplication.primaryScreen()
        room = screen.availableGeometry()

        right = QPoint(frame.right() + WINDOW_GAP, frame.top())
        left = QPoint(frame.left() - WINDOW_GAP - size.width(), frame.top())

        if right.x() + size.width() <= room.right():
            spot = right
        elif left.x() >= room.left():
            spot = left
        else:
            spot = QPoint(frame.right() - size.width() - WINDOW_GAP, frame.top() + 40)

        spot.setY(
            min(
                max(spot.y(), room.top()),
                max(room.top(), room.bottom() - size.height()),
            )
        )
        window.move(spot)

    def _on_closed(self):
        self._place = self._window.frameGeometry()
        self._refresh_timer.stop()
        self._pointed = None

        for block in self._ctx.video_blocks:
            block.marks.clear_window_marks()

    # what it shows -------------------------------------------------------

    def _cells(self) -> list:
        """The cells, first to last in the grid."""

        return self._ctx.video_blocks.blocks_for_ids(self._ctx.commands.layout_order())

    def _refresh(self):
        window = self._window
        if window is None:
            return

        cells = self._cells()
        numbers = {block.video_id: n for n, block in enumerate(cells, start=1)}

        self._picked = [video_id for video_id in self._picked if video_id in numbers]
        if self._pointed not in numbers:
            self._pointed = None

        player = self.parent()
        places = [
            CellPlace(block.video_id, numbers[block.video_id], _place_of(block, player))
            for block in stacking_order(cells)
        ]
        boxes, aspect = map_boxes(places, (player.width(), player.height()))
        names = {block.video_id: video_name(block) for block in cells}

        window.show_map(boxes, aspect, names, set(self._picked))
        window.show_picked(self._picked_state(cells))

        if not window.isVisible():
            return

        picked = set(self._picked)
        for block in cells:
            block.marks.set_window_marks(
                numbers[block.video_id],
                block.video_id in picked,
                block.video_id == self._pointed,
            )

    def _picked_blocks(self, cells: list | None = None) -> list:
        by_id = {
            block.video_id: block
            for block in (self._cells() if cells is None else cells)
        }
        return [by_id[video_id] for video_id in self._picked if video_id in by_id]

    def _picked_state(self, cells: list) -> PickedState:
        numbers = {block.video_id: n for n, block in enumerate(cells, start=1)}
        blocks = self._picked_blocks(cells)
        pictures = [block.video_params.picture for block in blocks]
        # whose settings to copy, or give to all: one video's alone
        is_one = len(blocks) == 1

        state = PickedState(
            values={
                name: [getattr(p, name) for p in pictures] for name in SHOWN_FIELDS
            },
            unavailable=frozenset().union(
                *(block.picture.unavailable() for block in blocks)
            ),
            can_copy=is_one,
            can_paste=bool(blocks) and self._copied is not None,
            can_apply_to_all=is_one and len(cells) > 1,
            can_undo=bool(self._undo),
            can_redo=bool(self._redo),
        )

        if not blocks:
            state.title = translate("Video Parameters", "No video picked")
        elif len(blocks) == 1:
            video_id = blocks[0].video_id
            #: the video the window is for, by its number on the map
            state.title = translate("Video Parameters", "Video {number}").format(
                number=numbers[video_id]
            )
            state.detail = video_name(blocks[0])
        else:
            #: how many videos the window is for
            state.title = translate("Video Parameters", "{count} videos").format(
                count=len(blocks)
            )
            listed = ", ".join(str(numbers[block.video_id]) for block in blocks)
            #: NUMBERS is as "4, 5, 6": the videos' numbers on the map
            state.detail = translate("Video Parameters", "Videos {numbers}").format(
                numbers=listed
            )

        return state

    # what it does --------------------------------------------------------

    def _on_map_clicked(self, video_id, is_shift: bool):
        if not is_shift:
            self._picked = [video_id]
        elif video_id in self._picked:
            self._picked.remove(video_id)
        else:
            self._picked.append(video_id)

        self._refresh()

    def _on_map_pointed(self, video_id):
        self._pointed = video_id
        self._refresh()

    def _pick_all(self):
        self._picked = [block.video_id for block in self._cells()]
        self._refresh()

    def _set_value(self, name: str, value: int | bool):
        blocks = self._picked_blocks()
        self._change(
            {
                block: block.video_params.picture.model_copy(update={name: value})
                for block in blocks
            },
            # a slider moved, not an effect switched
            same_as=(
                None
                if isinstance(value, bool)
                else (name, tuple(block.video_id for block in blocks))
            ),
        )

        # the map stays as it is
        if self._window is not None:
            self._window.show_picked(self._picked_state(self._cells()))

    def _copy(self):
        blocks = self._picked_blocks()
        if blocks:
            self._copied = blocks[0].video_params.picture
        self._refresh()

    def _paste(self):
        if self._copied is None:
            return

        self._change(dict.fromkeys(self._picked_blocks(), self._copied))

        self._refresh()

    def _apply_to_all(self):
        blocks = self._picked_blocks()
        if not blocks:
            return

        picture = blocks[0].video_params.picture
        self._change(dict.fromkeys(self._ctx.video_blocks, picture))

        self._refresh()

    def _reset(self):
        self._change(dict.fromkeys(self._picked_blocks(), VideoPicture()))

        self._refresh()

    # undo ------------------------------------------------------------------

    def _change(self, pictures: dict, same_as: tuple | None = None):
        """Each block given its picture, as one change to undo; or, with
        same_as what the last change was too, a moment ago, part of it."""

        changed = {
            block: picture
            for block, picture in pictures.items()
            if block.video_params.picture != picture
        }
        if not changed:
            return

        before = {block.video_id: block.video_params.picture for block in changed}

        now = time.monotonic()
        is_same = (
            same_as is not None
            and same_as == self._last_change
            and now - self._last_change_at < SAME_CHANGE_S
            and self._undo
        )
        if is_same:
            for video_id, picture in before.items():
                self._undo[-1].setdefault(video_id, picture)
        else:
            self._undo.append(before)
            del self._undo[:-UNDO_LIMIT]
        self._redo.clear()
        self._last_change, self._last_change_at = same_as, now

        for block, picture in changed.items():
            block.set_picture(picture)

    def undo(self):
        self._go_back(self._undo, self._redo)

    def redo(self):
        self._go_back(self._redo, self._undo)

    def _go_back(self, source: list, target: list):
        """The pictures of the last change in source put back, those they
        had kept in target; a change to videos all closed since passed by."""

        self._last_change = None

        while source:
            pictures = source.pop()
            blocks = [b for b in self._ctx.video_blocks if b.video_id in pictures]
            if not blocks:
                continue

            target.append({b.video_id: b.video_params.picture for b in blocks})
            for block in blocks:
                block.set_picture(pictures[block.video_id])
            break

        self._refresh()


def _place_of(block, player) -> tuple[int, int, int, int] | None:
    """Where a cell is in the player's window, None out of sight."""

    if not block.isVisible():
        return None

    corner = block.mapTo(player, QPoint(0, 0))
    return corner.x(), corner.y(), block.width(), block.height()
