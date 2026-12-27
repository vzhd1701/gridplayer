"""libvlccore's variables, for what libvlc 3 has no call for.

A libvlc media player is a VLC object, and its variables are what its video
outputs inherit as they open: the video filter chain ("video-filter"), and
which converter VLC's OpenGL output takes pictures through ("glconv"), the
subtitles' look ("freetype-color"). Set on the player, a variable holds for
every output it opens after; libvlc's own adjust calls work the same way.
An output open has its own copy of some ("sub-margin"), set on the output
itself: it is one of the player's children.

libvlccore is loaded already, by libvlc; this only finds it.
"""

import ctypes
import logging
import struct
import sys
from collections.abc import Callable
from contextlib import suppress

from gridplayer.utils.players.libvlc_fixer import get_libvlc_root_path
from gridplayer.vlc_player.libvlc import vlc

_log = logging.getLogger(__name__)

# include/vlc_variables.h
VLC_VAR_BOOL = 0x0020
VLC_VAR_INTEGER = 0x0030
VLC_VAR_STRING = 0x0040
VLC_VAR_FLOAT = 0x0050

_CORE_NAMES = {
    "win32": "libvlccore.dll",
    "darwin": "libvlccore.dylib",
}
_CORE_NAME_LINUX = "libvlccore.so.9"


class _VlcList(ctypes.Structure):
    """VLC 3's vlc_list_t: its values are vlc_value_t, 8 bytes, here the
    objects' addresses."""

    _fields_ = (
        ("i_type", ctypes.c_int),
        ("i_count", ctypes.c_int),
        ("p_values", ctypes.c_void_p),
    )


_VALUE_STRIDE = 8


class _Core(ctypes.CDLL):
    """libvlccore, with what is made of it here."""

    # var_SetChecked, for a value of each kind
    gp_var_set_float: Callable[[int, bytes, int, int], int]
    gp_var_set_integer: Callable[[int, bytes, int, int], int]
    gp_has_children: bool


_core: _Core | None = None
_is_core_looked_for = False


def _core_name() -> str:
    return _CORE_NAMES.get(sys.platform, _CORE_NAME_LINUX)


def _load_core() -> _Core | None:
    candidates = []
    with suppress(KeyError, OSError):
        folder = get_libvlc_root_path()
        if folder is not None:
            candidates.append(str(folder / _core_name()))
    # by its name, as the one already loaded with libvlc
    candidates.append(_core_name())

    for candidate in candidates:
        try:
            core = _Core(candidate)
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
            # and for an integer, an int64_t
            set_integer = core["var_SetChecked"]
            set_integer.argtypes = (
                ctypes.c_void_p,
                ctypes.c_char_p,
                ctypes.c_int,
                ctypes.c_int64,
            )
            set_integer.restype = ctypes.c_int
            core.gp_var_set_integer = set_integer
        except (OSError, AttributeError):
            continue

        _load_children_calls(core)

        return core

    _log.warning(
        "libvlccore not found: on VLC, the picture effects and the subtitle"
        " style stay as VLC starts them"
    )

    return None


def _load_children_calls(core: _Core) -> None:
    """For an output open: without them, a variable it has its own copy of
    changes only for the next."""

    # VLC 4's vlc_list_children takes other arguments
    core.gp_has_children = _is_vlc3()
    if not core.gp_has_children:
        return

    try:
        core.var_Type.argtypes = (ctypes.c_void_p, ctypes.c_char_p)
        core.var_Type.restype = ctypes.c_int
        core.vlc_list_children.argtypes = (ctypes.c_void_p,)
        core.vlc_list_children.restype = ctypes.POINTER(_VlcList)
        core.vlc_list_release.argtypes = (ctypes.POINTER(_VlcList),)
        core.vlc_list_release.restype = None
    except AttributeError:
        core.gp_has_children = False


def _get_core() -> _Core | None:
    global _core, _is_core_looked_for

    if not _is_core_looked_for:
        _is_core_looked_for = True
        _core = _load_core()

    return _core


