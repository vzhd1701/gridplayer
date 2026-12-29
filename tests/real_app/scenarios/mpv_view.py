"""The picture on the mpv driver: every turn and flip comes out the way round the
VLC drivers have it, on files that say to turn it as well, with a crop and a zoom
going by the picture as shown. A screenshot has all the picture's pixels, however
small its cell. Many cells loaded paused all get their picture. Zooms and sync go
by the picture too, and a paused live stream stays up."""

from PyQt6.QtCore import QPoint, QRect
from PyQt6.QtGui import QImage

from gridplayer.params.static import VideoAnchor, VideoCellViewMode, VideoTransform
from tests.real_app.composed import is_direct
from tests.real_app.media import ffmpeg
from tests.real_app.support.cells import close_video, open_video
from tests.real_app.support.corners import (
    CLIP_W,
    FILE_TURNS,
    _nearest,
    corners_after,
    corners_clip,
    corners_of,
    corners_on_show,
    picture_rect,
)
from tests.real_app.support.pictures import grab_cell, take_screenshot

SETTINGS = {
    "player/video_driver": "mpv_hw",
    "video_defaults/cell_view_mode": "fit",
    "video_defaults/initial_state": "paused",
}

SMALL_CELLS = 16

LIVE_SECONDS = 30


def scenario(d):
    _turns_and_flips(d)

    _crop_on_a_flip(d)
    _zoom_on_a_flip(d)
    _view_modes_on_a_flip(d)

    _zoom_to_selection(d)
    _zoom_to_cursor(d)
    _sync_view(d)

    _screenshots(d)

    _live_pause(d)


def _surface(block):
    return block.video_driver.video_surface


def _has_frame(block) -> bool:
    """Whether a frame is on show: mpv drawing into its own window (Direct) has
    one as soon as it says how big the picture is."""

    if is_direct(block):
        return block.is_video_initialized

    return _surface(block).has_frame()


def _wait_for_transform(d, block, transform):
    block.set_transform(transform)

    d.wait_until(
        lambda: (
            block.is_video_initialized
            and block.video_params.transform == transform
            and _has_frame(block)
            and corners_on_show(block) is not None
        ),
        f"it's shown {transform.name}",
    )
    # the frame at its new size
    d.wait(0.3)


def _turns_and_flips(d):
    for file_turn in (VideoTransform.NONE, *FILE_TURNS):
        block = open_video(d, corners_clip(d, file_turn))

        # before any transform is asked for, which opens it again with its track
        # known: the software renderer turns it by a filter set as it preloads
        d.wait_until(
            lambda block=block: (
                _has_frame(block) and corners_on_show(block) is not None
            ),
            "it's shown",
        )
        as_opened = corners_after(VideoTransform.NONE, file_turn)
        d.stays(
            f"file {file_turn.name}: as first opened",
            lambda block=block, corners=as_opened: corners_on_show(block) == corners,
            0.3,
            lambda block=block: corners_on_show(block),
        )

        for transform in (
            VideoTransform.NONE,
            VideoTransform.ROTATE_90,
            VideoTransform.ROTATE_180,
            VideoTransform.ROTATE_270,
            VideoTransform.HFLIP,
            VideoTransform.VFLIP,
            VideoTransform.TRANSPOSE,
            VideoTransform.ANTITRANSPOSE,
        ):
            what = f"file {file_turn.name}, {transform.name}"
            expected = corners_after(transform, file_turn)

            _wait_for_transform(d, block, transform)

            rect = picture_rect(block)
            is_tall = (transform in _SIDEWAYS) != (file_turn in _SIDEWAYS)

            d.check(
                f"{what}: the shape", (rect.height() > rect.width()) == is_tall, rect
            )
            d.check(
                f"{what}: the colours",
                corners_on_show(block) == expected,
                (corners_on_show(block), expected),
            )

            image = take_screenshot(d, block)
            whole = QRect(0, 0, image.width(), image.height())

            d.check(
                f"{what}: the screenshot",
                corners_of(image, whole) == expected,
                (corners_of(image, whole), expected),
            )

        close_video(d, block)


_SIDEWAYS = {
    VideoTransform.ROTATE_90,
    VideoTransform.ROTATE_270,
    VideoTransform.TRANSPOSE,
    VideoTransform.ANTITRANSPOSE,
}


