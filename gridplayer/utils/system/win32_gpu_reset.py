"""Windows: told when a GPU's driver resets, as it does when something hangs the
GPU for a couple of seconds (a TDR), or when a driver is updated.

Every Direct3D device made on that GPU is lost then. mpv's Direct output and
VLC's hardware output never make theirs again: their videos stay blank or
black, playing on, until they are opened again (see "Surviving a GPU reset" in
docs/ROADMAP.md). So a device of our own is made on each GPU in use, doing
nothing, and Windows asked to set an event when it's lost: a thread sleeps on
those events, with no polling. ID3D11Device4 has it from Windows 10 1703.

In use: the one the app's videos are drawn on, which Windows lists first for
the app (its graphics preference), and each one driving a screen, as a reset
of that one loses the other's devices too. Not every GPU: a device on a
laptop's discrete one, drawing nothing, would keep it from powering down.
Which drives a screen is asked of the display configuration: DXGI puts every
screen under the GPU the app prefers.
"""

import ctypes
import logging
import struct
import threading
from collections.abc import Callable, Iterator
from ctypes import wintypes

from gridplayer.utils.system.win32_com import GUID, com_call

_log = logging.getLogger(__name__)

_IID_DXGI_FACTORY1 = "770aae78-f26f-4dba-a829-253c83d1b387"
_IID_D3D11_DEVICE4 = "8992ab71-02e6-4b8d-ba48-b056dcda42c4"
_DXGI_ERROR_NOT_FOUND = ctypes.c_long(0x887A0002).value
_DXGI_ADAPTER_FLAG_SOFTWARE = 2
_D3D_DRIVER_TYPE_UNKNOWN = 0
_D3D11_SDK_VERSION = 7

# places in the COM interfaces' tables of methods
_QUERY_INTERFACE = 0
_RELEASE = 2
_ENUM_ADAPTERS1 = 12  # IDXGIFactory1
_GET_DESC1 = 10  # IDXGIAdapter1
_REGISTER_DEVICE_REMOVED_EVENT = 65  # ID3D11Device4
_UNREGISTER_DEVICE_REMOVED = 66

# the screens shown now, and the sizes of what is said of each (wingdi.h)
_QDC_ONLY_ACTIVE_PATHS = 2
_PATH_INFO_SIZE = 72
_MODE_INFO_SIZE = 64

_INFINITE = 0xFFFFFFFF
_WAIT_OBJECT_0 = 0

_OUT = ctypes.POINTER(ctypes.c_void_p)


class _Luid(ctypes.Structure):
    _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]


class _AdapterDesc1(ctypes.Structure):
    _fields_ = [
        ("Description", ctypes.c_wchar * 128),
        ("VendorId", ctypes.c_uint),
        ("DeviceId", ctypes.c_uint),
        ("SubSysId", ctypes.c_uint),
        ("Revision", ctypes.c_uint),
        ("DedicatedVideoMemory", ctypes.c_size_t),
        ("DedicatedSystemMemory", ctypes.c_size_t),
        ("SharedSystemMemory", ctypes.c_size_t),
        ("AdapterLuid", _Luid),
        ("Flags", ctypes.c_uint),
    ]


_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateEventW.restype = wintypes.HANDLE
_kernel32.CreateEventW.argtypes = [
    ctypes.c_void_p,
    wintypes.BOOL,
    wintypes.BOOL,
    wintypes.LPCWSTR,
]
_kernel32.SetEvent.argtypes = [wintypes.HANDLE]
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.WaitForMultipleObjects.restype = wintypes.DWORD
_kernel32.WaitForMultipleObjects.argtypes = [
    wintypes.DWORD,
    ctypes.POINTER(wintypes.HANDLE),
    wintypes.BOOL,
    wintypes.DWORD,
]


class _Watched:
    """A device of our own on one GPU, and the event Windows sets when it's lost."""

    def __init__(
        self, name: str, device: ctypes.c_void_p, device4: ctypes.c_void_p
    ) -> None:
        self.name = name
        self._device = device
        self._device4 = device4
        self._cookie = wintypes.DWORD()

        self.event = _kernel32.CreateEventW(None, True, False, None)
        if not self.event:
            self._release()
            raise ctypes.WinError(ctypes.get_last_error())

        hresult = com_call(
            device4,
            _REGISTER_DEVICE_REMOVED_EVENT,
            (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)),
            self.event,
            ctypes.byref(self._cookie),
        )
        if hresult < 0:
            _kernel32.CloseHandle(self.event)
            self._release()
            raise OSError(
                f"RegisterDeviceRemovedEvent failed: {hresult & 0xFFFFFFFF:#x}"
            )

    def close(self) -> None:
        com_call(
            self._device4,
            _UNREGISTER_DEVICE_REMOVED,
            (wintypes.DWORD,),
            self._cookie,
        )
        _kernel32.CloseHandle(self.event)
        self._release()

    def _release(self) -> None:
        com_call(self._device4, _RELEASE)
        com_call(self._device, _RELEASE)


