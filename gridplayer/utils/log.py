import logging
import multiprocessing
import os
import platform
import pprint
import sys
from pathlib import Path

from PyQt6.QtCore import qVersion
from PyQt6.QtWidgets import QStyleFactory

from gridplayer.params import env
from gridplayer.version import __display_name__, __version__


def log_environment() -> None:
    log = logging.getLogger("ENV")

    log.info(f"{__display_name__} v.{__version__} starting")

    if log.getEffectiveLevel() != logging.DEBUG:
        return

    pretty_environment = pprint.pformat(dict(os.environ))[1:-1]

    env_log = [
        "Environment info",
        "========",
        f"OS: {platform.platform()}",
        f"OS Ver: {platform.version()}",
        f"OS Release: {platform.release()}",
        f"Python: {platform.python_version()}",
        f"Qt: {qVersion()}",
        f"Qt platform: {env.QT_PLATFORM}" if env.QT_PLATFORM else "",
        f"MP Start method: {multiprocessing.get_start_method()}",
        f"is_pyinstaller_frozen: {env.IS_PYINSTALLER}",
        # PyInstaller's own, there only in an app it made
        f"_MEIPASS: {sys._MEIPASS}"  # ty: ignore[missing-attribute]
        if env.IS_PYINSTALLER
        else "",
        f"is_flatpak: {env.IS_FLATPAK}",
        f"is_snap: {env.IS_SNAP}",
        f"is_appimage: {env.IS_APPIMAGE}",
        f"sys.argv: {sys.argv}",
        f"sys.executable: {sys.executable}",
        f"sys.path: {sys.path}",
        f"os.getcwd: {Path.cwd()}",
        f"QT Styles: {QStyleFactory.keys()}",
        "========",
        f"ENV\n {pretty_environment}",
        "========",
    ]

    for e in filter(None, env_log):
        log.debug(e)
