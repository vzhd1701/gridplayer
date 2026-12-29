"""A player started again hands what it was given to the one running."""

import os
import socket
import sys
import tempfile
from types import SimpleNamespace
from uuid import uuid4

import pytest

from gridplayer.utils.system import single_instance
from tests.support.qt import wait_until

unix_only = pytest.mark.skipif(sys.platform == "win32", reason="sockets are files")


@pytest.fixture
def address(monkeypatch):
    """An address of the test's own, never the one of a player running."""

    # a short one: a socket's path has 104 characters at most on macOS
    with tempfile.TemporaryDirectory(prefix="gp-") as folder:
        if sys.platform == "win32":
            name, kind = rf"\\.\pipe\gridplayer-test-{uuid4().hex}", "AF_PIPE"
        else:
            name, kind = os.path.join(folder, "s"), "AF_UNIX"  # noqa: PTH118

        monkeypatch.setattr(single_instance, "S_NAME", name, raising=False)
        monkeypatch.setattr(single_instance, "S_TYPE", kind, raising=False)
        monkeypatch.setattr(single_instance, "LISTENER", None)
        monkeypatch.setattr(single_instance, "_allow_foreground", lambda: None)

        yield name

        if single_instance.LISTENER is not None:
            single_instance.LISTENER.close()


@pytest.fixture
def running(address):
    """The player started first, listening."""

    assert not single_instance.is_delegated_to_primary(["gridplayer", "first.mp4"])

    listener = single_instance.Listener()
    told = []
    listener.activate.connect(lambda: told.append("shown"))
    listener.open_files.connect(told.append)
    listener.start()

    yield SimpleNamespace(listener=listener, told=told)

    listener.cleanup()


def test_the_files_go_to_the_one_running(running):
    assert single_instance.is_delegated_to_primary(["gridplayer", "a.mp4", "b.mp4"])

    wait_until(lambda: len(running.told) == 2)
    assert running.told == ["shown", ["a.mp4", "b.mp4"]]


def test_started_with_no_files_it_is_only_shown(running):
    assert single_instance.is_delegated_to_primary(["gridplayer"])
    assert single_instance.is_delegated_to_primary(["gridplayer", "a.mp4"])

    wait_until(lambda: len(running.told) == 3)
    assert running.told == ["shown", "shown", ["a.mp4"]]


def test_it_goes_on_listening_whatever_it_is_sent(running):
    single_instance._send_data("ping")
    single_instance._send_data({"not": "files"})
    # one that goes with nothing said
    single_instance.connection.Client(
        single_instance.S_NAME, single_instance.S_TYPE
    ).close()

    assert single_instance.is_delegated_to_primary(["gridplayer", "a.mp4"])

    wait_until(lambda: running.told)
    wait_until(lambda: ["a.mp4"] in running.told)
    assert running.told == ["shown", ["a.mp4"]]


@unix_only
def test_several_started_at_once_wait_their_turn(address):
    """The one running has yet to take any of them."""

    assert not single_instance.is_delegated_to_primary(["gridplayer"])

    for _ in range(5):
        client = socket.socket(socket.AF_UNIX)
        client.settimeout(5)
        # refused on macOS where it finds no room, timed out on Linux
        client.connect(address)
        client.close()


def test_closed_it_listens_no_more(running):
    running.listener.cleanup()

    assert not running.listener._thread.is_alive()
    # and once more is no matter
    running.listener.cleanup()


def test_the_next_one_started_after_it_is_the_first(running):
    running.listener.cleanup()

    assert not single_instance.is_delegated_to_primary(["gridplayer", "a.mp4"])
    assert single_instance.LISTENER is not None


def test_with_no_address_to_listen_at_it_plays_on(address, mocker):
    mocker.patch.object(single_instance.connection, "Listener", side_effect=OSError)
    mocker.patch.object(single_instance, "_send_data", side_effect=FileNotFoundError)

    # nobody answers there either: this one is to play the files itself
    assert not single_instance.is_delegated_to_primary(["gridplayer", "a.mp4"])

    listener = single_instance.Listener()
    listener.start()

    assert listener._thread is None
    listener.cleanup()


@unix_only
class TestTheSocketFile:
    @pytest.fixture(autouse=True)
    def _as_on_linux(self, monkeypatch):
        monkeypatch.setattr(single_instance.env, "IS_LINUX", True)

    def test_one_left_by_a_player_that_crashed_is_taken_away(self, address):
        left = socket.socket(socket.AF_UNIX)
        left.bind(address)
        left.close()

        assert not single_instance.is_other_instance_running()
        assert single_instance.LISTENER is not None

    def test_a_plain_file_in_its_place_is_taken_away(self, address):
        with open(address, "w"):  # noqa: PTH123
            pass

        assert not single_instance.is_other_instance_running()
        assert single_instance.LISTENER is not None

    def test_one_that_answers_is_another_player(self, running):
        assert single_instance.is_other_instance_running()
