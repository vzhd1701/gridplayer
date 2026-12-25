"""Events given to Python as the object of an event that is gone (#349).

PyQt finds an event's Python object by its address. Should the object of a
finished event still be held somewhere, the next event Qt makes at that
address is given as that object: a tooltip as an old window state change, a
resize as an old move. Its methods then fail ("no attribute 'globalPos'"),
or read the event as the old kind, which can crash the process.

Only what is given an event as a plain QEvent is open to it: an event filter,
`event()`, `changeEvent()`. A `mousePressEvent()` is given an object of its
own kind. The first of the app's event filters, the tooltips', lets go of
such an object before any other is given the event, which they are then
given as an object of its own.
"""

from PyQt6 import sip
from PyQt6.QtCore import (
    QChildEvent,
    QDynamicPropertyChangeEvent,
    QEvent,
    QObject,
    QTimerEvent,
)
from PyQt6.QtGui import (
    QActionEvent,
    QChildWindowEvent,
    QCloseEvent,
    QContextMenuEvent,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDragMoveEvent,
    QDropEvent,
    QEnterEvent,
    QExposeEvent,
    QFileOpenEvent,
    QFocusEvent,
    QHelpEvent,
    QHideEvent,
    QHoverEvent,
    QIconDragEvent,
    QInputMethodEvent,
    QInputMethodQueryEvent,
    QKeyEvent,
    QMouseEvent,
    QMoveEvent,
    QNativeGestureEvent,
    QPaintEvent,
    QPlatformSurfaceEvent,
    QResizeEvent,
    QScrollEvent,
    QScrollPrepareEvent,
    QShortcutEvent,
    QShowEvent,
    QStatusTipEvent,
    QTabletEvent,
    QTouchEvent,
    QWhatsThisClickedEvent,
    QWheelEvent,
    QWindowStateChangeEvent,
)
from PyQt6.QtWidgets import (
    QApplication,
    QGestureEvent,
    QGraphicsSceneContextMenuEvent,
    QGraphicsSceneDragDropEvent,
    QGraphicsSceneHelpEvent,
    QGraphicsSceneHoverEvent,
    QGraphicsSceneMouseEvent,
    QGraphicsSceneMoveEvent,
    QGraphicsSceneResizeEvent,
    QGraphicsSceneWheelEvent,
)

from gridplayer.utils.qt import running_app

_T = QEvent.Type

