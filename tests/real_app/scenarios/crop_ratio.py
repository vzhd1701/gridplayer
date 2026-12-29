"""A crop shape picked from the menu is the shape the picture is cut to, as
it is shown: turned by the file, of wide pixels, or in the aspect ratio
picked. A nudge goes on from the margins that cut it so, and Off takes all
of it back. Its screenshot comes out the same shape."""

from gridplayer.params.action_ids import ratio_id
from tests.real_app.support.pictures import (
    SHAPE_SLACK,
    as_number,
    check_shape,
    open_picture,
    screenshot_box,
    shoot_picture,
    shown_ratio,
)

SETTINGS = {"video_defaults/cell_view_mode": "fit"}


def scenario(d):
    shapes = d.media.shapes

    b = open_picture(d, shapes / "square.mp4")
    _cut(d, b, "4:3")
    check_shape(d, "16:9 cut to 4:3", shoot_picture(d, b, "square_4_3"), 4 / 3)
    check_shape(d, "its screenshot", screenshot_box(d, b), 4 / 3)

    d.act(b, "crop.top.more")
    d.check(
        "a nudge is margins from then on",
        b.video_params.crop_ratio == "" and b.video_params.crop == (80, 1, 80, 0),
        (b.video_params.crop_ratio, b.video_params.crop),
    )

    d.act(b, "crop.reset")
    d.check("Off cuts nothing", not any(b.video_params.crop))
    d.wait_until(lambda: abs(shown_ratio(b) - 16 / 9) < SHAPE_SLACK, "all of it")

    d.act(b, "view.aspect_ratio.4x3")
    _cut(d, b, "16:9")
    check_shape(
        d, "shown 4:3, cut to 16:9", shoot_picture(d, b, "square_4_3_16_9"), 16 / 9
    )
    d.act(b, "video.close")

    b = open_picture(d, shapes / "phone.mp4")
    _cut(d, b, "1:1")
    check_shape(d, "a file turned cut to 1:1", shoot_picture(d, b, "phone_1_1"), 1)
    d.act(b, "video.close")

    b = open_picture(d, shapes / "wide_pixels.ts")
    d.wait_until(
        lambda: b.video_driver.media.cur_video_track.sar is not None,
        "the stream says its pixels",
    )
    _cut(d, b, "2.35:1")
    check_shape(
        d, "wide pixels cut to 2.35:1", shoot_picture(d, b, "wide_pixels_2_35"), 2.35
    )


def _cut(d, b, ratio):
    d.act(b, f"crop.ratio.{ratio_id(ratio)}")
    d.check(f"{ratio} is ticked", b.video_params.crop_ratio == ratio)
    d.wait_until(
        lambda: abs(shown_ratio(b) - as_number(ratio)) < SHAPE_SLACK,
        f"the picture is {ratio}",
    )
