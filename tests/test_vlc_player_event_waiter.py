import threading
from unittest.mock import Mock

from gridplayer.vlc_player.player_event_waiter import EventWaiter


def _wait_in_background(waiter, timeout=5):
    completed, timed_out = Mock(), Mock()
    waiter.async_wait_for("buffering", completed, timed_out, timeout)
    return completed, timed_out


def test_let_go_of_as_its_thread_is_about_to_start(monkeypatch):
    """A video closed at that moment froze the player: the thread was there
    to wait for, but not started, which raised."""

    waiter = EventWaiter()
    start = threading.Thread.start
    raised = []

    def let_go():
        try:
            waiter.abort()
        except RuntimeError as e:
            raised.append(e)

    letting_go = threading.Thread(target=let_go)

    def let_go_then_start(thread):
        if thread is not letting_go:
            start(letting_go)
            letting_go.join(0.2)
        start(thread)

    monkeypatch.setattr(threading.Thread, "start", let_go_then_start)

    completed, timed_out = _wait_in_background(waiter)
    letting_go.join(5)

    assert not letting_go.is_alive()
    assert raised == []
    completed.assert_not_called()
    timed_out.assert_not_called()


def test_let_go_of_while_waiting():
    waiter = EventWaiter()
    completed, timed_out = _wait_in_background(waiter, timeout=60)

    waiter.abort()

    completed.assert_not_called()
    timed_out.assert_not_called()


def test_waits_for_nothing_once_let_go_of(monkeypatch):
    waiter = EventWaiter()
    waiter.abort()
    started = Mock()
    monkeypatch.setattr(threading.Thread, "start", started)

    completed, timed_out = _wait_in_background(waiter)

    started.assert_not_called()
    completed.assert_not_called()
    timed_out.assert_not_called()

    # the player's own cleanup lets go of it once more
    waiter.abort()
