import ctypes
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")

if sys.platform == "win32":
    from gridplayer.utils.system import win32_layered_child as layered


def _load_plugin() -> None:
    """Qt's windows plugin, loaded beside the offscreen one the tests run on."""

    import PyQt6

    plugin = Path(PyQt6.__file__).parent / "Qt6" / "plugins" / "platforms"
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LoadLibraryExW.restype = ctypes.c_void_p
    kernel32.LoadLibraryExW.argtypes = (
        ctypes.c_wchar_p,
        ctypes.c_void_p,
        ctypes.c_uint,
    )
    # its Qt libraries found beside it, as the app loads it
    load_with_altered_search_path = 0x8
    path = str(plugin / layered.PLUGIN)
    assert kernel32.LoadLibraryExW(path, None, load_with_altered_search_path)


def _base(name: str) -> int:
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetModuleHandleW.restype = ctypes.c_void_p
    kernel32.GetModuleHandleW.argtypes = (ctypes.c_wchar_p,)
    return kernel32.GetModuleHandleW(name)


def _windows_own() -> int:
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetProcAddress.restype = ctypes.c_void_p
    kernel32.GetProcAddress.argtypes = (ctypes.c_void_p, ctypes.c_char_p)
    return kernel32.GetProcAddress(_base("user32.dll"), b"UpdateLayeredWindowIndirect")


def test_qt_draws_layered_windows_through_its_import_table():
    _load_plugin()

    slot = layered.import_slot(
        _base(layered.PLUGIN), b"user32.dll", b"UpdateLayeredWindowIndirect"
    )

    held = ctypes.c_void_p.from_address(slot).value
    hook = ctypes.cast(layered._hook, ctypes.c_void_p).value
    assert held in {_windows_own(), hook}


def test_qt_draws_through_ours_once_kept():
    _load_plugin()
    # an overlay made on the offscreen platform found no plugin to change
    layered.keep_layered_children_in_place.cache_clear()

    assert layered.keep_layered_children_in_place()
    assert layered.keep_layered_children_in_place()

    slot = layered.import_slot(
        _base(layered.PLUGIN), b"user32.dll", b"UpdateLayeredWindowIndirect"
    )
    held = ctypes.c_void_p.from_address(slot).value
    assert held == ctypes.cast(layered._hook, ctypes.c_void_p).value
    assert ctypes.cast(layered._original, ctypes.c_void_p).value == _windows_own()


@pytest.mark.parametrize("is_child", [True, False])
def test_a_call_through_the_table_reaches_windows(monkeypatch, is_child):
    _load_plugin()
    layered.keep_layered_children_in_place.cache_clear()
    assert layered.keep_layered_children_in_place()
    monkeypatch.setattr(layered, "_is_child", lambda hwnd: is_child)

    slot = layered.import_slot(
        _base(layered.PLUGIN), b"user32.dll", b"UpdateLayeredWindowIndirect"
    )
    as_qt_calls_it = layered._Update(ctypes.c_void_p.from_address(slot).value)
    info = layered._UpdateInfo(cbSize=ctypes.sizeof(layered._UpdateInfo))

    # from native code into ours and on to Windows', which has no such window
    assert not as_qt_calls_it(None, ctypes.pointer(info))


def test_another_platform_plugin_is_left_alone():
    assert not layered.keep_layered_children_in_place.__wrapped__("qnosuch.dll")


def test_a_function_not_imported_is_told():
    _load_plugin()

    with pytest.raises(ValueError, match="not imported"):
        layered.import_slot(_base(layered.PLUGIN), b"user32.dll", b"NoSuchFunction")


@pytest.fixture
def drawn(monkeypatch):
    calls = []

    def original(hwnd, info):
        # ours hands on a copy by reference, Qt's own is a pointer
        given = info._obj if hasattr(info, "_obj") else info.contents
        calls.append((hwnd, given.pptDst, given.psize))
        return True

    monkeypatch.setattr(layered, "_original", original)
    return calls


def _info():
    where = ctypes.c_long * 2
    info = layered._UpdateInfo(cbSize=ctypes.sizeof(layered._UpdateInfo))
    info.pptDst = ctypes.addressof(where(-960, 0))
    info.psize = 1234
    return info


def test_a_child_window_is_drawn_where_it_is(drawn, monkeypatch):
    monkeypatch.setattr(layered, "_is_child", lambda hwnd: True)
    info = _info()
    asked = info.pptDst

    assert layered._update(7, ctypes.pointer(info))

    assert drawn == [(7, None, 1234)]
    # Qt's own left as it gave it
    assert info.pptDst == asked


def test_a_top_level_window_goes_where_qt_says(drawn, monkeypatch):
    monkeypatch.setattr(layered, "_is_child", lambda hwnd: False)
    info = _info()

    assert layered._update(7, ctypes.pointer(info))

    assert drawn == [(7, info.pptDst, 1234)]
