"""Which of the GridPlayers open is the one used last, for only one of them to
open what is copied: they are programs apart, and all hear of it."""

import contextlib
import os
import uuid
from pathlib import Path

from gridplayer.utils.held_file import HeldFile, is_held_elsewhere

# another player looks whether a file is held by holding it for a moment, and
# takes it away: one just made can be caught before this player holds it
HOLD_TIMEOUT_S = 0.5


class LastUsed:
    """A file of this player's own in a folder they share, held while it takes
    what is copied, and dated when it was used last."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._file = HeldFile(folder / uuid.uuid4().hex)
        self._is_on = False

    def start(self) -> None:
        self._is_on = True

        # where nothing can be written, each is as good as the only one
        with contextlib.suppress(OSError):
            self._folder.mkdir(parents=True, exist_ok=True)
            self._file.hold(HOLD_TIMEOUT_S)

    def stop(self) -> None:
        self._is_on = False
        self._file.let_go(remove=True)

        # one that couldn't be held is still there
        with contextlib.suppress(OSError):
            self._file.path.unlink()

    def used(self) -> None:
        # it couldn't be held before
        if self._is_on and not self._file.is_held:
            self.start()

        with contextlib.suppress(OSError):
            os.utime(self._file.path)

    def is_this(self) -> bool:
        try:
            own = _date(self._file.path)
            others = [
                path for path in self._folder.iterdir() if path != self._file.path
            ]
        except OSError:
            return True

        return all(
            _date(path) <= own
            for path in others
            # where files can't be held, each is taken for another player's: one
            # left by a crash is older than this once it's used. Not where this
            # couldn't make its own, to be older than
            if _is_held(path, if_not_told=own > 0)
        )


def _date(path: Path) -> int:
    """When it was used last; never, for one closed since it was listed."""

    try:
        return path.stat().st_mtime_ns
    # Windows may refuse one being deleted rather than not find it
    except OSError:
        return 0


def _is_held(path: Path, if_not_told: bool) -> bool:
    """Whether its player still runs, and takes what is copied."""

    try:
        return is_held_elsewhere(path)
    except OSError:
        return if_not_told
