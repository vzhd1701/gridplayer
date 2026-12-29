"""Work done off the interface thread: the answer told back on it, and whether
the interface goes first meanwhile."""

import ctypes
import sys
import threading
import time

import pytest
from PyQt6.QtCore import QObject

from gridplayer.params import env
from gridplayer.utils.off_thread import (
    READING_SWITCH_INTERVAL_S,
    OffThread,
    interface_first,
)
from tests.support.qt import wait_until

if env.IS_WINDOWS:
    from tests.support.throttling import run_as_if_seen


@pytest.fixture
def parent():
    return QObject()


def _answer(off_thread, function):
    told = []
    off_thread.done.connect(
        lambda *answer: told.append((*answer, threading.current_thread()))
    )
    off_thread.run("word", function)

    wait_until(lambda: told)

    ((what, result, error, thread),) = told
    assert what == "word"
    assert thread is threading.current_thread()

    return result, error


def test_the_result_is_told_on_this_thread(parent):
    thread, error = _answer(OffThread(parent), threading.current_thread)

    assert thread is not threading.current_thread()
    assert error is None


def test_what_it_raised_is_told(parent):
    def _fail():
        raise ValueError("no")

    result, error = _answer(OffThread(parent), _fail)

    assert result is None
    assert isinstance(error, ValueError)


def test_the_interface_goes_first_only_until_it_is_done(parent):
    usual = sys.getswitchinterval()

    during, _error = _answer(OffThread(parent), sys.getswitchinterval)

    assert during == pytest.approx(READING_SWITCH_INTERVAL_S)
    assert sys.getswitchinterval() == pytest.approx(usual)


def test_one_that_mostly_waits_leaves_the_turns_alone(parent):
    usual = sys.getswitchinterval()

    during, _error = _answer(
        OffThread(parent, mostly_waits=True), sys.getswitchinterval
    )

    assert during == pytest.approx(usual)


def test_threads_waiting_for_their_turn_cost_next_to_nothing():
    busy_until = time.perf_counter() + 0.5

    def _work():
        while time.perf_counter() < busy_until:
            pass

    threads = [threading.Thread(target=_work) for _ in range(4)]
    cpu, started = time.process_time(), time.perf_counter()
    with interface_first():
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    cores = (time.process_time() - cpu) / (time.perf_counter() - started)

    # one of them runs at a time: near 4 where the others don't sleep meanwhile
    assert cores < 2


@pytest.fixture
def as_if_seen():
    run_as_if_seen()
    yield
    run_as_if_seen(is_on=False)


@pytest.mark.skipif(not env.IS_WINDOWS, reason="Windows' timer")
@pytest.mark.usefixtures("as_if_seen")
def test_a_short_wait_beside_a_reader_is_short_on_windows():
    """As the interface waits for its turn: with the timer left as it is, one of a
    millisecond lasts up to 15.6."""

    waits = []

    with interface_first():
        for _ in range(20):
            started = time.perf_counter()
            # not time.sleep, which has a finer timer of its own
            ctypes.windll.kernel32.Sleep(1)
            waits.append(time.perf_counter() - started)

    assert sorted(waits)[10] < 0.008
