"""Windows: a child window scaled once for a screen of another scale, not twice.

As the window goes to a screen of another scale, Windows tells each child
window with WM_DPICHANGED_AFTERPARENT, and Qt scales the child's place by the
change (QWindowsWindow::handleDpiChangedAfterParent), taking it to be the one
for the old scale still. Moved by the window's own thread (dragged, put on
another screen by Win+Shift+arrow, or by the app), the children are told
before Qt lays them out again, and that holds. Moved by another program's
SetWindowPos, Qt may have laid them out for the new scale already: they were
scaled once more, the cells 1.5 times too big on a 150% screen and the video
windows in them bigger still.

A child already the size Qt gives it at the new scale is laid out again once
Qt is done: by its parent's layout as it places it now, or, placed by hand,
given back the place it had, unless its parent has been resized since and so
placed it anew.
"""

import ctypes
from ctypes import wintypes

from PyQt6 import sip
from PyQt6.QtCore import QAbstractNativeEventFilter, QByteArray, QRect, QSize, QTimer
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QWidget

from gridplayer.utils.qt import running_app

_WM_DPICHANGED_AFTERPARENT = 0x02E3
# where a MSG has its message, after the window's handle
_MSG_MESSAGE_AT = wintypes.MSG.message.offset
_GA_ROOT = 2

_user32 = ctypes.WinDLL("user32")
_user32.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
_user32.GetAncestor.restype = wintypes.HWND
_user32.GetAncestor.argtypes = (wintypes.HWND, wintypes.UINT)

# kept for as long as the application runs
_FILTER: list = []


def _native_size(hwnd: int) -> tuple[int, int]:
    rect = wintypes.RECT()
    _user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return rect.right - rect.left, rect.bottom - rect.top


def is_laid_out_for(native: tuple[int, int], logical: QRect, ratio: float) -> bool:
    """Whether a window this size natively is already this size in Qt's
    pixels at this ratio."""

    width, height = native
    return (
        abs(width - round(logical.width() * ratio)) <= 1
        and abs(height - round(logical.height() * ratio)) <= 1
    )


class _ChildDpiFilter(QAbstractNativeEventFilter):
    def __init__(self) -> None:
        super().__init__()

        # the children to lay out again, by window: each with its place, and
        # its parent's size, as they were before Qt scaled it
        self._places: dict[int, tuple[QWidget, QRect, QSize]] = {}

    def nativeEventFilter(
        self,
        eventType: QByteArray | bytes | bytearray | memoryview,
        message: sip.voidptr,
    ) -> tuple[bool, int]:
        # every message the app gets comes here: its number read alone first
        address = int(message)
        if (
            ctypes.c_uint.from_address(address + _MSG_MESSAGE_AT).value
            == _WM_DPICHANGED_AFTERPARENT
            and bytes(eventType) == b"windows_generic_MSG"
        ):
            hwnd = wintypes.MSG.from_address(address).hWnd
            if hwnd:
                self._note(hwnd)
        # PyQt requires (filter, result)
        return False, 0

    def _note(self, hwnd: int) -> None:
        child = QWidget.find(sip.voidptr(hwnd))
        root = QWidget.find(sip.voidptr(_user32.GetAncestor(hwnd, _GA_ROOT)))
        window = root.windowHandle() if root is not None else None
        if child is None or window is None:
            return

        # the window has its new screen by now; the child not yet
        ratio = window.devicePixelRatio()
        place = child.geometry()
        if not is_laid_out_for(_native_size(hwnd), place, ratio):
            return

        parent = child.parentWidget()
        if parent is None:
            return

        if not self._places:
            QTimer.singleShot(0, self._lay_out_again)
        self._places[int(hwnd)] = (child, place, parent.size())

    def _lay_out_again(self) -> None:
        places, self._places = self._places, {}
        noted = sorted(
            (
                (child, place, parent_size)
                for child, place, parent_size in places.values()
                if not sip.isdeleted(child)
            ),
            key=lambda noted: _depth(noted[0]),
        )
        laid_out = set()

        # outermost first: each one laid out may place those inside it anew
        for child, place, parent_size in noted:
            # one laid out may have done away with those inside it
            parent = None if sip.isdeleted(child) else child.parentWidget()
            if parent is None:
                continue

            layout = parent.layout()

            if layout is not None and layout.indexOf(child) >= 0:
                # as its layout places it now, whatever came in between:
                # once, for all of them it places
                if id(layout) not in laid_out:
                    laid_out.add(id(layout))
                    layout.invalidate()
                    layout.activate()
            elif parent.size() == parent_size and child.geometry() != place:
                # placed by hand, by a parent the same size as it was then
                child.setGeometry(place)


def _depth(widget: QWidget) -> int:
    depth = 0
    parent = widget.parentWidget()
    while parent is not None:
        depth += 1
        parent = parent.parentWidget()
    return depth


def scale_children_once() -> None:
    """Child windows on Windows scaled once as the window changes scale,
    from now on. Asked for as the first native child window is made: with
    none, as in the software modes, nothing is filtered."""

    if _FILTER or QGuiApplication.platformName() != "windows":
        return

    _FILTER.append(_ChildDpiFilter())
    running_app().installNativeEventFilter(_FILTER[-1])
