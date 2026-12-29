"""The Video Parameters window's View and Zoom pages: opened by the menu's
Custom crop on View, and by Set Position on Zoom, for that video; a shape,
a turn and a fit set on one, a zoom and an alignment on the other, as it
plays; the previews dragged, the margins in one and, in the other, the
cell's box, which moves the picture or, by a corner, zooms; Apply to All
giving the others the groups ticked, a video of another size the same
share of its picture; Undo taking that back, the zoom's reset and the
Shape card's giving them the view of a new video."""

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtTest import QTest

from gridplayer.dialogs.video_parameters_copy import ASPECT, CROP, TURN, ZOOM
from gridplayer.dialogs.video_parameters_view import FLIP_ACROSS
from gridplayer.params.static import VideoAnchor, VideoCellViewMode, VideoTransform
from tests.real_app.support.parameters_window import (
    choose,
    open_parameters,
    pick_all,
    picked_videos,
    slide,
)

SETTINGS = {"video_defaults/cell_view_mode": "fit"}


def scenario(d):
    a, b = d.media.clips[:2]
    other_size = d.media.root / "shapes" / "square.mp4"

    d.open(a, b, other_size)
    d.wait_until(
        lambda: len(d.cells) == 3 and all(c.is_playable for c in d.cells),
        "the videos are open",
    )
    window = open_parameters(d, d.cells[0], action="crop.set")

    d.part(_shape_turn_and_fit, window)
    d.part(_margins_dragged, window)
    d.part(_shape_given_to_all, window)
    d.part(_zoom_and_alignment, window)
    d.part(_position_dragged, window)
    d.part(_zoom_given_to_all, window)
    d.part(_zoom_reset, window)
    d.part(_view_reset, window)

    window.close()


def _shape_turn_and_fit(d, window):
    first = d.cells[0]
    params = first.video_params
    page = window.view_page

    d.check("at the View card", window.pages.current_index() == 0)
    d.check("for that video", picked_videos(d) == [first.video_id])

    choose(d, page.crop_box, "1:1")
    page.flip_buttons[FLIP_ACROSS].click()
    choose(d, page.view_mode_choice, VideoCellViewMode.FILL)

    d.check_soon(
        "shaped as it plays",
        lambda: (
            (params.crop_ratio, params.transform, params.cell_view_mode)
            == ("1:1", VideoTransform.HFLIP, VideoCellViewMode.FILL)
        ),
        params,
    )
    d.shot("view-page", window)


def _margins_dragged(d, window):
    first = d.cells[0]
    params = first.video_params
    page = window.view_page

    choose(d, page.view_mode_choice, VideoCellViewMode.FIT)
    choose(d, page.crop_box, "custom")
    page.crop_preview_button.setChecked(True)
    d.stays("its margins shown", lambda: page.margin_boxes["left"].value() > 0, 1)
    d.check_soon("and its preview", lambda: page.crop_preview.isVisible())
    d.shot("view-custom", window)

    was = params.crop
    kept = _held(page.crop_preview)
    side = QPointF(kept.left() + 1, kept.center().y())
    _drag(d, page.crop_preview, side, side + QPointF(12, 0))
    d.check(
        "the preview's side dragged cuts the left more",
        params.crop.Left > was.Left and params.crop.Right == was.Right,
        (was, params.crop),
    )
    window.undo_button.click()
    d.check_soon("one change to undo", lambda: params.crop == was, lambda: params.crop)


def _shape_given_to_all(d, window):
    """Needs margins of its own on the first."""

    first, second = d.cells[:2]
    params = first.video_params

    _give_all(d, window, {ASPECT, TURN, CROP})
    d.check(
        "every video shaped as it is",
        all(
            c.video_params.transform is VideoTransform.HFLIP
            and c.video_params.crop_ratio == ""
            and c.video_params.crop == params.crop
            for c in (first, second)
        ),
        [c.video_params for c in d.cells],
    )


