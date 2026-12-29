"""An aspect ratio picked from the menu is the shape the picture is shown
in, as it is shown: turned by hand or by the file, and whatever shape the
video's own pixels are. Its screenshot comes out the same shape."""

from gridplayer.params.action_ids import ratio_id
from gridplayer.params.static import VideoTransform
from tests.real_app.support.pictures import (
    SHAPE_SLACK,
    as_number,
    check_shape,
    grab_cell,
    open_picture,
    picture_box,
    screenshot_box,
    shoot_picture,
    shown_ratio,
)

SETTINGS = {"video_defaults/cell_view_mode": "fit"}


def scenario(d):
    shapes = d.media.shapes

    b = open_picture(d, shapes / "square.mp4")
    _pick(d, b, "4:3")
    check_shape(d, "16:9 shown 4:3", shoot_picture(d, b, "square_4_3"), 4 / 3)
    check_shape(d, "its screenshot", screenshot_box(d, b), 4 / 3)

    d.act(b, "picture.transform.rotate_90")
    d.wait_until(
        lambda: (
            b.is_video_initialized
            and b.video_driver._transform == VideoTransform.ROTATE_90
            and picture_box(grab_cell(b)) is not None
        ),
        "the picture is turned",
    )
    check_shape(d, "turned, still 4:3", shoot_picture(d, b, "square_turned_4_3"), 4 / 3)

    _pick(d, b, "")
    d.wait_until(lambda: 0 < shown_ratio(b) < 1, "back to its own")
    check_shape(
        d, "Default, its own again", shoot_picture(d, b, "square_turned"), 9 / 16
    )
    d.act(b, "video.close")

    b = open_picture(d, shapes / "phone.mp4")
    _pick(d, b, "16:9")
    check_shape(
        d, "a file turned shown 16:9", shoot_picture(d, b, "phone_16_9"), 16 / 9
    )
    check_shape(d, "its screenshot", screenshot_box(d, b), 16 / 9)
    d.act(b, "video.close")

    b = open_picture(d, shapes / "wide_pixels.ts")
    d.wait_until(
        lambda: b.video_driver.media.cur_video_track.sar is not None,
        "the stream says its pixels",
    )
    _pick(d, b, "1:1")
    check_shape(d, "wide pixels shown 1:1", shoot_picture(d, b, "wide_pixels_1_1"), 1)


def _pick(d, b, ratio):
    d.act(b, f"view.aspect_ratio.{ratio_id(ratio) or 'default'}")
    d.check(f"{ratio or 'Default'} is ticked", b.video_params.aspect_ratio == ratio)

    if ratio:
        d.wait_until(
            lambda: abs(shown_ratio(b) - as_number(ratio)) < SHAPE_SLACK,
            f"the picture is {ratio}",
        )
