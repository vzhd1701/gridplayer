"""What of its picture a video block shows: zoomed, cropped, moved, and
the same as another video shows of its own, where views are synced."""

from typing import TYPE_CHECKING, NamedTuple, cast

from PyQt6.QtCore import QRect, QRectF
from PyQt6.QtGui import QCursor

from gridplayer.params.static import (
    NO_CROP_RATIO,
    NO_FILL_LIMIT,
    OWN_ASPECT_RATIO,
    PictureScaling,
    VideoAnchor,
    VideoCellViewMode,
    VideoCrop,
    VideoShift,
    VideoTransform,
    ViewParams,
    is_crop_unpicked,
)
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.utils.video.aspect_calc import (
    SyncedView,
    calc_frame_pixel_shape,
    calc_shown_pixel_aspect,
)
from gridplayer.utils.video.step_sizes import zoom_stepped
from gridplayer.widgets.video_block_guards import (
    VideoBlockPart,
    only_initialized,
    only_with_video_tacks,
)

if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock
    from gridplayer.widgets.video_frame_picture import VideoFramePicture


class ViewState(NamedTuple):
    """How a video's picture is shown, as the viewer set it: what the
    Parameters window's View and Zoom and position pages copy, reset and
    undo, in parts."""

    aspect_ratio: str
    crop_ratio: str
    crop: VideoCrop
    transform: VideoTransform
    cell_view_mode: VideoCellViewMode
    scale: float
    anchor: VideoAnchor
    shift: VideoShift
    is_shift_past_edges: bool
    is_zoom_to_cursor: bool


# what of a view the View page sets, and what the Zoom and position page does
SHAPE_FIELDS = ("aspect_ratio", "crop_ratio", "crop", "transform", "cell_view_mode")
ZOOM_FIELDS = ("scale", "anchor", "shift", "is_shift_past_edges", "is_zoom_to_cursor")


def new_video_view() -> ViewState:
    """As a new video is shown: the defaults for new videos."""

    settings = PlaylistSettings()

    return ViewState(
        aspect_ratio=settings.get("video_defaults/aspect_ratio"),
        crop_ratio=settings.get("video_defaults/crop_ratio"),
        crop=settings.get("video_defaults/crop"),
        transform=settings.get("video_defaults/transform"),
        cell_view_mode=settings.get("video_defaults/cell_view_mode"),
        scale=settings.get("video_defaults/scale"),
        anchor=settings.get("video_defaults/anchor"),
        shift=VideoShift(0, 0),
        is_shift_past_edges=settings.get("video_defaults/shift_past_edges"),
        is_zoom_to_cursor=settings.get("video_defaults/zoom_to_cursor"),
    )


