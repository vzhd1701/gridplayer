"""Windows: a see-through child window kept where Qt puts it.

Qt draws a window with alpha by UpdateLayeredWindowIndirect, which moves it
too: to the window's place in native pixels, worked out as a top-level
window's is, from its screen's origin (qwindowsbackingstore.cpp). The
overlay over a hardware video is a child window of its cell
(OverlayBlockChild), whose place is in the cell. On a scaled screen that
doesn't start at 0, every paint put it outside the cell: on a 150% screen
right of a 1920 wide one, at (0 - 1920) * 1.5 + 1920 = -960, and the
controls were gone or cut off. Qt places a child window rightly as it
moves or resizes it: the call in its windows plugin's import table is
pointed here, where a child window is drawn and left where it is.
"""

import ctypes
import functools
import logging
import struct
from collections.abc import Callable
from ctypes import wintypes

_log = logging.getLogger(__name__)

PLUGIN = "qwindows.dll"
_DLL = b"user32.dll"
_FUNCTION = b"UpdateLayeredWindowIndirect"

_PE32_PLUS = 0x20B
_GWL_STYLE = -16
_WS_CHILD = 0x40000000
_PAGE_READWRITE = 0x04


class _UpdateInfo(ctypes.Structure):
    """UPDATELAYEREDWINDOWINFO"""

    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hdcDst", wintypes.HDC),
        ("pptDst", ctypes.c_void_p),
        ("psize", ctypes.c_void_p),
        ("hdcSrc", wintypes.HDC),
        ("pptSrc", ctypes.c_void_p),
        ("crKey", wintypes.DWORD),
        ("pblend", ctypes.c_void_p),
        ("dwFlags", wintypes.DWORD),
        ("prcDirty", ctypes.c_void_p),
    ]


_Update = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, ctypes.POINTER(_UpdateInfo))

_user32 = ctypes.WinDLL("user32")
_user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
_user32.GetWindowLongPtrW.argtypes = (wintypes.HWND, ctypes.c_int)

# Windows' own, called on from ours
_original: Callable[..., int] | None = None


def _is_child(hwnd: int) -> bool:
    return bool(_user32.GetWindowLongPtrW(hwnd, _GWL_STYLE) & _WS_CHILD)


def _update(hwnd: int, info: "ctypes._Pointer[_UpdateInfo]") -> int:
    if _original is None:
        # not put in the table yet: never called
        return 0

    if info and _is_child(hwnd):
        staying = _UpdateInfo.from_buffer_copy(info.contents)
        staying.pptDst = None
        return _original(hwnd, ctypes.byref(staying))

    return _original(hwnd, info)


# the import table points at it: kept for as long as the process runs
_hook = _Update(_update)


@functools.cache
def keep_layered_children_in_place(module_name: str = PLUGIN) -> bool:
    """Point the loaded module's call to UpdateLayeredWindowIndirect at ours,
    once. Whether it does."""

    global _original

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetModuleHandleW.restype = ctypes.c_void_p
    kernel32.GetModuleHandleW.argtypes = (ctypes.c_wchar_p,)
    kernel32.GetProcAddress.restype = ctypes.c_void_p
    kernel32.GetProcAddress.argtypes = (ctypes.c_void_p, ctypes.c_char_p)
    kernel32.VirtualProtect.argtypes = (
        ctypes.c_void_p,
        ctypes.c_size_t,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    )

    base = kernel32.GetModuleHandleW(module_name)
    if not base:
        # another platform plugin: offscreen, say
        return False

    try:
        slot = import_slot(base, _DLL, _FUNCTION)
    except ValueError as err:
        _log.warning(f"Overlays drawn as Qt does: {err}")
        return False

    pointer = ctypes.c_void_p.from_address(slot)
    hook = ctypes.cast(_hook, ctypes.c_void_p).value
    if pointer.value == hook:
        return True

    real = kernel32.GetProcAddress(kernel32.GetModuleHandleW("user32.dll"), _FUNCTION)
    if pointer.value != real:
        _log.warning(f"Overlays drawn as Qt does: {_FUNCTION.decode()} taken over")
        return False

    _original = _Update(real)

    old = wintypes.DWORD()
    size = ctypes.sizeof(ctypes.c_void_p)
    if not kernel32.VirtualProtect(slot, size, _PAGE_READWRITE, ctypes.byref(old)):
        _log.warning(f"Overlays drawn as Qt does: error {ctypes.get_last_error()}")
        return False
    pointer.value = hook
    kernel32.VirtualProtect(slot, size, old.value, ctypes.byref(old))

    _log.info("Overlays over hardware video kept in their cells")

    return True


def import_slot(base: int, dll: bytes, function: bytes) -> int:
    """Where the loaded 64-bit module keeps the address of a function it
    imports by name, read from its import table in memory."""

    def read(rva: int, fmt: str) -> int:
        return struct.unpack_from(fmt, ctypes.string_at(base + rva, 8))[0]

    pe = read(0x3C, "<I")
    if read(pe + 24, "<H") != _PE32_PLUS:
        raise ValueError("not a 64-bit module")

    # the optional header's data directory 1: the import table
    descriptor = read(pe + 24 + 120, "<I")

    while descriptor:
        lookup = read(descriptor, "<I")
        name = read(descriptor + 12, "<I")
        addresses = read(descriptor + 16, "<I")
        if not name:
            break
        if lookup and ctypes.string_at(base + name).lower() == dll.lower():
            # the lookup table names each one, the address table beside it
            # holds its address once loaded
            for i in range(0x10000):
                entry = read(lookup + 8 * i, "<Q")
                if not entry:
                    break
                # by name, not by ordinal: a hint, then the name
                is_named = not entry >> 63
                if (
                    is_named
                    and ctypes.string_at(base + (entry & 0x7FFFFFFF) + 2) == function
                ):
                    return base + addresses + 8 * i
        descriptor += 20

    raise ValueError(f"{function.decode()} not imported from {dll.decode()}")
