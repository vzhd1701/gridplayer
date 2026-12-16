import ctypes

import pytest
from PyQt6 import sip
from PyQt6.QtCore import QEvent, QObject, QPoint
from PyQt6.QtGui import QHelpEvent, QMouseEvent, QWindowStateChangeEvent
from PyQt6.QtWidgets import QApplication, QWidget

from gridplayer.utils.stale_events import (
    KIND_OF_TYPE,
    filter_app_events,
    filter_first,
)
from gridplayer.widgets.tooltip import TooltipManager

# where QEvent keeps its type, after its table of virtual functions
TYPE_OFFSET = ctypes.sizeof(ctypes.c_void_p)


class Taken(QObject):
    """The kinds of objects the app's filters are given for events of a type."""

    def __init__(self, parent, event_type=QEvent.Type.ToolTip):
        super().__init__(parent)
        self.event_type = event_type
        self.kinds = []

    def eventFilter(self, watched, event):
        if event.type() == self.event_type:
            self.kinds.append(type(event))
        return False


@pytest.fixture
def qapp():
    return QApplication.instance()


@pytest.fixture
def app(qapp):
    """Puts in a filter for the whole app, taken out after the test."""

    filters = []

    def put_in(event_filter):
        filters.append(event_filter)
        qapp.installEventFilter(event_filter)
        return event_filter

    yield put_in

    for event_filter in filters:
        qapp.removeEventFilter(event_filter)
    first = qapp.__dict__.pop("_first_event_filter", None)
    if first is not None:
        qapp.removeEventFilter(first)


@pytest.fixture
def tooltips(qapp, app, widget):
    """The app's tooltips, its first filter: put in last, as at the start."""

    def put_in():
        filter_first(qapp, TooltipManager(widget))

    return put_in


@pytest.fixture
def widget():
    widget = QWidget()
    yield widget
    widget.deleteLater()


def left_an_old_object(event, old_type):
    """`event` as one of Qt's, with the object of an old event of `old_type`
    that was at its address still about: what the app would be given for it
    (#349)."""

    # of Qt's own kind, not PyQt's, which points back to its object
    event = event.clone()
    address = sip.unwrapinstance(event)
    event_type = ctypes.c_uint16.from_address(address + TYPE_OFFSET)
    its_type = event.type()
    assert event_type.value == its_type.value

    # forgotten, the event left be, as one Qt sends
    sip.setdeleted(event)

    # made while the address held the old event
    event_type.value = old_type.value
    old = sip.wrapinstance(address, QEvent)
    event_type.value = its_type.value

    assert old.type() == its_type

    return address, old


@pytest.fixture
def old_object():
    """A tooltip given as an old window state change."""

    tooltip = QHelpEvent(QEvent.Type.ToolTip, QPoint(1, 2), QPoint(30, 40))
    address, old = left_an_old_object(tooltip, QEvent.Type.WindowStateChange)
    assert isinstance(old, QWindowStateChangeEvent)

    yield old

    if not sip.isdeleted(old):
        sip.setdeleted(old)
    tooltip = sip.wrapinstance(address, QHelpEvent)
    sip.transferback(tooltip)
    del tooltip


def test_kinds_are_those_pyqt_makes():
    made = {}
    for event_type in QEvent.Type:
        if event_type in {QEvent.Type.None_, QEvent.Type.User, QEvent.Type.MaxUser}:
            continue

        # of Qt's own kind, forgotten and looked up anew: PyQt makes an object
        # of the type's kind for it (and the event is let go of, being tiny)
        event = QEvent(event_type).clone()
        address = sip.unwrapinstance(event)
        sip.setdeleted(event)

        given = sip.wrapinstance(address, QEvent)
        if type(given) is not QEvent:
            made[event_type] = type(given)
        sip.setdeleted(given)

    assert KIND_OF_TYPE == made


def test_old_object_is_given_without_the_first_filter(app, widget, old_object):
    taken = app(Taken(widget))

    QApplication.sendEvent(widget, old_object)

    assert taken.kinds == [QWindowStateChangeEvent]


def test_tooltip_given_its_own_object(app, tooltips, widget, old_object):
    taken = app(Taken(widget))
    tooltips()

    # the tooltips' filter, given the old one, would fail on it
    QApplication.sendEvent(widget, old_object)

    assert taken.kinds == [QHelpEvent]
    assert sip.isdeleted(old_object)
    with pytest.raises(RuntimeError):
        old_object.type()


def test_filter_put_in_later_is_behind_the_first(
    qapp, app, tooltips, widget, old_object
):
    tooltips()
    taken = Taken(widget)
    filter_app_events(taken)

    QApplication.sendEvent(widget, old_object)

    qapp.removeEventFilter(taken)
    assert taken.kinds == [QHelpEvent]


def test_event_the_app_made_is_left_be(app, tooltips, widget):
    tooltips()
    # a plain QEvent where Qt would send a QEnterEvent
    event = QEvent(QEvent.Type.Enter)

    QApplication.sendEvent(widget, event)

    assert not sip.isdeleted(event)
    assert event.type() == QEvent.Type.Enter


def test_plain_event_given_its_own_object(app, tooltips, widget):
    leave = QEvent(QEvent.Type.Leave)
    _, old = left_an_old_object(leave, QEvent.Type.MouseMove)
    assert isinstance(old, QMouseEvent)
    taken = app(Taken(widget, QEvent.Type.Leave))
    tooltips()

    QApplication.sendEvent(widget, old)

    assert taken.kinds == [QEvent]
    assert sip.isdeleted(old)