def _zoom_and_alignment(d, window):
    first, second, third = d.cells
    params = first.video_params
    zoom = window.zoom_page

    d.act(first, "view.position.set")
    d.check_soon(
        "Set Position at the Zoom and position card",
        lambda: window.pages.current_index() == 1,
    )

    slide(zoom.zoom_slider, 200)
    zoom.anchor_buttons[VideoAnchor.TOP_LEFT].click()
    zoom.position_preview_button.setChecked(True)
    d.stays(
        "zoomed as it plays",
        lambda: (params.scale, params.anchor) == (2.0, VideoAnchor.TOP_LEFT),
        1,
        params,
    )
    d.check(
        "the others left alone",
        all(c.video_params.scale == 1.0 for c in (second, third)),
    )
    d.shot("zoom-page", window)
    d.shot("zoom-set", first)


def _position_dragged(d, window):
    """Zoomed in, the cell's box is the handle, over the picture. Needs the first
    zoomed to 200%, its preview open."""

    first = d.cells[0]
    params = first.video_params
    zoom = window.zoom_page

    preview = zoom.position_preview
    box = _held(preview)
    was = first.video_driver.picture_rect()
    _drag(d, preview, box.center(), box.center() + QPointF(15, 8))
    now = first.video_driver.picture_rect()
    d.check(
        "the preview's box dragged moves the picture the other way",
        now[0] < was[0] and now[1] < was[1],
        (was, now),
    )
    d.shot("zoom-dragged", first)

    box = _held(preview)
    corner = box.bottomRight()
    _drag(d, preview, corner, corner + QPointF(box.width() / 4, 0))
    d.check(
        "its corner dragged out zooms out",
        1.0 < params.scale < 2.0,
        params.scale,
    )
    d.shot("zoom-cornered", first)

    window.undo_button.click()
    window.undo_button.click()
    d.check_soon(
        "a drag each one change to undo",
        lambda: (params.scale, tuple(params.shift)) == (2.0, (0, 0)),
        params,
    )


def _zoom_given_to_all(d, window):
    """Needs the first zoomed to 200%, the others not."""

    first, second, third = d.cells

    _give_all(d, window, {ZOOM})
    d.check(
        "every video zoomed as it is",
        all(
            (c.video_params.scale, c.video_params.anchor) == (2.0, VideoAnchor.TOP_LEFT)
            for c in d.cells
        ),
        [c.video_params for c in d.cells],
    )
    d.shot("applied", d.player)

    window.undo_button.click()
    d.check_soon(
        "undone, the others as they were",
        lambda: (
            all(c.video_params.scale == 1.0 for c in (second, third))
            and first.video_params.scale == 2.0
        ),
        lambda: [c.video_params.scale for c in d.cells],
    )


def _zoom_reset(d, window):
    """Needs the first two flipped."""

    first, second = d.cells[:2]
    zoom = window.zoom_page

    pick_all(d, window)
    d.pump(0.5)
    zoom.zoom_reset.click()
    d.check_soon(
        "the zoom reset, the shape kept",
        lambda: all(
            c.video_params.scale == 1.0
            and c.video_params.transform is VideoTransform.HFLIP
            for c in (first, second)
        ),
        lambda: [c.video_params for c in d.cells],
    )


def _view_reset(d, window):
    """Needs every video picked."""

    first = d.cells[0]

    window.show_card("view")
    d.pump(0.5)
    window.card_resets["view"].click()
    d.check_soon(
        "the view reset, as new videos are",
        lambda: all(
            (c.video_params.crop_ratio, c.video_params.transform)
            == ("", VideoTransform.NONE)
            and c.video_params.crop == first.video_params.crop
            for c in d.cells
        ),
        lambda: [c.video_params for c in d.cells],
    )


def _give_all(d, window, groups):
    """Apply to All with these on, its card opened for a look first."""

    card = window.apply_card
    window.apply_to_all_button.click()
    card.set_groups(frozenset(groups))
    d.pump(0.5)
    d.shot("apply-list-" + "-".join(sorted(groups)), window)

    card.give()
    d.pump(1)


def _held(preview):
    """What a preview's drag takes hold of, where it is on it."""

    return preview._held_rect(preview._mapping())


def _drag(d, widget, start, end, steps=5):
    left, plain = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    QTest.mousePress(widget, left, plain, start.toPoint())
    for step in range(1, steps + 1):
        QTest.mouseMove(widget, (start + (end - start) * (step / steps)).toPoint())
        d.pump(0.05)
    QTest.mouseRelease(widget, left, plain, end.toPoint())
    d.pump(1)
