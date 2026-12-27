"""The bookmarks manager: every bookmark of a video, to go to, name, move and
take away, under the video's own bar.

Changes are made on the video as they go, as the crop is in Set Crop, so the
bar over the video and the one here show them at once; Cancel puts back the
bookmarks the video had.
"""

import html
import math
from collections.abc import Callable, Iterable, Sequence
from time import monotonic
from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import QEvent, QModelIndex, QPoint, QSize, Qt, QTimer, pyqtBoundSignal
from PyQt6.QtGui import QColor, QCursor, QIcon, QKeySequence, QPalette
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from gridplayer.dialogs.bookmarks_player_row import HoverTip, PlayerRow
from gridplayer.dialogs.bookmarks_table import (
    ADD_KEY,
    EDIT_TIME_KEY,
    MOVE_HERE_KEY,
    REMOVE_KEY,
    RENAME_KEY,
    BookmarkList,
    BookmarksModel,
    Column,
)
from gridplayer.dialogs.list_common import (
    HERE_ICON_PX,
    STATUS_MS,
    dialog_button,
    with_key_txt,
)
from gridplayer.models.bookmark import Bookmark
from gridplayer.models.seek_mark import SeekMark, SeekMarkKind, chapter_at
from gridplayer.params.static import VideoEndAction
from gridplayer.params.theme import set_secondary
from gridplayer.utils.qt import detach_modal_dialog, translate
from gridplayer.utils.time_txt import get_time_txt, ms_time_txt, parse_time_txt
from gridplayer.utils.video.bookmarks import (
    bookmark_on,
    bookmarks_txt,
    held_end_action_txt,
    is_bookmarked,
    new_in_txt,
    parse_bookmarks_txt,
    with_bookmark,
)
from gridplayer.widgets.bookmark_colors import (
    bookmark_color_menu,
    color_picked_by_hand,
    text_marker_html,
)
from gridplayer.widgets.bookmark_markers import BOOKMARK_STRIP_HEIGHT
from gridplayer.widgets.custom_menu import CustomMenu
from gridplayer.widgets.video_overlay_base import mixed_color

if TYPE_CHECKING:
    from gridplayer.dialogs.bookmarks_table import Edge
    from gridplayer.widgets.video_block import VideoBlock


# The bar is the overlay's, in a grey of the dialog's own: this much of the
# text's colour in the window's.
BAR_TINT = 0.13

# the loop's edges drawn across the list, in the green of its marks on the
# bar, darker where the list is light for the words on them to read
LOOP_EDGE_COLOR_LIGHT = "#1e9e3a"
LOOP_EDGE_COLOR_DARK = "#5ad06a"

# VLC tells the time four times a second, every so often only twice, and the
# bar and the time to the millisecond would go in jumps of that: in between,
# while it plays, they go on by themselves at the video's speed. No further
# than this past the last time told, for a video that stalls; and a time told
# no more than this short of where they got to is them a hair ahead, not the
# video going back, which they wait for rather than step back to.
GLIDE_INTERVAL_MS = 16
GLIDE_MAX_MS = 600
GLIDE_SLACK_MS = 150

DIALOG_SIZE = QSize(560, 470)
DIALOG_MIN_SIZE = QSize(460, 360)


def _video_title(block: "VideoBlock") -> str | None:
    return block.title or None


