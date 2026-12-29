"""The mpv driver in the real grid: videos load and play, the picture follows
the cell through a resize, zoom and pan are the right part of the picture, and
cells close and come back."""

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QColor, QImage

from gridplayer.mpv_player.quality import FAST
from gridplayer.params.static import MpvPictureQuality
from tests.real_app.composed import is_direct
from tests.real_app.support.pictures import box_ratio, grab_cell, picture_box
from tests.real_app.support.players import has_mpv_picture, mpv_of, mpv_player

SETTINGS = {
    "player/video_driver": "mpv_hw",
    "video_defaults/cell_view_mode": "fit",
    "video_defaults/initial_state": "paused",
}

# How long a video can take to be rendered at a new size, once settled
SETTLE_S = 5

# How far a pixel can be off a picture worked out by hand: scaled twice over,
# through smooth scaling, on a picture full of hard edges
PICTURE_SLACK = 40


def scenario(d):
    _playing(d)
    _resizing(d)
    _zoom_and_pan(d)
    _shapes(d)
    _closing(d)
    _broken_file(d)
    _reload_all(d)
    _skipping_frames(d)
    _picture_quality(d)


def _driver(block):
    return block.video_driver


def _rendered_size(block):
    return _driver(block).video_surface.frame_size()


def _picture_size(frame):
    if hasattr(frame.video_surface, "picture_size"):
        return frame.video_surface.picture_size()

    return frame._view_frame_size()


def _open_paused(d, path, name):
    d.open(path)
    block = d.wait_for_cell(name)
    d.wait_until(lambda: has_mpv_picture(block), "a frame came")
    return block


def _playing(d):
    a, b = d.media.clips[:2]
    d.open(a, b)
    first = d.wait_for_cell("a.mp4")
    second = d.wait_for_cell("b.mp4")

    d.check(
        "it is the mpv driver",
        type(_driver(first)).__name__ in ("VideoFrameMpv", "VideoFrameMpvWindow"),
    )

    d.act(first, "playback.play_pause")
    d.wait_until(lambda: not first.video_params.is_paused, "a plays")
    before = grab_cell(first)
    time_before = first.time
    d.check_soon(
        "the time moves",
        lambda: first.time > time_before,
        lambda: (time_before, first.time),
    )
    d.check_soon("the picture moves", lambda: grab_cell(first) != before)
    d.stays("b stays paused", lambda: second.video_params.is_paused, 1.5)

    d.act(first, "playback.play_pause")
    d.wait_until(lambda: first.video_params.is_paused, "a pauses")
    d.wait(0.3)
    paused_at = first.time
    still = grab_cell(first)
    d.stays(
        "paused, it stays",
        lambda: grab_cell(first) == still and first.time == paused_at,
        0.7,
    )

    d.act(first, "seek.to_percent.50")
    d.wait_until(lambda: 9_000 <= first.time <= 11_000, "a seeks while paused")
    d.wait_until(lambda: grab_cell(first) != still, "and shows where it went")

    d.act(first, "video.close")
    d.act(second, "video.close")


def _resizing(d):
    # the source is 640x360: the frame goes down as the window does, and back
    block = _open_paused(d, d.media.shapes / "square.mp4", "square.mp4")

    if is_direct(block):
        # mpv draws at its window's size: the picture follows the cell
        for size in ((1280, 720), (320, 240), (1280, 720)):
            d.player.resize(*size)
            d.wait(0.5)
            _shaped(d, f"follows the cell at {size[0]}x{size[1]}", block, 16 / 9)

        d.act(block, "video.close")
        return

    d.player.resize(1280, 720)
    d.wait_until(lambda: _rendered_size(block) == (640, 360), "own size", SETTLE_S)

    d.player.resize(320, 240)
    d.stays(
        "mid-resize the frame stays and is scaled",
        lambda: _rendered_size(block) == (640, 360),
        0.05,
        lambda: _rendered_size(block),
    )
    _shaped(d, "scaled to the new size", block, 16 / 9)

    d.wait_until(
        lambda: _rendered_size(block)[0] < 640, "rendered for the new size", SETTLE_S
    )
    _shaped(d, "rendered for the new size", block, 16 / 9)
    d.shot("small", block)
    small = _rendered_size(block)

    # all it has if zoomed in far enough, and no more than the screen shows
    d.run(block, "active_block.do", "view.set_scale", 4.0)
    d.wait_until(lambda: _rendered_size(block) == (640, 360), "zoomed: all", SETTLE_S)
    d.run(block, "active_block.do", "view.set_scale", 1.0)
    d.wait_until(lambda: _rendered_size(block) == small, "not zoomed: small", SETTLE_S)

    d.player.resize(1280, 720)
    d.wait_until(lambda: _rendered_size(block) == (640, 360), "and back", SETTLE_S)

    d.act(block, "video.close")


