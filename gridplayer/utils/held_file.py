"""A file held by this process, to tell other GridPlayers that something is
in use or being changed.

The system lets go of it once the process ends, however it ends, which a
process id can't promise: the Flatpak's sandbox gives every run the same
one, so Qt's lock files (QLockFile) took one left by a run that was killed
for held by the run going now, for good."""

import contextlib
import errno
import os
import sys
import time
from pathlib import Path

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

# how often a wait for the file tries again
POLL_S = 0.05
# what the system says when another holds it
_HELD_ELSEWHERE = frozenset(
    {errno.EAGAIN, errno.EWOULDBLOCK, errno.EACCES, errno.EDEADLK}
)
# times a file taken away as it was held is made again before giving up
_TRIES = 5
# Windows refuses to open a file in the moment another takes it away: how long
# until it is tried again
_REFUSED_S = 0.01


class HeldFile:
    """Made if missing. Held by one open file at a time, another of this
    process too; the descriptor isn't passed on to processes started."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._fd: int | None = None

    def __del__(self) -> None:
        with contextlib.suppress(Exception):
            self.let_go()

    @property
    def is_held(self) -> bool:
        return self._fd is not None

    def try_hold(self, is_made: bool = True) -> bool:
        """Held now, unless another holds it. A missing one is made, or with
        is_made off, a FileNotFoundError."""

        if self._fd is not None:
            return True

        flags = os.O_RDWR | (os.O_CREAT if is_made else 0)

        for tries_left in reversed(range(_TRIES)):
            try:
                fd = os.open(self.path, flags, 0o644)
            except PermissionError:
                if sys.platform != "win32" or not tries_left:
                    raise
                time.sleep(_REFUSED_S)
                continue

            try:
                is_locked = _lock(fd)
            # a disk that takes no locks, say
            except OSError:
                os.close(fd)
                raise

            if not is_locked:
                os.close(fd)
                return False

            # removed by one that found it let go, as this opened it: the
            # name is another file's now, or none's
            if _is_same_file(fd, self.path):
                self._fd = fd
                return True

            _unlock(fd)
            os.close(fd)

        return False

    def hold(self, timeout_s: float) -> bool:
        """Held, waiting for another to let go for up to that long."""

        deadline = time.monotonic() + timeout_s

        while not self.try_hold():
            if time.monotonic() >= deadline:
                return False

            time.sleep(POLL_S)

        return True

    def let_go(self, remove: bool = False) -> None:
        """No longer held; and the file gone, if asked, unless another has
        come to hold it."""

        fd, self._fd = self._fd, None

        if fd is None:
            return

        # Windows removes no file open, so it goes once closed; elsewhere,
        # while held, so none takes it in between
        if remove and sys.platform != "win32":
            with contextlib.suppress(OSError):
                self.path.unlink()

        with contextlib.suppress(OSError):
            _unlock(fd)
        os.close(fd)

        if remove and sys.platform == "win32":
            with contextlib.suppress(OSError):
                self.path.unlink()


def is_held_elsewhere(path: Path) -> bool:
    """Whether what made the file still runs and holds it. One that nothing
    holds, left by a run that didn't end as it should, is taken away."""

    file = HeldFile(path)

    # only looked at: one gone since it was listed isn't made again, to be left
    # there on a disk that takes no locks
    try:
        if not file.try_hold(is_made=False):
            return True
    except FileNotFoundError:
        return False

    file.let_go(remove=True)
    return False


def _lock(fd: int) -> bool:
    try:
        if sys.platform == "win32":
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as e:
        if e.errno in _HELD_ELSEWHERE:
            return False
        raise

    return True


def _unlock(fd: int) -> None:
    if sys.platform == "win32":
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(fd, fcntl.LOCK_UN)


def _is_same_file(fd: int, path: Path) -> bool:
    try:
        return os.path.samestat(os.fstat(fd), path.stat())
    except OSError:
        return False
