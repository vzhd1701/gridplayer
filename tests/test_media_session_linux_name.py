"""The D-Bus name the media keys come to: one per copy of the player, and
in the Flatpak one under its app id, the only kind Flathub lets it own."""

import re

import pytest

from gridplayer.utils.system import media_session_linux
from gridplayer.utils.system.media_session_linux import _service_name

APP_ID = "com.vzhd1701.gridplayer"

# the elements of a D-Bus name: letters, digits, _ and -, none starting
# with a digit
BUS_NAME = re.compile(r"^[A-Za-z_-][\w-]*(\.[A-Za-z_-][\w-]*)+$")


@pytest.fixture
def flatpak(monkeypatch, tmp_path):
    """In the Flatpak, with what it says of the sandbox to be written."""

    info = tmp_path / ".flatpak-info"
    monkeypatch.setattr(media_session_linux.env, "IS_FLATPAK", True)
    monkeypatch.setattr(media_session_linux, "FLATPAK_INFO", str(info))
    monkeypatch.setenv("FLATPAK_ID", APP_ID)
    return info


def test_outside_the_flatpak_the_process_tells_copies_apart(monkeypatch):
    monkeypatch.setattr(media_session_linux.env, "IS_FLATPAK", False)
    monkeypatch.setattr(media_session_linux.os, "getpid", lambda: 1234)

    assert _service_name() == "org.mpris.MediaPlayer2.gridplayer.instance1234"


def test_in_the_flatpak_the_sandbox_does(flatpak):
    flatpak.write_text(
        "[Application]\nname=com.vzhd1701.gridplayer\n\n"
        "[Instance]\ninstance-id=1873451207\n",
        encoding="utf-8",
    )

    assert _service_name() == f"org.mpris.MediaPlayer2.{APP_ID}.instance1873451207"


@pytest.mark.parametrize(
    "written",
    [
        None,
        b"[Application]\nname=com.vzhd1701.gridplayer\n",
        b"[Instance]\ninstance-id=\xff\xfe\n",
        b"not an ini file",
    ],
    ids=["missing", "no instance id", "not utf-8", "unreadable"],
)
def test_without_the_sandbox_id_each_copy_takes_another(flatpak, written):
    """Not the process number: that is 2 in every sandbox."""

    if written is not None:
        flatpak.write_bytes(written)

    names = {_service_name() for _ in range(3)}

    assert len(names) == 3
    for name in names:
        assert name.startswith(f"org.mpris.MediaPlayer2.{APP_ID}.instance")
        assert BUS_NAME.match(name), name