class ViewControl(VideoBlockPart):
    def __init__(self, block: "VideoBlock") -> None:
        super().__init__(block)

        # the part of the picture being selected to zoom to, while it is
        self._zoom_selection: QRect | None = None
        # how to select one, said once Zoom to Selection is picked
        self._is_zoom_hint_shown = False
        # where the picture stands is a zoom to a selection's doing, which
        # the zoom's reset undoes along with it
        self._is_zoomed_to_selection = False
        # another video's view, to show once this one is playing
        self._view_to_follow: SyncedView | None = None
        # see ViewParams.fill_limit: Single Mode's, while shown big
        self.fill_limit = NO_FILL_LIMIT
        # how many times the view followed another's late (take_followed)
        self.late_follows = 0

    def set_fill_limit(self, fill_limit: int) -> None:
        """Fill the cell only where it cuts no more of the picture than this,
        a percentage (see ViewParams.fill_limit). Kept for a video stopped
        or not loaded yet too, its driver made then loading with it."""

        self.fill_limit = fill_limit

        if self._block.has_driver:
            self._block.video_driver.set_fill_limit(fill_limit)

    @only_with_video_tacks
    @only_initialized
    def scale_increase(self) -> None:
        self._zoom_to(zoom_stepped(self._block.video_params.scale, 1))

    @only_with_video_tacks
    @only_initialized
    def scale_decrease(self) -> None:
        self._zoom_to(zoom_stepped(self._block.video_params.scale, -1))

    @only_with_video_tacks
    @only_initialized
    def scale_reset(self) -> None:
        """Back to the whole picture, and, zoomed about the pointer or to a
        selection, back in its place: where it stands then is the zooms'
        doing, not a move."""

        if self._block.video_params.is_zoom_to_cursor or self._is_zoomed_to_selection:
            self._set_zoom(1.0, VideoShift(0, 0))
        else:
            self.set_scale(1.0)

        self._is_zoomed_to_selection = False

    @only_with_video_tacks
    @only_initialized
    def set_scale(self, scale: float, is_silent: bool = False) -> None:
        self._block.video_params.scale = scale

        self._block.video_driver.set_scale(scale)
        self._block.overlay_control.sync_mark_state()

        if not is_silent:
            self._block.info_change.emit(f"Zoom: {scale}")

    def _zoom_to(self, scale: float) -> None:
        """Zoom about the pointer where this video zooms to it, else as usual."""

        focus = self._zoom_focus()

        if focus is None or scale == self._block.video_params.scale:
            self.set_scale(scale)
            return

        self._set_zoom(scale, self._block.video_driver.zoomed_shift(scale, focus))

    @only_with_video_tacks
    @only_initialized
    def place(self, scale: float, shift: VideoShift) -> None:
        """Zoom and move the picture in one: a zoom about a point of the
        cell worked out elsewhere, as the position preview's."""

        self._set_zoom(scale, shift, is_silent=True)

    def _set_zoom(
        self, scale: float, shift: VideoShift, is_silent: bool = False
    ) -> None:
        self._block.video_params.scale = scale
        self._block.video_params.shift = shift

        self._block.video_driver.set_zoom(scale, shift)
        self._block.overlay_control.sync_mark_state()

        if not is_silent:
            self._block.info_change.emit(f"Zoom: {scale}")

    def state(self) -> ViewState:
        params = self._block.video_params

        return ViewState(
            aspect_ratio=params.aspect_ratio,
            crop_ratio=params.crop_ratio,
            crop=params.crop,
            transform=params.transform,
            cell_view_mode=params.cell_view_mode,
            scale=params.scale,
            anchor=params.anchor,
            shift=params.shift,
            is_shift_past_edges=params.is_shift_past_edges,
            is_zoom_to_cursor=params.is_zoom_to_cursor,
        )

    @only_with_video_tacks
    @only_initialized
    def take_state(self, state: ViewState) -> None:
        """Shown just as it says, quietly: put back, or reset."""

        self.set_aspect_ratio(state.aspect_ratio, is_silent=True)
        self._take_crop(state)
        self._block.set_transform(state.transform)
        self._take_cell_view_mode(state.cell_view_mode)
        self.set_anchor(state.anchor)
        self.set_shift_past_edges(state.is_shift_past_edges)
        self.set_zoom_to_cursor(state.is_zoom_to_cursor)
        self._set_zoom(state.scale, state.shift, is_silent=True)

    def _take_cell_view_mode(self, mode: VideoCellViewMode) -> None:
        if mode != self._block.video_params.cell_view_mode:
            self.set_cell_view_mode(mode)

    @only_with_video_tacks
    @only_initialized
    def take_view_of(
        self, state: ViewState, synced: SyncedView | None, fields: frozenset
    ) -> None:
        """Shown as another video is, in these of its ViewState's fields: its
        shape, crop, turn and fit as they are, the crop's margins no bigger
        than this frame; zoomed and placed (any of ZOOM_FIELDS) to show the
        same part of the picture, as Sync does."""

        if "aspect_ratio" in fields:
            self.set_aspect_ratio(state.aspect_ratio, is_silent=True)

        if "crop" in fields or "crop_ratio" in fields:
            width, height = self.crop_frame()[0]
            if not state.crop_ratio and width and height:
                crop = state.crop
                state = state._replace(
                    crop=VideoCrop(
                        min(crop.Left, width),
                        min(crop.Top, height),
                        min(crop.Right, width),
                        min(crop.Bottom, height),
                    )
                )
            self._take_crop(state)

        if "transform" in fields:
            self._block.set_transform(state.transform)

        if "cell_view_mode" in fields:
            self._take_cell_view_mode(state.cell_view_mode)

        if not fields & set(ZOOM_FIELDS):
            return

        self.set_shift_past_edges(state.is_shift_past_edges)
        self.set_zoom_to_cursor(state.is_zoom_to_cursor)

        if synced is None:
            # the anchor puts the picture back on it: its shift after
            self.set_anchor(state.anchor)
            self._set_zoom(state.scale, state.shift, is_silent=True)
        else:
            self.follow(synced)

    def _take_crop(self, state: ViewState) -> None:
        if state.crop_ratio:
            self.set_crop_ratio(state.crop_ratio, is_silent=True)
        else:
            self.set_crop(state.crop, is_silent=True)

    def crop_frame(self) -> tuple[tuple[int, int], tuple[float, float]]:
        """The frame the crop's margins are in: its size, (0, 0) where it
        isn't known, and how wide and tall one of its pixels is on screen.

        The margins are in frame pixels along the axes the picture is shown
        in, which need not be square (see calc_frame_pixel_shape): a turn
        keeps the frame at its unturned size and squeezes the turned
        picture into it, so Left and Right still take from the raw width,
        and a video can be stored narrower than it is shown.
        """

        block = self._block
        tracks = block.video_tracks or {}
        track = tracks.get(block.video_params.video_track_id)
        if track is None and tracks:
            track = next(iter(tracks.values()))

        if track is None:
            return (0, 0), (1.0, 1.0)

        width, height = track.video_dimensions
        # turned by VLC before it is cropped, see VideoTrack.is_turned
        dimensions = (height, width) if track.is_turned else (width, height)

        if not all(dimensions):
            return (0, 0), (1.0, 1.0)

        transform = block.video_params.transform
        pixel_aspect = calc_shown_pixel_aspect(
            dimensions,
            transform,
            block.shown_aspect_ratio,
            # a Fraction, which counts like any float
            cast("float", track.pixel_aspect),
        )

        return dimensions, calc_frame_pixel_shape(dimensions, transform, pixel_aspect)

    def _zoom_focus(self) -> tuple[int, int] | None:
        """Where in the pane a zoom goes about, None for the anchor's place.

        The pointer, where this video zooms to it and it is over the video.
        A zoom picked from the context menu goes about where the menu was
        opened, the pointer being on the menu's item by then.
        """

        block = self._block

        if not block.video_params.is_zoom_to_cursor or not block.isVisible():
            return None

        pointer = block.ctx.context_menu_pos

        if pointer is None:
            pointer = QCursor.pos()

        if not block.rect().contains(block.mapFromGlobal(pointer)):
            return None

        focus = block.video_driver.mapFromGlobal(pointer)

        return focus.x(), focus.y()

    @only_with_video_tacks
    @only_initialized
    def zoom_to_selection(self, selection: QRect) -> None:
        """Fit a part of the picture into the cell, in its middle.

        The part is in this cell's pixels, where it was selected over the
        picture as drawn; see VideoFrameBase.selection_zoom.
        """

        video_driver = self._block.video_driver

        origin = video_driver.pos()
        zoom = video_driver.selection_zoom(
            (
                selection.x() - origin.x(),
                selection.y() - origin.y(),
                selection.width(),
                selection.height(),
            )
        )

        if zoom is None:
            return

        self._is_zoomed_to_selection = True
        self._set_zoom(*zoom)

    def zoom_selection_area(self) -> QRect | None:
        """Where in this cell a part of the picture can be selected to zoom
        to: over the picture as drawn. None where there is none on show."""

        block = self._block

        if not block.is_video_initialized or not block.video_tracks:
            return None

        area = block.video_driver.shown_picture_area()

        if area is None:
            return None

        x, y, width, height = area
        origin = block.video_driver.pos()

        return (
            QRectF(x + origin.x(), y + origin.y(), width, height)
            .toAlignedRect()
            .intersected(block.rect())
        )

    def show_zoom_selection(self, selection: QRect | None) -> None:
        """Mark the part of the picture being selected to zoom to.

        On the overlay, with its chrome out of the way, and shown even where
        it is off or the cell is too small for it. In place of the hint,
        which it says all of. None once the selecting is over, which puts
        the overlay back the way it would be.
        """

        was_zoom_ui = self.is_zoom_ui()

        if selection is not None:
            self._zoom_selection = QRect(selection)
            self._is_zoom_hint_shown = False

            self._block.overlay.set_zoom_hint(False)
            self._block.overlay.set_zoom_selection(selection)
        elif self._zoom_selection is not None:
            self._zoom_selection = None

            self._block.overlay.set_zoom_selection(None)

        self._zoom_ui_changed(was_zoom_ui)

    def show_zoom_hint(self, is_shown: bool) -> None:
        """Say how to select a part of the picture to zoom to, or not.

        Once Zoom to Selection is picked, until the selecting starts, on
        the overlay as the selection itself is (see show_zoom_selection).
        """

        if is_shown == self._is_zoom_hint_shown:
            return

        was_zoom_ui = self.is_zoom_ui()
        self._is_zoom_hint_shown = is_shown

        self._block.overlay.set_zoom_hint(is_shown)

        self._zoom_ui_changed(was_zoom_ui)

    def is_zoom_ui(self) -> bool:
        """The overlay shows a selection to zoom to, or how to make one."""

        return self._zoom_selection is not None or self._is_zoom_hint_shown

    def _zoom_ui_changed(self, was_zoom_ui: bool) -> None:
        """The overlay shown for zooming to a selection, with that alone on
        it, or put back the way it would be once it is done with."""

        block = self._block

        if self.is_zoom_ui() == was_zoom_ui:
            return

        if self.is_zoom_ui():
            block.overlay_control.hide_timer.stop()
            block.overlay.set_is_chrome_visible(False)
            block.overlay.show()
            return

        block.overlay_control.sync_chrome()

        if not block.overlay_control.show():
            block.overlay_control.settle()

    @only_with_video_tacks
    @only_initialized
    def sync_others(self) -> None:
        """Have the others show the part of their pictures this one shows."""

        synced = self.synced()

        if synced is not None:
            self._block.sync_view_single.emit(synced)

    def synced(self) -> SyncedView | None:
        """This video's view, for the others to follow; None for none."""

        block = self._block

        if not block.is_video_initialized or not block.video_tracks:
            return None

        shared = block.video_driver.shared_view()

        if shared is None:
            return None

        return SyncedView(shared, self._is_zoomed_to_selection)

    def follow(self, synced: SyncedView) -> None:
        """Show the part of the picture another video shows of its own.

        Quietly, the other saying what it shows. One that is not playing yet
        shows it once it is (see OpeningControl.finish), and one waiting for its
        frame's size once that is known (see VideoFrameBase.follow_view).
        """

        block = self._block

        if not block.is_video_initialized:
            self._view_to_follow = synced
            return

        if not block.video_tracks:
            return

        self._is_zoomed_to_selection = synced.is_zoomed_to_selection

        view = block.video_driver.follow_view(synced.view)

        if view is not None:
            self.remember_followed(view)

    def take_followed(self, view: ViewParams) -> None:
        """The view another's was followed to late, once the frame's size
        was known (see follow_view): the app's doing."""

        self.late_follows += 1
        self.remember_followed(view)

    def remember_followed(self, view: ViewParams) -> None:
        video_params = self._block.video_params

        video_params.scale = view.scale
        video_params.anchor = view.anchor
        video_params.shift = view.shift

        self._block.overlay_control.sync_mark_state()

    def follow_synced(self) -> None:
        """Show the view this one was to follow once playing, or else the
        one the videos are synced to, having just loaded."""

        synced = self._view_to_follow or self._block.ctx.synced_view
        self._view_to_follow = None

        if synced is not None:
            self.follow(synced)

    def forget_view_to_follow(self) -> None:
        """Let go of another video's view this one was to show once playing:
        one of its own is to be shown instead."""

        self._view_to_follow = None

    @only_with_video_tacks
    @only_initialized
    def toggle_zoom_to_cursor(self) -> None:
        self.set_zoom_to_cursor(not self._block.video_params.is_zoom_to_cursor)

    def set_zoom_to_cursor(self, is_zoom_to_cursor: bool) -> None:
        """Zoom about the point under the pointer, or about the anchor's.

        Kept for a video stopped or still loading too: nothing but a zoom
        looks at it, and that is only made with a picture on show.
        """

        self._block.video_params.is_zoom_to_cursor = is_zoom_to_cursor

    def set_picture_scaling(self, scaling: PictureScaling) -> None:
        """How a picture Qt draws is drawn bigger than it is. Kept for any
        video, to be used once a picture is on show."""

        self._block.video_params.picture_scaling = scaling

        if self._block.is_picture:
            # what is_picture says it is
            frame = cast("VideoFramePicture", self._block.video_driver)
            frame.set_picture_scaling(scaling)

    @only_with_video_tacks
    def set_cell_view_mode(self, mode: VideoCellViewMode) -> None:
        self._block.video_params.cell_view_mode = mode

        self._block.video_driver.set_cell_view_mode(mode)

    @only_with_video_tacks
    def set_aspect_ratio(self, aspect_ratio: str, is_silent: bool = False) -> None:
        """Show the picture in this shape, as it is shown: "16:9", or
        empty for its list's, or else the video's own; OWN_ASPECT_RATIO for
        the video's own, whatever its list says."""

        self._block.video_params.aspect_ratio = aspect_ratio
        self._block.video_driver.set_aspect_ratio(aspect_ratio)

        if not is_silent:
            if aspect_ratio == OWN_ASPECT_RATIO:
                shown = "Default"
            else:
                listed = _listed_txt(self._block.list_aspect_ratio)
                shown = aspect_ratio or listed or "Default"

            self._block.info_change.emit(f"Aspect Ratio: {shown}")

    def set_aspect_ratio_own(self) -> None:
        """Show the picture in the video's own shape: over its list's where
        it says one, and so on the next videos of the list too; nothing
        picked where it says none, to be shown as the list says."""

        is_listed = bool(self._block.list_aspect_ratio)

        self.set_aspect_ratio(OWN_ASPECT_RATIO if is_listed else "")

    @only_with_video_tacks
    @only_initialized
    def crop(
        self, left: int, top: int, right: int, bottom: int, is_silent: bool = False
    ) -> None:
        """Cut so many pixels more off each side, or fewer. One cut to a
        shape goes on from the margins that cut it so."""

        shown = self.shown_crop()

        crop = VideoCrop(
            shown.Left + left,
            shown.Top + top,
            shown.Right + right,
            shown.Bottom + bottom,
        )

        self.set_crop(crop, is_silent)

    def shown_crop(self) -> VideoCrop:
        """The margins the picture is cut by, its shape's if it has one, or
        its list's if it has none of its own."""

        params = self._block.video_params

        if is_crop_unpicked(params.crop_ratio, params.crop):
            shape = self._block.list_crop_ratio
        else:
            shape = params.crop_ratio

        if not shape or shape == NO_CROP_RATIO:
            return params.crop

        return self._block.video_driver.shown_crop()

    @only_with_video_tacks
    def set_crop_ratio(self, crop_ratio: str, is_silent: bool = False) -> None:
        """Cut the picture to this shape, as it is shown: "2.35:1", or
        empty for its list's, or else none. Its margins go, one or the other
        being kept."""

        video_params = self._block.video_params
        video_params.crop_ratio = crop_ratio
        video_params.crop = VideoCrop(0, 0, 0, 0)

        self._block.video_driver.set_crop_ratio(crop_ratio)

        if not is_silent:
            if crop_ratio == NO_CROP_RATIO:
                shown = "Off"
            else:
                listed = _listed_txt(self._block.list_crop_ratio)
                shown = crop_ratio or listed or "Off"

            self._block.info_change.emit(f"Crop: {shown}")

    @only_with_video_tacks
    @only_initialized
    def crop_reset(self, is_silent: bool = False) -> None:
        """Cut by no margins and to no shape picked: to its list's, where it
        says one."""

        self.set_crop(VideoCrop(0, 0, 0, 0), is_silent)

    @only_with_video_tacks
    def crop_off(self) -> None:
        """Cut nothing: not to its list's shape either where it says one, and
        so on the next videos of the list too."""

        if self._block.list_crop_ratio:
            self.set_crop_ratio(NO_CROP_RATIO)
        else:
            self.crop_reset()

    @only_with_video_tacks
    @only_initialized
    def set_crop(self, crop: VideoCrop, is_silent: bool = False) -> None:
        video_params = self._block.video_params

        crop = VideoCrop(
            max(crop.Left, 0),
            max(crop.Top, 0),
            max(crop.Right, 0),
            max(crop.Bottom, 0),
        )

        if video_params.crop != crop or video_params.crop_ratio:
            video_params.crop = crop
            video_params.crop_ratio = ""
            self._block.video_driver.set_crop(video_params.crop)

        if not is_silent and not any(crop) and self._block.list_crop_ratio:
            self._block.info_change.emit(
                f"Crop: {_listed_txt(self._block.list_crop_ratio)}"
            )
        elif not is_silent:
            self._block.info_change.emit(
                "Crop: L{} T{} R{} B{}".format(*video_params.crop)
            )

    @only_with_video_tacks
    @only_initialized
    def set_anchor(self, anchor: VideoAnchor) -> None:
        """Put the picture against a side or corner, or in the middle.

        Picking one is putting the picture there, so a move made from the
        one before is let go of.
        """

        self._block.video_params.anchor = anchor
        self._block.video_driver.set_anchor(anchor)

        self.set_shift(VideoShift(0, 0), is_silent=True)
        self._is_zoomed_to_selection = False

    @only_with_video_tacks
    @only_initialized
    def set_shift(self, shift: VideoShift, is_silent: bool = False) -> None:
        video_params = self._block.video_params

        if video_params.shift != shift:
            video_params.shift = shift
            self._block.video_driver.set_shift(shift)

        if not is_silent:
            self._block.info_change.emit("Position: X{} Y{}".format(*shift))

    @only_with_video_tacks
    @only_initialized
    def shift_by(self, steps_x: int, steps_y: int) -> None:
        """Move so many steps right and down, left and up negative.

        Where the picture is bigger than the pane, that is looking further
        that way; where it is smaller, the picture goes that way itself.
        """

        self.set_shift(self._block.video_driver.shifted_by(steps_x, steps_y))

    @only_with_video_tacks
    @only_initialized
    def pan_by(self, moved_x: float, moved_y: float) -> tuple[float, float]:
        """Take the picture along with the pointer, so many pane pixels.

        Right and down, left and up negative. The picture goes the way the
        pointer does, as a sheet of paper under a hand would. Hands back
        what is left over of the move, for the next one to go on from.
        """

        shift, left_over = self._block.video_driver.dragged_shift(moved_x, moved_y)

        self.set_shift(shift, is_silent=True)

        return left_over

    @only_with_video_tacks
    @only_initialized
    def shift_reset(self) -> None:
        self.set_shift(VideoShift(0, 0))
        self._is_zoomed_to_selection = False

    @only_with_video_tacks
    @only_initialized
    def toggle_shift_past_edges(self) -> None:
        self.set_shift_past_edges(not self._block.video_params.is_shift_past_edges)

    def set_shift_past_edges(self, is_shift_past_edges: bool) -> None:
        """Let the picture be moved past the edges of the pane, or not.

        Kept within them again, it stays where they hold it, which is where
        the next move goes from. Kept for a video stopped or still loading
        too, which takes it up with the rest of its view as it loads.
        """

        block = self._block

        block.video_params.is_shift_past_edges = is_shift_past_edges

        if not block.has_driver:
            return

        # one loading already has its view: it goes by this one instead
        block.video_driver.set_shift_past_edges(is_shift_past_edges)

        if block.is_video_initialized and block.video_tracks:
            # no steps is where the picture stands now
            self.set_shift(block.video_driver.shifted_by(0, 0), is_silent=True)


def _listed_txt(ratio: str) -> str:
    """A shape the video's list says, as told over it: "4:3 (list)"."""

    return f"{ratio} (list)" if ratio else ""
