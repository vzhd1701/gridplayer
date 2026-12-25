"""A picture's adjustments and effects, done by Qt on a picture it shows.

A picture shown by Qt (widgets/video_frame_picture.py) has no player to
change it, so it is changed here, once per change: by the sums of the shader
mpv is given (mpv_player/picture.py), the effects first, then the light, then
hue and saturation, so that a picture looks as a video does on MPV.

Not with GL, which Qt hasn't got on X11 (see mpv_player/gl_context.py) nor on
the offscreen platform, and not with numpy or Pillow, tens of megabytes in
every package. Each step is one Qt does on the whole picture, in C++ and
without holding Python's lock, or one done on its bytes at C speed:

* a colour changed alike in red, green and blue (posterize, invert): a
  256-entry table over the bytes, `bytes.translate`;
* what is added to the light (sharpen, grain, contrast, brightness, gamma):
  the light worked out, what it gains and what it loses made two grey
  pictures, added by QPainter and taken away by adding to the inverse;
* hue and saturation, grayscale being no saturation: a 3x3 matrix, which Qt
  does as it converts the picture between two colour spaces made up for it.
  The shader turns the colour and changes the light before either is cut
  off at black or white: here the light is added first to a picture of 16
  bits a colour with room past both ends, which the second space's curve
  takes away;
* sharpen's pixels around: added up in Python's big integers, each one a
  row of 16-bit lanes.

A big picture is done in bands, so that what is held at once, and each step
holding Python's lock, stays small.
"""

import functools
import logging
import math
import random
from collections.abc import Callable, Sequence

from PyQt6.QtCore import QPointF
from PyQt6.QtGui import QColor, QColorSpace, QImage, QPainter

from gridplayer.models.video_picture import (
    GRAIN_MAX,
    LUMA,
    SEPIA_BLUE,
    SEPIA_RED,
    VideoPicture,
    grain_share,
    sepia_share,
)

_log = logging.getLogger(__name__)

# about how many pixels are done at once
_BAND_PIXELS = 2**20

# The least saturation the colour spaces can do: none at all is a matrix with
# no inverse, which Qt can't convert by. This little leaves the colour less
# than a level of 255 off grey.
_LEAST_SATURATION = 0.003

# BT.709's light and colour, made red, green and blue again: what of v goes
# to red, of u and v to green, and of u to blue (the shader's numbers)
_RED_V = 1.5748
_GREEN_U = -0.1873
_GREEN_V = -0.4681
_BLUE_U = 1.8556

_FORMAT = QImage.Format.Format_RGB32

# A picture with room past black and white: a third of each colour, a third
# up, in 16 bits. The curve of the colour space it is converted to, from
# its colours to the light: a third up, a third of it, the ends at 0 and 1
# as Qt wants them, so that undone it takes the room away.
_ROOMY_FORMAT = QImage.Format.Format_RGBX64
_GREY_FORMAT = QImage.Format.Format_Grayscale8
_GREY_16_FORMAT = QImage.Format.Format_Grayscale16
_THIRD = round(65535 / 3)
_CURVE_POINTS = 4096
_ROOM_CURVE = [
    0,
    *(
        round((point / (_CURVE_POINTS - 1) + 1) / 3 * 65535)
        for point in range(1, _CURVE_POINTS - 1)
    ),
    65535,
]


def changed(image: QImage, picture: VideoPicture, seed: int = 0) -> QImage:
    """The image, opaque, as the picture's values change it; the same image
    for none. The seed is the grain's: the same picture and seed, the same
    grain."""

    if not picture.is_changed:
        return image

    # Out of memory, or a picture Qt can't convert: shown as it is. Run in a
    # Qt slot, a raise would end the app.
    try:
        return _changed(image, picture, seed)
    except Exception:
        _log.exception("Can't change the picture, shown as it is")
        return image


def _changed(image: QImage, picture: VideoPicture, seed: int) -> QImage:
    image = image.convertToFormat(_FORMAT)
    width, height = image.width(), image.height()
    rows = max(1, _BAND_PIXELS // max(width, 1))

    if height <= rows:
        return _changed_band(image, picture, random.Random(seed))

    # one row more above and below each band, for sharpen's pixels around
    shown = QImage(width, height, _FORMAT)
    painter = QPainter(shown)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)

    for top in range(0, height, rows):
        above = 1 if top else 0
        count = min(rows, height - top)
        below = 1 if top + count < height else 0

        band = image.copy(0, top - above, width, count + above + below)
        band = _changed_band(band, picture, random.Random(seed * 100_003 + top))

        painter.drawImage(0, top, band, 0, above, width, count)

    painter.end()

    return shown


