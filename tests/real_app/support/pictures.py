"""What a cell shows, and what its screenshot saves."""

from PyQt6.QtGui import QImage

from tests.real_app.composed import grab_composed, has_own_window_video
from tests.real_app.support.cells import open_video

# how far a shape may be from the one asked for: a picture a few hundred pixels
# across, to the pixel or so
SHAPE_SLACK = 0.03


def grab_cell(block) -> QImage:
    if has_own_window_video(block.video_driver):
        return grab_composed(block.video_driver)

    return block.video_driver.grab().toImage()


def picture_box(image: QImage):
    """The lit part, (left, right, top, bottom), on a row and a column through the
    middle; None where nothing is lit."""

    width, height = image.width(), image.height()

    def lit(x, y):
        color = image.pixelColor(x, y)
        return color.red() + color.green() + color.blue() > 90

    xs = [x for x in range(width) if lit(x, height // 2)]
    ys = [y for y in range(height) if lit(width // 2, y)]

    if not xs or not ys:
        return None

    return min(xs), max(xs) + 1, min(ys), max(ys) + 1


def box_ratio(box) -> float:
    if box is None:
        return 0.0

    left, right, top, bottom = box
    return (right - left) / (bottom - top)


def shown_ratio(block) -> float:
    """The shape the cell shows its picture in, 0 with none on show."""

    return box_ratio(picture_box(grab_cell(block)))


def shoot_picture(d, block, name):
    """Where the picture is in the cell, kept as a screenshot of that name."""

    box = picture_box(QImage(str(d.shot(name, block.video_driver))))
    d.note(f"{name}: {box}, sar {block.video_driver.media.cur_video_track.sar}")
    return box


def open_picture(d, path):
    """The video, with its picture on show."""

    block = open_video(d, path)
    # the loading status off it too: on MPV's Direct output, captured as Windows
    # composes it, the status is in the picture
    d.wait_until(
        lambda: (
            not block.video_status.isVisible()
            and picture_box(grab_cell(block)) is not None
        ),
        "a picture is on show",
    )
    return block


def as_number(ratio: str) -> float:
    """4:3 as 1.333"""

    width, height = ratio.split(":")
    return float(width) / float(height)


def check_shape(d, what, box, ratio: float) -> None:
    d.check(
        what,
        box is not None and abs(box_ratio(box) - ratio) < SHAPE_SLACK,
        (box, round(box_ratio(box), 3), round(ratio, 3)),
    )


def take_screenshot(d, block) -> QImage:
    """The app's own, as it was saved."""

    folder = d.out / "screenshots"
    before = set(folder.glob("*")) if folder.is_dir() else set()
    found = []

    def saved():
        for path in set(folder.glob("*")) - before if folder.is_dir() else ():
            image = QImage(str(path))
            if not image.isNull():
                found.append(image)
                return True
        return False

    d.act(block, "video.screenshot")
    d.wait_until(saved, "the screenshot is saved")

    return found[0]


def screenshot_box(d, block) -> tuple[int, int, int, int]:
    """The app's screenshot, taken now, as the box all of it fills."""

    image = take_screenshot(d, block)
    return 0, image.width(), 0, image.height()


def frame_bytes(block) -> bytes:
    """What the frame has to show, none of what's over it."""

    image = block.video_driver.shown_frame_image()

    if image is None:
        return b""

    bits = image.bits()
    bits.setsize(image.sizeInBytes())

    return bytes(bits)


def wait_for_motion(d, block) -> bool:
    d.wait_until(lambda: frame_bytes(block), "there's a picture")

    start = frame_bytes(block)

    return d.wait_until(lambda: frame_bytes(block) != start, "the picture moves")
