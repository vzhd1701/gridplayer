"""Whether files are still there, asked off to the side and each told on
the asker's own thread, on a later turn of it."""

import threading
import time
from pathlib import Path

from PyQt6.QtTest import QTest

from gridplayer.utils.media_lists.file_checks import FileChecks


def _wait_until(condition, timeout=5):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        QTest.qWait(10)
        if condition():
            return True
    return False


def test_a_check_done_at_once_is_not_told_while_asking():
    """A future done already calls a callback given it there and then: the
    List window was marking its files missing while still filling its rows,
    on Linux, where a file is looked for quicker."""

    checks = FileChecks(lambda path: True)
    told = []
    checks.checked.connect(
        lambda key, found: told.append((key, found, threading.current_thread()))
    )

    submit = checks._pool.submit

    def submit_and_finish(*args):
        future = submit(*args)
        future.result()
        return future

    checks._pool.submit = submit_and_finish

    try:
        checks.check("a", Path("a"))

        assert told == []

        assert _wait_until(lambda: told)
        assert told == [("a", True, threading.main_thread())]
    finally:
        checks.stop()


def test_nothing_is_looked_for_once_stopped():
    """The Playlist window closed, the player asking whether to share the
    bookmarks: its page asked again as the theme changed, which ended the app."""

    looked = []
    checks = FileChecks(looked.append)
    checks.stop()

    checks.check("a", Path("a"))

    assert looked == []
