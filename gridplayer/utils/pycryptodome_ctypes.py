"""Windows: pycryptodome loads its C code through ctypes, not cffi.

pycryptodome (streamlink's Crypto, yt-dlp's Cryptodome) loads a library of
its own for each module, the first time it is imported: in a resolver's
thread, as a stream is opened. cffi keeps the GIL while it loads one,
ctypes lets it go. Should the load wait for Windows' loader lock, held by
one of VLC's threads as it starts a video, the whole app stood still with
it, VLC's callbacks included: 20 s on a CI runner, for good should the
thread holding the lock want the GIL. With ctypes only that thread waits.

Windows only: elsewhere, pycryptodome's ctypes asks platform.architecture()
as it loads the first library, which runs `file` in a process of its own,
from that thread (on macOS, a fork after Qt can hang).

pycryptodome takes ctypes when it can't import cffi: its _raw_api is
imported first with cffi hidden, before any thread (one importing cffi
meanwhile would fail to).
"""

import importlib
import sys

PACKAGES = ("Crypto", "Cryptodome")

_NOT_IMPORTED = object()


def load_pycryptodome_by_ctypes() -> None:
    cffi = sys.modules.get("cffi", _NOT_IMPORTED)
    sys.modules["cffi"] = None

    try:
        for package in PACKAGES:
            try:
                importlib.import_module(f"{package}.Util._raw_api")
            except ImportError:
                pass
    finally:
        if cffi is _NOT_IMPORTED:
            del sys.modules["cffi"]
        else:
            sys.modules["cffi"] = cffi
