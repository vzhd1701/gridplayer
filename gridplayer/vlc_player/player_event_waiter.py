import logging
import threading
from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING, Self

from gridplayer.vlc_player.player_event_manager import EventManager

if TYPE_CHECKING:
    from gridplayer.vlc_player.libvlc import vlc


class EventWaiter:
    events = [
        "buffering",
        "paused",
        "snapshot_taken",
        "stopped",
        "time_changed",
        "vout",
    ]
    oneshot_events = ["vout"]

    default_timeout = 5

    def __init__(self) -> None:
        self._log = logging.getLogger(self.__class__.__name__)

        self._is_abort = False

        self._wait_event: str | None = None
        self._wait_timeout = self.default_timeout

        self._events = {state: threading.Event() for state in self.events}
        self._async_wait_thread: threading.Thread | None = None

        # abort() comes from another thread than the waits do
        self._async_wait_lock = threading.Lock()

    def __enter__(self) -> Self:
        self._clear()
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self._wait()

    def subscribe(self, event_manager: EventManager) -> None:
        for event_name in self.events:
            callback = getattr(self, f"_cb_{event_name}", None)
            if callback is None:
                callback = partial(self._cb_generic, event_name)

            event_manager.subscribe(event_name, callback)

    def waiting_for(self, event: str, timeout: int | None = None) -> Self:
        """Context manager"""

        if event not in self.events:
            raise ValueError(f"Event type not supported: {event}")

        self._wait_event = event
        self._wait_timeout = timeout or self.default_timeout

        return self

    def wait_for(self, event: str, timeout: int | None = None) -> None:
        self._clear()

        self.waiting_for(event, timeout)

        self._wait()

    def async_wait_for(
        self,
        event: str,
        on_completed: Callable[[], object],
        on_timeout: Callable[[], object],
        timeout: int | None = None,
    ) -> None:
        self._clear()

        self.waiting_for(event, timeout)

        thread = threading.Thread(
            target=self._async_wait,
            args=(on_completed, on_timeout),
        )

        with self._async_wait_lock:
            if self._is_abort:
                return

            thread.start()
            self._async_wait_thread = thread

    def abort(self) -> None:
        self._log.debug("Aborting waiter")

        with self._async_wait_lock:
            self._is_abort = True
            thread, self._async_wait_thread = self._async_wait_thread, None

        for event in self._events.values():
            event.set()

        if thread is not None:
            thread.join()

    def _wait(self) -> None:
        # Let go of: the rest of a load waits for nothing on its way out, as the
        # player closing is waiting for it to finish.
        if self._is_abort:
            return

        if self._wait_event is None:
            raise RuntimeError("No event to wait for")

        self._log.debug(f"Waiting for {self._wait_event}")

        res = self._events[self._wait_event].wait(self._wait_timeout)
        if not res:
            self._log.error(
                f"Waiting for {self._wait_event} timed out"
                f" after {self._wait_timeout} seconds"
            )
            raise TimeoutError

    def _async_wait(
        self, on_completed: Callable[[], object], on_timeout: Callable[[], object]
    ) -> None:
        try:
            self._wait()
        except TimeoutError:
            on_timeout()
            return

        if self._is_abort:
            return

        on_completed()

    def _clear(self) -> None:
        for event_name, event in self._events.items():
            if event_name not in self.oneshot_events:
                event.clear()

    def _cb_generic(self, event_name: str, event: "vlc.Event") -> None:
        if not self._events[event_name].is_set():
            if event_name == self._wait_event:
                self._log.debug(f"Waiter event set: {event_name}")

            self._events[event_name].set()

    def _cb_buffering(self, event: "vlc.Event") -> None:
        buffered_percent = int(event.u.new_cache)

        if buffered_percent == 100 and not self._events["buffering"].is_set():
            self._log.debug(f"Buffered {buffered_percent}%")

            self._events["buffering"].set()

    def _cb_time_changed(self, event: "vlc.Event") -> None:
        new_time = int(event.u.new_time)

        if new_time > 0 and not self._events["time_changed"].is_set():
            self._log.debug("Time started")

            self._events["time_changed"].set()


def async_timer(time: float, callback: Callable[[], object]) -> threading.Timer:
    return threading.Timer(time, callback)


def async_wait(time: float, callback: Callable[[], object]) -> threading.Timer:
    timer = threading.Timer(time, callback)
    timer.start()
    return timer
