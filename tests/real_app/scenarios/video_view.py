"""The Video Parameters window's View and Zoom pages: opened by the menu's
Custom crop on View, and by Set Position on Zoom, for that video; a shape,
a turn and a fit set on one, a zoom and an alignment on the other, as it
plays; Apply to All giving the others the groups ticked, a video of
another size the same share of its picture; Undo taking that back, the
zoom's reset and the Shape card's giving them the view of a new video."""

from gridplayer.dialogs.video_parameters import VIEW_TAB, ZOOM_TAB
from gridplayer.dialogs.video_parameters_copy import ASPECT, CROP, TURN, ZOOM
from gridplayer.dialogs.video_parameters_view import FLIP_ACROSS
from gridplayer.params.static import VideoAnchor, VideoCellViewMode, VideoTransform

SETTINGS = {"video_defaults/cell_view_mode": "fit"}


def scenario(d):
    a, b = d.media.clips[:2]
    other_size = d.media.root / "shapes" / "square.mp4"

    d.open(a, b, other_size)
    d.wait_until(
        lambda: len(d.cells) == 3 and all(c.is_playable for c in d.cells),
        "the videos are open",
    )
    first, second, third = d.cells

    manager = d.player._managers_inst["video_parameters"]

    d.act(first, "Set Crop")
    window = manager._window
    d.wait_until(window.isVisible, "the window is open")
    page = window.view_page

    d.check("on the View page", window.tab == VIEW_TAB)
    d.check("for that video", manager._picked == [first.video_id])

    page.crop_box.chosen.emit("1:1")
    page.flip_buttons[FLIP_ACROSS].click()
    page.view_mode_choice.chosen.emit(VideoCellViewMode.FILL)
    d.pump(1)

    params = first.video_params
    d.check(
        "shaped as it plays",
        (params.crop_ratio, params.transform, params.cell_view_mode)
        == ("1:1", VideoTransform.HFLIP, VideoCellViewMode.FILL),
        params,
    )
    d.shot("view-page", window)

    page.view_mode_choice.chosen.emit(VideoCellViewMode.FIT)
    page.crop_box.chosen.emit("custom")
    page.crop_preview_button.setChecked(True)
    d.pump(1)
    d.check("its margins shown", page.margin_boxes["left"].value() > 0)
    d.check("and its preview", page.crop_preview.isVisible())
    d.shot("view-custom", window)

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

    d.act(first, "Set Position")
    d.pump(1)
    d.check("Set Position on the Zoom page", window.tab == ZOOM_TAB)
    zoom = window.zoom_page

    zoom.zoom_slider._set_by_viewer(200)
    zoom.anchor_buttons[VideoAnchor.TOP_LEFT].click()
    zoom.position_preview_button.setChecked(True)
    d.pump(1)
    d.check(
        "zoomed as it plays",
        (params.scale, params.anchor) == (2.0, VideoAnchor.TOP_LEFT),
        params,
    )
    d.check(
        "the others left alone",
        all(c.video_params.scale == 1.0 for c in (second, third)),
    )
    d.shot("zoom-page", window)
    d.shot("zoom-set", first)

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
    d.pump(1)
    d.check(
        "undone, the others as they were",
        all(c.video_params.scale == 1.0 for c in (second, third))
        and first.video_params.scale == 2.0,
        [c.video_params.scale for c in d.cells],
    )

    window.pick_all_asked.emit()
    d.pump(0.5)
    zoom.zoom_reset.click()
    d.pump(1)
    d.check(
        "the zoom reset, the shape kept",
        all(
            c.video_params.scale == 1.0
            and c.video_params.transform is VideoTransform.HFLIP
            for c in (first, second)
        ),
        [c.video_params for c in d.cells],
    )

    window.show_tab(VIEW_TAB)
    d.pump(0.5)
    window.card_resets["shape"].click()
    d.pump(1)
    d.check(
        "the shape reset, as new videos are",
        all(
            (c.video_params.crop_ratio, c.video_params.transform)
            == ("", VideoTransform.NONE)
            and c.video_params.crop == first.video_params.crop
            for c in d.cells
        ),
        [c.video_params for c in d.cells],
    )

    window.close()


def _give_all(d, window, groups):
    """Apply to All with these on, its card opened for a look first."""

    card = window.apply_card
    window.apply_to_all_button.click()
    card.set_groups(frozenset(groups))
    d.pump(0.5)
    d.shot("apply-list-" + "-".join(sorted(groups)), window)

    card.give()
    d.pump(1)
