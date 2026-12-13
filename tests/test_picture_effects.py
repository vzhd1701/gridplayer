"""Picture values done by Qt on a picture, as mpv's shader does them."""

import math
import random

import pytest
from PyQt6.QtGui import QColor, QImage

from gridplayer.models.video_picture import VideoPicture
from gridplayer.mpv_player.picture import (
    GRAIN_SHADER_MAX,
    LUMA,
    SEPIA_BLUE,
    SEPIA_RED,
    grain_share,
    sepia_share,
)
from gridplayer.utils import picture_effects
from gridplayer.utils.picture_effects import changed

# how far from the shader's sums a colour may be, in levels of 255: each
# step rounds to a level
_NEAR = 2.5


def _clamp(value: float) -> float:
    return min(max(value, 0.0), 1.0)


def _light(rgb) -> float:
    return sum(c * w for c, w in zip(rgb, LUMA, strict=True))


def _shader(rgb, picture: VideoPicture, around=()):
    """mpv_player/picture.py's shader, a pixel at a time (no grain)."""

    r, g, b = rgb

    if picture.sharpen and around:
        add = picture.sharpen_strength * (
            _light((r, g, b)) - sum(_light(a) for a in around) / 8
        )
        r, g, b = (_clamp(c + add) for c in (r, g, b))

    if picture.sepia:
        light = _light((r, g, b))
        blue = -sepia_share(picture) * SEPIA_BLUE
        red = sepia_share(picture) * SEPIA_RED
        r, g, b = (
            _clamp(light + 1.5748 * red),
            _clamp(light - 0.1873 * blue - 0.4681 * red),
            _clamp(light + 1.8556 * blue),
        )

    if picture.posterize:
        levels = picture.posterize_levels
        r, g, b = (
            min(math.floor(c * levels), levels - 1) / (levels - 1) for c in (r, g, b)
        )

    if picture.invert:
        r, g, b = 1 - r, 1 - g, 1 - b

    if picture.is_adjust_shown:
        y = _light((r, g, b))
        u = (b - y) / 1.8556
        v = (r - y) / 1.5748
        y = _clamp(
            (y - 0.5) * (1 + picture.contrast / 100) + 0.5 + picture.brightness / 100
        ) ** (1 / 8 ** (picture.gamma / 100))
        turn = math.radians(picture.hue * 1.8)
        factor = 1 + picture.saturation_shown / 100
        cos, sin = math.cos(turn) * factor, math.sin(turn) * factor
        u2 = u * cos + v * sin
        v2 = v * cos - u * sin
        r, g, b = (
            _clamp(y + 1.5748 * v2),
            _clamp(y - 0.1873 * u2 - 0.4681 * v2),
            _clamp(y + 1.8556 * u2),
        )

    return r, g, b


def _noise_picture(width=24, height=16, seed=1) -> QImage:
    data = random.Random(seed).randbytes(width * height * 4)
    return QImage(data, width, height, width * 4, QImage.Format.Format_RGB32).copy()


def _soft_picture(width=24, height=16) -> QImage:
    """Colours as a photo's: far from black, white and each other."""

    image = QImage(width, height, QImage.Format.Format_RGB32)
    for y in range(height):
        for x in range(width):
            image.setPixelColor(
                x,
                y,
                QColor(
                    int(90 + 80 * math.sin(x / 5)),
                    int(110 + 60 * math.cos(y / 4)),
                    int(100 + 50 * math.sin((x + y) / 6)),
                ),
            )
    return image


def _rgb(image: QImage, x, y):
    c = image.pixelColor(x, y)
    return c.redF(), c.greenF(), c.blueF()


def _furthest_from_shader(image: QImage, picture: VideoPicture) -> float:
    shown = changed(image, picture)
    furthest = 0.0

    # the edge is left out: sharpen leaves it as it is
    for y in range(1, image.height() - 1):
        for x in range(1, image.width() - 1):
            around = [
                _rgb(image, x + dx, y + dy)
                for dx in (-1, 0, 1)
                for dy in (-1, 0, 1)
                if dx or dy
            ]
            wanted = _shader(_rgb(image, x, y), picture, around)
            got = _rgb(shown, x, y)
            furthest = max(
                furthest, *(abs(w - g) * 255 for w, g in zip(wanted, got, strict=True))
            )

    return furthest


