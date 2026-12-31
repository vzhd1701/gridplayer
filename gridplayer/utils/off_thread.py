"""Something slow done off the interface thread, told back on it once done."""

import contextlib
import ctypes
import sys
import threading
from collections.abc import Callable, Generator
from typing import Any

from PyQt6.QtCore import QObject, pyqtSignal

from gridplayer.params import env


class Teller(QObject):
    """What a thread says to a QObject that may be deleted meanwhile, a window's:
    its slot, connected to `said`, gets it on the thread this was made on.

    Not the QObject's own signal: emitted as it is being deleted, that ends the
    app. This is nobody's child, and there for as long as a thread has it."""

    # all that was said, in one tuple
    said = pyqtSignal(object)

    def say(self, *what: object) -> None:
        self.said.emit(what)


class OffThread(QObject):
    """Runs a function on a thread of its own, and says what came of it:
    what was asked for, by a word of the caller's, and the result, or the
    error it raised. One still at it doesn't keep the app from closing, as on
    a drive that stopped answering.

    The interface goes first while it runs, but for what mostly waits, on a
    disk or a server: that has little to give way with, and one stuck would
    keep every thread on short turns."""

    done = pyqtSignal(str, object, object)

    def __init__(self, parent: QObject, mostly_waits: bool = False) -> None:
        super().__init__(parent)

        self._turns = contextlib.nullcontext if mostly_waits else interface_first

        # (whoever asked may be gone by the time a slow one is done)
        self._teller = Teller()
        self._teller.said.connect(self._on_said)

    def run(self, what: str, function: Callable[..., object], *args: Any) -> None:
        teller = self._teller

        def work() -> None:
            try:
                with self._turns():
                    result, error = function(*args), None
            except Exception as e:  # what went wrong is for the caller to say
                result, error = None, e

            teller.say(what, result, error)

        threading.Thread(target=work, daemon=True, name=f"off-thread-{what}").start()

    def _on_said(self, answer: tuple[str, object, Exception | None]) -> None:
        self.done.emit(*answer)


# How long a thread runs before another may take its turn, while something
# slow is read off the interface thread. Python's own is 5 ms, and the
# interface handles each of its events in Python, so behind a busy reader it
# waits up to that long for every one of them: an animated cell a frame at a
# time is a stutter of a few hundred ms. A short turn keeps it smooth, for
# the reading taking a little longer.
#
# On Windows no shorter than 1 ms: Python waits for its turn there in whole
# milliseconds, and less is none at all. Every waiting thread then asks again and
# again without a pause, which on a PC with few cores left the reader next to
# nothing: a link that opens in a second took over 40 s, the window stuck. And a
# wait of 1 ms is one only with the system's timer set to it, see `_set_timer`.
READING_SWITCH_INTERVAL_S = 0.001 if env.IS_WINDOWS else 0.0005

# Windows' timer, in ms: its own ticks are 15.6 ms apart, and a wait ends on one
_TIMER_MS = 1

_readers = 0
_readers_lock = threading.Lock()
_kept_switch_interval = sys.getswitchinterval()


@contextlib.contextmanager
def interface_first() -> Generator[None]:
    """Short turns for every thread while this runs, back as they were once
    nothing else is being read either."""

    global _readers, _kept_switch_interval

    with _readers_lock:
        if _readers == 0:
            _kept_switch_interval = sys.getswitchinterval()
            sys.setswitchinterval(READING_SWITCH_INTERVAL_S)
            _set_timer(is_fine=True)
        _readers += 1

    try:
        yield
    finally:
        with _readers_lock:
            _readers -= 1
            if _readers == 0:
                sys.setswitchinterval(_kept_switch_interval)
                _set_timer(is_fine=False)


def _set_timer(is_fine: bool) -> None:
    """Windows: have waits of a millisecond last one, for this process, or no longer.
    Each time it is asked for has to be given back. Windows 11 pays it no heed while
    none of the app's windows is seen, when there is nothing to keep smooth."""

    if sys.platform != "win32":
        return

    if is_fine:
        ctypes.windll.winmm.timeBeginPeriod(_TIMER_MS)
    else:
        ctypes.windll.winmm.timeEndPeriod(_TIMER_MS)