class BookmarksDialog(QDialog):
    def __init__(
        self,
        block: "VideoBlock",
        selected: Iterable[int] = (),
        parent: QWidget | None = None,
    ) -> None:
        self._is_set_up = False

        super().__init__(parent)

        # to be moved off the video it plays, to see the video beside it
        detach_modal_dialog(self)

        self._block = block
        self._original = block.bookmarks

        # The video's length as it last played, for while it has no player:
        # stopped, reconnecting, or loaded again. The bookmarks are still
        # there to name, move and take away then.
        self._length = block.video_driver.length

        # what the list shows, to tell a change of the video's from none
        self._shown: tuple[Any, ...] | None = None

        # closed, by the viewer or with the video: an edit still on its way
        # from the list then has nothing to be made on
        self._is_done = False

        # the video held at its start, said under the list until it plays
        self._is_held = False

        title = _video_title(block)
        if title:
            self.setWindowTitle(
                translate("Dialog - Bookmarks", "Bookmarks — {VIDEO}").format(
                    VIDEO=title
                )
            )
        else:
            self.setWindowTitle(translate("Dialog - Bookmarks", "Bookmarks"))

        self.setMinimumSize(DIALOG_MIN_SIZE)
        self.resize(DIALOG_SIZE)

        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.setInterval(STATUS_MS)
        self._status_timer.timeout.connect(self._show_hint)

        # the last time told, and when; and no further back than this until
        # the next, where the bar was then
        self._told = (0, monotonic())
        self._glide_floor = 0
        self._glided_to = 0

        self._glide_timer = QTimer(self)
        self._glide_timer.setInterval(GLIDE_INTERVAL_MS)
        self._glide_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._glide_timer.timeout.connect(self._glide)

        self._ui_setup()
        self._ui_connect()

        self._update_look()
        self._show_position(block.bookmarker.time_to_add, self._length)
        self._player.set_marks(self._bar_marks())
        self._show_loop()
        self._reload()
        self._pick_rows(sorted(selected))
        self._update_paste()
        self._show_hint()

        self._list.setFocus()

        self._is_set_up = True

    def _ui_setup(self) -> None:
        self._player = PlayerRow()
        self._hover_tip = HoverTip(self)

        # the bookmarks of the marker the tip is over, none over the bar
        self._tip_marks: tuple[SeekMark, ...] = ()

        self._model = BookmarksModel(self._block, self)

        self._list = BookmarkList()
        self._list.setModel(self._model)
        self._list.empty_txt = (
            translate("Dialog - Bookmarks", "No bookmarks yet"),
            translate(
                "Dialog - Bookmarks",
                "Add marks where the video is now. Paste adds bookmarks from"
                " copied timestamps, one to a line, like 1:23 Intro.",
            ),
        )

        header = self._list.header()
        header.setStretchLastSection(True)
        header.setSectionResizeMode(Column.TIME, QHeaderView.ResizeMode.Fixed)

        # the count, or what was just done, wrapped onto a line more if long
        self._hint = QLabel()
        self._hint.setWordWrap(True)

        self._add_button = dialog_button(
            "bookmark-add",
            translate("Dialog - Bookmarks", "Add"),
            translate("Dialog - Bookmarks", "Add a bookmark where the video is now"),
        )
        self._remove_button = dialog_button(
            "bookmark-remove", translate("Dialog - Bookmarks", "Remove")
        )
        self._copy_button = dialog_button(
            "copy",
            translate("Dialog - Bookmarks", "Copy All"),
            translate(
                "Dialog - Bookmarks",
                "Copy all the bookmarks as timestamps, one to a line, like 1:23 Intro",
            ),
        )
        self._paste_button = dialog_button(
            "paste",
            translate("Dialog - Bookmarks", "Paste"),
            translate(
                "Dialog - Bookmarks",
                "Add bookmarks from copied timestamps, one to a line, like 1:23 Intro",
            ),
        )
        self._remove_all_button = dialog_button(
            "bookmark-remove-all", translate("Dialog - Bookmarks", "Remove All")
        )

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )

        tools = QHBoxLayout()
        tools.setSpacing(6)
        tools.addWidget(self._add_button)
        tools.addWidget(self._remove_button)
        tools.addStretch(1)
        tools.addWidget(self._copy_button)
        tools.addWidget(self._paste_button)

        bottom = QHBoxLayout()
        bottom.addWidget(self._remove_all_button)
        bottom.addStretch(1)
        bottom.addWidget(self._buttons)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 16)
        root.setSpacing(10)
        root.addWidget(self._player)
        root.addWidget(self._list, 1)
        root.addSpacing(-4)
        root.addWidget(self._hint)
        root.addLayout(tools)
        root.addSpacing(4)
        root.addLayout(bottom)

    def _ui_connect(self) -> None:
        block = self._block

        # the video's, let go of once the dialog is done
        self._block_connections: list[tuple[pyqtBoundSignal, Callable[..., object]]] = [
            (block.time_change, self._show_position),
            (block.is_paused_change, self._show_paused),
            (block.is_stopped_change, self._show_stopped),
            (block.seek_marks_change, self._on_marks_change),
            (block.loop_start_change, self._show_loop),
            (block.loop_end_change, self._show_loop),
        ]
        for signal, slot in self._block_connections:
            signal.connect(slot)

        clipboard = QApplication.clipboard()
        clipboard.dataChanged.connect(self._update_paste)
        self._block_connections.append((clipboard.dataChanged, self._update_paste))

        player = self._player
        player.play_pause.clicked.connect(self._play_pause)
        player.bar.position_changed.connect(
            lambda position: block.manual_seek("seek.to_percent", position)
        )
        player.bar.mouse_over.connect(self._show_bar_tooltip)
        player.bar.mouse_left.connect(self._hide_hover_tip)
        player.markers.marker_over.connect(self._show_marker_tooltip)
        player.markers.marker_left.connect(self._hide_hover_tip)
        player.markers.marker_clicked.connect(self._on_marker_clicked)
        player.markers.marker_menu_requested.connect(self._on_marker_menu)

        # edits are made once the editor they came from is closed: made at
        # once, they would take the rows from under it
        self._model.renamed.connect(self._rename, Qt.ConnectionType.QueuedConnection)
        self._model.retimed.connect(self._retime, Qt.ConnectionType.QueuedConnection)

        self._list.selectionModel().selectionChanged.connect(self._on_pick)
        self._list.selectionModel().currentChanged.connect(self._on_pick)
        self._list.doubleClicked.connect(self._on_double_click)
        self._list.jump_requested.connect(self._jump)
        self._list.rename_requested.connect(self._edit_name)
        self._list.edit_time_requested.connect(self._edit_time)
        self._list.move_here_requested.connect(self._move_here)
        self._list.remove_requested.connect(self._remove)
        self._list.add_requested.connect(self._add)
        self._list.copy_requested.connect(self._copy)
        self._list.paste_requested.connect(self._paste)
        self._list.play_pause_requested.connect(self._play_pause)
        self._list.menu_requested.connect(self._show_row_menu)
        self._list.list_menu_requested.connect(self._show_list_menu)

        self._add_button.clicked.connect(self._add)
        self._remove_button.clicked.connect(self._remove)
        self._copy_button.clicked.connect(lambda _=False: self._copy_all())
        self._paste_button.clicked.connect(self._paste)
        self._remove_all_button.clicked.connect(self._remove_all)

        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)

    def reject(self) -> None:
        if self._block.bookmarks != self._original:
            self._block.bookmarker.replace(self._original)

        super().reject()

    def done(self, result: int) -> None:
        self._is_done = True

        for signal, slot in self._block_connections:
            signal.disconnect(slot)

        self._block_connections = []

        self._glide_timer.stop()

        self._hide_hover_tip()

        super().done(result)

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)

        # (one may come while the dialog is still being put together)
        if self._is_set_up and event.type() in {
            QEvent.Type.PaletteChange,
            QEvent.Type.FontChange,
        }:
            self._update_look()

    # The video

    @property
    def _video_length(self) -> int:
        if self._block.is_video_initialized:
            return self._block.video_driver.length

        return self._length

    def _show_position(self, position_ms: int, length_ms: int) -> None:
        if length_ms > 0:
            self._length = length_ms

        # Where Add would put a bookmark, to the millisecond: a seek on its
        # way counts as there, as VLC reports a time a hair short of where
        # one landed, and a jump to a bookmark would read as short of it.
        if self._block.is_video_initialized:
            position_ms = self._block.bookmarker.time_to_add

        self._tell(position_ms)
        self._model.set_here(self._block.bookmarker.here)

        self._update_buttons()

        # over a marker standing for several, the one the video is on, after
        # a click on it, say
        if self._tip_marks and self._hover_tip.isVisible():
            self._show_hover_tip(self._marker_tip_txt())

    def _tell(self, position_ms: int) -> None:
        """Show a time the video told, and go on from it while it plays."""

        is_hair_ahead = 0 < self._glided_to - position_ms <= GLIDE_SLACK_MS

        self._told = (position_ms, monotonic())
        self._glide_floor = (
            self._glided_to if is_hair_ahead and self._is_gliding else position_ms
        )

        self._glide()

    @property
    def _is_playing(self) -> bool:
        block = self._block

        return (
            block.is_video_initialized
            and not block.is_live
            and not block.is_stopped
            and not block.video_params.is_paused
            and self._length > 0
        )

    @property
    def _is_gliding(self) -> bool:
        # A seek on its way shows where it is going, and the video plays on
        # from there once it lands; the times told meanwhile are not that.
        return self._is_playing and not self._block.seek.is_on_its_way

    def _glide(self) -> None:
        position_ms, told_at = self._told

        if self._is_gliding:
            rate = self._block.video_params.rate
            gone_ms = min((monotonic() - told_at) * 1000, GLIDE_MAX_MS) * rate

            # the video starts over at the loop's end, or stops at its own
            end_ms = min(self._block.loop.end, self._length) - 1
            glided_ms = min(position_ms + round(gone_ms), end_ms)

            position_ms = max(position_ms, glided_ms, self._glide_floor)

        # kept going through a seek, to go on as soon as it has landed
        if not self._is_playing:
            self._glide_timer.stop()
        elif not self._glide_timer.isActive():
            self._glide_timer.start()

        self._glided_to = position_ms
        self._player.set_position(position_ms, self._length)

    def _show_paused(self, is_paused: bool) -> None:
        self._player.play_pause.is_off = not is_paused

        # Paused, exactly where it was told to be, for a bookmark to be added
        # there; played on, from there and from now.
        self._tell(self._told[0])

        # held at the start, and played on from there
        if not is_paused and self._is_held:
            self._show_hint()

    def _show_stopped(self, is_stopped: bool) -> None:
        # back at the start, where it plays from again
        if is_stopped:
            self._show_position(0, self._length)

    def _show_loop(self, _position: object = None) -> None:
        block = self._block

        # with no player the loop's end is nowhere to be read, and the marks
        # stay where they were: a stop clears them first
        if block.is_video_initialized and self._video_length > 0:
            self._player.bar.loop_start = block.loop.start / self._video_length
            self._player.bar.loop_end = block.loop.end / self._video_length

        self._refresh()

    def _on_marks_change(self, _marks: object) -> None:
        self._player.set_marks(self._bar_marks())

        self._refresh()

    def _bar_marks(self) -> Sequence[SeekMark]:
        """What the bar marks: what the bar over the video does, or while the
        video has no player, its bookmarks still, where they were."""

        block = self._block

        if block.is_video_initialized:
            return block.seek_marks

        return block.bookmarker.marks(self._length)

    def _play_pause(self) -> None:
        # Stopped, it is played from the start. Loading, or reconnecting,
        # there is nothing to play or pause yet, and a start now would race
        # the one on its way.
        if self._block.is_playable:
            self._block.play_pause()

    def _update_look(self) -> None:
        palette = self.palette()

        self._player.set_color(
            mixed_color(
                palette.color(QPalette.ColorRole.Window),
                palette.color(QPalette.ColorRole.WindowText),
                BAR_TINT,
            )
        )
        self._show_paused(self._block.video_params.is_paused)

        self._model.set_look(palette, self._list.font())

        self._fit_time_column()
        self._update_edges()
        self._show_count()

    # The list

    def _refresh(self) -> None:
        """Show the video's bookmarks again, if they read otherwise now: new
        ones, or ones come into reach or gone out of it."""

        if self._shown != self._shown_now():
            self._reload()

    def _shown_now(self) -> tuple[Any, ...]:
        block = self._block
        bookmarks = block.bookmarks

        return (
            bookmarks,
            block.is_video_initialized,
            tuple(block.bookmarker.is_reachable(bookmark) for bookmark in bookmarks),
            self._video_length,
            block.loop.start,
            block.loop.end,
        )

    def _reload(self) -> None:
        picked_times = self._picked_times()
        current_time = self._current_time()

        self._model.length = self._video_length
        self._model.reload()
        self._shown = self._shown_now()

        self._fit_time_column()
        self._update_edges()
        self._show_count()

        times = [bookmark.time_ms for bookmark in self._block.bookmarks]
        self._pick_rows(
            [times.index(time) for time in picked_times if time in times],
            times.index(current_time) if current_time in times else None,
        )

    def _fit_time_column(self) -> None:
        length = self._video_length
        widest = self._list.fontMetrics().horizontalAdvance(ms_time_txt(length, length))

        # the play mark and the room either side of it and the time
        self._list.header().resizeSection(Column.TIME, HERE_ICON_PX + widest + 32)

    def _update_edges(self) -> None:
        self._list.edges = self._edges()
        self._list.viewport().update()

    def _edges(self) -> "Sequence[Edge]":
        """Where the loop starts and ends among the bookmarks, and the video
        ends, each above the first row past it."""

        block = self._block

        if not block.is_video_initialized:
            return ()

        length = self._video_length
        bookmarks = block.bookmarks

        on_bar = sum(1 for bookmark in bookmarks if bookmark.time_ms < length)
        reachable = [
            i
            for i, bookmark in enumerate(bookmarks[:on_bar])
            if block.bookmarker.is_reachable(bookmark)
        ]

        loop_color = QColor(
            LOOP_EDGE_COLOR_DARK
            if self.palette().color(QPalette.ColorRole.Base).lightness() < 128
            else LOOP_EDGE_COLOR_LIGHT
        )
        end_color = self.palette().color(
            QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text
        )

        def time_txt(time_ms: int) -> str:
            return get_time_txt(time_ms // 1000, length // 1000)

        edges = []

        is_loop_set = block.loop.start > 0 or block.loop.end < length

        if is_loop_set and on_bar:
            if not reachable:
                # the loop sits between two of them
                row = sum(
                    1
                    for bookmark in bookmarks[:on_bar]
                    if bookmark.time_ms < block.loop.start
                )
                #: mark in the bookmark list, between bookmarks, where the loop is;
                #: START and END are times, as "1:05"
                loop_txt = translate("Dialog - Bookmarks", "loop {START}-{END}").format(
                    START=time_txt(block.loop.start), END=time_txt(block.loop.end)
                )
                edges.append((row, loop_txt, loop_color))
            else:
                if reachable[0] > 0:
                    #: mark in the bookmark list, between bookmarks, where the loop
                    #: starts; TIME is as "1:05"
                    start_txt = translate(
                        "Dialog - Bookmarks", "loop start {TIME}"
                    ).format(TIME=time_txt(block.loop.start))
                    edges.append((reachable[0], start_txt, loop_color))

                if reachable[-1] < on_bar - 1:
                    #: mark in the bookmark list, between bookmarks, where the loop
                    #: ends; TIME is as "1:05"
                    end_txt = translate("Dialog - Bookmarks", "loop end {TIME}").format(
                        TIME=time_txt(block.loop.end)
                    )
                    edges.append((reachable[-1] + 1, end_txt, loop_color))

        if on_bar < len(bookmarks):
            #: mark in the bookmark list where the video ends; TIME is as "1:05"
            video_end_txt = translate("Dialog - Bookmarks", "end {TIME}").format(
                TIME=time_txt(length)
            )
            edges.append((on_bar, video_end_txt, end_color))

        return tuple(_joined_edges(edges))

    def _picked_rows(self) -> list[int]:
        return sorted(
            index.row() for index in self._list.selectionModel().selectedRows()
        )

    def _picked_times(self) -> list[int]:
        bookmarks = self._block.bookmarks

        return [
            bookmarks[row].time_ms
            for row in self._picked_rows()
            if row < len(bookmarks)
        ]

    def _current_row(self) -> int | None:
        index = self._list.currentIndex()

        if not index.isValid() or index.row() >= len(self._block.bookmarks):
            return None

        return index.row()

    def _current_time(self) -> int | None:
        row = self._current_row()

        return None if row is None else self._block.bookmarks[row].time_ms

    def _pick_rows(self, rows: Iterable[int], current: int | None = None) -> None:
        """Pick these rows out, the current one the given one or the first."""

        selection = self._list.selectionModel()
        selection.clearSelection()

        rows = [row for row in rows if 0 <= row < self._model.rowCount()]

        if not rows:
            self._on_pick()
            return

        if current not in rows:
            current = rows[0]

        selection.setCurrentIndex(
            self._model.index(current, Column.NAME), selection.SelectionFlag.NoUpdate
        )

        for row in rows:
            selection.select(
                self._model.index(row, Column.TIME),
                selection.SelectionFlag.Select | selection.SelectionFlag.Rows,
            )

        self._list.scrollTo(self._model.index(current, Column.TIME))

        self._on_pick()

    def _pick_times(
        self, times: Sequence[int], current_time: int | None = None
    ) -> None:
        bookmark_times = [bookmark.time_ms for bookmark in self._block.bookmarks]

        rows = [bookmark_times.index(t) for t in times if t in bookmark_times]
        current = (
            bookmark_times.index(current_time)
            if current_time in bookmark_times
            else None
        )

        self._pick_rows(rows, current)

    def _on_pick(self, *_: object) -> None:
        self._player.markers.set_picked(self._picked_times())

        self._update_buttons()

    def _update_buttons(self) -> None:
        has_any = bool(self._block.bookmarks)
        is_playing = self._block.is_video_initialized

        self._player.play_pause.setEnabled(self._block.is_playable)
        self._add_button.setEnabled(is_playing)
        self._remove_button.setEnabled(bool(self._picked_rows()))
        self._copy_button.setEnabled(has_any)
        self._remove_all_button.setEnabled(has_any)

    def _update_paste(self) -> None:
        self._paste_button.setEnabled(bool(self._pasted()))

    def _pasted(self) -> list[Bookmark]:
        return parse_bookmarks_txt(QApplication.clipboard().text())

    # What is said under the list

    def _show_hint(self) -> None:
        """Back to the count, from what was said."""

        self._status_timer.stop()
        self._is_held = False

        self._show_count()

    def _show_count(self) -> None:
        # not over what is being said
        if self._status_timer.isActive() or self._is_held:
            return

        count = len(self._block.bookmarks)

        self._hint.setText(
            translate("Dialog - Bookmarks", "Bookmarks: {COUNT}").format(COUNT=count)
            if count
            else ""
        )
        set_secondary(self._hint)

    def _say(self, text: str, is_lasting: bool = False) -> None:
        self._hint.setText(text)
        set_secondary(self._hint, False)

        self._is_held = is_lasting

        if is_lasting:
            self._status_timer.stop()
        else:
            self._status_timer.start()

    def hold_end(self, end_action: VideoEndAction) -> None:
        """Say the video is held at its start in place of its end action;
        said until it plays again, being easily missed.

        The end action is not made up for once the dialog is closed: the
        video stays where it is, and ends as it is set to the next time.
        """

        self._say(
            #: ACTION is what the video does when it ends, as "Next File"
            translate(
                "Dialog - Bookmarks",
                "Paused at the start instead of “{ACTION}” while this is open.",
            ).format(ACTION=held_end_action_txt(end_action)),
            is_lasting=True,
        )

    # Tooltips over the bar

    def _show_bar_tooltip(
        self, _top_edge: QPoint, position: float, _bar_width: int
    ) -> None:
        # no times to go to with nothing playing
        if not self._block.is_video_initialized:
            return

        length = self._video_length
        time_ms = int(position * length)

        lines = [ms_time_txt(time_ms, length)]

        chapter = chapter_at(self._block.seek_marks, time_ms, length)
        if chapter is not None:
            lines.append(chapter[0].label)

        self._tip_marks = ()
        self._show_hover_tip("\n".join(lines))

    def _show_marker_tooltip(
        self, _top_edge: QPoint, marks: Iterable[SeekMark], _bar_width: int
    ) -> None:
        self._tip_marks = tuple(
            mark for mark in marks if mark.kind == SeekMarkKind.BOOKMARK
        )

        self._show_hover_tip(self._marker_tip_txt())

    def _marker_tip_txt(self) -> str:
        """The bookmarks of the marker under the mouse, a line each; of
        several, the one the video is on in bold, a click going to the one
        after it. Each with its marker in its colour between its time and its
        name, as in the list and over the video; of a striped marker, that
        tells the stripes apart."""

        length = self._video_length
        marks = self._tip_marks

        on = None
        if len(marks) > 1 and self._block.is_video_initialized:
            on = bookmark_on(marks, self._block.bookmarker.time_to_add)

        lines = []

        for mark in marks:
            time_txt = html.escape(ms_time_txt(mark.time_ms, length))
            name_txt = html.escape(mark.label)

            lines.append(f"{time_txt} {self._tip_marker_html(mark.color)}{name_txt}")

        if on is not None:
            lines[on] = f"<b>{lines[on]}</b>"

        return '<div style="white-space: pre">{}</div>'.format("<br>".join(lines))

    def _tip_marker_html(self, color: str | None) -> str:
        tip = self._hover_tip

        return text_marker_html(
            color,
            tip.palette().color(QPalette.ColorRole.ToolTipText),
            math.ceil(tip.devicePixelRatioF()),
        )

    def _hide_hover_tip(self) -> None:
        self._tip_marks = ()
        self._hover_tip.hide()

    def _show_hover_tip(self, text: str) -> None:
        """Under the bar, where the mouse is along it."""

        bar = self._player.bar
        top = bar.mapToGlobal(QPoint(0, 0)).y() - BOOKMARK_STRIP_HEIGHT
        bottom = bar.mapToGlobal(QPoint(0, bar.height())).y()

        self._hover_tip.show_at(text, QCursor.pos().x(), top, bottom)

    # What the viewer does

    def _on_marker_clicked(self, times: Sequence[int]) -> None:
        # each of those it stands for in turn, as over the video
        row = self._block.bookmarker.marker_to_go(times)

        if row is None:
            self._pick_times(times[:1])
            return

        self._pick_rows([row])
        self._jump()

    def _on_marker_menu(self, global_pos: QPoint, times: Sequence[int]) -> None:
        self._pick_times(times)
        self._show_row_menu(global_pos)

    def _on_double_click(self, index: QModelIndex) -> None:
        if index.isValid():
            self._jump()

    def _jump(self) -> None:
        row = self._current_row()

        if (
            self._is_done
            or row is None
            or not self._block.bookmarker.is_reachable_at(row)
        ):
            return

        self._block.manual_seek("bookmarker.seek", row)

    def _edit_name(self) -> None:
        self._edit(Column.NAME)

    def _edit_time(self) -> None:
        self._edit(Column.TIME)

    def _edit(self, column: int) -> None:
        row = self._current_row()

        if row is not None:
            self._list.edit(self._model.index(row, column))

    def _add(self) -> None:
        block = self._block

        if not block.is_video_initialized:
            return

        time_ms = block.bookmarker.time_to_add

        if is_bookmarked(block.bookmarks, time_ms):
            self._pick_times([self._nearest_time(time_ms)])
            self._say(translate("Bookmarks", "Already bookmarked"))
            return

        self._apply(
            with_bookmark(block.bookmarks, Bookmark(time_ms=time_ms)), [time_ms]
        )

        # named straight away, or left to go by its number with Enter or Esc
        self._edit_name()

    def _remove(self) -> None:
        rows = self._picked_rows()

        if not rows:
            return

        remaining = [
            bookmark
            for row, bookmark in enumerate(self._block.bookmarks)
            if row not in rows
        ]

        self._apply(remaining, [])

        # the one after those, where they were
        if remaining:
            self._pick_rows([min(rows[0], len(remaining) - 1)])

    def _remove_all(self) -> None:
        self._apply([], [])

    def _rename(self, row: int, name: str) -> None:
        bookmarks = self._block.bookmarks

        if row >= len(bookmarks):
            return

        bookmark = bookmarks[row]
        new_name = name.strip() or None

        if new_name == bookmark.name:
            return

        renamed = list(bookmarks)
        renamed[row] = bookmark.model_copy(update={"name": new_name})

        self._apply(renamed, [bookmark.time_ms])

    def _retime(self, row: int, time_txt: str) -> None:
        bookmarks = self._block.bookmarks

        if row >= len(bookmarks):
            return

        # left as it was shown, it stays where it is
        shown_txt = self._model.index(row, Column.TIME).data(Qt.ItemDataRole.EditRole)
        if time_txt.strip() == shown_txt:
            return

        time_ms = parse_time_txt(time_txt)

        if time_ms is None:
            self._say(
                #: status line: what was typed as a bookmark's time is not one; TEXT is
                #: what was typed
                translate("Dialog - Bookmarks", "Not a time: {TEXT}").format(
                    TEXT=time_txt.strip()
                )
            )
            return

        self._move(row, time_ms)

    def _move_here(self) -> None:
        row = self._current_row()

        if row is None or not self._block.is_video_initialized:
            return

        self._move(row, self._block.bookmarker.time_to_add)

    def _move(self, row: int, time_ms: int) -> None:
        bookmarks = self._block.bookmarks
        bookmark = bookmarks[row]

        if time_ms == bookmark.time_ms:
            return

        if time_ms >= self._video_length:
            #: said of a bookmark's time: it is after the video ends
            self._say(translate("Dialog - Bookmarks", "Past the end of the video"))
            return

        others = [b for i, b in enumerate(bookmarks) if i != row]

        if is_bookmarked(others, time_ms):
            self._say(
                translate("Dialog - Bookmarks", "Another bookmark is there already")
            )
            return

        moved = bookmark.model_copy(update={"time_ms": time_ms})

        self._apply(with_bookmark(others, moved), [time_ms])

    def _color(self, color: str | None) -> None:
        """Colour the picked bookmarks, None giving them back the bookmarks'
        own."""

        bookmarks = self._block.bookmarks
        picked = [row for row in self._picked_rows() if row < len(bookmarks)]

        colored = [
            bookmark.model_copy(update={"color": color}) if row in picked else bookmark
            for row, bookmark in enumerate(bookmarks)
        ]

        if colored == list(bookmarks):
            return

        self._apply(
            colored,
            [bookmarks[row].time_ms for row in picked],
            self._current_time(),
        )

    def _pick_color(self) -> None:
        """Colour the picked bookmarks in one picked by hand, starting from
        the current one's."""

        row = self._current_row()

        if row is None:
            return

        color = color_picked_by_hand(self, self._block.bookmarks[row].color)

        if color is not None and not self._is_done:
            self._color(color)

    def _copy(self, is_precise: bool = False) -> None:
        """Copy the picked bookmarks."""

        bookmarks = self._block.bookmarks
        picked = self._picked_rows()

        self._copy_bookmarks(
            [bookmarks[row] for row in picked if row < len(bookmarks)], is_precise
        )

    def _copy_all(self, is_precise: bool = False) -> None:
        self._copy_bookmarks(self._block.bookmarks, is_precise)

    def _copy_bookmarks(self, bookmarks: Sequence[Bookmark], is_precise: bool) -> None:
        if not bookmarks:
            return

        QApplication.clipboard().setText(
            bookmarks_txt(bookmarks, self._video_length, is_precise)
        )

        self._say(
            translate("Dialog - Bookmarks", "Bookmarks copied: {COUNT}").format(
                COUNT=len(bookmarks)
            )
        )

    def _paste(self) -> None:
        pasted = self._pasted()

        # (the button is grayed out then, but not the key)
        if not pasted:
            self._say(translate("Dialog - Bookmarks", "No timestamps to paste"))
            return

        new = new_in_txt(
            self._block.bookmarks,
            QApplication.clipboard().text(),
            self._video_length,
        )

        if not new:
            self._say(translate("Dialog - Bookmarks", "Nothing new to add"))
            return

        bookmarks = list(self._block.bookmarks)
        for bookmark in new:
            bookmarks = with_bookmark(bookmarks, bookmark)

        self._apply(bookmarks, [bookmark.time_ms for bookmark in new])

        self._say(
            translate("Dialog - Bookmarks", "Bookmarks added: {COUNT}").format(
                COUNT=len(new)
            )
        )

    def _apply(
        self,
        bookmarks: Iterable[Bookmark],
        picked_times: Sequence[int],
        current_time: int | None = None,
    ) -> None:
        """Give the video these bookmarks, and pick out those at these times,
        the one at current_time the current one, or the first."""

        if self._is_done:
            return

        self._block.bookmarker.replace(bookmarks)

        # the video's bar marks them for this one while it plays; with
        # nothing playing it marks none, and this one goes on its own
        self._player.set_marks(self._bar_marks())

        self._reload()
        self._pick_times(picked_times, current_time)

    def _nearest_time(self, time_ms: int) -> int:
        return min(
            (bookmark.time_ms for bookmark in self._block.bookmarks),
            key=lambda bookmark_ms: abs(bookmark_ms - time_ms),
        )

    def _show_row_menu(self, global_pos: QPoint) -> None:
        row = self._current_row()

        if row is None:
            return

        is_playing = self._block.is_video_initialized

        menu = CustomMenu(parent=self)

        jump = menu.addAction(
            QIcon.fromTheme("jump-to"),
            with_key_txt(translate("Actions", "Jump to Bookmark"), Qt.Key.Key_Enter),
        )
        jump.setEnabled(self._block.bookmarker.is_reachable_at(row))
        jump.triggered.connect(lambda _=False: self._jump())

        menu.addSeparator()

        rename = menu.addAction(
            QIcon.fromTheme("bookmark-rename"),
            with_key_txt(translate("Dialog - Bookmarks", "Rename"), RENAME_KEY),
        )
        rename.triggered.connect(lambda _=False: self._edit_name())

        edit_time = menu.addAction(
            QIcon.fromTheme("delay"),
            with_key_txt(translate("Dialog - Bookmarks", "Edit Time"), EDIT_TIME_KEY),
        )
        edit_time.triggered.connect(lambda _=False: self._edit_time())

        move_here = menu.addAction(
            QIcon.fromTheme("empty"),
            with_key_txt(
                translate("Dialog - Bookmarks", "Move to Current Position"),
                MOVE_HERE_KEY,
            ),
        )
        move_here.setEnabled(is_playing)
        move_here.triggered.connect(lambda _=False: self._move_here())

        bookmarks = self._block.bookmarks

        menu.addMenu(
            bookmark_color_menu(
                menu,
                [bookmarks[row].color for row in self._picked_rows()],
                slot_for=lambda color: lambda _=False: self._color(color),
                custom_slot=lambda _=False: self._pick_color(),
            )
        )

        menu.addSeparator()

        copy = menu.addAction(
            QIcon.fromTheme("copy"),
            with_key_txt(
                translate("Dialog - Bookmarks", "Copy"), QKeySequence.StandardKey.Copy
            ),
        )
        copy.setEnabled(bool(self._picked_rows()))
        copy.triggered.connect(lambda _=False: self._copy())

        copy_precise = menu.addAction(
            QIcon.fromTheme("empty"),
            translate("Dialog - Bookmarks", "Copy with Milliseconds"),
        )
        copy_precise.setEnabled(copy.isEnabled())
        copy_precise.triggered.connect(lambda _=False: self._copy(is_precise=True))

        menu.addSeparator()

        remove = menu.addAction(
            QIcon.fromTheme("bookmark-remove"),
            with_key_txt(translate("Dialog - Bookmarks", "Remove"), REMOVE_KEY),
        )
        remove.triggered.connect(lambda _=False: self._remove())

        menu.exec(global_pos)
        menu.deleteLater()

    def _show_list_menu(self, global_pos: QPoint) -> None:
        """What can be done with the list as a whole, from under its rows."""

        has_any = bool(self._block.bookmarks)

        menu = CustomMenu(parent=self)

        add = menu.addAction(
            QIcon.fromTheme("bookmark-add"),
            with_key_txt(translate("Dialog - Bookmarks", "Add"), ADD_KEY),
        )
        add.setEnabled(self._block.is_video_initialized)
        add.triggered.connect(lambda _=False: self._add())

        menu.addSeparator()

        copy_all = menu.addAction(
            QIcon.fromTheme("copy"), translate("Dialog - Bookmarks", "Copy All")
        )
        copy_all.setEnabled(has_any)
        copy_all.triggered.connect(lambda _=False: self._copy_all())

        copy_all_precise = menu.addAction(
            QIcon.fromTheme("empty"),
            translate("Dialog - Bookmarks", "Copy All with Milliseconds"),
        )
        copy_all_precise.setEnabled(has_any)
        copy_all_precise.triggered.connect(
            lambda _=False: self._copy_all(is_precise=True)
        )

        paste = menu.addAction(
            QIcon.fromTheme("paste"),
            with_key_txt(
                translate("Dialog - Bookmarks", "Paste"), QKeySequence.StandardKey.Paste
            ),
        )
        paste.setEnabled(bool(self._pasted()))
        paste.triggered.connect(lambda _=False: self._paste())

        menu.addSeparator()

        remove_all = menu.addAction(
            QIcon.fromTheme("bookmark-remove-all"),
            translate("Dialog - Bookmarks", "Remove All"),
        )
        remove_all.setEnabled(has_any)
        remove_all.triggered.connect(lambda _=False: self._remove_all())

        menu.exec(global_pos)
        menu.deleteLater()


def _joined_edges(edges: "Iterable[Edge]") -> "list[Edge]":
    """One line to a row: two falling on the same one say both on it."""

    joined = {}

    for row, edge_txt, color in edges:
        if row in joined:
            first_txt, first_color = joined[row]
            joined[row] = (f"{first_txt} · {edge_txt}", first_color)
        else:
            joined[row] = (edge_txt, color)

    return [(row, edge_txt, color) for row, (edge_txt, color) in sorted(joined.items())]
