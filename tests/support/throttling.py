"""Windows 11 makes a process whose windows no one sees slower to wake, a few seconds
in: every timer to 15.6 ms, whatever the process asks for."""

import ctypes
from ctypes import wintypes

_PROCESS_POWER_THROTTLING = 4
_EXECUTION_SPEED = 0x1
_IGNORE_TIMER_RESOLUTION = 0x4


class _ThrottlingState(ctypes.Structure):
    _fields_ = [
        ("Version", wintypes.ULONG),
        ("ControlMask", wintypes.ULONG),
        ("StateMask", wintypes.ULONG),
    ]


def run_as_if_seen(is_on: bool = True) -> None:
    """Never slowed down so, or as Windows sees fit again."""

    kernel32 = ctypes.windll.kernel32
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.SetProcessInformation.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]

    # what is taken from Windows to decide, and none of it switched on
    decided_here = _EXECUTION_SPEED | _IGNORE_TIMER_RESOLUTION if is_on else 0
    state = _ThrottlingState(Version=1, ControlMask=decided_here, StateMask=0)

    if not kernel32.SetProcessInformation(
        kernel32.GetCurrentProcess(),
        _PROCESS_POWER_THROTTLING,
        ctypes.byref(state),
        ctypes.sizeof(state),
    ):
        raise ctypes.WinError()
