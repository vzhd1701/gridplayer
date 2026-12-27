"""Pictures shown by Qt, not by a player.

VLC and libmpv each open a different set of picture kinds in every package,
turn phone photos or not, show a 48 MP photo or not, and VLC holds a
gigabyte for one; Qt's reader does the same everywhere, turns them upright
and reads a big JPEG straight to the size it is shown at (measured in
docs/findings/PICTURES.md). What Qt doesn't read here (HEIC, AVIF, JPEG XL
in most packages, APNG's animation) is left to the player.

An animated GIF or WebP is read whole, every frame of it at the size it is
shown at, and played from memory (see PictureDriver): a seek or a step back
is then only another frame to show. Each cell's frames are kept to
ANIMATION_BUDGET_BYTES, a long one read that much smaller.

A cell's picture values (brightness, effects) are done on a still as it
is read, here on the reader's thread (see utils/video/picture_effects.py), what
was read kept to do them again from; on an animation's frames as each is
shown (PictureDriver).
"""

import functools
import math
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from itertools import accumulate
from pathlib import Path

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QImage, QImageIOHandler, QImageReader, QPainter

from gridplayer.models.video_picture import VideoPicture
from gridplayer.params.extensions import is_picture_name
from gridplayer.utils.video.picture_effects import changed

# one picture read while another one is: a folder stepped through, a grid
# of them opened at once, each read on its own would hold the CPU only longer
_READERS_AT_ONCE = 2

# The most a picture is read at whole, in MB at 4 bytes a pixel: Qt's own
# limit, 64 megapixels.
_READ_LIMIT_MB = 256
# What Qt may hold as it reads one, up to 268 megapixels. JPEG is read
# scaled down as it is decoded; PNG, TIFF, BMP and WebP are read whole first,
# and one past Qt's 256 MB would not open at all.
_DECODE_LIMIT_MB = 1024

# the frames of an animation one cell keeps at most, at 4 bytes a pixel
ANIMATION_BUDGET_BYTES = 64 * 2**20
# but read no smaller than this share of the size it is shown at, however
# long it is
MIN_ANIMATION_SHARE = 0.25

# A frame said to last less than this lasts 100 ms, as browsers have it: a
# GIF saying 0 or 10 ms is one made to go as fast as can be.
_SHORTEST_DELAY_MS = 20
_SHORT_DELAY_MS = 100

_executor: ThreadPoolExecutor | None = None


class PictureError(Exception):
    """Why Qt could not read it, as Qt says."""


@dataclass(frozen=True)
class ReadPicture:
    # the picture as it is shown: upright, over black, 4 bytes a pixel,
    # changed by the picture values
    image: QImage
    # all of it, upright, in its own pixels
    size: tuple[int, int]
    # as Qt names it: "jpeg", "png"
    format: str
    # the picture values it is changed by, and the picture as read
    picture: VideoPicture = field(default_factory=VideoPicture)
    plain: QImage | None = None

    def changed_by(self, picture: VideoPicture) -> "ReadPicture":
        """Changed by these picture values instead."""

        plain = self.image if self.plain is None else self.plain

        return replace(
            self, image=changed(plain, picture), picture=picture, plain=plain
        )


@dataclass(frozen=True)
class ReadAnimation:
    # every frame as it is shown, as ReadPicture's image
    frames: tuple[QImage, ...]
    # how long each is shown, in ms
    delays: tuple[int, ...]
    # all of it, upright, in its own pixels
    size: tuple[int, int]
    format: str

    @property
    def image(self) -> QImage:
        return self.frames[0]

    @functools.cached_property
    def starts(self) -> tuple[int, ...]:
        """Where each frame starts, in ms, and where the last one ends."""

        return tuple(accumulate(self.delays, initial=0))

    @property
    def length(self) -> int:
        return self.starts[-1]


@functools.cache
def _qt_formats() -> frozenset[str]:
    return frozenset(
        bytes(name).decode().lower() for name in QImageReader.supportedImageFormats()
    )


def is_qt_picture(uri: object) -> bool:
    """A picture file of a kind Qt reads here, by its extension: nothing is
    opened to look. One that turns out not to be is the usual error."""

    if not isinstance(uri, Path) or not is_picture_name(uri.name):
        return False

    return uri.suffix[1:].lower() in _qt_formats()