@pytest.mark.parametrize(
    "values",
    [
        {"brightness": 30},
        {"brightness": -40},
        {"contrast": 50},
        {"contrast": -60},
        {"gamma": 40},
        {"gamma": -70},
        {"saturation": 80},
        {"saturation": -50},
        {"saturation": -100},
        {"hue": 40},
        {"hue": -100, "saturation": 100},
        {"grayscale": True},
        {"sepia": True},
        {"sepia": True, "sepia_amount": 100},
        {"posterize": True},
        {"posterize": True, "posterize_levels": 2},
        {"invert": True},
        {"sharpen": True},
        {"sharpen": True, "sharpen_amount": 100},
        # the light changed before the colour is turned, nothing cut off
        # between: saturated colours go past white on the way
        {"brightness": 20, "saturation": 30},
        {"contrast": 40, "hue": 30},
        {"brightness": -30, "saturation": 60},
        {"saturation": 100, "hue": 100, "gamma": -80},
        {"invert": True, "brightness": 20, "hue": 30},
        {"sepia": True, "grayscale": True, "contrast": 30},
        {"grayscale": True, "contrast": 50},
        {"posterize": True, "posterize_levels": 3, "saturation": 50},
        # posterize not after another: a level off on the way is a step off
        {"sharpen": True, "sepia": True, "invert": True, "hue": 20},
    ],
)
@pytest.mark.parametrize("made", [_noise_picture, _soft_picture])
def test_a_picture_changed_as_mpvs_shader_does(made, values):
    assert _furthest_from_shader(made(), VideoPicture(**values)) <= _NEAR


def test_a_picture_unchanged_is_the_same():
    image = _noise_picture()

    assert changed(image, VideoPicture()) is image


def test_sharpen_leaves_a_flat_picture_and_the_edge_alone():
    flat = QImage(8, 8, QImage.Format.Format_RGB32)
    flat.fill(QColor(120, 60, 200))

    shown = changed(flat, VideoPicture(sharpen=True, sharpen_amount=100))
    assert shown == flat

    noise = _noise_picture(8, 8)
    shown = changed(noise, VideoPicture(sharpen=True, sharpen_amount=100))
    for x in range(8):
        assert shown.pixel(x, 0) == noise.pixel(x, 0)
        assert shown.pixel(0, x) == noise.pixel(0, x)
        assert shown.pixel(x, 7) == noise.pixel(x, 7)
        assert shown.pixel(7, x) == noise.pixel(7, x)


def _grey(level) -> QImage:
    image = QImage(64, 64, QImage.Format.Format_RGB32)
    image.fill(QColor(level, level, level))
    return image


def _levels(image: QImage) -> list[int]:
    return [
        image.pixelColor(x, y).green()
        for y in range(image.height())
        for x in range(image.width())
    ]


def test_grain_is_noise_in_the_light_as_strong_as_the_shaders():
    picture = VideoPicture(grain=True, grain_amount=100)
    shown = changed(_grey(128), picture)

    levels = _levels(shown)
    mean = sum(levels) / len(levels)
    spread = max(levels) - min(levels)

    # the light kept on the whole, the noise as wide as the shader's
    assert abs(mean - 128) < 1
    wanted = GRAIN_SHADER_MAX * grain_share(picture) * 255
    assert wanted - 2 <= spread <= wanted + 2
    # grey stays grey
    colour = shown.pixelColor(3, 3)
    assert colour.red() == colour.green() == colour.blue()


def test_grain_is_the_same_for_the_same_seed_only():
    picture = VideoPicture(grain=True)

    assert changed(_grey(128), picture, seed=3) == changed(_grey(128), picture, seed=3)
    assert changed(_grey(128), picture, seed=3) != changed(_grey(128), picture, seed=4)


def test_a_big_picture_done_in_bands_is_done_as_whole(monkeypatch):
    image = _noise_picture(16, 40)
    picture = VideoPicture(sharpen=True, contrast=30, hue=40, sepia=True)

    whole = changed(image, picture)

    monkeypatch.setattr(picture_effects, "_BAND_PIXELS", 16 * 7)
    banded = changed(image, picture)

    assert banded == whole


def test_a_colour_space_qt_refuses_leaves_the_colours(monkeypatch, caplog):
    def refused(*_):
        return picture_effects.QColorSpace()

    monkeypatch.setattr(picture_effects, "_space", refused)
    image = _soft_picture()

    shown = changed(image, VideoPicture(hue=40))

    assert shown == image
    assert "no colour space" in caplog.text


@pytest.mark.parametrize(
    "values",
    [{"sharpen": True}, {"grain": True}, {"invert": True}, {"posterize": True}],
)
def test_the_picture_given_is_left_as_it_is(values):
    image = _noise_picture()
    kept = image.copy()

    changed(image, VideoPicture(**values))

    assert image == kept


def test_a_picture_that_cannot_be_changed_is_shown_as_it_is(mocker, caplog):
    mocker.patch(
        "gridplayer.utils.picture_effects._changed_band", side_effect=MemoryError
    )
    image = _noise_picture()

    assert changed(image, VideoPicture(invert=True)) is image
    assert "Can't change the picture" in caplog.text
