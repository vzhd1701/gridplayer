"""Starting another GridPlayer of its own, as New Window does, and how the
app finds itself to start again (the yt-dlp trial, utils/ytdlp/ytdlp_trial.py)."""

import os
import subprocess
import sys
from typing import Any

from gridplayer.params import env

# what a started player is told it is a window of its own
NEW_INSTANCE_OPTION = "--new-instance"
ON_DISPLAY_OPTION = "--on-display"


def own_command() -> list[str]:
    """How GridPlayer is started again: the app itself when frozen, its
    Python with the package otherwise (the AppImage, the Flatpak, the snap,
    from source), with the environment it was started with."""

    if env.IS_PYINSTALLER:
        return [sys.executable]

    return [sys.executable, "-m", "gridplayer"]


def new_window_command(display_selector: str | None = None) -> list[str]:
    """The command that starts a new empty window, on the display a
    selector names."""

    command = [*own_command(), NEW_INSTANCE_OPTION]

    # a platform asked for on the command line, not picked from settings,
    # is not in the environment to pass along by itself
    if env.IS_LINUX and env.QT_PLATFORM and not env.IS_QT_PLATFORM_PICKED:
        command += ["--platform", env.QT_PLATFORM]

    if display_selector:
        command += [ON_DISPLAY_OPTION, display_selector]

    return command


def spawn_new_instance(display_selector: str | None = None) -> subprocess.Popen[Any]:
    """Start a player of its own, apart from this one: no terminal or
    process group waiting on it, and no console of its own on Windows."""

    command = new_window_command(display_selector)

    if env.IS_WINDOWS:
        return subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=dict(os.environ),
            creationflags=_windows_detach_flags(),
        )

    return subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=dict(os.environ),
        start_new_session=True,
    )


def _windows_detach_flags() -> int:
    return getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
        subprocess, "CREATE_NEW_PROCESS_GROUP", 0
    )
