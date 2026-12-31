"""Whether files are still there, asked off to the side and each told on
the asker's own thread, on a later turn of it."""

import threading
from pathlib import Path

from PyQt6 import sip
from PyQt6.QtWidgets import QApplication

from gridplayer.utils.media_lists.file_checks import FileChecks
from tests.support.qt import wait_until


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

        wait_until(lambda: told)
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


def test_the_window_gone_as_a_file_is_looked_for():
    """What the thread tells through is not deleted with it: emitting a signal of
    what is being deleted ended the app."""

    is_looking, is_gone = threading.Event(), threading.Event()

    def look(_path):
        is_looking.set()
        is_gone.wait(5)

    checks = FileChecks(look)
    told = []
    checks.checked.connect(lambda *what: told.append(what))
    checks.check("a", Path("a"))
    assert is_looking.wait(5)

    sip.delete(checks)

    assert not sip.isdeleted(checks._teller)
    is_gone.set()
    checks._pool.shutdown()
    QApplication.processEvents()
    assert told == []
