import logging
import os
import sys
import sysconfig
from pathlib import Path

from gridplayer.params import env


def set_embed_vlc_env() -> None:
    """Point python-vlc at the VLC that came with the app, if one did. It has to
    be before importing it, in whichever process does."""

    log = logging.getLogger(__name__)

    vlc_plugins_path, vlc_lib_path = get_embed_vlc_paths()

    if vlc_plugins_path and vlc_lib_path:
        log.debug("Setting paths for embedded VLC")

        log.debug(f"PYTHON_VLC_MODULE_PATH: {vlc_plugins_path}")
        log.debug(f"PYTHON_VLC_LIB_PATH: {vlc_lib_path}")

        if not vlc_lib_path.is_file() or not vlc_plugins_path.is_dir():
            log.info("Embedded vlc lib not found, will try to find system VLC...")
        else:
            os.environ["PYTHON_VLC_MODULE_PATH"] = str(vlc_plugins_path)
            os.environ["PYTHON_VLC_LIB_PATH"] = str(vlc_lib_path)
    else:
        log.info("No embedded vlc path, will try to find system VLC...")


def get_embed_vlc_paths() -> tuple[Path, Path] | tuple[None, None]:
    vlc_root = get_embed_vlc_root()

    if vlc_root is None:
        return None, None

    if env.IS_WINDOWS:
        vlc_plugins_path = vlc_root / "plugins"
        vlc_lib_path = vlc_root / "libvlc.dll"

    elif env.IS_MACOS:
        vlc_plugins_path = vlc_root / "plugins"
        vlc_lib_path = vlc_root / "lib" / "libvlc.dylib"

    elif env.IS_LINUX:
        vlc_plugins_path = vlc_root / "vlc" / "plugins"
        vlc_lib_path = vlc_root / "libvlc.so.5"

    else:
        return None, None

    return vlc_plugins_path, vlc_lib_path


def get_embed_vlc_root() -> Path | None:
    if env.IS_PYINSTALLER:
        return Path(sys.executable).parent / "libVLC"

    if env.IS_SNAP:
        # the snap's own Python is Ubuntu's: x86_64-linux-gnu, aarch64-linux-gnu
        multiarch = sysconfig.get_config_var("MULTIARCH")
        if not multiarch:
            return None
        return Path(os.environ["SNAP"]) / "usr" / "lib" / multiarch

    if env.IS_APPIMAGE:
        return Path(os.environ["APPDIR"]) / "usr" / "lib"

    if env.IS_FLATPAK:
        return Path("/app") / "lib"

    return None
