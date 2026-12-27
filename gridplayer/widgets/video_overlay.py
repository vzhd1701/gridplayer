import sys
from collections.abc import Callable, Iterable
from enum import Enum, auto
from typing import Protocol, cast

from PyQt6.QtCore import (
    QEvent,
    QObject,
    QPoint,
    QRect,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    pyqtSignal,
    pyqtSlot,
)
from PyQt6.QtGui import (
    QGuiApplication,
    QMoveEvent,
    QPainter,
    QPaintEvent,
    QPalette,
    QRegion,
    QResizeEvent,
    QShowEvent,
)
from PyQt6.QtWidgets import (
    QApplication,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLayout,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from gridplayer.models.overlay_rules import OverlayRules
from gridplayer.models.seek_mark import SeekMark
from gridplayer.params import env
from gridplayer.params.static import OVERLAY_ACTIVITY_EVENT, OverlayMark, OverlayPart
from gridplayer.utils.drop_zone import DropIndicator
from gridplayer.utils.qt import (
    MILLISECONDS,
    parent_of,
    qt_connect,
    translate,
    window_of,
)
from gridplayer.utils.system.compositor_linux import is_compositor_running
from gridplayer.utils.system.macos_window import without_window_animation
from gridplayer.utils.time_txt import get_time_txt, is_short_video, tenths_time_txt
from gridplayer.widgets.video_overlay_bars import (
    OverlayBar,
    OverlayBookmarkMarkers,
    OverlayProgressBar,
    OverlaySeekLine,
    OverlayTraceLine,
    OverlayVolumeBar,
)
from gridplayer.widgets.video_overlay_base import BOX_SHADOW_MARGIN, OverlayWidget
from gridplayer.widgets.video_overlay_buttons import (
    OverlayButton,
    OverlayCellBiggerButton,
    OverlayCellSizeButton,
    OverlayCellSmallerButton,
    OverlayExitButton,
    OverlayFillSpaceButton,
    OverlayFitVideoButton,
    OverlayListPlaceButton,
    OverlayLockTileButton,
    OverlayNextButton,
    OverlayParametersButton,
    OverlayPlayPauseButton,
    OverlayPreviousButton,
    OverlayTextButton,
    OverlayVolumeButton,
)
from gridplayer.widgets.video_overlay_hints import (
    DISC_OPACITY,
    OverlayBorder,
    OverlayDropIndicator,
    OverlayZoomHint,
    OverlayZoomSelection,
)
from gridplayer.widgets.video_overlay_hover_label import OverlayShortLabelFloating
from gridplayer.widgets.video_overlay_icons import (
    draw_pause,
    draw_play,
    draw_stop,
    draw_volume_on,
)
from gridplayer.widgets.video_overlay_labels import (
    OverlayLabel,
    OverlayListWindowTag,
    OverlayShortLabel,
)
from gridplayer.widgets.video_overlay_marks import (
    OverlayCellMarks,
    OverlayCellTag,
    OverlayOffsetTag,
    OverlayStatusMarks,
    StatusMark,
    draw_effects_mark,
    draw_offset_mark,
)
from gridplayer.widgets.video_overlay_spinner import OverlaySpinner

# how long the controls take to come, and to go; a fade cut short goes
# back from where it got to, in as much of the time as is left
FADE_IN_MS = 150
FADE_OUT_MS = 250

# how far in from the cell's edges the controls are: over a video, and as
# far in over a cell with no picture, clear of its frame, which runs close
# round the edge for them to stay where they are
CONTROL_MARGIN = 10

# a cell narrower than this has no room for the buttons that size it, with
# its name and the close button, in pixels: they go in the row under them
CELL_SIZE_MIN_WIDTH = 280

# the least room the name and the bars are kept for, in pixels: they
# shrink, the name cut short, but not past being of any use
TITLE_MIN_WIDTH = 40
PROGRESS_BAR_MIN_WIDTH = 40
VOLUME_BAR_MIN_HEIGHT = 40

# the band along the bottom edge of a Mini cell that seeks
SEEK_LINE_BAND_PX = 10


class OverlayLayout(Enum):
    """What the overlay shows over a video, by its cell's size: in a smaller
    cell, fewer of its controls, all at once, rather than one by one as
    room runs out (see layout_for)."""

    # play, previous and next, close, and a line along the bottom edge to
    # seek with
    MINI = 0
    # the title, parameters and close; play, previous and next, and the bar
    STRIP = 1
    # all but the size buttons
    COMPACT = 2
    FULL = 3


# the least size of each, in logical pixels: below Strip's, Mini
LAYOUT_MIN_SIZES = {
    OverlayLayout.FULL: (560, 300),
    OverlayLayout.COMPACT: (300, 160),
    OverlayLayout.STRIP: (160, 90),
}

# a cell changes layout only this far past a size line: dragging a grid line
# across one doesn't make it flicker
LAYOUT_SLACK_PX = 16


def layout_for(width: int, height: int, current: OverlayLayout | None) -> OverlayLayout:
    """The layout for a cell of this size, coming from the one it has."""

    for layout, (least_width, least_height) in LAYOUT_MIN_SIZES.items():
        if current is None:
            slack = 0
        elif layout.value > current.value:
            slack = LAYOUT_SLACK_PX
        else:
            slack = -LAYOUT_SLACK_PX

        if width >= least_width + slack and height >= least_height + slack:
            return layout

    return OverlayLayout.MINI


class _TakesDrags(Protocol):
    """The player's window, for what is dragged over an overlay of a window
    of its own."""

    def filter_event(self, event: QEvent, source: QObject | None = None) -> bool: ...


class OverlayMode(Enum):
    """What the cell under the overlay shows, which says what it offers."""

    # a video: play, the bar, the time and the sound
    VIDEO = auto()
    # stopped: a way to play it
    STOPPED = auto()
    # still loading: a way to stop it
    LOADING = auto()
    # another on its way, what was shown kept up a moment (see
    # VideoStatus.hold_picture): its buttons kept where they were, to go
    # on to the next one again, Play/Pause dim till it is there; no time,
    # bar or volume until the next one has them; the spinner once it is
    # slow to come
    HELD = auto()
    # failed: try again, more about why, and on to the next of its list
    ERROR = auto()


PROPAGATED_EVENTS = (
    QEvent.Type.MouseButtonRelease,
    QEvent.Type.MouseButtonPress,
    QEvent.Type.MouseMove,
    QEvent.Type.MouseButtonDblClick,
    QEvent.Type.Wheel,
    QEvent.Type.ContextMenu,
)

PROPAGATED_EVENTS_FILTERED = (
    QEvent.Type.DragEnter,
    QEvent.Type.DragMove,
    QEvent.Type.DragLeave,
    QEvent.Type.Drop,
)

# what a box does that takes its shadow somewhere else, see _track_shadow
SHADOW_EVENTS = frozenset(
    {QEvent.Type.Show, QEvent.Type.Hide, QEvent.Type.Move, QEvent.Type.Resize}
)

# The first Windows to layer a child window, not only a top-level one. The
# executable has to say in its manifest that it knows Windows 8 as well,
# which python.exe's and PyInstaller's both do.
WINDOWS_8 = (6, 2)


def is_layered_child_supported() -> bool:
    """Whether the overlay over a hardware video can be a child window."""

    return env.IS_WINDOWS and sys.getwindowsversion()[:2] >= WINDOWS_8


class OverlayBlock(QWidget):
    set_vid_pos = pyqtSignal(float)
    set_volume = pyqtSignal(float)

    exit_clicked = pyqtSignal()
    play_pause_clicked = pyqtSignal()
    mute_unmute_clicked = pyqtSignal()

    # one of its controls pressed, whatever it does
    controls_pressed = pyqtSignal()

    # a bookmark's marker clicked, by the bookmark's time
    bookmark_clicked = pyqtSignal(tuple)

    # a marker's menu asked for: where, and the times of its bookmarks
    bookmark_menu_requested = pyqtSignal(QPoint, tuple)

    # which item of its list the cell plays clicked, for the List window
    list_place_clicked = pyqtSignal()

    # its cell made a step bigger or smaller, or its size to be picked,
    # under the button for it, where that is on the screen
    cell_bigger_clicked = pyqtSignal()
    cell_smaller_clicked = pyqtSignal()
    cell_size_clicked = pyqtSignal(QRect)

    # in Free Tiles, its tile made as big as the room around it, made its
    # video's shape, or locked
    fill_space_clicked = pyqtSignal()
    fit_video_clicked = pyqtSignal()
    lock_tile_clicked = pyqtSignal()

    # the Video Parameters window asked for, for its video
    parameters_clicked = pyqtSignal()

    # the item of its list or file of its folder before this one, or after
    previous_file_clicked = pyqtSignal()
    next_file_clicked = pyqtSignal()

    # whether it has anything to show with its controls out of sight may
    # have changed, see has_trace
    trace_changed = pyqtSignal()

    # the actions of a cell still loading, or failed
    stop_clicked = pyqtSignal()
    retry_clicked = pyqtSignal()
    details_clicked = pyqtSignal()
    next_clicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.setMouseTracking(True)

        self._is_chrome_visible = True
        self._is_active = False
        self._mode = OverlayMode.VIDEO
        self._is_on_chrome = False
        self._last_position = (0, 0)
        # what a still picture shows in place of the time, "" for nothing;
        # None for no still (see StillControl)
        self._still_txt: str | None = None
        # whether that still has a time to pause: Play/Pause shown for it
        self._is_still_pausable = False
        self._volume_button_wanted = True
        self._cell_size_wanted = False
        self._cell_size_picker_wanted = False
        self._tile_buttons_wanted = False
        self._fill_buttons_wanted = True
        self._is_cell_size_in_title = True
        # the parts of it shown over a video, as the playlist picks them: a
        # cell with no picture offers all it has; and whether there is
        # anything for Previous and Next to go to
        self._parts = frozenset(OverlayPart)
        # what its cell's size makes room for, see layout_for
        self._layout: OverlayLayout | None = None
        self._can_step = False

        # whether each of the controls is wanted, by what the cell shows;
        # those there is no room for in a small cell are left out, see
        # _fit_controls
        self._wanted: dict[QWidget, bool] = {}

        # what a failed cell offers past trying again; its Next goes back
        # where its list is played back to front
        self._has_error_details = False
        self._can_go_next = False
        self._is_going_back = False

        # shown with only what stays of it, its controls out of sight: the
        # line and the marks, as wanted, and the active cell's border
        self._is_trace = False
        self._is_line_wanted = True
        self._is_marks_wanted = True
        self._mark_kinds = frozenset(OverlayMark)
        self._has_trace = False
        # its video waiting, see BufferingControl: the spinner, whatever is
        # shown of the rest
        self._is_waiting = False
        # held a while for the next one (see VideoStatus.hold_is_slow)
        self._is_held_slow = False
        # what the marks are made from, past what the controls show
        self._rate = 1.0
        self._is_live = False
        # as it plays, 1.0 for 100%
        self._volume = 1.0
        self._zoom = 1.0
        self._has_effects = False

        # the controls let through this much as they come and go, see
        # fade_in; and what is done once they are gone
        self._controls_opacity = 1.0
        self._fade_done: Callable[[], object] | None = None
        self._fade = QVariantAnimation(self)
        self._fade.valueChanged.connect(self._set_controls_opacity)
        self._fade.finished.connect(self._fade_finished)

        self.ui_setup()
        self._map_parts()

        self.ui_customize_dynamic()

        self.ui_connect()

        # as it is to start with; from then on, as what it shows changes
        self._sync_bottom_bar()

        # the shadows round the boxes go where the boxes go
        for widget in self.findChildren(OverlayWidget):
            widget.installEventFilter(self)

    def ui_customize_dynamic(self) -> None:
        self.label_info_hide_timer = QTimer()
        self.label_info_hide_timer.setSingleShot(True)
        self.label_info_hide_timer.timeout.connect(self._hide_info_label)

        self.floating_progress.hide()

        self._set_wanted(
            (self.label_info, False),
            (self.list_place_button, False),
            *((button, False) for button in self._cell_size_buttons()),
            (self.label_list_window, False),
            (self.label_cell_tag, False),
            (self.label_progress, False),
            (self.progress_bar, False),
            (self.play_button, False),
            (self.stop_button, False),
            (self.retry_button, False),
            (self.details_button, False),
            (self.next_button, False),
        )

    def ui_connect(self) -> None:
        qt_connect(
            (self.progress_bar.mouse_over, self.floating_progress.on_mouse_over),
            (self.progress_bar.mouse_left, self.floating_progress.on_mouse_left),
            (self.bookmark_markers.marker_over, self.floating_progress.on_marker_over),
            (self.bookmark_markers.marker_left, self.floating_progress.on_mouse_left),
            (self.bookmark_markers.marker_clicked, self.bookmark_clicked),
            (
                self.bookmark_markers.marker_menu_requested,
                self.bookmark_menu_requested,
            ),
            (self.exit_button.clicked, self.exit),
            (self.list_place_button.clicked, self.list_place_clicked),
            (self.cell_bigger_button.clicked, self.cell_bigger_clicked),
            (self.cell_smaller_button.clicked, self.cell_smaller_clicked),
            (self.cell_size_button.clicked, self._cell_size_clicked),
            (self.fill_space_button.clicked, self.fill_space_clicked),
            (self.fit_video_button.clicked, self.fit_video_clicked),
            (self.lock_tile_button.clicked, self.lock_tile_clicked),
            (self.parameters_button.clicked, self.parameters_clicked),
            (self.previous_file_button.clicked, self.previous_file_clicked),
            (self.next_file_button.clicked, self.next_file_clicked),
            (self.play_pause_button.clicked, self.play_pause),
            (self.progress_bar.position_changed, self.emit_position),
            (self.seek_line.position_changed, self.emit_position),
            (self.volume_button.clicked, self.mute_unmute),
            (self.volume_bar.position_changed, self.emit_volume_position),
            (self.play_button.clicked, self.play_pause),
            (self.stop_button.clicked, self.stop_clicked),
            (self.retry_button.clicked, self.retry_clicked),
            (self.details_button.clicked, self.details_clicked),
            (self.next_button.clicked, self.next_clicked),
        )

    def ui_setup(self) -> None:
        self.layout_main = QStackedLayout(self)

        self.layout_main.setContentsMargins(0, 0, 0, 0)
        self.layout_main.setStackingMode(QStackedLayout.StackingMode.StackAll)
        # as small as its cell, a window of its own as well: the controls
        # with no room are left out, see _fit_controls
        self.layout_main.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)

        self.control_widget = QWidget(self)
        self.control_widget.setMouseTracking(True)

        self.border_widget = OverlayBorder(parent=self)
        self.border_widget.hide()

        # its number and ring while the Video Parameters window is open, and
        # the mark of its picture changed
        self.cell_marks = OverlayCellMarks(parent=self)
        self.cell_marks.hide()

        # what stays with the controls out of sight
        self.trace_line = OverlayTraceLine(parent=self)
        self.trace_line.hide()
        self.status_marks = OverlayStatusMarks(parent=self)
        self.status_marks.hide()
        self.spinner = OverlaySpinner(parent=self)
        self.spinner.hide()

        # the bar of a Mini cell: on its bottom edge alone, placed as it's
        # resized, see resizeEvent
        self.seek_line = OverlaySeekLine(parent=self)
        self.seek_line.hide()

        self.layout_control = QVBoxLayout(self.control_widget)
        self.layout_control.setContentsMargins(
            CONTROL_MARGIN, CONTROL_MARGIN, CONTROL_MARGIN, CONTROL_MARGIN
        )

        self.drop_indicator = OverlayDropIndicator(opacity=DISC_OPACITY, parent=self)
        self.drop_indicator.hide()

        self.zoom_selection = OverlayZoomSelection(parent=self)
        self.zoom_hint = OverlayZoomHint(parent=self)

        self.layout_main.addWidget(self.control_widget)
        self.layout_main.addWidget(self.border_widget)
        self.layout_main.addWidget(self.cell_marks)
        self.layout_main.addWidget(self.trace_line)
        self.layout_main.addWidget(self.status_marks)
        self.layout_main.addWidget(self.spinner)
        self.layout_main.addWidget(self.drop_indicator)
        self.layout_main.addWidget(self.zoom_selection)
        self.layout_main.addWidget(self.zoom_hint)

        self.top_bar = QVBoxLayout()
        self.middle = QHBoxLayout()
        self.bottom_bar = QHBoxLayout()

        self.layout_control.addLayout(self.top_bar)
        self.layout_control.addLayout(self.middle, 1)
        self.layout_control.addLayout(self.bottom_bar)

        self.label_text = OverlayLabel(parent=self)
        self.exit_button = OverlayExitButton(parent=self)

        # which item of its list a cell plays, "3/12", for a cell with a
        # list: what its window is opened by
        self.list_place_button = OverlayListPlaceButton(parent=self)

        # in a Fixed Grid, its cell made bigger and smaller, a step at a
        # time or picked
        self.cell_smaller_button = OverlayCellSmallerButton(parent=self)
        self.cell_bigger_button = OverlayCellBiggerButton(parent=self)
        self.cell_size_button = OverlayCellSizeButton(parent=self)

        # in Free Tiles, its tile made as big as the room around it, or its
        # video's shape, or locked
        self.fill_space_button = OverlayFillSpaceButton(parent=self)
        self.fit_video_button = OverlayFitVideoButton(parent=self)
        self.lock_tile_button = OverlayLockTileButton(parent=self)

        # the Video Parameters window, for this video
        self.parameters_button = OverlayParametersButton(parent=self)

        self.title_bar = QHBoxLayout()
        self.title_bar.addWidget(self.list_place_button)
        self.title_bar.addWidget(self.label_text, 1)
        # the close button kept at the end with the name left out
        self.title_bar.addStretch()
        for button in self._cell_size_buttons():
            self.title_bar.addWidget(button)
        self.title_bar.addWidget(self.parameters_button)
        self.title_bar.addWidget(self.exit_button)

        self.label_info = OverlayShortLabel(parent=self)

        # the List window is open on the cell, and plays in it
        self.label_list_window = OverlayListWindowTag(parent=self)
        #: tag on a cell: the List window open now is this cell's list
        self.label_list_window.text = translate("Lists", "Current list")

        # the same marks, under the title with the controls shown
        self.label_cell_tag = OverlayCellTag(parent=self)

        self.info_bar = QHBoxLayout()
        self.info_bar.addWidget(self.label_list_window)
        self.info_bar.addWidget(self.label_cell_tag)
        self.info_bar.addWidget(self.label_info)
        self.info_bar.addStretch()

        self.top_bar.addLayout(self.title_bar)
        self.top_bar.addLayout(self.info_bar)

        self.right_bar = QVBoxLayout()

        self.middle.addStretch()
        self.middle.addLayout(self.right_bar)

        self.volume_bar = OverlayVolumeBar(parent=self)

        self.right_bar.addStretch()
        self.right_bar.addWidget(self.volume_bar, 1)

        self.play_pause_button = OverlayPlayPauseButton(parent=self)
        self.previous_file_button = OverlayPreviousButton(parent=self)
        self.next_file_button = OverlayNextButton(parent=self)
        self.label_progress = OverlayShortLabel(parent=self)
        self.progress_bar = OverlayProgressBar(parent=self)
        self.progress_bar_placeholder = QWidget(parent=self)
        self.volume_button = OverlayVolumeButton(parent=self)

        self.play_button = OverlayTextButton(
            text=translate("Overlay", "Play"), sign=draw_play, parent=self
        )
        self.stop_button = OverlayTextButton(
            text=translate("Overlay", "Stop"), sign=draw_stop, parent=self
        )
        self.retry_button = OverlayTextButton(
            text=translate("Overlay", "Try Again"), parent=self
        )
        self.details_button = OverlayTextButton(
            #: button on a cell that failed: shows what went wrong
            text=translate("Overlay", "Details"),
            parent=self,
        )
        self.next_button = OverlayTextButton(
            #: button on a cell that failed: plays the next video of its list
            text=translate("Overlay", "Next"),
            parent=self,
        )

        self.bottom_bar.addWidget(self.play_pause_button)
        self.bottom_bar.addWidget(self.previous_file_button)
        self.bottom_bar.addWidget(self.next_file_button)
        self.bottom_bar.addWidget(self.play_button)
        self.bottom_bar.addWidget(self.stop_button)
        self.bottom_bar.addWidget(self.retry_button)
        self.bottom_bar.addWidget(self.details_button)
        self.bottom_bar.addWidget(self.label_progress)
        self.bottom_bar.addWidget(self.progress_bar, 1)
        self.bottom_bar.addWidget(self.progress_bar_placeholder, 1)
        self.bottom_bar.addWidget(self.next_button)
        self.bottom_bar.addWidget(self.volume_button)

        # right above the bar, outside of the layout; under the rest, so that
        # in a short cell a notice under the title shows over it
        self.bookmark_markers = OverlayBookmarkMarkers(
            bar=self.progress_bar, parent=self.control_widget
        )
        self.bookmark_markers.lower()

        # the cell's offset in seeks synced by the time, right above the
        # time, outside of the layout too and as far under the rest
        self.offset_tag = OverlayOffsetTag(
            bar=self.progress_bar,
            time_label=self.label_progress,
            strip=self.bookmark_markers,
            parent=self.control_widget,
        )
        self.offset_tag.lower()

        self.floating_progress = OverlayShortLabelFloating(parent=self)

    def customEvent(self, event: QEvent) -> None:
        if event.type() == OVERLAY_ACTIVITY_EVENT:
            QGuiApplication.sendEvent(self.parent(), QEvent(OVERLAY_ACTIVITY_EVENT))

    def resizeEvent(self, event: QResizeEvent) -> None:
        self._layout = layout_for(self.width(), self.height(), self._layout)
        self.seek_line.setGeometry(
            0, self.height() - SEEK_LINE_BAND_PX, self.width(), SEEK_LINE_BAND_PX
        )

        self._sync_progress_label()
        self._sync_cell_size_buttons()
        self._fit_controls()

    @property
    def layout_shown(self) -> OverlayLayout:
        """Its layout for its cell's size."""

        return self._layout or OverlayLayout.FULL

    def paintEvent(self, event: QPaintEvent) -> None:
        self._paint_shadows(event.rect())

    def _paint_shadows(self, area: QRect) -> None:
        """The soft shadows round the boxes, under them, where they are.

        Painted by the overlay itself: a box's shadow falls past the box,
        where the box cannot paint. The boxes paint over this after.
        """

        painter = None
        reach = BOX_SHADOW_MARGIN

        for widget in self._shadow_casters():
            origin = widget.mapTo(self, QPoint(0, 0))
            bounds = QRect(origin, widget.size())

            if not bounds.adjusted(-reach, -reach, reach, reach).intersects(area):
                continue

            shadow = widget.shadow()

            if shadow is None:
                continue

            if painter is None:
                painter = QPainter(self)

            painter.setOpacity(self.shadow_opacity(widget))
            pixmap, at = shadow
            painter.drawPixmap(origin + at, pixmap)

    def shadow_opacity(self, widget: QWidget) -> float:
        """The controls' shadows faded with them; the rest, the active
        cell's border among them, as solid as what casts them, which stays
        up as the controls come and go."""

        if self.control_widget.isAncestorOf(widget):
            return self._controls_opacity

        return 1.0

    def _shadow_casters(self) -> list[OverlayWidget]:
        return [
            widget
            for widget in self.findChildren(OverlayWidget)
            if widget.casts_shadow and widget.isVisibleTo(self)
        ]

    def _track_shadow(self, widget: QObject | None, event: QEvent) -> None:
        """Paint again where a box's shadow was and where it is now: Qt
        paints again only where the box itself was and is."""

        if not isinstance(widget, OverlayWidget) or not widget.casts_shadow:
            return

        if event.type() not in SHADOW_EVENTS:
            return

        rects = [widget.geometry()]

        # both asked: PyQt may give an event as the object of an old one (#349)
        if event.type() == QEvent.Type.Move and isinstance(event, QMoveEvent):
            rects.append(QRect(event.oldPos(), widget.size()))
        elif event.type() == QEvent.Type.Resize and isinstance(event, QResizeEvent):
            rects.append(QRect(widget.pos(), event.oldSize()))

        parent = parent_of(widget)
        reach = BOX_SHADOW_MARGIN

        for rect in rects:
            if parent is not self:
                rect = QRect(parent.mapTo(self, rect.topLeft()), rect.size())

            self.update(rect.adjusted(-reach, -reach, reach, reach))

    def eventFilter(self, event_object: QObject | None, event: QEvent) -> bool:
        self._track_shadow(event_object, event)

        if event.type() == QEvent.Type.MouseButtonPress and self._is_control(
            event_object
        ):
            self.controls_pressed.emit()

        return super().eventFilter(event_object, event)

    def _is_control(self, widget: QObject | None) -> bool:
        """One of its boxes, to be pointed at and clicked: the bars' and
        their buttons, and Mini's line; not what it shows over the picture
        by itself (the border, the marks, the spinner)."""

        if widget is self.seek_line:
            return True

        return isinstance(widget, OverlayWidget) and self.control_widget.isAncestorOf(
            widget
        )

    def is_on_controls(self, pos: QPoint) -> bool:
        """Whether the point, on the screen, is on one of its controls in
        sight."""

        if not self.isVisible() or self.control_widget.isHidden():
            return False

        controls = [*self.control_widget.findChildren(OverlayWidget), self.seek_line]

        return any(
            widget.isVisible() and widget.rect().contains(widget.mapFromGlobal(pos))
            for widget in controls
            if self._is_control(widget)
        )

    @pyqtSlot(MILLISECONDS, MILLISECONDS)
    def set_position(self, position: int, length: int) -> None:
        position = max(0, position)
        _, last_length = self._last_position
        self._last_position = (position, length)

        # the bar is there or not by whether there is a length: told the
        # time several times a second, laid out again only as that changes
        if (length > 0) != (last_length > 0):
            self._sync_bottom_bar()
            self._sync_trace()

        if self._still_txt is not None:
            self.label_progress.text = self._still_txt
            return

        if length <= 0:
            position_txt = get_time_txt(position // 1000)

            self.label_progress.text = f"{position_txt}"

            return

        position_percent = position / length

        # moved on smoothly, by the tenth: see ShortTimeControl
        if is_short_video(length):
            position_txt = tenths_time_txt(position, length)
            length_txt = tenths_time_txt(length)
        else:
            position_txt = get_time_txt(position // 1000, length // 1000)
            length_txt = get_time_txt(length // 1000)

        self.floating_progress.length = length
        self.floating_progress.on_position(position)
        self.progress_bar.length = length
        self.bookmark_markers.set_length(length)
        self.label_progress.text = f"{position_txt} / {length_txt}"
        self.progress_bar.position = position_percent
        self.trace_line.set_fraction(position_percent)
        self.seek_line.set_fraction(position_percent)

    @pyqtSlot(object, bool)
    def set_still_txt(self, still_txt: str | None, is_pausable: bool) -> None:
        """What a still picture shows of its time left in place of the time:
        "Next in 4 s", "" for nothing, None for no still on show; and
        whether it can be paused or played (VideoBlock.is_pausable),
        Play/Pause left out where not."""

        if (still_txt, is_pausable) == (self._still_txt, self._is_still_pausable):
            return

        self._still_txt = still_txt
        self._is_still_pausable = is_pausable

        if still_txt is not None:
            self.label_progress.text = still_txt

        self._sync_bottom_bar()
        self._sync_trace()

    @pyqtSlot(str)
    def set_offset_tag(self, offset_txt: str) -> None:
        """The cell's offset, "" for none to show."""

        self.offset_tag.text = offset_txt
        self._sync_trace()

    @pyqtSlot(float)
    def set_loop_start(self, position: float) -> None:
        self.progress_bar.loop_start = position
        self._sync_trace()

    @pyqtSlot(float)
    def set_loop_end(self, position: float) -> None:
        self.progress_bar.loop_end = position
        self._sync_trace()

    @pyqtSlot(tuple)
    def set_seek_marks(self, marks: tuple[SeekMark, ...]) -> None:
        self.progress_bar.marks = marks
        self.floating_progress.marks = marks
        self.bookmark_markers.set_marks(marks)

    @pyqtSlot(str)
    def set_label(self, label: str) -> None:
        self.label_text.label = label

    @pyqtSlot(str)
    def set_list_place(self, place_txt: str) -> None:
        """Which item of its list the cell plays; nothing, where it has none."""

        if place_txt:
            self.list_place_button.text = place_txt

        self._set_wanted((self.list_place_button, bool(place_txt)))
        self._sync_trace()

    def set_cell_size_controls(
        self,
        is_shown: bool,
        has_picker: bool,
        has_tile_buttons: bool = False,
        has_fill_buttons: bool = True,
    ) -> None:
        """The buttons that make the cell bigger and smaller, and the one
        that picks its size, in a Fixed Grid; or those that make the tile as
        big as the room around it, and its video's shape, and lock it, in
        Free Tiles; or, in Mosaic (not has_fill_buttons), only the one that
        locks it."""

        self._cell_size_wanted = is_shown
        self._cell_size_picker_wanted = has_picker
        self._tile_buttons_wanted = has_tile_buttons
        self._fill_buttons_wanted = has_fill_buttons
        self._sync_cell_size_buttons()

    def has_cell_size_buttons(self) -> bool:
        return self._cell_size_wanted and self.cell_bigger_button.isVisibleTo(self)

    def set_cell_steps(self, can_grow: bool, can_shrink: bool) -> None:
        """Whether there is room for the cell a step bigger, and smaller."""

        self.cell_bigger_button.is_available = can_grow
        self.cell_smaller_button.is_available = can_shrink

    def has_tile_buttons(self) -> bool:
        return self._tile_buttons_wanted and self.lock_tile_button.isVisibleTo(self)

    def set_tile_states(self, can_fill: bool, can_fit: bool, is_locked: bool) -> None:
        """Whether the tile has room around it to fill; whether it can be
        made its video's shape; whether it is locked."""

        self.fill_space_button.is_available = can_fill
        self.fit_video_button.is_available = can_fit
        self.lock_tile_button.is_down = is_locked

    def _cell_size_buttons(self) -> tuple[OverlayButton, ...]:
        # those that size the cell, or the tile, in the same place
        return (
            self.cell_smaller_button,
            self.cell_bigger_button,
            self.cell_size_button,
            *self._tile_buttons(),
        )

    def _tile_buttons(self) -> tuple[OverlayButton, ...]:
        return (*self._fill_buttons(), self.lock_tile_button)

    def _fill_buttons(self) -> tuple[OverlayButton, ...]:
        return (self.fill_space_button, self.fit_video_button)

    def _sync_cell_size_buttons(self) -> None:
        """In the title row, before the close button; in a narrower cell,
        under it, at the end of the row there."""

        is_in_title = self.width() >= CELL_SIZE_MIN_WIDTH

        if is_in_title != self._is_cell_size_in_title:
            self._is_cell_size_in_title = is_in_title
            for button in self._cell_size_buttons():
                self.title_bar.removeWidget(button)
                self.info_bar.removeWidget(button)
            if is_in_title:
                # before the parameters and close buttons
                at = self.title_bar.indexOf(self.parameters_button)
                for offset, button in enumerate(self._cell_size_buttons()):
                    self.title_bar.insertWidget(at + offset, button)
            else:
                for button in self._cell_size_buttons():
                    self.info_bar.addWidget(button)

        self._set_wanted(
            (self.cell_smaller_button, self._cell_size_wanted),
            (self.cell_bigger_button, self._cell_size_wanted),
            (
                self.cell_size_button,
                self._cell_size_wanted and self._cell_size_picker_wanted,
            ),
            *(
                (button, self._tile_buttons_wanted and self._fill_buttons_wanted)
                for button in self._fill_buttons()
            ),
            (self.lock_tile_button, self._tile_buttons_wanted),
        )

        for button in self._cell_size_buttons():
            # the grid laid out again: lit or not, where the pointer is now
            button.update()

    def set_cell_size_picking(self, is_picking: bool) -> None:
        """The picker of the cell's size is open, from its button."""

        self.cell_size_button.is_down = is_picking

    def _cell_size_clicked(self) -> None:
        button = self.cell_size_button
        self.cell_size_clicked.emit(
            QRect(button.mapToGlobal(QPoint(0, 0)), button.size())
        )

    def set_list_window_shown(self, is_shown: bool) -> None:
        """Said under the title while the List window plays in the cell."""

        self._set_wanted((self.label_list_window, is_shown))

    def set_cell_marks(
        self, number: int | None, is_picked: bool, is_pointed: bool, is_changed: bool
    ) -> None:
        """See OverlayCellMarks."""

        marks = self.cell_marks
        if (number, is_picked, is_pointed, is_changed) == (
            marks.number,
            marks.is_picked,
            marks.is_pointed,
            marks.is_changed,
        ):
            return

        self.cell_marks.set_marks(number, is_picked, is_pointed, is_changed)
        self.label_cell_tag.set_marks(number, is_changed)
        self._set_wanted((self.label_cell_tag, self.label_cell_tag.has_marks()))

    def _sync_cell_marks(self) -> None:
        """The number and the mark in the corners, where the tag under the
        title is out of sight; and the marks shown where there are any."""

        is_tag_shown = self.control_widget.isVisibleTo(
            self
        ) and self.label_cell_tag.isVisibleTo(self)
        self.cell_marks.set_badges_shown(not is_tag_shown)
        self.cell_marks.setVisible(self.cell_marks.has_marks())

    @pyqtSlot(str)
    def set_color(self, color: str) -> None:
        for widget in self.findChildren(OverlayWidget):
            widget.color = color

    @pyqtSlot(str)
    def set_info_label(self, info_text: str) -> None:
        # the same again (a held cell's "Ended", at every tick of the others):
        # only kept up longer, the controls as they are
        if info_text != self.label_info.text or not self._wanted.get(self.label_info):
            self.label_info.text = info_text
            self._set_wanted((self.label_info, True))
        self.label_info_hide_timer.start(1000 * 2)

    def _hide_info_label(self) -> None:
        self._set_wanted((self.label_info, False))

    @pyqtSlot()
    def set_is_in_progress(self) -> None:
        self.play_pause_button.is_in_progress = True

    @pyqtSlot(bool)
    def set_is_paused(self, is_paused: bool) -> None:
        self.play_pause_button.is_off = not is_paused
        self._sync_trace()

    def set_rate(self, rate: float) -> None:
        self._rate = rate
        self._sync_trace()

    def set_is_live(self, is_live: bool) -> None:
        self._is_live = is_live
        self._sync_trace()

    @property
    def mode(self) -> OverlayMode:
        return self._mode

    def set_mode(self, mode: OverlayMode) -> None:
        # told again on every move of the mouse over the cell
        if mode is self._mode:
            return

        self._mode = mode
        self._is_held_slow = False

        if mode is OverlayMode.HELD:
            self._start_over()

        self._sync_bottom_bar()
        self._sync_trace()

    def _start_over(self) -> None:
        """Another video on its way: the time and the length of the one
        before are not its own."""

        self.progress_bar.position = 0
        self.progress_bar.length = 0
        self.trace_line.set_fraction(0)
        self.seek_line.set_fraction(0)
        self.set_position(0, 0)

    def set_can_step(self, can_step: bool) -> None:
        """Whether Previous and Next have anything to go to."""

        if can_step == self._can_step:
            return

        self._can_step = can_step
        # shown over a video only; read again as it shows one
        if self._is_over_video():
            self._sync_bottom_bar()

    def _map_parts(self) -> None:
        # which part of it each widget the playlist may leave out is
        widgets = {
            OverlayPart.TITLE: (self.label_text,),
            OverlayPart.LIST_PLACE: (self.list_place_button,),
            OverlayPart.SIZE: self._cell_size_buttons(),
            OverlayPart.PARAMETERS: (self.parameters_button,),
            OverlayPart.CLOSE: (self.exit_button,),
            OverlayPart.PLAY_PAUSE: (self.play_pause_button,),
            OverlayPart.PREVIOUS_NEXT: (
                self.previous_file_button,
                self.next_file_button,
            ),
            OverlayPart.TIME: (self.label_progress,),
            OverlayPart.SEEK_BAR: (self.progress_bar,),
            OverlayPart.VOLUME: (self.volume_button, self.volume_bar),
        }
        self._part_of = {
            widget: part
            for part, part_widgets in widgets.items()
            for widget in part_widgets
        }

    def _is_over_video(self) -> bool:
        return self._mode in {OverlayMode.VIDEO, OverlayMode.HELD}

    def _is_part_left_out(self, widget: QWidget) -> bool:
        """Over a video, a part the playlist leaves out; what it has to say
        for a moment under where the title is still said."""

        part = self._part_of.get(widget)

        return part is not None and part not in self._parts and self._is_over_video()

    def _layout_left_out(self) -> frozenset[QWidget]:
        """Over a video, what its layout has no room for."""

        layout = self.layout_shown

        if layout is OverlayLayout.FULL or not self._is_over_video():
            return frozenset()

        if layout is OverlayLayout.MINI:
            # play, previous and next, close, the line for the bar
            kept = {
                self.play_pause_button,
                self.previous_file_button,
                self.next_file_button,
                self.exit_button,
            }
            return frozenset(self._fitted_controls()) - kept

        left_out = set(self._cell_size_buttons())

        if layout is OverlayLayout.STRIP:
            left_out |= {
                self.list_place_button,
                self.volume_button,
                self.volume_bar,
            }

        return frozenset(left_out)

    def _has_bar_part(self) -> bool:
        return self.progress_bar.isEnabled() and OverlayPart.SEEK_BAR in self._parts

    def set_error_actions(
        self, has_details: bool, can_go_next: bool, is_going_back: bool = False
    ) -> None:
        """What a failed cell offers past trying again."""

        actions = (has_details, can_go_next, is_going_back)
        shown = (self._has_error_details, self._can_go_next, self._is_going_back)

        if actions == shown:
            return

        self._has_error_details = has_details
        self._can_go_next = can_go_next
        self._is_going_back = is_going_back

        if is_going_back:
            #: button on a cell that failed: plays the previous video of its list
            self.next_button.text = translate("Overlay", "Previous")
        else:
            #: button on a cell that failed: plays the next video of its list
            self.next_button.text = translate("Overlay", "Next")

        self._sync_bottom_bar()

    def set_is_on_chrome(self, is_on_chrome: bool) -> None:
        """Over a cell with no picture, its controls drawn as the app's own
        boxes, and the frame itself telling the active cell rather than a
        border of its own."""

        if self._is_on_chrome == is_on_chrome:
            return

        self._is_on_chrome = is_on_chrome

        for widget in self.findChildren(OverlayWidget):
            widget.set_on_chrome(is_on_chrome)

        self._sync_trace()
        self.update()

    @pyqtSlot(bool)
    def set_is_muted(self, is_muted: bool) -> None:
        self.volume_button.is_off = is_muted
        self._sync_volume_chrome()
        self._sync_trace()

    @pyqtSlot(float, float)
    def set_volume_position(self, volume: float, maximum: float) -> None:
        self.volume_bar.set_volume(volume, maximum)
        self._volume = volume
        self._sync_trace()

    def set_mark_state(self, zoom: float, has_effects: bool) -> None:
        """What the marks tell of the video that nothing else here shows:
        how far it is zoomed, and whether its picture or sound is changed."""

        if (zoom, has_effects) == (self._zoom, self._has_effects):
            return

        self._zoom = zoom
        self._has_effects = has_effects
        self._sync_trace()

    @pyqtSlot()
    def exit(self) -> None:
        self.exit_clicked.emit()

    @pyqtSlot()
    def play_pause(self) -> None:
        self.play_pause_clicked.emit()

    @pyqtSlot()
    def mute_unmute(self) -> None:
        self.mute_unmute_clicked.emit()

    @pyqtSlot(float)
    def emit_position(self, position: float) -> None:
        self.set_vid_pos.emit(position)

    @pyqtSlot(float)
    def emit_volume_position(self, volume: float) -> None:
        self.set_volume.emit(volume)

    @pyqtSlot(bool)
    def set_is_active(self, is_active: bool) -> None:
        self._is_active = is_active
        self._sync_trace()
        self.update()

    def set_is_chrome_visible(self, visible: bool) -> None:
        self._is_chrome_visible = visible
        self._fit_controls()
        self._sync_border()
        self._sync_spinner()
        self._sync_bottom_bar()
        self.update()

    def apply_rules(self, rules: OverlayRules) -> None:
        """The playlist's overlay settings: whether the line and the marks
        stay with the controls gone, which marks, and how much of the picture
        the boxes' fill hides (Opacity). What is written and drawn on the
        boxes stays solid."""

        alpha = rules.opacity / 100
        for widget in self.findChildren(OverlayWidget):
            if widget.has_box_fill:
                widget.set_fill_alpha(alpha)

        self._is_line_wanted = rules.is_line
        self._is_marks_wanted = rules.is_marks
        self._mark_kinds = rules.mark_kinds
        self._sync_trace()

        if rules.parts != self._parts:
            self._parts = rules.parts
            # the time may take the bar's place
            self._sync_progress_label()

    def set_is_trace(self, is_trace: bool) -> None:
        """Shown with only what stays of it, its controls out of sight
        (see OverlayControl.put_away)."""

        if is_trace != self._is_trace:
            self._is_trace = is_trace
            self._sync_trace()

    def set_is_waiting(self, is_waiting: bool) -> None:
        """Its video waiting for more of it, or for a seek to land: the
        spinner, with the controls or without."""

        if is_waiting != self._is_waiting:
            self._is_waiting = is_waiting
            self._sync_trace()

    def set_held_is_slow(self) -> None:
        """Held for the next video a while: the spinner, as for a video
        waiting, until the next one is there."""

        if self._mode is OverlayMode.HELD and not self._is_held_slow:
            self._is_held_slow = True
            self._sync_trace()

    def has_trace(self) -> bool:
        """Whether it has anything to show with its controls out of
        sight, but the marks the cell has of its own (CellMarks)."""

        return self._has_trace

    def _is_line_shown_alone(self) -> bool:
        _, length = self._last_position

        return bool(
            self._is_line_wanted
            and self._mode is OverlayMode.VIDEO
            and length > 0
            and self._still_txt is None
        )

    def _is_border_wanted(self) -> bool:
        # over a cell with no picture its frame says it is the active one
        return self._is_active and not self._is_on_chrome

    def _status_marks(self) -> tuple[StatusMark, ...]:
        """What is unusual about the video: what it shows, in order."""

        if self._mode is not OverlayMode.VIDEO:
            return ()

        kinds = self._mark_kinds
        marks = []

        is_pausable = self._still_txt is None or self._is_still_pausable
        if (
            OverlayMark.PAUSED in kinds
            and is_pausable
            and not self.play_pause_button.is_off
        ):
            marks.append(StatusMark(draw=draw_pause))

        # louder than 100% said where it is heard, in place of sound on alone
        is_heard = self._volume_button_wanted and not self.volume_button.is_off
        is_loud = is_heard and round(self._volume, 2) > 1
        if is_loud and OverlayMark.LOUD in kinds:
            percent = f"{round(self._volume * 100)}%"
            marks.append(StatusMark(draw=draw_volume_on, text=percent))
        elif is_heard and OverlayMark.SOUND_ON in kinds:
            marks.append(StatusMark(draw=draw_volume_on))

        if self._is_live and OverlayMark.LIVE in kinds:
            #: tag on a cell: the video is a live stream
            marks.append(StatusMark(text=translate("Overlay", "Live")))

        if self._rate != 1 and not self._is_live and OverlayMark.SPEED in kinds:
            marks.append(StatusMark(text=f"{self._rate:g}x"))

        zoom = round(self._zoom, 2)
        if zoom != 1 and OverlayMark.ZOOMED in kinds:
            #: tag on a cell: its picture zoomed, FACTOR as "2x"
            text = translate("Overlay", "Zoom {FACTOR}").format(FACTOR=f"{zoom:g}x")
            marks.append(StatusMark(text=text))

        offset = self.offset_tag.text
        if offset and OverlayMark.SYNC_OFFSET in kinds:
            marks.append(StatusMark(draw=draw_offset_mark, text=offset))

        bar = self.progress_bar
        is_looped = bar.loop_start > 0 or bar.loop_end < 100
        if is_looped and OverlayMark.LOOP in kinds:
            #: tag on a cell: it plays a part of the video over and over
            marks.append(StatusMark(text=translate("Overlay", "Loop")))

        if self._has_effects and OverlayMark.EFFECTS in kinds:
            marks.append(StatusMark(draw=draw_effects_mark))

        if self._wanted.get(self.list_place_button) and (
            OverlayMark.LIST_PLACE in kinds
        ):
            marks.append(StatusMark(text=self.list_place_button.text))

        return tuple(marks)

    def _sync_trace(self) -> None:
        """What stays of it as it is now; and the cell told, where
        whether there is any of it changed."""

        marks = self._status_marks() if self._is_marks_wanted else ()
        is_line = self._is_line_shown_alone()

        self.status_marks.set_marks(marks)
        self.status_marks.setVisible(self._is_trace and bool(marks))
        self.trace_line.setVisible(self._is_trace and is_line)
        self._sync_border()
        self._sync_spinner()

        has_trace = (
            is_line
            or bool(marks)
            or self._is_border_wanted()
            or self._is_spinner_wanted()
        )
        if has_trace != self._has_trace:
            self._has_trace = has_trace
            self.trace_changed.emit()

    def _sync_seek_line(self) -> None:
        """In Mini, the line in place of the bar the cell would show."""

        is_shown = (
            self.layout_shown is OverlayLayout.MINI
            and not self.control_widget.isHidden()
            and self._wanted.get(self.progress_bar, True)
            and self._has_bar_part()
        )
        self.seek_line.setVisible(is_shown)
        if is_shown:
            self.seek_line.raise_()

    def _is_spinner_wanted(self) -> bool:
        if self._mode is OverlayMode.HELD:
            return self._is_held_slow

        return self._is_waiting and self._mode is OverlayMode.VIDEO

    def _sync_spinner(self) -> None:
        is_shown = self._is_spinner_wanted() and (
            self._is_chrome_visible or self._is_trace
        )
        self.spinner.setVisible(is_shown)

    def _sync_border(self) -> None:
        is_shown = self._is_border_wanted() and (
            self._is_chrome_visible or self._is_trace
        )
        self.border_widget.setVisible(is_shown)

        # what stays, inside it
        inset = self.border_widget.border_width if is_shown else 0
        self.trace_line.set_inset(inset)
        self.seek_line.set_inset(inset)
        self.status_marks.set_inset(inset)

    def _sync_bottom_bar(self) -> None:
        mode = self._mode
        is_video = mode is OverlayMode.VIDEO
        # held for the next one, its buttons where they were over the one
        # before, to go on again; the bar's place kept empty
        is_over_video = self._is_over_video()

        _, length = self._last_position
        has_bar = is_video and length > 0

        self.progress_bar.setEnabled(length > 0)

        is_error = mode is OverlayMode.ERROR
        has_steps = is_over_video and self._can_step

        # nothing to play or pause yet: in its place, before Previous and
        # Next, dim
        self.play_pause_button.is_available = mode is not OverlayMode.HELD
        self._wanted.update(
            (
                (
                    self.play_pause_button,
                    is_over_video
                    and (self._still_txt is None or self._is_still_pausable),
                ),
                (self.previous_file_button, has_steps),
                (self.next_file_button, has_steps),
                (self.progress_bar, has_bar),
                (self.play_button, mode is OverlayMode.STOPPED),
                (self.stop_button, mode is OverlayMode.LOADING),
                (self.retry_button, is_error),
                (self.details_button, is_error and self._has_error_details),
                (self.next_button, is_error and self._can_go_next),
            )
        )

        self._sync_volume_chrome()
        self._sync_progress_label()

    def _sync_progress_label(self) -> None:
        too_narrow_to_fit = 250
        # a Strip has room for the time only in place of the bar
        is_wide = self.width() > too_narrow_to_fit and self.layout_shown in {
            OverlayLayout.COMPACT,
            OverlayLayout.FULL,
        }
        if self._still_txt is not None:
            is_wanted = self._mode is OverlayMode.VIDEO and bool(self._still_txt)
        else:
            # in its place, where the bar is not there
            has_no_bar = not self._has_bar_part()
            is_wanted = self._mode is OverlayMode.VIDEO and (is_wide or has_no_bar)

        self._set_wanted((self.label_progress, is_wanted))

    @pyqtSlot(bool)
    def set_volume_button_visible(self, is_visible: bool) -> None:
        self._volume_button_wanted = is_visible
        self._sync_volume_chrome()
        self._sync_trace()

    def _sync_volume_chrome(self) -> None:
        # gone while the next is on its way, as the bar: at the end of the
        # row, nothing beside it moving
        is_wanted = self._mode is OverlayMode.VIDEO and self._volume_button_wanted
        self._set_wanted(
            (self.volume_button, is_wanted),
            (self.volume_bar, is_wanted and not self.volume_button.is_off),
        )

    def _set_wanted(self, *wanted: tuple[QWidget, bool]) -> None:
        self._wanted.update(wanted)
        self._fit_controls()

    def _is_shown(self, widget: QWidget, left_out: set[object]) -> bool:
        return (
            self._wanted.get(widget, True)
            and widget not in left_out
            and not self._is_part_left_out(widget)
        )

    def _fit_controls(self) -> None:
        """The controls the cell has room for, at its size: in a small
        one, the least needed are left out, a few at a time as it gets
        smaller, its close and play buttons kept to the last, in one row
        in a cell too short for two. In one too small even for those,
        only its frame is shown."""

        room = self.size()
        # the controls left out, by the layout and then for room, and the
        # title row itself, for one row
        left_out: set[object] = set(self._layout_left_out())
        narrower = iter(self._left_out_of_narrower())
        shorter = iter(self._left_out_of_shorter())

        while True:
            needed = self._controls_size(left_out)
            if needed.width() > room.width():
                group = next(narrower, None)
            elif needed.height() > room.height():
                group = next(shorter, None)
            else:
                break

            if group is None:
                break

            left_out.update(group)

        is_fitting = needed.width() <= room.width() and needed.height() <= room.height()

        self._place_exit_button(self.title_bar in left_out)

        for widget in self._fitted_controls():
            widget.setVisible(self._is_shown(widget, left_out))
        self._sync_notice()
        self.progress_bar_placeholder.setVisible(self.progress_bar.isHidden())
        self.control_widget.setVisible(self._is_chrome_visible and is_fitting)
        self._sync_seek_line()

        if self.progress_bar.isHidden() or self.control_widget.isHidden():
            self.floating_progress.hide()

        self._sync_cell_marks()

    def _sync_notice(self) -> None:
        """A notice with no room for its own row said in the title box."""

        is_lost = self._wanted.get(self.label_info, False) and (
            self.label_info.isHidden()
        )
        self.label_text.set_notice(self.label_info.text if is_lost else "")

    def _left_out_of_narrower(self) -> list[tuple[object, ...]]:
        """What goes as the cell gets narrower, the first first."""

        return [
            (self.label_progress,),
            self._cell_size_buttons(),
            (self.parameters_button,),
            (self.previous_file_button, self.next_file_button),
            (self.list_place_button,),
            (self.volume_button, self.volume_bar),
            (self.details_button,),
            (self.next_button,),
            self._info_row(),
            (self.progress_bar,),
            (self.label_text,),
        ]

    def _left_out_of_shorter(self) -> list[tuple[object, ...]]:
        """What goes as the cell gets shorter, the first first."""

        # last, the title row: its close button goes to the end of the
        # bottom row, the rest is left out
        cell_size = self._cell_size_buttons() if self._is_cell_size_in_title else ()
        title_row = (
            self.title_bar,
            self.list_place_button,
            self.label_text,
            *cell_size,
            self.parameters_button,
        )

        return [(self.volume_bar,), self._info_row(), title_row]

    def _place_exit_button(self, is_in_bottom_row: bool) -> None:
        row = self.bottom_bar if is_in_bottom_row else self.title_bar
        if row.indexOf(self.exit_button) >= 0:
            return

        self.title_bar.removeWidget(self.exit_button)
        self.bottom_bar.removeWidget(self.exit_button)
        row.addWidget(self.exit_button)

    def _info_row(self) -> tuple[QWidget, ...]:
        cell_size = () if self._is_cell_size_in_title else self._cell_size_buttons()
        return (
            self.label_list_window,
            self.label_cell_tag,
            self.label_info,
            *cell_size,
        )

    def _title_row(self) -> tuple[QWidget, ...]:
        cell_size = self._cell_size_buttons() if self._is_cell_size_in_title else ()
        return (
            self.list_place_button,
            self.label_text,
            *cell_size,
            self.parameters_button,
            self.exit_button,
        )

    def _bottom_row(self) -> tuple[QWidget, ...]:
        return (
            self.play_pause_button,
            self.previous_file_button,
            self.next_file_button,
            self.play_button,
            self.stop_button,
            self.retry_button,
            self.details_button,
            self.label_progress,
            self.progress_bar,
            self.next_button,
            self.volume_button,
        )

    def _fitted_controls(self) -> tuple[QWidget, ...]:
        return (
            *self._title_row(),
            *self._info_row(),
            self.volume_bar,
            *self._bottom_row(),
        )

    def _controls_size(self, left_out: set[object]) -> QSize:
        """How big the cell has to be for its controls, but those left out,
        as its layouts would lay them out."""

        def least(widget: QWidget) -> QSize:
            size = QLayout.closestAcceptableSize(widget, QSize(0, 0))
            if widget is self.label_text:
                size.setWidth(TITLE_MIN_WIDTH)
            if widget is self.progress_bar:
                size.setWidth(PROGRESS_BAR_MIN_WIDTH)
            if widget is self.volume_bar:
                size.setHeight(VOLUME_BAR_MIN_HEIGHT)
            return size

        def row(layout: QLayout, widgets: Iterable[QWidget]) -> QSize:
            sizes = [least(w) for w in widgets if self._is_shown(w, left_out)]
            if not sizes:
                return QSize()
            width = sum(size.width() for size in sizes)
            width += layout.spacing() * (len(sizes) - 1)
            return QSize(width, max(size.height() for size in sizes))

        def column(layout: QLayout, rows: Iterable[QSize]) -> QSize:
            rows = [size for size in rows if size.isValid()]
            if not rows:
                return QSize()
            height = sum(size.height() for size in rows)
            height += layout.spacing() * (len(rows) - 1)
            return QSize(max(size.width() for size in rows), height)

        is_one_row = self.title_bar in left_out
        title_row = () if is_one_row else self._title_row()
        exit_button = (self.exit_button,) if is_one_row else ()

        top = column(
            self.top_bar,
            (
                row(self.title_bar, title_row),
                row(self.info_bar, self._info_row()),
            ),
        )
        middle = row(self.right_bar, (self.volume_bar,))
        # the bar or, with none, the room kept in its place, a gap apart
        is_bar_shown = self._is_shown(self.progress_bar, left_out)
        filler = () if is_bar_shown else (self.progress_bar_placeholder,)
        bottom = row(self.bottom_bar, (*self._bottom_row(), *filler, *exit_button))
        needed = column(self.layout_control, (top, middle, bottom))

        margins = self.layout_control.contentsMargins()
        return QSize(
            needed.width() + margins.left() + margins.right(),
            needed.height() + margins.top() + margins.bottom(),
        )

    @property
    def is_fading_out(self) -> bool:
        return self._fade_done is not None

    def fade_in(self, is_from_nothing: bool) -> None:
        """The controls faded in: from nothing, just shown; or from where
        a fade out got to."""

        self._fade_done = None

        start = 0.0 if is_from_nothing else self._controls_opacity
        self._run_fade(start, 1.0, FADE_IN_MS * (1 - start))

    def fade_out(self, then: Callable[[], object]) -> None:
        """The controls faded out, and then done once they are gone:
        hidden, or kept up with what stays (see OverlayControl.hide)."""

        self._fade_done = then

        start = self._controls_opacity
        self._run_fade(start, 0.0, FADE_OUT_MS * start)

    def stop_fade(self) -> None:
        """The controls as they are to be shown, at once; nothing left to
        do for a fade out."""

        self._fade_done = None
        self._fade.stop()
        self._set_controls_opacity(1.0)

    def _run_fade(self, start: float, end: float, duration_ms: float) -> None:
        self._fade.stop()

        if duration_ms < 1:
            self._set_controls_opacity(end)
            self._fade_finished()
            return

        self._fade.setStartValue(float(start))
        self._fade.setEndValue(float(end))
        self._fade.setDuration(round(duration_ms))
        self._fade.start()

    def _fade_finished(self) -> None:
        then, self._fade_done = self._fade_done, None

        if then is not None:
            then()

    def _set_controls_opacity(self, opacity: float) -> None:
        """Painted through an effect only while they fade: it draws them
        into a picture of their own first, every time."""

        if opacity == self._controls_opacity:
            return

        self._controls_opacity = opacity

        if opacity >= 1:
            if self.control_widget.graphicsEffect() is not None:
                self.control_widget.setGraphicsEffect(None)
        else:
            effect = self.control_widget.graphicsEffect()
            if not isinstance(effect, QGraphicsOpacityEffect):
                effect = QGraphicsOpacityEffect(self.control_widget)
                self.control_widget.setGraphicsEffect(effect)
            effect.setOpacity(opacity)

        # the shadows round the boxes, which it paints itself
        self.update()

    def lay_out_now(self) -> None:
        """Its controls where they go now, rather than once the event loop
        comes round, for it to be painted at once as it is now."""

        self.layout_main.activate()
        self.layout_control.activate()

    def set_drop_indicator(self, indicator: DropIndicator) -> None:
        self.drop_indicator.set_indicator(indicator)
        if indicator != DropIndicator.NONE:
            self.drop_indicator.raise_()
        self.update()

    @property
    def is_shown(self) -> bool:
        return self.isVisible()

    def set_out_of_sight(self, is_out: bool) -> None:
        """Out of sight while a tile, or a line between cells, is dragged:
        hidden. Back in sight, it is for its cell to show it again."""

        if is_out:
            self.hide()

    def set_covered(self, covered: QRegion) -> None:
        """The part of its cell another cell in front covers (in Free
        Tiles), in its own pixels: nothing for an overlay that is its
        cell's, which goes behind with it; see OverlayBlockFloating."""

    def set_zoom_selection(self, selection: QRect | None) -> None:
        """Outline the part of the picture being selected to zoom to."""

        self.zoom_selection.set_selection(selection)

    def set_zoom_hint(self, is_shown: bool) -> None:
        """Say how to select a part of the picture to zoom to, or not."""

        self.zoom_hint.set_shown(is_shown)

    def is_control_at(self, global_pos: QPoint) -> bool:
        """Whether a press there is one of the overlay's own controls':
        a button, a bar or a bookmark's marker, which act on it themselves.

        Looked for here rather than with QApplication.widgetAt, which never
        looks inside a window of the cell's own, as OverlayBlockChild is.
        """

        if not self.isVisible():
            return False

        pos = self.mapFromGlobal(global_pos)
        widget = self.childAt(pos)

        if isinstance(widget, OverlayBookmarkMarkers):
            return widget.is_marker_at(widget.mapFrom(self, pos).x())

        return isinstance(widget, (OverlayButton, OverlayBar))


class OverlayBlockChild(OverlayBlock):
    """The overlay over a hardware video, as a child window of the cell.

    Nothing a cell paints shows over a hardware video. VLC presents into
    native windows of its own inside the cell's, and Qt paints the widgets
    of a window into one opaque image that it copies into each native
    window there is, so an overlay drawn into it covers the video, or is
    covered by it. What shows over the video is a window stacked above
    VLC's with alpha of its own: layered. Up to Windows 7 only a top-level
    window can be layered, hence OverlayBlockFloating, kept over the cell
    by hand. From Windows 8 a child window can be layered as well, so this
    one is inside the cell's: it moves, clips and hides with the cell by
    itself, and stays over the video by being stacked above it (see
    OpeningControl.ensure_driver).
    """

    def __init__(self, parent: QWidget) -> None:
        # before Qt first draws one, which would put it outside its cell on
        # a scaled screen that doesn't start at 0; and the cells, native
        # windows from now on, scaled once on a screen of another scale.
        # On the real Windows only: both call into its libraries
        if sys.platform == "win32":
            from gridplayer.utils.system.win32_child_dpi import scale_children_once
            from gridplayer.utils.system.win32_layered_child import (
                keep_layered_children_in_place,
            )

            keep_layered_children_in_place()
            scale_children_once()

        super().__init__(parent)

        # frameless with alpha is what Qt draws with UpdateLayeredWindow
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.NoDropShadowWindowHint
        )

        parent.winId()
        self.winId()
        window_of(self).setParent(parent.windowHandle())

    def event(self, event: QEvent) -> bool:
        # A window of its own, the mouse events nothing on it takes stop here
        # rather than going on to the cell. Drags never come: Qt takes them
        # only at the top-level window, the player.
        if event.type() in PROPAGATED_EVENTS:
            QApplication.sendEvent(self.parent(), event)

        return super().event(event)


class OverlayBlockFloating(OverlayBlock):
    # a window over every video: shown not where cells in front of its own
    # cover it (see set_covered)
    _covered = QRegion()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)

        # see-through while a tile is dragged, and how see-through it was
        # before; and whether it was hidden meanwhile (see set_out_of_sight)
        self._sight_opacity: float | None = None
        self._is_hidden_meanwhile = False

        self.ensure_black_text()

        self.init_flags()

        parent_of(self).window().installEventFilter(self)

    @property
    def is_shown(self) -> bool:
        return self.isVisible() and self._sight_opacity is None

    def set_out_of_sight(self, is_out: bool) -> None:
        """A window of its own, it may have the press the drag began with:
        hidden while the button is held, on Xwayland the desktop lets go of
        the button there, and the drag ends at once; on macOS the rest of
        the drag and its release go on to the hidden window, which Qt drops,
        and the drag stays, the tile still. So it is see-through till the
        drag is over, where a compositor draws it so (macOS always); with
        none, the X server keeps the press, and it is hidden. On Windows,
        hidden too: the player window's grab of the mouse keeps the drag."""

        if is_out:
            is_kept = env.IS_MACOS or (env.IS_LINUX and is_compositor_running())
            if not self.isVisible() or not is_kept:
                self.hide()
            elif self._sight_opacity is None:
                self._sight_opacity = self.windowOpacity()
                self.setWindowOpacity(0)
            return

        if self._sight_opacity is None:
            return
        opacity, self._sight_opacity = self._sight_opacity, None
        # hidden before it can be seen again, not a frame after
        if self._is_hidden_meanwhile:
            self._is_hidden_meanwhile = False
            self.hide()
        self.setWindowOpacity(opacity)

    def hide(self) -> None:
        if self._sight_opacity is not None:
            # not while the drag goes on: once it is over
            self._is_hidden_meanwhile = True
            return
        super().hide()

    def show(self) -> None:
        self._is_hidden_meanwhile = False
        super().show()

    def showEvent(self, event: QShowEvent) -> None:
        # macOS: hidden at once, not with AppKit's fade, which holds the
        # GUI thread some 30 ms a window: half a second as 16 cells' go
        without_window_animation(self)
        super().showEvent(event)

    def set_covered(self, covered: QRegion) -> None:
        if covered == self._covered:
            return

        self._covered = covered
        self._apply_covered_mask()

    def _apply_covered_mask(self) -> None:
        if self._covered.isEmpty():
            self.clearMask()
        else:
            self.setMask(QRegion(self.rect()).subtracted(self._covered))

    def ensure_black_text(self) -> None:
        """Some window managers make text look gray when window is out of focus"""

        pal = self.palette()
        col = pal.color(QPalette.ColorGroup.Active, QPalette.ColorRole.ButtonText)
        pal.setColor(QPalette.ColorGroup.Inactive, QPalette.ColorRole.Text, col)
        self.setPalette(pal)

    def init_flags(self) -> None:
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        # Prevent from shooting up on top of other windows on show()
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

        # Allow window to move beyond screen edge
        self.setAttribute(Qt.WidgetAttribute.WA_X11NetWmWindowTypeDesktop)

        # Don't allow overlay to receive focus
        self.setAttribute(Qt.WidgetAttribute.WA_X11DoNotAcceptFocus)

        # Drag and drop doesn't get through floating overlay
        # need to redirect drag events to Player window
        self.setAcceptDrops(True)

        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.NoDropShadowWindowHint
        )

        # workaround to avoid some compositors (KWin) making overlay opaque
        if env.IS_LINUX:
            self.setWindowOpacity(0.999)

    # only the cell's layout places it, with a rect (see QStackedLayoutFloating)
    def setGeometry(self, rect: QRect) -> None:  # ty: ignore[incompatible-method-override]
        new_pos = parent_of(self).mapToGlobal(QPoint())
        rect.moveTopLeft(new_pos)

        self.setFixedSize(rect.size())

        super().setGeometry(rect)

    def moveEvent(self, event: QMoveEvent) -> None:
        self.move_to_parent()

        event.accept()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if not self._covered.isEmpty():
            self._apply_covered_mask()

    def move_to_parent(self) -> None:
        new_pos = parent_of(self).mapToGlobal(QPoint())

        if new_pos != self.pos():
            self.move(new_pos)

    def eventFilter(self, event_object: QObject | None, event: QEvent) -> bool:
        """Track parent window move events and follow it"""

        cell = parent_of(self)

        if event_object == cell.window():
            if event.type() == QEvent.Type.Move:
                QApplication.sendEvent(self, event)
            if event.type() == QEvent.Type.LayoutRequest:
                self.move_to_parent()
        if event_object == cell and event.type() == QEvent.Type.Hide:
            self.hide()
        # a tile of Free Tiles moved, its size the same
        if event_object == cell and event.type() == QEvent.Type.Move:
            self.move_to_parent()

        return super().eventFilter(event_object, event)

    def event(self, event: QEvent) -> bool:
        """Events are not propagated for independent windows (like this one),
        so have to do it manually to emulate regular child widget behaviour.

        https://stackoverflow.com/a/3184510/13100286
        https://forum.qt.io/post/352629

        Also drag events create recursion, so they are filtered separately"""

        if event.type() in PROPAGATED_EVENTS:
            QApplication.sendEvent(self.parent(), event)
        elif event.type() in PROPAGATED_EVENTS_FILTERED:
            # the player's window, which no widget knows the class of
            window = cast("_TakesDrags", parent_of(self).window())
            # pos() is overlay-local; pass this widget so hit-testing can map it
            window.filter_event(event, source=self)
            return True

        return super().event(event)


class OverlayFakeInvisible(OverlayBlockFloating):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)

        self._is_visible = False

    def show(self) -> None:
        if not self.isVisible():
            self.setVisible(True)

        self._is_visible = True

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.update()

    def hide(self) -> None:
        if not self.isVisible():
            self.setVisible(True)

        self._is_visible = False

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.update()

    @property
    def is_shown(self) -> bool:
        return self._is_visible

    def set_out_of_sight(self, is_out: bool) -> None:
        # its hide never takes the window away, the press with it
        if is_out:
            self.hide()

    def move_beyond_screen(self) -> None:
        self.move(QPoint(-self.width(), -self.height()))

    def move_to_parent(self) -> None:
        if not self._is_visible:
            return self.move_beyond_screen()

        super().move_to_parent()

    def paintEvent(self, event: QPaintEvent) -> None:
        if not self._is_visible and self.windowOpacity() != 0:
            self.move_beyond_screen()
            self.setMask(QRegion(0, 0, 1, 1))
            self.setWindowOpacity(0)
            return

        if self.windowOpacity() == 0:
            self._apply_covered_mask()
            self.setWindowOpacity(1)

        super().paintEvent(event)
