"""Work done off the interface thread: the answer told back on it, and whether
the interface goes first meanwhile."""

import sys
import threading
import time

import pytest
from PyQt6.QtCore import QObject
from PyQt6.QtWidgets import QApplication

from gridplayer.utils.off_thread import READING_SWITCH_INTERVAL_S, OffThread


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def parent():
    return QObject()


def _answer(off_thread, function):
    told = []
    off_thread.done.connect(
        lambda *answer: told.append((*answer, threading.current_thread()))
    )
    off_thread.run("word", function)

    end = time.monotonic() + 5
    while not told and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.001)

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
