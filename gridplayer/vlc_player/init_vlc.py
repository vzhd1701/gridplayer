"""Loading libVLC, which python-vlc does as it is imported."""

import logging

from gridplayer.utils.players.libvlc import set_embed_vlc_env
from gridplayer.utils.players.libvlc_fixer import importing_embed_vlc


def init_vlc() -> tuple[str, str]:
    log = logging.getLogger(__name__)

    set_embed_vlc_env()

    vlc_version, vlc_python_version = _get_vlc_version()

    log.debug(f"python-vlc {vlc_python_version}")
    log.debug(f"VLC {vlc_version}")

    return vlc_version, vlc_python_version


def _get_vlc_version() -> tuple[str, str]:
    log = logging.getLogger(__name__)

    try:
        with importing_embed_vlc():
            from gridplayer.vlc_player import vlc
    except (OSError, NotImplementedError, SystemExit):
        # python-vlc exits by itself if the library it was pointed at won't load
        log.exception("Failed to load VLC")
        raise FileNotFoundError

    log.debug("VLC initialized paths")
    log.debug(f"VLC plugin_path: {vlc.plugin_path}")
    log.debug(f"VLC dll: {vlc.dll}")

    try:
        vlc_version = vlc.libvlc_get_version()
    except NameError:
        log.exception("Failed to get VLC version")
        raise FileNotFoundError

    return vlc_version.decode().split(" ")[0], vlc.__version__