def _shaped(d, what, block, ratio):
    box = picture_box(grab_cell(block))
    shape = box_ratio(box)
    d.check(what, abs(shape - ratio) < 0.05 * ratio, (box, round(shape, 3)))


def _difference(one: QImage, other: QImage) -> float:
    """How far apart two pictures the same size are, per colour, on average."""

    step_x, step_y = max(one.width() // 40, 1), max(one.height() // 40, 1)
    total = count = 0

    for y in range(step_y // 2, one.height(), step_y):
        for x in range(step_x // 2, one.width(), step_x):
            a, b = QColor(one.pixel(x, y)), QColor(other.pixel(x, y))
            total += (
                abs(a.red() - b.red())
                + abs(a.green() - b.green())
                + abs(a.blue() - b.blue())
            ) / 3
            count += 1

    return total / count


def _expected_zoom(whole: QImage, part: QRect) -> QImage:
    return whole.copy(part).scaled(
        whole.size(),
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )


def _zoom_and_pan(d):
    block = _open_paused(d, d.media.shapes / "square.mp4", "square.mp4")

    # the cell the picture's own shape, for a zoom to fill it edge to edge
    d.player.resize(800, 450)
    d.wait(0.4)
    frame = _driver(block)
    d.wait_until(lambda: frame.picture_rect() is not None, "placed")
    whole = grab_cell(block)
    size = whole.size()
    width, height = size.width(), size.height()

    d.note(f"cell {width}x{height}, picture at {frame.picture_rect()}")

    d.run(block, "active_block.do", "view.set_scale", 2.0)
    d.wait(0.4)
    d.shot("zoomed", frame)

    middle = QRect(width // 4, height // 4, width // 2, height // 2)
    off = _difference(grab_cell(block), _expected_zoom(whole, middle))
    d.check("zoomed in, it is the middle of the picture", off < PICTURE_SLACK, off)

    shift_before = block.video_params.shift
    d.act(block, "view.move.right")
    d.act(block, "view.move.right")
    d.act(block, "view.move.down")
    d.stays(
        "moved",
        lambda: block.video_params.shift != shift_before,
        0.2,
        lambda: block.video_params.shift,
    )

    source_x, source_y, source_w, source_h = frame.view_placement().source
    picture_w, picture_h = _picture_size(frame)
    part = QRect(
        round(source_x * width / picture_w),
        round(source_y * height / picture_h),
        round(source_w * width / picture_w),
        round(source_h * height / picture_h),
    )

    d.shot("moved", frame)
    off = _difference(grab_cell(block), _expected_zoom(whole, part))
    d.check(
        "moved, it is that part of the picture",
        off < PICTURE_SLACK,
        (off, part.getRect()),
    )

    d.act(block, "view.zoom.reset")
    d.check_soon(
        "zoom reset, the whole picture again",
        lambda: _difference(grab_cell(block), whole) < PICTURE_SLACK,
        lambda: _difference(grab_cell(block), whole),
    )

    d.act(block, "video.close")


def _shapes(d):
    shapes = d.media.shapes

    block = _open_paused(d, shapes / "wide_pixels.mp4", "wide_pixels.mp4")
    d.wait(0.3)
    d.shot("wide_pixels", _driver(block))
    _shaped(d, "pixels twice as wide, shown 16:9", block, 16 / 9)
    d.act(block, "video.close")

    block = _open_paused(d, shapes / "phone.mp4", "phone.mp4")
    d.wait(0.3)
    d.shot("phone", _driver(block))
    _shaped(d, "a file that says to turn it, shown 9:16", block, 9 / 16)
    d.act(block, "video.close")


def _closing(d):
    d.open(*d.media.clips)
    blocks = [d.wait_for_cell(name) for name in ("a.mp4", "b.mp4", "c.mp4")]

    d.act(blocks[1], "video.close")
    d.wait_until(lambda: len(d.cells) == 2, "b is closed")

    for block in blocks[0], blocks[2]:
        d.act(block, "playback.play_pause")
    before = blocks[0].time
    d.check_soon(
        "the others play on",
        lambda: blocks[0].time > before,
        lambda: (before, blocks[0].time),
    )

    d.open(d.media.clips[1])
    d.wait_for_cell("b.mp4")
    d.check("three again", len(d.cells) == 3)

    for block in list(d.cells):
        d.act(block, "video.close")


def _broken_file(d):
    broken = d.out / "broken.mp4"
    broken.write_bytes(b"this is not a video" * 1000)

    d.open(broken)
    d.wait_until(lambda: d.cell("broken.mp4").is_error, "the cell says it failed")
    d.note("the broken file", d.cell("broken.mp4"))
    d.act(d.cell("broken.mp4"), "video.close")


def _reload_all(d):
    d.open(*d.media.clips[:2])
    d.wait_for_cell("a.mp4")
    d.wait_for_cell("b.mp4")

    old = d.cell("a.mp4")
    d.act(old, "video.reload.all")
    d.wait_until(lambda: not old.is_playable or d.cell("a.mp4") is not old, "reloading")
    d.wait_for_cell("a.mp4")
    d.wait_for_cell("b.mp4")
    d.check("two again after Reload All", len(d.cells) == 2)
    d.wait_until(lambda: has_mpv_picture(d.cell("a.mp4")), "pictures again")
    d.shot("reloaded")


def _skipping_frames(d):
    def asks_for(block):
        return mpv_of(block).vd_lavc_skipframe

    block = d.cell("a.mp4")
    d.check("every frame to begin with", asks_for(block) == "default")

    d.change_setting("player/mpv_skip_frames", True)
    d.wait_until(lambda: asks_for(block) == "nonref", "skips, with no reload")

    d.act(block, "video.reload.all")
    d.wait_until(lambda: d.cell("a.mp4") is not block, "reloading")
    block = d.wait_for_cell("a.mp4")
    d.check("a video opened now skips too", asks_for(block) == "nonref")

    d.change_setting("player/mpv_skip_frames", False)
    d.wait_until(lambda: asks_for(block) == "default", "and back, with no reload")

    time_before = block.time
    d.act(block, "playback.play_pause")
    d.wait_until(lambda: block.time != time_before, "it still plays")


def _picture_quality(d):
    """Auto goes by the cell's size, which the window this runs in decides: only
    the two that hold whatever the size are checked."""

    def scales_with(block):
        return mpv_of(block).scale

    block = d.cell("a.mp4")
    # Software MPV scales on the CPU, its own way whatever the setting
    if mpv_player(block)._is_software:
        d.note("Software MPV: no picture quality to check")
        return

    own = mpv_player(block)._high_quality["scale"]

    d.change_setting("player/mpv_picture_quality", MpvPictureQuality.HIGH)
    d.wait_until(lambda: scales_with(block) == own, "mpv's own, with no reload")

    d.change_setting("player/mpv_picture_quality", MpvPictureQuality.FAST)
    d.wait_until(lambda: scales_with(block) == FAST["scale"], "and the fast way")

    time_before = block.time
    d.wait_until(lambda: block.time != time_before, "it plays on")

    d.change_setting("player/mpv_picture_quality", MpvPictureQuality.AUTO)