def read_picture(
    path: str,
    fit: tuple[int, int] | None = None,
    is_animated: bool = False,
) -> ReadPicture | ReadAnimation:
    """The picture upright, scaled down to cover `fit` if it is bigger (see
    read_size), or all of it for None; no bigger than _READ_LIMIT_MB
    lets it be. With is_animated, every frame of one that has more than
    one, read smaller if they would be too many bytes (see animation_size).

    Raises PictureError.
    """

    # Qt's, for every reader: the same set from any thread
    if QImageReader.allocationLimit() < _DECODE_LIMIT_MB:
        QImageReader.setAllocationLimit(_DECODE_LIMIT_MB)

    reader = QImageReader(path)
    reader.setAutoTransform(True)

    stored = reader.size()
    if not stored.isValid() or stored.isEmpty():
        raise PictureError(reader.errorString())

    # said only until it is read
    picture_format = bytes(reader.format()).decode()

    is_turned = bool(
        reader.transformation() & QImageIOHandler.Transformation.TransformationRotate90
    )
    full = (
        (stored.height(), stored.width())
        if is_turned
        else (stored.width(), stored.height())
    )

    width, height = read_size(full, fit, _READ_LIMIT_MB)

    # Qt reads all of a GIF to count its frames
    count = reader.imageCount() if is_animated and reader.supportsAnimation() else 1

    if count > 1:
        width, height = animation_size(full, (width, height), count)

    if (width, height) != full:
        # set the way it is stored: Qt scales before it turns
        reader.setScaledSize(
            QSize(height, width) if is_turned else QSize(width, height)
        )

    image = reader.read()
    if image.isNull():
        raise PictureError(reader.errorString())

    if count > 1:
        frames, delays = _read_frames(reader, image)

        if len(frames) > 1:
            return ReadAnimation(
                frames=frames, delays=delays, size=full, format=picture_format
            )

    return ReadPicture(
        image=over_black(image),
        size=full,
        format=picture_format,
    )


def _read_frames(
    reader: QImageReader, first: QImage
) -> tuple[tuple[QImage, ...], tuple[int, ...]]:
    """Every frame, from the first one read on; Qt's reader gives each whole,
    what is left of the ones before already in it."""

    frames = []
    delays = []
    image = first

    while not image.isNull():
        frames.append(over_black(image))

        delay = reader.nextImageDelay()
        delays.append(_SHORT_DELAY_MS if delay < _SHORTEST_DELAY_MS else delay)

        image = reader.read()

    return tuple(frames), tuple(delays)


def animation_size(
    full: tuple[int, int],
    wanted: tuple[int, int],
    count: int,
    budget: int = ANIMATION_BUDGET_BYTES,
) -> tuple[int, int]:
    """The size to read an animation's frames at: as wanted, or smaller for
    all of them to fit in the budget, down to MIN_ANIMATION_SHARE of it."""

    width, height = wanted

    if count * width * height * 4 <= budget:
        return wanted

    share = max(math.sqrt(budget / (count * width * height * 4)), MIN_ANIMATION_SHARE)

    return (
        min(max(math.floor(width * share), 1), full[0]),
        min(max(math.floor(height * share), 1), full[1]),
    )


def read_size(
    full: tuple[int, int],
    fit: tuple[int, int] | None,
    limit_mb: int,
) -> tuple[int, int]:
    """The size to read a picture this size at, keeping its shape, never up:
    down to cover all of `fit` (as it is shown filling a cell), and down to
    what Qt reads within its allocation limit (in MB, 0 for none), at 4
    bytes a pixel."""

    width, height = full
    scale = 1.0

    if fit is not None:
        fit_w, fit_h = fit
        if fit_w > 0 and fit_h > 0:
            scale = min(scale, max(fit_w / width, fit_h / height))

    if limit_mb > 0:
        max_pixels = limit_mb * 2**20 // 4
        if width * height * scale * scale > max_pixels:
            scale = math.sqrt(max_pixels / (width * height))

    if scale >= 1:
        return full

    return max(math.floor(width * scale), 1), max(math.floor(height * scale), 1)


def over_black(image: QImage) -> QImage:
    """4 bytes a pixel, what is see-through drawn over black."""

    if not image.hasAlphaChannel():
        return image.convertToFormat(QImage.Format.Format_RGB32)

    shown = QImage(image.size(), QImage.Format.Format_RGB32)
    shown.fill(Qt.GlobalColor.black)

    painter = QPainter(shown)
    painter.drawImage(0, 0, image)
    painter.end()

    return shown


def read_changed(
    path: str,
    fit: tuple[int, int] | None,
    is_animated: bool,
    picture: VideoPicture,
) -> ReadPicture | ReadAnimation:
    """read_picture, a still changed by the picture values; an animation's
    frames are changed as each is shown (PictureDriver)."""

    read = read_picture(path, fit, is_animated)

    if isinstance(read, ReadAnimation):
        return read

    return read.changed_by(picture)


def run_later(work: Callable[[], object], done: Callable[[Future], None]) -> Future:
    """A read, or a change of one, on the readers' threads; `done` is called
    there with the future once it has."""

    global _executor

    if _executor is None:
        _executor = ThreadPoolExecutor(
            max_workers=_READERS_AT_ONCE, thread_name_prefix="picture"
        )

    future = _executor.submit(work)
    future.add_done_callback(done)

    return future
