"""pycryptodome loads its C code through ctypes (utils/pycryptodome_ctypes.py).

Each check runs in a process of its own: in this one, pycryptodome may have
been imported already, by cffi.
"""

import subprocess
import sys
import textwrap

import pytest

from gridplayer.params import env


def _run(code: str, timeout: float = 60) -> str:
    run = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(code)],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    assert run.returncode == 0, run.stderr
    return run.stdout


def test_both_copies_by_ctypes_and_cffi_still_there():
    out = _run(
        """
        import sys

        from gridplayer.utils.pycryptodome_ctypes import load_pycryptodome_by_ctypes

        load_pycryptodome_by_ctypes()

        # as streamlink and yt-dlp import them
        import streamlink.stream.hls
        from streamlink.utils.crypto import AES
        from yt_dlp.dependencies import Cryptodome

        from Crypto.Util import _raw_api as crypto
        from Cryptodome.Util import _raw_api as cryptodome

        key = bytes(range(16))
        for aes in (AES, Cryptodome.AES):
            data = aes.new(key, aes.MODE_CBC, iv=key).encrypt(b"x" * 32)
            assert aes.new(key, aes.MODE_CBC, iv=key).decrypt(data) == b"x" * 32

        import cffi

        print(crypto.backend, cryptodome.backend, "cffi" in sys.modules)
        """
    )

    assert out.split() == ["ctypes", "ctypes", "True"]


@pytest.mark.skipif(not env.IS_WINDOWS, reason="Windows' loader lock")
def test_load_waiting_for_the_loader_lock_lets_python_run():
    """The holder of the loader lock wants the GIL back to let go of it: by
    cffi, the thread loading kept the GIL as it waited, for good."""

    _run(
        """
        import ctypes
        import threading
        import time

        from gridplayer.utils.pycryptodome_ctypes import load_pycryptodome_by_ctypes

        load_pycryptodome_by_ctypes()

        import Crypto.Util._raw_api

        ntdll = ctypes.WinDLL("ntdll")
        held = threading.Event()

        def load():
            held.wait()
            import Crypto.Util.strxor

        def hold():
            cookie = ctypes.c_size_t()
            ntdll.LdrLockLoaderLock(0, None, ctypes.byref(cookie))
            held.set()
            time.sleep(0.5)
            ntdll.LdrUnlockLoaderLock(0, cookie)

        threads = [threading.Thread(target=load), threading.Thread(target=hold)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        """,
        timeout=30,
    )
