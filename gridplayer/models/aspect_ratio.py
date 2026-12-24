"""An aspect ratio, as a video and a list keep one: as VLC writes it."""

# The widest and the tallest an aspect ratio may make a picture: past
# those, a ratio is a mistake rather than a shape anybody wants.
_MAX_ASPECT_RATIO = 10.0
_MIN_ASPECT_RATIO = 1 / _MAX_ASPECT_RATIO


def parse_aspect_ratio(text: str) -> float | None:
    """How wide for its height a ratio as VLC writes one says: "16:9",
    "2.35:1". None for anything else, an empty one among them."""

    width, colon, height = text.partition(":")

    if not colon:
        return None

    try:
        ratio = float(width) / float(height)
    except (ValueError, ZeroDivisionError):
        return None

    if not _MIN_ASPECT_RATIO <= ratio <= _MAX_ASPECT_RATIO:
        return None

    return ratio
