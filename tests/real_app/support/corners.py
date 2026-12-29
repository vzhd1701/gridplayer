"""A clip with a colour in each corner, which every turn and flip only moves about."""

from PyQt6.QtCore import QRect
from PyQt6.QtGui import QColor, QImage

from gridplayer.params.static import VideoTransform
from gridplayer.utils.video.screenshots import transformed_image
from tests.real_app.media import ffmpeg
from tests.real_app.support.pictures import grab_cell

CLIP_W, CLIP_H = 640, 360

# what the file says to turn it by, and how to tell ffmpeg, anticlockwise
FILE_TURNS = {
    VideoTransform.ROTATE_90: "270",
    VideoTransform.ROTATE_180: "180",
    VideoTransform.ROTATE_270: "90",
}

# what's in each corner of the clip: the turns and flips only move these about
CORNERS = {
    "top_left": "red",
    "top_right": "green",
    "bottom_left": "blue",
    "bottom_right": "white",
}

# how close a corner's colour has to be, the video having been through a codec
COLOR_SLACK = 110


def corners_clip(d, file_turn=VideoTransform.NONE):
    plain = d.out / "corners.mp4"

    if not plain.exists():
        boxes = ",".join(
            f"drawbox=x={x}:y={y}:w={CLIP_W // 2}:h={CLIP_H // 2}:color={color}:t=fill"
            for (x, y), color in zip(
                (
                    (0, 0),
                    (CLIP_W // 2, 0),
                    (0, CLIP_H // 2),
                    (CLIP_W // 2, CLIP_H // 2),
                ),
                CORNERS.values(),
                strict=True,
            )
        )

        ffmpeg(
            "-f", "lavfi", "-i",
            f"color=gray:size={CLIP_W}x{CLIP_H}:rate=30:duration=4",
            "-vf", boxes,
            "-c:v", "libx264", "-pix_fmt", "yuv420p", plain, cwd=d.out,
        )  # fmt: skip

    if file_turn == VideoTransform.NONE:
        return plain

    turned = d.out / f"corners_{file_turn.name}.mp4"

    if not turned.exists():
        ffmpeg(
            "-display_rotation:v:0", FILE_TURNS[file_turn],
            "-i", plain, "-c", "copy", turned, cwd=d.out,
        )  # fmt: skip

    return turned


def picture_rect(block) -> QRect | None:
    placement = block.video_driver.view_placement()

    if placement is None:
        return None

    return QRect(*(round(side) for side in placement.target))


def corners_on_show(block):
    rect = picture_rect(block)

    if rect is None:
        return None

    return corners_of(grab_cell(block), rect)


def corners_of(image: QImage, rect: QRect):
    """The name of the colour nearest what's in each of the four corners."""

    left, top = rect.left(), rect.top()
    width, height = rect.width(), rect.height()

    spots = {
        "top_left": (left + width // 4, top + height // 4),
        "top_right": (left + width * 3 // 4, top + height // 4),
        "bottom_left": (left + width // 4, top + height * 3 // 4),
        "bottom_right": (left + width * 3 // 4, top + height * 3 // 4),
    }

    return {corner: _nearest(image.pixelColor(*spot)) for corner, spot in spots.items()}


def _nearest(color: QColor) -> str | None:
    def far(name):
        known = QColor(name)
        return (
            abs(known.red() - color.red())
            + abs(known.green() - color.green())
            + abs(known.blue() - color.blue())
        )

    # ffmpeg's green is half lit
    near = {
        name: far("#008000" if name == "green" else name) for name in CORNERS.values()
    }
    best = min(near, key=near.get)

    return best if near[best] < COLOR_SLACK else None


def corners_after(transform, file_turn=VideoTransform.NONE):
    """Where the colours should be: the corners as an image, what's picked done to
    the frame as stored, and the file's turn after that, as the VLC drivers have
    it. A flip on a file on its side comes out the other way on screen."""

    image = QImage(2, 2, QImage.Format.Format_RGB32)
    image.setPixelColor(0, 0, QColor("red"))
    image.setPixelColor(1, 0, QColor("green"))
    image.setPixelColor(0, 1, QColor("blue"))
    image.setPixelColor(1, 1, QColor("white"))

    image = transformed_image(image, transform)
    image = transformed_image(image, file_turn)

    def name(x, y):
        return QColor(image.pixelColor(x, y)).name()

    names = {
        "#ff0000": "red",
        "#008000": "green",
        "#00ff00": "green",
        "#0000ff": "blue",
        "#ffffff": "white",
    }

    return {
        "top_left": names[name(0, 0)],
        "top_right": names[name(1, 0)],
        "bottom_left": names[name(0, 1)],
        "bottom_right": names[name(1, 1)],
    }
