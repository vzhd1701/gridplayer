"""A time left that counts down while it runs, and keeps while it waits: a still
picture's on show, and a video's turn in its cell."""

from collections.abc import Callable

from PyQt6.QtCore import QElapsedTimer, QObject, QTimer


class Countdown:
    def __init__(
        self,
        parent: QObject,
        ended: Callable[[], None],
        each_second: Callable[[], None] | None = None,
    ) -> None:
        """each_second: told at each whole second of the time left, where what
        is shown of it changes."""

        self._ended = ended
        self._each_second = each_second

        # what was left as it last began to run, or stopped; None for none
        self._left_ms: int | None = None
        # since it began to run
        self._clock = QElapsedTimer()

        self._timer = QTimer(parent)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._tick)

    @property
    def left_ms(self) -> int | None:
        """The time left, None for none."""

        if self._left_ms is None or not self._timer.isActive():
            return self._left_ms

        return max(self._left_ms - self._clock.elapsed(), 0)

    def put(self, left_ms: int | None) -> None:
        """This much left from now on, waiting till it is run."""

        self._timer.stop()
        self._left_ms = left_ms

    def run(self) -> None:
        """Count, if there is anything to, and it isn't already."""

        if self._left_ms is not None and not self._timer.isActive():
            self._start(self._left_ms)

    def wait(self) -> None:
        self.put(self.left_ms)

    def _start(self, left_ms: int) -> None:
        self._left_ms = left_ms
        self._clock.start()

        if self._each_second is None:
            self._timer.start(left_ms)
        else:
            self._timer.start(min(left_ms % 1000 or 1000, left_ms))

    def _tick(self) -> None:
        if self._left_ms is None:
            return

        self._left_ms = max(self._left_ms - self._clock.elapsed(), 0)

        # a whole second gone, or the timer a little early
        if self._left_ms > 0:
            if self._each_second is not None:
                self._each_second()
            self.run()
            return

        self._left_ms = None
        self._ended()
