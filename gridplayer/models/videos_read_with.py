"""The defaults of the videos of a playlist being read: its own, not those of
the playlist open meanwhile."""

from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar

_DEFAULTS: ContextVar[dict | None] = ContextVar("_DEFAULTS", default=None)


@contextmanager
def videos_read_with(defaults: dict) -> Generator[None]:
    """`defaults`: what the playlist has of its own, by setting."""

    token = _DEFAULTS.set(defaults)
    try:
        yield
    finally:
        _DEFAULTS.reset(token)


def defaults_read_with() -> dict | None:
    """None with no playlist being read."""

    return _DEFAULTS.get()