class GpuResetWatch:
    """Calls `on_reset(gpu name)` from a thread of its own, once, when a GPU's
    driver resets; then it's done, and a new one is needed to watch again,
    the devices it had being lost."""

    def __init__(self, on_reset: Callable[[str], object]) -> None:
        self._on_reset = on_reset
        self._watched = _watch_gpus_in_use()

        # as just after a reset, while the driver isn't back yet
        if not self._watched:
            raise OSError("no GPU to watch")

        self._stop = _kernel32.CreateEventW(None, True, False, None)
        self._thread = threading.Thread(
            target=self._wait, name="gpu reset watch", daemon=True
        )
        self._thread.start()

    @property
    def gpus(self) -> list[str]:
        return [one.name for one in self._watched]

    def close(self) -> None:
        _kernel32.SetEvent(self._stop)
        self._thread.join()

        for one in self._watched:
            one.close()
        self._watched = []

        _kernel32.CloseHandle(self._stop)

    def _wait(self) -> None:
        events = [one.event for one in self._watched] + [self._stop]
        handles = (wintypes.HANDLE * len(events))(*events)

        found = _kernel32.WaitForMultipleObjects(len(events), handles, False, _INFINITE)

        index = found - _WAIT_OBJECT_0
        if 0 <= index < len(self._watched):
            self._on_reset(self._watched[index].name)
        elif index != len(self._watched):
            _log.warning(f"Waiting for a GPU reset failed: {found:#x}")


def _watch_gpus_in_use() -> list[_Watched]:
    """A device on each GPU in use. Empty when there's none to make, or before
    Windows 10 1703."""

    watched = []

    for name, adapter in _adapters():
        try:
            device = _make_device(adapter)
        except OSError as e:
            _log.warning(f"No device to watch on {name}: {e}")
            continue
        finally:
            com_call(adapter, _RELEASE)

        device4 = ctypes.c_void_p()
        hresult = com_call(
            device,
            _QUERY_INTERFACE,
            (ctypes.POINTER(GUID), _OUT),
            ctypes.byref(GUID.of(_IID_D3D11_DEVICE4)),
            ctypes.byref(device4),
        )
        if hresult < 0:
            com_call(device, _RELEASE)
            _log.info("No ID3D11Device4 before Windows 10 1703: GPU resets not watched")
            break

        try:
            watched.append(_Watched(name, device, device4))
        except OSError as e:
            _log.warning(f"GPU resets on {name} not watched: {e}")

    return watched


def _adapters() -> Iterator[tuple[str, ctypes.c_void_p]]:
    """Each hardware GPU in use, as (its name, its IDXGIAdapter1) to release:
    the first, the app's own, and those with a screen."""

    with_screens = _screen_gpus()

    factory = ctypes.c_void_p()
    hresult = ctypes.WinDLL("dxgi").CreateDXGIFactory1(
        ctypes.byref(GUID.of(_IID_DXGI_FACTORY1)), ctypes.byref(factory)
    )
    if hresult < 0:
        _log.warning(f"CreateDXGIFactory1 failed: {hresult & 0xFFFFFFFF:#x}")
        return

    try:
        index = 0
        while True:
            adapter = ctypes.c_void_p()
            hresult = com_call(
                factory,
                _ENUM_ADAPTERS1,
                (ctypes.c_uint, _OUT),
                index,
                ctypes.byref(adapter),
            )
            if hresult == _DXGI_ERROR_NOT_FOUND:
                return
            index += 1
            if hresult < 0:
                _log.warning(f"EnumAdapters1 failed: {hresult & 0xFFFFFFFF:#x}")
                return

            desc = _AdapterDesc1()
            hresult = com_call(
                adapter,
                _GET_DESC1,
                (ctypes.POINTER(_AdapterDesc1),),
                ctypes.byref(desc),
            )
            is_software = hresult < 0 or desc.Flags & _DXGI_ADAPTER_FLAG_SOFTWARE
            luid = (desc.AdapterLuid.LowPart, desc.AdapterLuid.HighPart)
            if is_software or (index > 1 and luid not in with_screens):
                com_call(adapter, _RELEASE)
                continue

            yield desc.Description, adapter
    finally:
        com_call(factory, _RELEASE)


def _screen_gpus() -> set[tuple[int, int]]:
    """The GPUs driving a screen, by their LUIDs; none should it fail."""

    user32 = ctypes.WinDLL("user32")
    paths_count, modes_count = ctypes.c_uint32(), ctypes.c_uint32()

    result = user32.GetDisplayConfigBufferSizes(
        _QDC_ONLY_ACTIVE_PATHS, ctypes.byref(paths_count), ctypes.byref(modes_count)
    )
    if result:
        _log.warning(f"GetDisplayConfigBufferSizes failed: {result}")
        return set()

    paths = ctypes.create_string_buffer(_PATH_INFO_SIZE * paths_count.value)
    modes = ctypes.create_string_buffer(_MODE_INFO_SIZE * modes_count.value)

    result = user32.QueryDisplayConfig(
        _QDC_ONLY_ACTIVE_PATHS,
        ctypes.byref(paths_count),
        paths,
        ctypes.byref(modes_count),
        modes,
        None,
    )
    if result:
        _log.warning(f"QueryDisplayConfig failed: {result}")
        return set()

    # each path starts with its source's adapterId
    return {
        struct.unpack_from("<Ii", paths, i * _PATH_INFO_SIZE)
        for i in range(paths_count.value)
    }


def _make_device(adapter: ctypes.c_void_p) -> ctypes.c_void_p:
    device = ctypes.c_void_p()
    hresult = ctypes.WinDLL("d3d11").D3D11CreateDevice(
        adapter,
        _D3D_DRIVER_TYPE_UNKNOWN,
        None,
        0,
        None,
        0,
        _D3D11_SDK_VERSION,
        ctypes.byref(device),
        None,
        None,
    )
    if hresult < 0:
        raise OSError(f"D3D11CreateDevice failed: {hresult & 0xFFFFFFFF:#x}")

    return device