def _changed_band(image: QImage, picture: VideoPicture, rng: random.Random) -> QImage:
    # changed in place, which Qt does on its own copy of what is shared
    if picture.sharpen:
        _sharpen(image, picture.sharpen_strength)

    if picture.sepia:
        image = _sepia(image, sepia_share(picture))

    if picture.posterize:
        image = _posterized(image, picture.posterize_levels)

    if picture.invert:
        image.invertPixels()

    if picture.grain:
        _grain(image, GRAIN_MAX * grain_share(picture), rng)

    if picture.is_adjust_shown:
        image = _adjust(image, picture)

    return image


# the steps, each as the shader's


def _posterized(image: QImage, levels: int) -> QImage:
    """Each of red, green and blue in so many steps from none to all."""

    table = _table(
        lambda value: min(math.floor(value * levels), levels - 1) / (levels - 1)
    )

    data = bytearray(_bytes(image).translate(table))
    data[3::4] = b"\xff" * (len(data) // 4)

    return _image(data, image.width(), image.height())


def _sepia(image: QImage, share: float) -> QImage:
    """The light as it is, the colour one tint."""

    blue = -share * SEPIA_BLUE
    red = share * SEPIA_RED

    light = _light(image)
    data = bytearray(len(light) * 4)
    # 4 bytes a pixel: blue, green, red and the opaque one
    data[0::4] = light.translate(_table(lambda y: y + _BLUE_U * blue))
    data[1::4] = light.translate(_table(lambda y: y + _GREEN_U * blue + _GREEN_V * red))
    data[2::4] = light.translate(_table(lambda y: y + _RED_V * red))
    data[3::4] = b"\xff" * len(light)

    return _image(data, image.width(), image.height())


def _grain(image: QImage, strength: float, rng: random.Random) -> None:
    """Noise in the light, of this much of all of it from end to end."""

    noise = rng.randbytes(image.width() * image.height())

    def made(byte: int) -> float:
        return strength * ((byte + 0.5) / 256 - 0.5) * 255

    more = noise.translate(_level_table(lambda b: max(made(b), 0)))
    less = noise.translate(_level_table(lambda b: max(-made(b), 0)))

    _raise_light(image, more, less)


def _adjust(image: QImage, picture: VideoPicture) -> QImage:
    """The light from the middle by contrast, brightness added, then gamma;
    the colour turned by the hue and scaled by the saturation."""

    # a third of each colour, in 16 bits
    thirds = image.copy()
    thirds.setColorSpace(_thirds_space())
    roomy = thirds.convertedToColorSpace(_linear_space(), _ROOMY_FORMAT)
    roomy.setColorSpace(QColorSpace())

    # and a third of what the light gains or loses, a third up: room for a
    # third past black and white
    if picture.contrast or picture.brightness or picture.gamma:
        contrast = picture.contrast_factor
        brightness = picture.brightness_shift
        gamma = picture.gamma_power

        def moved(y: float) -> float:
            return min(max((y - 0.5) * contrast + 0.5 + brightness, 0), 1) ** gamma

        def raised(byte: int) -> float:
            y = byte / 255
            return (moved(y) - y + 1) / 3

        _add(roomy, _grey_16(_light(image), raised, image.width(), image.height()))
    else:
        painter = QPainter(roomy)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        painter.fillRect(roomy.rect(), QColor.fromRgba64(_THIRD, _THIRD, _THIRD))
        painter.end()

    factor = max(picture.saturation_factor, _LEAST_SATURATION)
    # turned, a colour so near grey is still grey
    turn = picture.hue_turn if factor > _LEAST_SATURATION else 0

    mixed = _mixed(roomy, _hue_saturation_matrix(turn, factor), is_roomy=True)

    return image if mixed is None else mixed


def _sharpen(image: QImage, strength: float) -> None:
    """The difference of the light from the 8 pixels around, times the
    strength, added to it. The pixels at the edge are left as they are."""

    width, height = image.width(), image.height()
    if width < 3 or height < 3:
        return

    light = _light(image)
    count = len(light)

    # a lane of 16 bits a pixel, the first pixel in the lowest
    wide = bytearray(count * 2)
    wide[0::2] = light
    x = int.from_bytes(wide, "little")

    ones = int.from_bytes(b"\x01\x00" * count, "little")
    lane = 16
    row = lane * width

    across = x + (x >> lane) + (x << lane)
    # the 3x3 around each, the edge's own and the next row's ends past it
    whole = (across + (across >> row) + (across << row)) & (ones * 0xFFFF)

    # 8 times the difference, rounded, from -2040 to 2040: 2048 up keeps
    # every lane above 0, so that none takes from the next
    up = 9 * x + ones * (2048 + 4) - whole
    # the difference, 256 up: 9 bits, the next lane's bottom ones cut off
    difference = (up >> 3) & (ones * 0x1FF)
    # and 256 down from 512, its negative
    negative = ones * 512 - difference

    more = _lane_bytes(_above_256(difference, ones), count)
    less = _lane_bytes(_above_256(negative, ones), count)

    for side in (more, less):
        _clear_edges(side, width, height)

    scaled = _level_table(lambda b: strength * b)

    _raise_light(image, bytes(more).translate(scaled), bytes(less).translate(scaled))


def _above_256(lanes: int, ones: int) -> int:
    """Each lane's value less 256, and 0 for one below: the 9th bit kept as a
    mask over the 8 below it."""

    return lanes & (((lanes >> 8) & ones) * 0xFF)


def _lane_bytes(lanes: int, count: int) -> bytearray:
    return bytearray(lanes.to_bytes(count * 2, "little")[0::2])


def _clear_edges(values: bytearray, width: int, height: int) -> None:
    values[:width] = bytes(width)
    values[-width:] = bytes(width)
    values[0::width] = bytes(height)
    values[width - 1 :: width] = bytes(height)


# what each step does it with


def _light(image: QImage) -> bytes:
    """Each pixel's light, BT.709's, a byte a pixel: the colour taken out."""

    grey = _mixed(image, _hue_saturation_matrix(0, _LEAST_SATURATION))

    # green, the most of the light, if Qt won't
    return _bytes(image if grey is None else grey)[1::4]


def _raise_light(image: QImage, more: bytes, less: bytes) -> None:
    """Each pixel raised by `more` and lowered by `less`, in levels of 255,
    alike in red, green and blue; one of the two is 0 for a pixel, so that
    nothing is cut off on the way."""

    width, height = image.width(), image.height()

    # what isn't added is left alone
    if more.strip(b"\0"):
        _add(image, _grey(more, width, height))

    if less.strip(b"\0"):
        image.invertPixels()
        _add(image, _grey(less, width, height))
        image.invertPixels()


def _add(image: QImage, other: QImage) -> None:
    """Each colour of the other added, cut off at white. Never a share of
    it: Qt cuts off before it takes the share."""

    painter = QPainter(image)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
    painter.drawImage(0, 0, other)
    painter.end()


def _grey(values: bytes, width: int, height: int) -> QImage:
    # its own copy: the values may go once this returns
    return QImage(values, width, height, width, _GREY_FORMAT).copy()


def _grey_16(
    values: bytes, made: Callable[[int], float], width: int, height: int
) -> QImage:
    """A grey picture of 16 bits a pixel: `made` takes each byte and gives a
    value from 0 to 1."""

    levels = [min(max(round(made(byte) * 65535), 0), 65535) for byte in range(256)]

    data = bytearray(len(values) * 2)
    data[0::2] = values.translate(bytes(level & 0xFF for level in levels))
    data[1::2] = values.translate(bytes(level >> 8 for level in levels))

    # (it takes a bytearray too, whatever its types say)
    image = QImage(data, width, height, width * 2, _GREY_16_FORMAT)  # ty: ignore[no-matching-overload]

    return image.copy()


def _table(made: Callable[[float], float]) -> bytes:
    """A byte for each byte: `made` takes and gives a value from 0 to 1."""

    return _level_table(lambda byte: made(byte / 255) * 255)


def _level_table(made: Callable[[int], float]) -> bytes:
    """A byte for each byte: `made` takes the byte and gives levels of 255."""

    return bytes(_level(made(byte)) for byte in range(256))


def _level(value: float) -> int:
    return min(max(round(value), 0), 255)


def _bytes(image: QImage) -> bytes:
    """Its pixels, 4 bytes each, no gap at the rows' ends for this format."""

    bits = image.constBits()

    # an image of nothing
    if bits is None:
        return b""

    return bits.asstring(image.sizeInBytes())


def _image(data: bytes | bytearray, width: int, height: int) -> QImage:
    # (it takes a bytearray too, whatever its types say)
    image = QImage(data, width, height, width * 4, _FORMAT)  # ty: ignore[no-matching-overload]

    # its own copy: the data goes once this returns
    return image.copy()


# hue and saturation as Qt converts colours


def _hue_saturation_matrix(turn: float, factor: float) -> tuple[tuple[float, ...], ...]:
    """The shader's: the colour, as BT.709's u and v, turned (in radians)
    and scaled by the factor, the light kept. Rows of red, green and blue
    out, columns of them in."""

    cos = math.cos(turn) * factor
    sin = math.sin(turn) * factor

    def turned(rgb: tuple[float, float, float]) -> tuple[float, float, float]:
        red, green, blue = rgb
        y = LUMA[0] * red + LUMA[1] * green + LUMA[2] * blue
        u = (blue - y) / _BLUE_U
        v = (red - y) / _RED_V
        u2 = u * cos + v * sin
        v2 = v * cos - u * sin
        return (
            y + _RED_V * v2,
            y + _GREEN_U * u2 + _GREEN_V * v2,
            y + _BLUE_U * u2,
        )

    columns = [turned(unit) for unit in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]

    return tuple(tuple(column[i] for column in columns) for i in range(3))


def _mixed(
    image: QImage, matrix: Sequence[Sequence[float]], is_roomy: bool = False
) -> QImage | None:
    """Each pixel's red, green and blue times the matrix, which keeps the
    light, as BT.709 has it, as it is; 4 bytes a pixel. None if Qt takes
    neither colour space, which it does.

    A roomy image is a third of the colours, a third up: the matrix keeps
    the third up, and the room is taken away as the second space's curve
    is undone, what is past black or white cut off.

    Converting between two colour spaces of no gamma, Qt takes red, green and
    blue by one to the light and colour all see (XYZ) and back by the other:
    the second one's inverse times the first. The second is made of the
    light, that of every primary, and a little of each primary on its own
    (`share`); the first is the second times the matrix, the light again and
    a little of the matrix. Every primary of either is then a colour Qt takes
    (none of X, Y and Z below 0), the less of the matrix the more it has below
    0, and both have the same white.
    """

    # each below 0 of the matrix, made up by the light of its column
    share = (
        min(
            [
                LUMA[column] / -value
                for row in matrix
                for column, value in enumerate(row)
                if value < 0
            ]
            + [1.0]
        )
        / 2
    )

    second = tuple(
        tuple(LUMA[column] + (share if row == column else 0) for column in range(3))
        for row in range(3)
    )
    first = tuple(
        tuple(
            sum(second[row][k] * matrix[k][column] for k in range(3))
            for column in range(3)
        )
        for row in range(3)
    )

    source, target = _space(first), _space(second)
    if is_roomy:
        target = target.withTransferFunction(_ROOM_CURVE)

    if not source.isValid() or not target.isValid():
        _log.warning("Can't change the picture's colours: no colour space for it")
        return None

    image = image.copy()
    image.setColorSpace(source)

    mixed = image.convertedToColorSpace(target, _FORMAT)
    mixed.setColorSpace(QColorSpace())

    return mixed


@functools.cache
def _linear_space() -> QColorSpace:
    return QColorSpace(QColorSpace.NamedColorSpace.SRgbLinear)


@functools.cache
def _thirds_space() -> QColorSpace:
    """As _linear_space, but its colours are a third of the light: converted
    to that one, a third of each."""

    return _linear_space().withTransferFunction(
        [
            round(point / (_CURVE_POINTS - 1) / 3 * 65535)
            for point in range(_CURVE_POINTS)
        ]
    )


def _space(matrix: Sequence[Sequence[float]]) -> QColorSpace:
    """A colour space with no gamma whose red, green and blue are the
    matrix's columns of X, Y and Z."""

    def point(xyz: Sequence[float]) -> QPointF:
        whole = sum(xyz)
        return QPointF(xyz[0] / whole, xyz[1] / whole)

    red, green, blue = (tuple(row[column] for row in matrix) for column in range(3))
    white = tuple(sum(row) for row in matrix)

    return QColorSpace(
        point(white),
        point(red),
        point(green),
        point(blue),
        QColorSpace.TransferFunction.Linear,
    )
