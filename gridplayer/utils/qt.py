from abc import ABCMeta
from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING, TypeVar

from PyQt6.QtCore import QCoreApplication, QLocale, QObject, Qt, QTimer, pyqtBoundSignal
from PyQt6.QtGui import QGuiApplication, QScreen, QWindow
from PyQt6.QtWidgets import QApplication, QLayout, QWidget

# what a screen saying nothing of its refresh, or too little, is taken to do
MIN_REFRESH_HZ = 30
# see paint_interval_s: 120 swaps a second at 120 Hz with it, 105 without
PAINT_SLACK_S = 0.001

# how long something to show waits for a dialog in the way to be closed
BUSY_RETRY_MS = 5000

QT_LOG_IGNORED = ("requestActivate() called for",)

# What a signal carrying milliseconds has to be declared as. PyQt maps a
# plain int to a 32-bit one, which runs out after 24.8 days and wraps
# without raising, quietly turning a time into a negative number. A live
# stream whose clock is counted from the epoch, as DASH manifests have
# it, is three orders of magnitude past that on its first frame.
MILLISECONDS = "qint64"

# Qt's xcb plugin writes a window's _NET_WM_WINDOW_TYPE from this property of
# its QWindow. 1 is QXcbWindowFunctions::Normal.
XCB_WM_WINDOW_TYPE = "_q_xcb_wm_window_type"
XCB_WM_WINDOW_TYPE_NORMAL = 0x000001

# a window's property: its title bar on Windows 11 the colour of its
# background, as the player's is (utils/system/win32_window.py)
CAPTION_AS_BACKGROUND = "caption_as_background"


# the widgets given, of whatever class they are
AnyWidget = TypeVar("AnyWidget", bound=QWidget)


if TYPE_CHECKING:
    # PyQt's types say nothing of QObject having a meta class of its own
    QABC = ABCMeta
else:

    class QABC(type(QObject), ABCMeta):
        """Meta for abstract classes derived from QObject"""


def running_app() -> QApplication:
    """The app, once it has been made."""

    app = QApplication.instance()
    if isinstance(app, QApplication):
        return app
    raise RuntimeError("The app has not been made yet")


def window_of(widget: QWidget) -> QWindow:
    """The system's window of a widget that has one: created, or shown."""

    window = widget.windowHandle()
    if window is None:
        raise RuntimeError(f"{type(widget).__name__} has no window of its own yet")
    return window


def parent_of(widget: QWidget | QLayout) -> QWidget:
    """The widget a widget or a layout is in, for one that is always made in
    another."""

    parent = widget.parentWidget()
    if parent is None:
        raise RuntimeError(f"{type(widget).__name__} is in no other widget")
    return parent


def is_modal_open() -> bool:
    return bool(QApplication.activeModalWidget() or QApplication.activePopupWidget())


def when_no_modal(show: Callable[[], object]) -> None:
    """show() now, or once no dialog or popup is in the way: a notice
    nobody asked for doesn't come up over one."""

    if is_modal_open():
        QTimer.singleShot(BUSY_RETRY_MS, lambda: when_no_modal(show))
        return

    show()


def detach_modal_dialog(dialog: QWidget) -> None:
    """Let a modal dialog be moved apart from the window it belongs to.

    GNOME attaches a modal dialog to its window: it is pinned under that
    window's title bar, dragged along with it, and can't be moved on its own.
    It only does that to dialogs, so the dialog is called a normal window
    instead, which still stays above its window and keeps it blocked. Only
    X11 (Xwayland too) has the type. Goes before the dialog is first shown.
    """

    if QGuiApplication.platformName() != "xcb":
        return

    # Qt writes the type from the property when it makes the native window,
    # or when the window's flags change. The QWindow to hold the property
    # only comes with the native window, so that is made here, as showing
    # would, not shown yet, and the flags changed back and forth with one
    # that X11 has no use for. Not with winId() or WA_NativeWindow: those
    # make every other child of the dialog's parent native too.
    dialog.create()

    window = window_of(dialog)
    window.setProperty(XCB_WM_WINDOW_TYPE, XCB_WM_WINDOW_TYPE_NORMAL)

    flags = window.flags()
    window.setFlags(flags ^ Qt.WindowType.WindowContextHelpButtonHint)
    window.setFlags(flags)


def qt_connect(
    *connections: tuple[pyqtBoundSignal, Callable[..., object] | pyqtBoundSignal],
) -> None:
    for c_sig, c_slot in connections:
        c_sig.connect(c_slot)


def tr(text: str) -> str:
    return QCoreApplication.translate("@default", text)


def translate(context: str, text: str, disambiguation: str | None = None) -> str:
    return QCoreApplication.translate(context, text, disambiguation)


def count_txt(count: int) -> str:
    """A number as the viewer's language writes it: 40,000 in English."""

    return QLocale().toString(count)


def fit_height(window: QWidget) -> None:
    """A window as tall as its words need at the width it is.

    Qt sizes a window at its size hint's width, where wrapped lines wrap
    more, and only then widens it to its minimum width: the height left
    over is spread between its rows, as gaps."""

    height = window.heightForWidth(window.width())

    if height > 0:
        window.resize(window.width(), height)


def bold(widget: QWidget) -> None:
    font = widget.font()
    font.setBold(True)
    widget.setFont(font)


def stacking_order(widgets: Iterable[AnyWidget]) -> list[AnyWidget]:
    """These widgets, all of one parent, back to front: in the order of
    their parent's children, which raise_() puts last."""

    widgets = list(widgets)
    parent = widgets[0].parent() if widgets else None
    if parent is None:
        return widgets

    order = {id(child): at for at, child in enumerate(parent.children())}
    return sorted(widgets, key=lambda widget: order.get(id(widget), -1))


def topmost(widgets: Iterable[AnyWidget]) -> AnyWidget | None:
    """Of these widgets, all of one parent, the one in front of the
    others."""

    widgets = stacking_order(widgets)
    return widgets[-1] if widgets else None


def refresh_interval_s(screen: QScreen | None) -> float:
    """How long a screen shows each picture, as long as at 30 Hz at most:
    the screen may not say, or say something odd."""

    rate = screen.refreshRate() if screen is not None else 0

    return 1 / max(rate, MIN_REFRESH_HZ)


def paint_interval_s(screen: QScreen | None) -> float:
    """How long to wait between pictures sent to a screen: a refresh, short
    by a little. A timer comes as late as early, and one waiting the whole
    refresh misses one now and then, where a swap waits out the rest."""

    return refresh_interval_s(screen) - PAINT_SLACK_S


def is_qt_log_ignored(message: str) -> bool:
    for ignored in QT_LOG_IGNORED:
        if ignored in message:
            return True

    return False
