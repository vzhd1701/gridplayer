"""Videos whose pixels are not square, as they say: shown, turned and
screenshot the same as one of square pixels, whether VLC says how wide they
are on opening or only once the stream is decoded."""

from gridplayer.params.static import VideoTransform
from tests.real_app.support.pictures import (
    box_ratio,
    open_picture,
    screenshot_box,
    shoot_picture,
    shown_ratio,
)

SETTINGS = {"video_defaults/cell_view_mode": "fit"}

# a picture worked out from a frame of other pixels lands a pixel or so off
SLACK_PX = 2


def scenario(d):
    shapes = d.media.shapes

    b = open_picture(d, shapes / "square.mp4")
    wide = shoot_picture(d, b, "square")
    d.check("the square one is 16:9", box_ratio(wide) > 1.7, wide)
    b = _turn(d, b)
    tall = shoot_picture(d, b, "square_turned")
    d.act(b, "video.close")

    b = open_picture(d, shapes / "wide_pixels.mp4")
    _same(d, "wide pixels", shoot_picture(d, b, "wide_pixels"), wide)
    _same_size(d, "its screenshot", screenshot_box(d, b), (640, 360))
    b = _turn(d, b)
    _same(d, "wide pixels turned", shoot_picture(d, b, "wide_pixels_turned"), tall)
    d.act(b, "video.close")

    b = open_picture(d, shapes / "wide_pixels.ts")
    # and the picture shown again in their shape: a slow machine takes a while
    d.wait_until(
        lambda: (
            b.video_driver.media.cur_video_track.sar is not None
            and shown_ratio(b) > 1.7
        ),
        "the stream's pixels are shown in their shape",
    )
    _same(d, "a stream's wide pixels", shoot_picture(d, b, "wide_pixels_ts"), wide)
    d.act(b, "video.close")

    b = open_picture(d, shapes / "phone.mp4")
    _same(d, "wide pixels the file turns", shoot_picture(d, b, "phone"), tall)
    _same_size(d, "its screenshot", screenshot_box(d, b), (360, 640))


def _turn(d, b):
    d.act(b, "picture.transform.rotate_90")
    d.wait_until(
        lambda: (
            b.is_video_initialized
            and b.video_params.transform == VideoTransform.ROTATE_90
            and 0 < shown_ratio(b) < 1
        ),
        "the picture is turned",
    )
    return b


def _same(d, what, box, expected):
    d.check(
        f"{what} look as square ones do",
        box is not None
        and expected is not None
        and all(abs(a - b) <= SLACK_PX for a, b in zip(box, expected)),
        (box, expected),
    )


def _same_size(d, what, box, expected):
    _left, width, _top, height = box
    size = (width, height)
    d.check(f"{what} is {expected[0]}x{expected[1]}", size == expected, size)