# The kind of object PyQt makes for an event of each type, of those it
# doesn't make a plain QEvent for: test_stale_events.py checks it against
# PyQt's own. An old object of any other kind is let go of too.
_KINDS = {
    QTimerEvent: (_T.Timer,),
    QChildEvent: (_T.ChildAdded, _T.ChildPolished, _T.ChildRemoved),
    QDynamicPropertyChangeEvent: (_T.DynamicPropertyChange,),
    QActionEvent: (_T.ActionAdded, _T.ActionChanged, _T.ActionRemoved),
    QChildWindowEvent: (_T.ChildWindowAdded, _T.ChildWindowRemoved),
    QCloseEvent: (_T.Close,),
    QContextMenuEvent: (_T.ContextMenu,),
    QDragEnterEvent: (_T.DragEnter,),
    QDragLeaveEvent: (_T.DragLeave,),
    QDragMoveEvent: (_T.DragMove,),
    QDropEvent: (_T.Drop,),
    QEnterEvent: (_T.Enter,),
    QExposeEvent: (_T.Expose,),
    QFileOpenEvent: (_T.FileOpen,),
    QFocusEvent: (_T.FocusIn, _T.FocusOut),
    QHelpEvent: (_T.ToolTip, _T.WhatsThis),
    QHideEvent: (_T.Hide,),
    QHoverEvent: (_T.HoverEnter, _T.HoverLeave, _T.HoverMove),
    QIconDragEvent: (_T.IconDrag,),
    QInputMethodEvent: (_T.InputMethod,),
    QInputMethodQueryEvent: (_T.InputMethodQuery,),
    QKeyEvent: (_T.KeyPress, _T.KeyRelease, _T.ShortcutOverride),
    QMouseEvent: (
        _T.MouseButtonPress,
        _T.MouseButtonRelease,
        _T.MouseButtonDblClick,
        _T.MouseMove,
    ),
    QMoveEvent: (_T.Move,),
    QNativeGestureEvent: (_T.NativeGesture,),
    QPaintEvent: (_T.Paint,),
    QPlatformSurfaceEvent: (_T.PlatformSurface,),
    QResizeEvent: (_T.Resize,),
    QScrollEvent: (_T.Scroll,),
    QScrollPrepareEvent: (_T.ScrollPrepare,),
    QShortcutEvent: (_T.Shortcut,),
    QShowEvent: (_T.Show,),
    QStatusTipEvent: (_T.StatusTip,),
    QTabletEvent: (
        _T.TabletMove,
        _T.TabletPress,
        _T.TabletRelease,
        _T.TabletEnterProximity,
        _T.TabletLeaveProximity,
    ),
    QTouchEvent: (_T.TouchBegin, _T.TouchUpdate, _T.TouchEnd, _T.TouchCancel),
    QWhatsThisClickedEvent: (_T.WhatsThisClicked,),
    QWheelEvent: (_T.Wheel,),
    QWindowStateChangeEvent: (_T.WindowStateChange,),
    QGestureEvent: (_T.Gesture,),
    QGraphicsSceneContextMenuEvent: (_T.GraphicsSceneContextMenu,),
    QGraphicsSceneDragDropEvent: (
        _T.GraphicsSceneDragEnter,
        _T.GraphicsSceneDragMove,
        _T.GraphicsSceneDragLeave,
        _T.GraphicsSceneDrop,
    ),
    QGraphicsSceneHelpEvent: (_T.GraphicsSceneHelp,),
    QGraphicsSceneHoverEvent: (
        _T.GraphicsSceneHoverEnter,
        _T.GraphicsSceneHoverMove,
        _T.GraphicsSceneHoverLeave,
    ),
    QGraphicsSceneMouseEvent: (
        _T.GraphicsSceneMouseMove,
        _T.GraphicsSceneMousePress,
        _T.GraphicsSceneMouseRelease,
        _T.GraphicsSceneMouseDoubleClick,
    ),
    QGraphicsSceneMoveEvent: (_T.GraphicsSceneMove,),
    QGraphicsSceneResizeEvent: (_T.GraphicsSceneResize,),
    QGraphicsSceneWheelEvent: (_T.GraphicsSceneWheel,),
}

KIND_OF_TYPE = {
    event_type: kind
    for kind, event_types in _KINDS.items()
    for event_type in event_types
}


def own_object(event: QEvent, event_type: QEvent.Type) -> QEvent:
    """The event's own object. One left over from an old event is let go of,
    for the address to be looked up anew for every other given the event.
    Whatever holds the old one gets an error using it, rather than reading
    what is there now."""

    # one the app made itself is the event's own, whatever its kind
    if type(event) is KIND_OF_TYPE.get(event_type, QEvent) or sip.ispyowned(event):
        return event

    address = sip.unwrapinstance(event)
    sip.setdeleted(event)

    return sip.wrapinstance(address, QEvent)


def filter_first(app: QApplication, event_filter: QObject) -> None:
    """The app's first event filter, which gives each event its own object
    (`own_object`) before any other is given it: put in after all those of
    the start, and again after one put in later (`filter_app_events`).

    It is one asked of every event already: one more filter in Python asked
    of each would make the Settings window open a sixth slower."""

    # kept for filter_app_events, for as long as the app is there
    app._first_event_filter = event_filter  # ty: ignore[missing-attribute]
    app.installEventFilter(event_filter)


def filter_app_events(event_filter: QObject) -> None:
    """An event filter for the whole app, put in once it is running. Qt asks
    the one put in last first: the first filter is put in again after it."""

    app = running_app()
    app.installEventFilter(event_filter)

    first = getattr(app, "_first_event_filter", None)
    if first is not None:
        app.installEventFilter(first)
