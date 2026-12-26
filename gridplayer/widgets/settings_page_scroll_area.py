from PyQt6.QtCore import QChildEvent, QEvent, QObject, QSize, Qt
from PyQt6.QtGui import QWheelEvent
from PyQt6.QtWidgets import (
    QAbstractScrollArea,
    QAbstractSlider,
    QAbstractSpinBox,
    QComboBox,
    QFrame,
    QScrollArea,
    QScrollBar,
    QSizePolicy,
    QWidget,
)

# fields that take the wheel only once clicked or tabbed to; a field of
# another kind says so with a true TAKES_WHEEL_FOCUSED
_FOCUSED_WHEEL_FIELDS = (QAbstractSpinBox, QAbstractSlider)


# all the scroll area acts on of what its page's widgets get
_WATCHED_EVENTS = frozenset(
    {QEvent.Type.ChildAdded, QEvent.Type.Polish, QEvent.Type.Wheel}
)


def _scrollbar_extent(bar: QScrollBar) -> int:
    return bar.sizeHint().width()


def _takes_wheel(widget: QWidget) -> bool | None:
    """Whether a field under the pointer takes the wheel: True, False, or
    None for one the rule leaves alone.

    A field the pointer passes over while the page scrolls would take the
    wheel and change its value: a box or a slider only takes it once clicked
    or tabbed to, a list never (it keeps the focus once picked from)."""

    if isinstance(widget, QComboBox):
        return False
    if isinstance(widget, QScrollBar):
        return None
    if isinstance(widget, _FOCUSED_WHEEL_FIELDS) or getattr(
        widget, "TAKES_WHEEL_FOCUSED", False
    ):
        return widget.hasFocus()
    return None


def _scroll_area_of(widget: QWidget) -> QAbstractScrollArea | None:
    """The scroll area a widget is on, if any."""

    parent = widget.parentWidget()
    while parent is not None:
        if isinstance(parent, QAbstractScrollArea) and parent.viewport().isAncestorOf(
            widget
        ):
            return parent
        if parent.isWindow():
            return None
        parent = parent.parentWidget()
    return None


class PageScrollArea(QScrollArea):
    """Scroll area that reserves width for the vertical bar and does not
    force the dialog to the inner page's full height.

    The wheel over a field of its page, made with it or later, scrolls the
    page, but where the field takes it (_takes_wheel): it goes to the
    scroll area the field is on, and on to the one that is on, where that
    one is at its end."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setContentsMargins(0, 1, 1, 1)

    # never given none, which Qt would take
    def setWidget(self, widget: QWidget) -> None:  # ty: ignore[incompatible-method-override]
        super().setWidget(widget)

        self._watch(widget)

    def _watch(self, widget: QWidget) -> None:
        """It and what is in it, one put in with its own parts; not a window
        of its own made from the page (a field's file dialog, a list's
        popup), nor what is in that."""

        if widget.isWindow():
            return

        widget.installEventFilter(self)
        self._keep_wheel_focus(widget)
        for child in widget.children():
            if isinstance(child, QWidget):
                self._watch(child)

    @staticmethod
    def _keep_wheel_focus(widget: QWidget) -> None:
        """A field given the focus by the wheel would take it from then."""

        if (
            _takes_wheel(widget) is not None
            and widget.focusPolicy() == Qt.FocusPolicy.WheelFocus
        ):
            widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def eventFilter(self, obj: QObject | None, event: QEvent) -> bool:
        kind = event.type()
        if kind not in _WATCHED_EVENTS:
            # most of what comes: a paint, a move of the pointer
            return False

        if kind == QEvent.Type.ChildAdded and isinstance(event, QChildEvent):
            # one made later: a page's part shown once asked for
            child = event.child()
            if isinstance(child, QWidget):
                self._watch(child)
        elif not isinstance(obj, QWidget):
            return False
        elif kind == QEvent.Type.Polish:
            # once made: its focus policy is its own by then
            self._keep_wheel_focus(obj)
        elif isinstance(event, QWheelEvent) and _takes_wheel(obj) is False:
            self._scroll_past(obj, event)
            return True

        return super().eventFilter(obj, event)

    @staticmethod
    def _scroll_past(field: QWidget, event: QWheelEvent) -> None:
        area = _scroll_area_of(field)
        while area is not None:
            event.ignore()
            area.wheelEvent(event)
            if event.isAccepted():
                return
            area = _scroll_area_of(area)

    def sizeHint(self) -> QSize:
        inner = self.widget()
        extra = _scrollbar_extent(self.verticalScrollBar())
        if inner is None:
            return QSize(extra, 0)
        hint = inner.sizeHint()
        return QSize(hint.width() + extra, hint.height())

    def minimumSizeHint(self) -> QSize:
        inner = self.widget()
        extra = _scrollbar_extent(self.verticalScrollBar())
        min_h = super().minimumSizeHint().height()
        if inner is None:
            return QSize(extra, min_h)
        hint = inner.minimumSizeHint()
        return QSize(hint.width() + extra, min_h)
