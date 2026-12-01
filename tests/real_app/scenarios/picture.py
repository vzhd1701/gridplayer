"""A video's picture changed as it plays: brighter, greyer, inverted, sepia,
then as it was, in what the app's screenshot saves of a paused video; and
kept through a reload."""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage

from gridplayer.models.video_picture import VideoPicture

SETTINGS = {
    "video_defaults/cell_view_mode": "fit",
    "video_defaults/initial_state": "paused",
}

# how far two screenshots of the same picture can be apart, of 255
SLACK = 6


def scenario(d):
    clip = d.media.clips[0]
    d.open(clip)
    b = d.wait_for_cell(clip.name)
    d.wait_until(lambda: b.is_playable, "the video is open")

    plain = _screenshot(d, b)
    plain_light, plain_colour = _light(plain), _colour(plain)
    d.check("it has colour to take away", plain_colour > 20, plain_colour)

    b.set_picture(VideoPicture(brightness=40))
    brighter = _light(_screenshot(d, b))
    d.check("brighter", brighter > plain_light + 30, (plain_light, brighter))

    b.set_picture(VideoPicture(saturation=-100))
    grey = _screenshot(d, b)
    d.check("grey", _colour(grey) < 6, _colour(grey))

    b.set_picture(VideoPicture(invert=True))
    inverted = _light(_screenshot(d, b))
    d.check(
        "inverted",
        abs(inverted - (255 - plain_light)) < 2 * SLACK,
        (plain_light, inverted),
    )

    b.set_picture(VideoPicture(grayscale=True, sepia=True))
    sepia = _screenshot(d, b)
    d.check(
        "one warm tint",
        _warmth(sepia) > 15 and abs(_colour(sepia) - _warmth(sepia)) < SLACK,
        (_colour(sepia), _warmth(sepia)),
    )

    b.set_picture(VideoPicture())
    again = _screenshot(d, b)
    d.check(
        "as it was",
        abs(_light(again) - plain_light) < SLACK
        and abs(_colour(again) - plain_colour) < SLACK,
        (_light(again), plain_light),
    )

    b.set_picture(VideoPicture(brightness=40))
    b.reload()
    d.wait_until(
        lambda: b.is_playable and b.video_params.picture.brightness == 40,
        "open again",
    )
    reloaded = _light(_screenshot(d, b))
    d.check("still brighter", reloaded > plain_light + 30, (plain_light, reloaded))


def _screenshot(d, b) -> QImage:
    folder = d.out / "screenshots"
    before = set(folder.glob("*")) if folder.is_dir() else set()
    found = []

    def taken() -> bool:
        if folder.is_dir():
            for path in set(folder.glob("*")) - before:
                image = QImage(str(path))
                if not image.isNull():
                    found.append(image)
                    return True
        return False

    # what's shown after a change is the next picture VLC makes
    d.pump(1)
    d.act(b, "Take Screenshot")
    d.wait_until(taken, "the screenshot is saved")

    return found[0]


def _pixels(image: QImage):
    small = image.scaled(
        32,
        32,
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    return [small.pixelColor(x, y) for x in range(32) for y in range(32)]


def _light(image: QImage) -> float:
    pixels = _pixels(image)
    return sum(c.red() + c.green() + c.blue() for c in pixels) / (3 * len(pixels))


def _colour(image: QImage) -> float:
    """How far from grey, on average."""

    pixels = _pixels(image)
    return sum(
        max(c.red(), c.green(), c.blue()) - min(c.red(), c.green(), c.blue())
        for c in pixels
    ) / len(pixels)


def _warmth(image: QImage) -> float:
    """How much redder than blue, on average."""

    pixels = _pixels(image)
    return sum(c.red() - c.blue() for c in pixels) / len(pixels)
