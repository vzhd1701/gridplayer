import ctypes
import logging
import os
import sys
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from gridplayer.params import env


@contextmanager
def importing_embed_vlc() -> Generator[None]:
    if "vlc" in sys.modules:
        yield
        return

    if env.IS_PYINSTALLER and env.IS_MACOS:
        lib_path = os.environ.get("PYTHON_VLC_LIB_PATH")

        if not lib_path:
            raise RuntimeError("PYTHON_VLC_LIB_PATH not set")

        vlc_core = str(Path(lib_path).parent / "libvlccore.dylib")
        ctypes.CDLL(vlc_core)

    yield

    _fix_plugins_path()

    # before any VLC instance, so before any VLC thread waits
    if env.IS_WINDOWS:
        _use_system_waits()


def _use_system_waits() -> None:
    from gridplayer.utils.players.libvlc_waits import use_system_waits

    vlc_module = sys.modules["gridplayer.vlc_player.vlc"]

    try:
        vlc_version = vlc_module.libvlc_get_version().decode().split(" ")[0]
    except (NameError, AttributeError, OSError):
        logging.getLogger(__name__).warning(
            "VLC waits left as they are: no VLC version"
        )
        return

    use_system_waits(vlc_version)


def _fix_plugins_path() -> None:
    vlc_module: Any = sys.modules["gridplayer.vlc_player.vlc"]

    if vlc_module.plugin_path is not None:
        if Path(vlc_module.plugin_path).name == "plugins":
            return

    vlc_lib_root = get_libvlc_root_path()
    if vlc_lib_root is None:
        logging.getLogger(__name__).warning(
            "VLC lib root not found, won't be using plugin cache"
        )
        return

    if env.IS_MACOS:
        vlc_module.plugin_path = str(vlc_lib_root.parent / "plugins")
    elif env.IS_WINDOWS:
        vlc_module.plugin_path = str(vlc_lib_root / "plugins")
    elif env.IS_LINUX:
        vlc_module.plugin_path = str(vlc_lib_root / "vlc" / "plugins")
    else:
        raise RuntimeError("Unsupported platform")


def get_libvlc_root_path() -> Path | None:
    vlc_module = sys.modules["gridplayer.vlc_player.vlc"]

    if vlc_module.dll is None or vlc_module.dll._name is None:
        return None

    vlc_lib_root = Path(vlc_module.dll._name)

    if vlc_lib_root.is_absolute():
        return vlc_lib_root.parent

    # this usually happens on linux only
    if not env.IS_LINUX:
        return None

    return _get_libvlc_root_path_linux()


def _get_libvlc_root_path_linux() -> Path | None:
    # https://github.com/videolan/vlc/blob/3.0.16/src/linux/dirs.c#L33

    with Path("/proc/self/maps").open() as f:
        maps = {line.split(" ")[-1] for line in f.readlines()}

    maps_seek = (m for m in maps if "/libvlc.so" in m)

    libvlc_path = next(maps_seek, None)

    if libvlc_path:
        return Path(libvlc_path).parent

    return None
