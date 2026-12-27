import contextlib
import logging
import traceback
from collections.abc import Generator
from types import TracebackType

from PyQt6.QtGui import QDrag
from PyQt6.QtWidgets import QApplication

from gridplayer.dialogs.exception import ExceptionDialog
from gridplayer.utils import plugin_guard
from gridplayer.utils.misc import force_terminate

# drags under way: the system holds the mouse for one, and a dialog shown
# from inside it cannot be clicked until it is over
_drags = 0

# what went wrong during one, to be said once it is over
_untold: str | None = None


@contextlib.contextmanager
def dragging() -> Generator[None]:
    """A drag under way, for what goes wrong meanwhile to be said once it
    is over: it is called off for that."""

    global _drags

    _drags += 1

    try:
        yield
    finally:
        _drags -= 1

        if not _drags and _untold is not None:
            _tell_and_quit(_untold)
        elif not _drags and plugin_guard.failures.untold:
            plugin_guard.failures.failed.emit()


def is_dragging() -> bool:
    return bool(_drags)


def excepthook(
    exc_type: type[BaseException],
    exc_value: BaseException,
    exc_tb: TracebackType | None,
) -> None:
    if exc_type is KeyboardInterrupt:
        logging.info("KeyboardInterrupt")  # noqa: LOG015
        force_terminate()

    # a plugin's, which is off from here on: the app goes on without it
    if plugin_guard.blame(exc_value, exc_tb):
        return

    fatal("".join(traceback.format_exception(exc_type, exc_value, exc_tb)))


def fatal(exception_txt: str) -> None:
    """The app can't go on from this: into the log and said in a dialog, all
    else hidden, then the app ends."""

    global _untold

    # Log into file
    logging.getLogger("UNHANDLED").critical(exception_txt)

    # Terminate if Qt is not up
    if QApplication.instance() is None:
        force_terminate(1)

    if _drags:
        if _untold is None:
            _untold = exception_txt

        # Windows and X11 only: on macOS it's told once the drag is dropped
        cancel = getattr(QDrag, "cancel", None)
        if cancel is not None:
            cancel()
        return

    _tell_and_quit(exception_txt)


def _tell_and_quit(exception_txt: str) -> None:
    for w in QApplication.topLevelWidgets():
        w.hide()
    QApplication.restoreOverrideCursor()

    exc_dialog = ExceptionDialog(exception_txt)
    exc_dialog.exec()

    force_terminate()
