import errno
import os
import subprocess
import sys

import pytest

from gridplayer.utils import held_file
from gridplayer.utils.held_file import HeldFile, is_held_elsewhere

# holds the file named, says so and waits to be killed, or ends at once
# without letting go with "end"
HOLDER = (
    "import os, sys, pathlib;"
    "from gridplayer.utils.held_file import HeldFile;"
    "held = HeldFile(pathlib.Path(sys.argv[1]));"
    "assert held.try_hold();"
    "print('held', flush=True);"
    "sys.argv[2:] and os._exit(0);"
    "sys.stdin.read()"
)


@pytest.fixture
def path(tmp_path):
    return tmp_path / "x.lock"


def test_held_by_one_at_a_time(path):
    first, second = HeldFile(path), HeldFile(path)

    assert first.try_hold()
    assert first.is_held
    assert not second.try_hold()
    assert not second.is_held

    first.let_go()

    assert second.try_hold()
    second.let_go()


def test_made_if_missing_and_kept_once_let_go(path):
    held = HeldFile(path)

    assert held.try_hold()
    assert path.exists()

    held.let_go()

    assert path.exists()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' own")
def test_held_though_refused_as_another_takes_it_away(path, monkeypatch):
    refused = [PermissionError(errno.EACCES, "Permission denied")] * 2
    really_open = os.open

    def _open(*args):
        if refused:
            raise refused.pop()
        return really_open(*args)

    monkeypatch.setattr(held_file.os, "open", _open)
    held = HeldFile(path)

    assert held.try_hold()
    held.let_go()


def test_refused_for_good_is_told(path, monkeypatch):
    def _open(*_args):
        raise PermissionError(errno.EACCES, "Permission denied")

    monkeypatch.setattr(held_file.os, "open", _open)

    with pytest.raises(PermissionError):
        HeldFile(path).try_hold()


def test_let_go_and_removed(path):
    held = HeldFile(path)
    held.try_hold()

    held.let_go(remove=True)

    assert not path.exists()
    assert not held.is_held


def test_let_go_twice_is_no_matter(path):
    held = HeldFile(path)
    held.try_hold()

    held.let_go()
    held.let_go()


def test_held_again_by_the_one_holding(path):
    held = HeldFile(path)

    assert held.try_hold()
    assert held.try_hold()

    held.let_go()


def test_left_with_the_object(path):
    held = HeldFile(path)
    held.try_hold()

    del held

    assert HeldFile(path).try_hold()


def test_waits_for_another_to_let_go(path, monkeypatch):
    theirs = HeldFile(path)
    theirs.try_hold()
    tried = []

    def sleep(_):
        tried.append(1)
        if len(tried) == 2:
            theirs.let_go()

    monkeypatch.setattr(held_file.time, "sleep", sleep)

    ours = HeldFile(path)

    assert ours.hold(60)
    assert len(tried) == 2

    ours.let_go()


def test_gives_up_waiting(path):
    theirs = HeldFile(path)
    theirs.try_hold()

    assert not HeldFile(path).hold(0.1)

    theirs.let_go()


@pytest.mark.skipif(sys.platform == "win32", reason="Windows removes no file open")
def test_one_removed_as_it_was_held_is_made_again(path, monkeypatch):
    """Another found it let go and removed it, as this one opened it."""

    real_lock = held_file._lock
    removed = []

    def lock(fd):
        if not removed:
            removed.append(1)
            path.unlink()
        return real_lock(fd)

    monkeypatch.setattr(held_file, "_lock", lock)
    held = HeldFile(path)

    assert held.try_hold()
    assert path.exists()
    assert not HeldFile(path).try_hold()

    held.let_go()


def test_not_left_open_on_a_disk_that_takes_no_locks(path, monkeypatch):
    opened = []
    real_open = os.open

    def open_it(*args):
        opened.append(real_open(*args))
        return opened[-1]

    def lock(_fd):
        raise OSError(errno.ENOLCK, "No locks available")

    monkeypatch.setattr(held_file.os, "open", open_it)
    monkeypatch.setattr(held_file, "_lock", lock)

    with pytest.raises(OSError, match="No locks"):
        HeldFile(path).try_hold()

    assert len(opened) == 1
    with pytest.raises(OSError, match=r"descriptor|handle"):
        os.fstat(opened[0])


class TestLookingAtOne:
    def test_held_by_another(self, path):
        theirs = HeldFile(path)
        theirs.try_hold()

        assert is_held_elsewhere(path)
        assert path.exists()

        theirs.let_go()

    def test_one_left_behind_is_taken_away(self, path):
        path.touch()

        assert not is_held_elsewhere(path)
        assert not path.exists()

    @pytest.mark.parametrize("takes_locks", [True, False])
    def test_one_gone_is_not_made_again(self, path, monkeypatch, takes_locks):
        """Its player closed since the folder was listed."""

        def lock(_fd):
            raise OSError(errno.ENOLCK, "No locks available")

        if not takes_locks:
            monkeypatch.setattr(held_file, "_lock", lock)

        assert not is_held_elsewhere(path)
        assert not path.exists()


class TestAnotherProcess:
    def test_held_while_it_runs_let_go_once_killed(self, path):
        holder = subprocess.Popen(
            [sys.executable, "-c", HOLDER, str(path)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )

        try:
            assert holder.stdout.readline().strip() == "held"
            assert not HeldFile(path).try_hold()
        finally:
            holder.kill()
            holder.communicate()

        assert HeldFile(path).try_hold()

    def test_let_go_once_ended_without_letting_go(self, path):
        subprocess.run([sys.executable, "-c", HOLDER, str(path), "end"], check=True)

        assert path.exists()
        assert HeldFile(path).try_hold()

    def test_not_passed_on_to_one_started(self, path):
        """One started while it is held, still running once the one holding
        ended, holds nothing."""

        code = HOLDER.replace(
            "sys.argv[2:] and os._exit(0);",
            "import subprocess;"
            "subprocess.Popen([sys.executable, '-c', 'import sys; sys.stdin.read()'],"
            " close_fds=False);"
            "os._exit(0);",
        )
        holder = subprocess.Popen(
            [sys.executable, "-c", code, str(path)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )

        try:
            assert holder.stdout.readline().strip() == "held"
            holder.wait(timeout=30)

            assert HeldFile(path).try_hold()
        finally:
            # its child reads the same input: closed, it ends
            holder.stdin.close()
