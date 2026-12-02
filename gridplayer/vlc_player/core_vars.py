"""libvlccore's variables, for what libvlc 3 has no call for.

A libvlc media player is a VLC object, and its variables are what its video
outputs inherit as they open: the video filter chain ("video-filter"), and
which converter VLC's OpenGL output takes pictures through ("glconv"). Set
on the player, a variable holds for every output it opens after; libvlc's
own adjust calls work the same way.

libvlccore is loaded already, by libvlc; this only finds it.
"""

import ctypes
import logging
import struct
import sys
from contextlib import suppress

from gridplayer.utils.libvlc_fixer import get_libvlc_root_path
from gridplayer.vlc_player.libvlc import vlc

_log = logging.getLogger(__name__)

# include/vlc_variables.h
VLC_VAR_STRING = 0x0040
VLC_VAR_FLOAT = 0x0050

_CORE_NAMES = {
    "win32": "libvlccore.dll",
    "darwin": "libvlccore.dylib",
}
_CORE_NAME_LINUX = "libvlccore.so.9"

_core: ctypes.CDLL | None = None
_is_core_looked_for = False


def _core_name() -> str:
    return _CORE_NAMES.get(sys.platform, _CORE_NAME_LINUX)


def _load_core() -> ctypes.CDLL | None:
    candidates = []
    with suppress(KeyError, OSError):
        folder = get_libvlc_root_path()
        if folder is not None:
            candidates.append(str(folder / _core_name()))
    # by its name, as the one already loaded with libvlc
    candidates.append(_core_name())

    for candidate in candidates:
        try:
            core = ctypes.CDLL(candidate)
            core.var_Create.argtypes = (ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int)
            core.var_Create.restype = ctypes.c_int
            core.var_SetChecked.argtypes = (
                ctypes.c_void_p,
                ctypes.c_char_p,
                ctypes.c_int,
                ctypes.c_char_p,
            )
            core.var_SetChecked.restype = ctypes.c_int
            core.var_GetChecked.argtypes = (
                ctypes.c_void_p,
                ctypes.c_char_p,
                ctypes.c_int,
                ctypes.c_void_p,
            )
            core.var_GetChecked.restype = ctypes.c_int
            # the same call for a float: vlc_value_t by value, its 8 bytes
            # in one register, the float in the low 4
            set_float = core["var_SetChecked"]
            set_float.argtypes = (
                ctypes.c_void_p,
                ctypes.c_char_p,
                ctypes.c_int,
                ctypes.c_uint64,
            )
            set_float.restype = ctypes.c_int
            core.gp_var_set_float = set_float
        except (OSError, AttributeError):
            continue

        return core

    _log.warning("libvlccore not found: VLC's filters stay as they start")

    return None


def _get_core() -> ctypes.CDLL | None:
    global _core, _is_core_looked_for

    if not _is_core_looked_for:
        _is_core_looked_for = True
        _core = _load_core()

    return _core


def _address_of(media_player) -> int | None:
    """The player's address, as python-vlc hands it to libvlc."""

    handle = getattr(media_player, "_as_parameter_", None)
    address = getattr(handle, "value", handle)

    return address if isinstance(address, int) else None


def create_string(media_player, name: str) -> bool:
    """A variable of the player's own, for one that it doesn't have: its
    outputs only inherit what is there. Whether it is there now."""

    core = _get_core()
    address = _address_of(media_player)
    if core is None or not address:
        return False

    return core.var_Create(address, name.encode(), VLC_VAR_STRING) == 0


# vlc_value_t, a union of 8 bytes at most on 64 bits: room to spare
_VALUE_SIZE = 16


def get_string(media_player, name: str) -> str | None:
    """None if it can't be read: no libvlccore, or no such variable."""

    core = _get_core()
    address = _address_of(media_player)
    if core is None or not address:
        return None

    value = (ctypes.c_char * _VALUE_SIZE)()
    if core.var_GetChecked(address, name.encode(), VLC_VAR_STRING, value) != 0:
        return None

    pointer = ctypes.c_void_p.from_buffer(value).value
    if not pointer:
        return ""

    text = ctypes.string_at(pointer).decode(errors="replace")
    # libvlccore's allocation, freed by the same C run-time
    vlc.libvlc_free(pointer)

    return text


def set_string(media_player, name: str, value: str) -> bool:
    """Whether it took: a variable the player hasn't got is refused."""

    core = _get_core()
    address = _address_of(media_player)
    if core is None or not address:
        return False

    return (
        core.var_SetChecked(address, name.encode(), VLC_VAR_STRING, value.encode()) == 0
    )


def set_float(media_player, name: str, value: float) -> bool:
    """A variable of the player's own made for it, as a filter's setting its
    outputs inherit: one a filter reads only from VLC's options, not from
    its place in the chain. Whether it took."""

    core = _get_core()
    address = _address_of(media_player)
    if core is None or not address:
        return False

    if core.var_Create(address, name.encode(), VLC_VAR_FLOAT) != 0:
        return False

    (bits,) = struct.unpack("<I", struct.pack("<f", value))

    return core.gp_var_set_float(address, name.encode(), VLC_VAR_FLOAT, bits) == 0