def _crop_on_a_flip(d):
    block = open_video(d, corners_clip(d))

    _wait_for_transform(d, block, VideoTransform.HFLIP)

    # the left half of the picture as shown, which holds the clip's right half
    block.view.crop(CLIP_W // 2, 0, 0, 0)

    d.check_soon(
        "a crop on a flip goes by the picture as shown",
        lambda: set(corners_on_show(block).values()) == {"red", "blue"},
        lambda: corners_on_show(block),
    )

    close_video(d, block)


def _zoom_on_a_flip(d):
    block = open_video(d, corners_clip(d))

    _wait_for_transform(d, block, VideoTransform.VFLIP)

    rect = picture_rect(block)
    # what's top left as shown is the clip's bottom left
    part = QRect(
        rect.left() + rect.width() // 10,
        rect.top() + rect.height() // 10,
        rect.width() // 4,
        rect.height() // 4,
    )
    block.view.zoom_to_selection(part.translated(block.video_driver.pos()))

    d.check_soon(
        "a zoom on a flip goes by the picture as shown",
        lambda: set(corners_on_show(block).values()) == {"blue"},
        lambda: corners_on_show(block),
    )

    close_video(d, block)


def _view_modes_on_a_flip(d):
    """On a picture turned and flipped: tall, in a wide cell, with red and blue on
    top and green and white below it, red and green on its left."""

    block = open_video(d, corners_clip(d))

    _wait_for_transform(d, block, VideoTransform.TRANSPOSE)

    whole = {
        "top_left": "red",
        "top_right": "blue",
        "bottom_left": "green",
        "bottom_right": "white",
    }

    def shown(what, expected):
        d.wait(0.3)
        colors = corners_on_show(block)
        d.check(what, colors == expected, colors)

    rect = picture_rect(block)
    d.check(
        "Fit: narrower than the cell", rect.width() < block.video_driver.width(), rect
    )
    d.check(
        "with black beside it",
        _nearest(grab_cell(block).pixelColor(rect.left() // 2, rect.height() // 2))
        is None
        and grab_cell(block).pixelColor(rect.left() // 2, rect.height() // 2).value()
        < 30,
    )
    shown("Fit: all of it", whole)

    block.view.set_anchor(VideoAnchor.LEFT)
    d.check_soon(
        "Fit, anchored left: against the left", lambda: picture_rect(block).left() == 0
    )
    shown("and still all of it", whole)
    block.view.set_anchor(VideoAnchor.CENTER)

    block.view.set_shift_past_edges(True)
    block.view.shift_by(100, 0)
    shown(
        "past the edges: on its way off the right, its left half is left",
        {
            "top_left": "red",
            "top_right": "red",
            "bottom_left": "green",
            "bottom_right": "green",
        },
    )
    block.view.shift_reset()
    block.view.set_shift_past_edges(False)

    block.view.shift_by(100, 0)
    d.stays(
        "not past the edges: stays where all of it is on show",
        lambda: picture_rect(block).right() < block.video_driver.width(),
        0.3,
        lambda: picture_rect(block),
    )
    block.view.shift_reset()

    block.view.set_cell_view_mode(VideoCellViewMode.STRETCH)
    d.check_soon(
        "Stretch: the whole cell",
        lambda: picture_rect(block).width() == block.video_driver.width(),
        lambda: picture_rect(block),
    )
    shown("and all of the picture", whole)

    block.view.set_cell_view_mode(VideoCellViewMode.FILL)
    shown("Fill: the middle has a bit of all four", whole)

    block.view.set_anchor(VideoAnchor.TOP)
    shown(
        "Fill, anchored to the top: only the top",
        {
            "top_left": "red",
            "top_right": "blue",
            "bottom_left": "red",
            "bottom_right": "blue",
        },
    )

    block.view.set_anchor(VideoAnchor.BOTTOM)
    shown(
        "Fill, anchored to the bottom: only the bottom",
        {
            "top_left": "green",
            "top_right": "white",
            "bottom_left": "green",
            "bottom_right": "white",
        },
    )

    close_video(d, block)


def _zoom_to_selection(d):
    block = open_video(d, corners_clip(d))
    d.wait_until(lambda: picture_rect(block) is not None, "it's placed")

    rect = picture_rect(block)
    part = QRect(
        rect.left() + rect.width() * 6 // 10,
        rect.top() + rect.height() * 6 // 10,
        rect.width() // 4,
        rect.height() // 4,
    )

    block.view.zoom_to_selection(part.translated(block.video_driver.pos()))

    d.check_soon(
        "zoom to selection shows what was selected",
        lambda: set(corners_on_show(block).values()) == {"white"},
        lambda: corners_on_show(block),
    )

    close_video(d, block)


def _zoom_to_cursor(d):
    block = open_video(d, corners_clip(d))
    d.wait_until(lambda: picture_rect(block) is not None, "it's placed")

    d.act(block, "view.zoom.to_cursor")

    rect = picture_rect(block)
    # over the green, top right, as a context menu would have opened
    spot = QPoint(rect.left() + rect.width() * 7 // 8, rect.top() + rect.height() // 8)

    block.ctx.context_menu_pos = block.video_driver.mapToGlobal(spot)
    for _ in range(12):
        d.act(block, "view.zoom.in")
    block.ctx.context_menu_pos = None

    def is_on_the_green():
        colors = corners_on_show(block)
        return colors["top_right"] == "green" and "white" not in colors.values()

    d.check_soon(
        "zoom to cursor stays on what's under it",
        is_on_the_green,
        lambda: corners_on_show(block),
    )

    d.act(block, "view.zoom.reset")
    d.act(block, "view.zoom.to_cursor")

    close_video(d, block)


def _sync_view(d):
    first = open_video(d, corners_clip(d))
    d.wait_until(lambda: picture_rect(first) is not None, "the first is placed")

    d.open(corners_clip(d))
    d.wait_until(lambda: len(d.cells) == 2, "both are there")
    second = next(cell for cell in d.cells if cell is not first)
    d.wait_until(lambda: picture_rect(second) is not None, "the second is placed")

    rect = picture_rect(first)
    part = QRect(
        rect.left() + rect.width() // 10,
        rect.top() + rect.height() * 6 // 10,
        rect.width() // 4,
        rect.height() // 4,
    )

    first.view.zoom_to_selection(part.translated(first.video_driver.pos()))
    d.wait(0.3)

    first.view.sync_others()

    d.check_soon(
        "the other shows the same part of its picture",
        lambda: set(corners_on_show(second).values()) == {"blue"},
        lambda: corners_on_show(second),
    )

    close_video(d, first)
    close_video(d, second)


def _detailed_clip(d):
    path = d.out / "stripes.mp4"

    if not path.exists():
        ffmpeg(
            "-f", "lavfi", "-i", "color=gray:size=1280x720:rate=30:duration=4",
            "-vf", "geq=lum='if(mod(floor(X/2),2),220,30)':cb=128:cr=128",
            "-c:v", "libx264", "-qp", "4", "-pix_fmt", "yuv420p", path, cwd=d.out,
        )  # fmt: skip

    return path


def _sharpness(image: QImage) -> float:
    """How much next pixels differ, along a row out of the middle of the picture."""

    row = image.height() // 2
    width = image.width()

    total = sum(
        abs(image.pixelColor(x, row).red() - image.pixelColor(x + 1, row).red())
        for x in range(width // 4, width * 3 // 4)
    )

    return total / (width // 2)


def _screenshots(d):
    path = _detailed_clip(d)

    # Small cells, each with a frame much smaller than the picture. Opened at
    # once they keep the render thread past what mpv waits for a frame, which
    # loaded paused is the only one coming.
    for _ in range(SMALL_CELLS):
        d.open(path)

    d.wait_until(
        lambda: (
            len(d.cells) == SMALL_CELLS
            and all(cell.is_video_initialized for cell in d.cells)
        ),
        "they're all in",
        60,
    )

    block = d.cells[0]
    surface = _surface(block)
    # MPV's Direct output: mpv draws at its window's size, no frame of the app's
    is_rendered = hasattr(surface, "frame_size")

    if is_rendered:
        d.wait_until(
            lambda: 0 < surface.frame_size()[0] < 1280 / 2,
            "its frame is what the cell needs",
            5,
        )
        small = surface.frame_size()
        d.note(f"the frame in a small cell: {small}")

    for is_playing in (False, True):
        what = "playing" if is_playing else "paused"

        if is_playing:
            d.act(block, "playback.play_pause")
            d.wait_until(lambda: not block.video_params.is_paused, "it plays")

        image = take_screenshot(d, block)

        d.check(
            f"{what}: a screenshot is the picture's own size",
            (image.width(), image.height()) == (1280, 720),
            (image.width(), image.height()),
        )
        d.check(
            f"{what}: and has its detail",
            _sharpness(image) > 60,
            _sharpness(image),
        )
        if not is_rendered:
            continue

        # to within a pixel: the first size can be from before the cell had settled
        d.wait_until(
            lambda s=small: (
                abs(surface.frame_size()[0] - s[0]) <= 1
                and abs(surface.frame_size()[1] - s[1]) <= 1
            ),
            f"{what}: the frame goes back",
            5,
        )
        d.note(f"{what}: the frame is back at {surface.frame_size()}")

    d.act(block, "playback.play_pause")

    # two at once both get theirs
    folder = d.out / "screenshots"
    before = set(folder.glob("*"))
    d.act(block, "video.screenshot")
    d.act(block, "video.screenshot")
    d.wait_until(lambda: len(set(folder.glob("*")) - before) == 2, "two are saved", 5)

    for cell in list(d.cells):
        close_video(d, cell)

    # with a crop on a flip, what's left of what's shown
    corners = open_video(d, corners_clip(d))
    _wait_for_transform(d, corners, VideoTransform.HFLIP)
    corners.view.crop(CLIP_W // 2, 0, 0, 0)

    d.wait(0.3)

    image = take_screenshot(d, corners)
    colors = corners_of(image, QRect(0, 0, image.width(), image.height()))

    d.check(
        "a crop on a flip: its screenshot is what's left",
        set(colors.values()) == {"red", "blue"},
        colors,
    )

    close_video(d, corners)


def _no_length_clip(d):
    """Plays as live does: bare H.264 has no length to tell, and moves all the time."""

    path = d.out / "no_length.h264"

    if not path.exists():
        ffmpeg(
            "-f", "lavfi", "-i",
            f"testsrc2=size=320x180:rate=25:duration={LIVE_SECONDS}",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-f", "h264", path, cwd=d.out,
        )  # fmt: skip

    return path


def _lit_points(image: QImage) -> int:
    """How many of a grid of points across a picture aren't black."""

    return sum(
        1
        for x in range(1, 10)
        for y in range(1, 10)
        if image.pixelColor(x * image.width() // 10, y * image.height() // 10).value()
        > 40
    )


def _live_pause(d):
    block = open_video(d, _no_length_clip(d))

    d.wait_until(lambda: block.is_live, "it's live")

    if block.video_params.is_paused:
        d.act(block, "playback.play_pause")

    d.wait_until(lambda: not block.video_params.is_paused, "it plays")
    d.wait(0.5)

    d.act(block, "playback.play_pause")
    d.wait_until(lambda: block.video_params.is_paused, "it pauses")

    d.stays("the last frame stays up", lambda: _has_frame(block), 0.3)
    picture = grab_cell(block)
    if is_direct(block):
        # mpv's own window shows nothing once the stream is let go of
        d.check(
            "its last picture is put up over it",
            block.video_driver.pause_snapshot.isVisible(),
        )
    else:
        d.check(
            "nothing's put over it",
            not block.video_driver.pause_snapshot.isVisible(),
        )

    d.stays("and doesn't change", lambda: grab_cell(block) == picture, 1.5)

    d.shot("live_paused", block)

    # Reloaded paused, it comes back with a picture up: Direct's window shows
    # nothing once the stream is let go of, and its picture is taken first
    d.act(block, "video.reload")
    d.wait_until(
        lambda: block.is_video_initialized and block.video_params.is_paused,
        "reloaded, paused",
    )
    d.check_soon("and a picture is up", lambda: _lit_points(grab_cell(block)) > 0)

    # Played and paused again at once, before mpv is back: no picture to take
    # then, and the one up stays
    d.act(block, "playback.play_pause")
    d.act(block, "playback.play_pause")
    d.wait_until(lambda: block.video_params.is_paused, "paused again at once")
    d.stays("the picture stays up", lambda: _lit_points(grab_cell(block)) > 0, 1.5)
    picture = grab_cell(block)

    d.act(block, "playback.play_pause")
    d.wait_until(lambda: not block.video_params.is_paused, "it plays again")
    d.wait_until(lambda: grab_cell(block) != picture, "and moves on", 5)

    close_video(d, block)