def _address_of(media_player: vlc.MediaPlayer) -> int | None:
    """The player's address, as python-vlc hands it to libvlc."""

    handle = getattr(media_player, "_as_parameter_", None)
    address = getattr(handle, "value", handle)

    return address if isinstance(address, int) else None


def create_string(media_player: vlc.MediaPlayer, name: str) -> bool:
    """A variable of the player's own, for one that it doesn't have: its
    outputs only inherit what is there. Whether it is there now."""

    core = _get_core()
    address = _address_of(media_player)
    if core is None or not address:
        return False

    return core.var_Create(address, name.encode(), VLC_VAR_STRING) == 0


# vlc_value_t, a union of 8 bytes at most on 64 bits: room to spare
_VALUE_SIZE = 16


def get_string(media_player: vlc.MediaPlayer, name: str) -> str | None:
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


def set_string(media_player: vlc.MediaPlayer, name: str, value: str) -> bool:
    """Whether it took: a variable the player hasn't got is refused."""

    core = _get_core()
    address = _address_of(media_player)
    if core is None or not address:
        return False

    return (
        core.var_SetChecked(address, name.encode(), VLC_VAR_STRING, value.encode()) == 0
    )


def set_float(media_player: vlc.MediaPlayer, name: str, value: float) -> bool:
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


def set_own(media_player: vlc.MediaPlayer, name: str, value: bool | int | str) -> bool:
    """A variable of the player's own, as its outputs inherit, made if it
    isn't there and set: a bool, an integer or a string. Whether it took."""

    core = _get_core()
    address = _address_of(media_player)
    if core is None or not address:
        return False

    if isinstance(value, str):
        return create_string(media_player, name) and set_string(
            media_player, name, value
        )

    # a bool is a vlc_value_t's low byte, as an integer's
    kind = VLC_VAR_BOOL if isinstance(value, bool) else VLC_VAR_INTEGER
    if core.var_Create(address, name.encode(), kind) != 0:
        return False

    return _set_integer(core, address, name, int(value), kind)


def get_integer(media_player: vlc.MediaPlayer, name: str) -> int | None:
    """None if it can't be read: no libvlccore, or no such variable."""

    core = _get_core()
    address = _address_of(media_player)
    if core is None or not address:
        return None

    return _get_integer(core, address, name)


def set_on_outputs(
    media_player: vlc.MediaPlayer, name: str, value: int | float | str
) -> int:
    """On each of the player's children that has it, its outputs open: how
    many took it. An integer, a float or a string."""

    core = _get_core()
    address = _address_of(media_player)
    if core is None or not address or not core.gp_has_children:
        return 0

    children = core.vlc_list_children(address)
    if not children:
        return 0

    took = 0
    encoded = name.encode()
    try:
        listed = children.contents
        for i in range(listed.i_count):
            child = ctypes.c_void_p.from_address(
                listed.p_values + i * _VALUE_STRIDE
            ).value
            if child and core.var_Type(child, encoded):
                took += _set_value(core, child, encoded, value)
    finally:
        core.vlc_list_release(children)

    return took


def _set_value(
    core: _Core, address: int, name: bytes, value: int | float | str
) -> bool:
    if isinstance(value, str):
        return core.var_SetChecked(address, name, VLC_VAR_STRING, value.encode()) == 0

    if isinstance(value, float):
        (bits,) = struct.unpack("<I", struct.pack("<f", value))
        return core.gp_var_set_float(address, name, VLC_VAR_FLOAT, bits) == 0

    return core.gp_var_set_integer(address, name, VLC_VAR_INTEGER, value) == 0


def _get_integer(core: _Core, address: int, name: str) -> int | None:
    value = ctypes.c_int64()
    is_read = core.var_GetChecked(
        address, name.encode(), VLC_VAR_INTEGER, ctypes.addressof(value)
    )
    if is_read != 0:
        return None

    return value.value


def _set_integer(
    core: _Core, address: int, name: str, value: int, kind: int = VLC_VAR_INTEGER
) -> bool:
    return core.gp_var_set_integer(address, name.encode(), kind, value) == 0


def _is_vlc3() -> bool:
    with suppress(AttributeError, OSError):
        return vlc.libvlc_get_version().startswith(b"3.")

    return False
