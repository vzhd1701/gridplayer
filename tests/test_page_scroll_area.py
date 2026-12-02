import pytest
from PyQt6.QtCore import QPoint, QPointF, Qt
from PyQt6.QtGui import QWheelEvent
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from gridplayer.widgets.settings_page_scroll_area import PageScrollArea


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    return QApplication.instance() or QApplication([])


def _wheel_down(widget):
    pos = QPointF(widget.rect().center())
    event = QWheelEvent(
        pos,
        QPointF(widget.mapToGlobal(pos.toPoint())),
        QPoint(),
        QPoint(0, -120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(widget, event)


@pytest.fixture
def page():
    form = QWidget()
    layout = QVBoxLayout(form)
    combo = QComboBox()
    combo.addItems(["a", "b", "c"])
    spin = QSpinBox()
    layout.addWidget(combo)
    layout.addWidget(spin)
    for _ in range(30):
        layout.addWidget(QSpinBox())

    scroll = PageScrollArea()
    scroll.setWidget(form)
    scroll.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    scroll.resize(200, 150)
    scroll.show()
    QApplication.processEvents()

    yield scroll, combo, spin

    scroll.close()


def test_wheel_over_unfocused_field_scrolls_the_page(page):
    scroll, combo, spin = page
    bar = scroll.verticalScrollBar()
    assert bar.maximum() > 0

    _wheel_down(combo)
    assert combo.currentIndex() == 0
    assert bar.value() > 0

    scrolled = bar.value()
    _wheel_down(spin)
    assert spin.value() == 0
    assert bar.value() > scrolled


def test_wheel_does_not_give_fields_focus(page):
    _, combo, spin = page

    # a list as the system has it otherwise: a Mac's takes it by Tab alone
    assert combo.focusPolicy() != Qt.FocusPolicy.WheelFocus
    assert spin.focusPolicy() != Qt.FocusPolicy.WheelFocus


def test_wheel_at_the_end_of_the_page_is_dropped(page):
    scroll, combo, _ = page
    bar = scroll.verticalScrollBar()
    bar.setValue(bar.maximum())

    _wheel_down(combo)
    assert combo.currentIndex() == 0
    assert bar.value() == bar.maximum()


def test_focused_box_takes_the_wheel(page):
    scroll, _, spin = page
    # a window kept off the screen is never active, so focus can't be given
    spin.hasFocus = lambda: True
    spin.setValue(5)

    _wheel_down(spin)
    assert spin.value() == 4
    assert scroll.verticalScrollBar().value() == 0


def test_a_list_never_takes_the_wheel(page):
    """It keeps the focus once picked from: the wheel on its way past would
    change it."""

    scroll, combo, _ = page
    combo.hasFocus = lambda: True

    _wheel_down(combo)
    assert combo.currentIndex() == 0
    assert scroll.verticalScrollBar().value() > 0


class _OwnField(QWidget):
    TAKES_WHEEL_FOCUSED = True

    def __init__(self, parent=None):
        super().__init__(parent)
        self.turned = 0

    def wheelEvent(self, event):
        self.turned += 1
        event.accept()


def test_a_field_made_later_follows_the_rule(page):
    scroll, _, _ = page
    later = QComboBox(scroll.widget())
    later.addItems(["a", "b"])
    scroll.widget().layout().insertWidget(0, later)
    later.show()
    QApplication.processEvents()

    assert later.focusPolicy() != Qt.FocusPolicy.WheelFocus

    _wheel_down(later)
    assert later.currentIndex() == 0
    assert scroll.verticalScrollBar().value() > 0


def test_a_field_of_its_own_kind_says_so(page):
    scroll, _, _ = page
    field = _OwnField()
    field.setMinimumHeight(20)
    scroll.widget().layout().insertWidget(0, field)
    QApplication.processEvents()

    _wheel_down(field)
    assert field.turned == 0
    assert scroll.verticalScrollBar().value() > 0

    field.hasFocus = lambda: True
    _wheel_down(field)
    assert field.turned == 1


def test_a_scroll_area_in_the_page_at_its_end_passes_it_on(page):
    scroll, _, _ = page
    rows = QWidget()
    rows_layout = QVBoxLayout(rows)
    inner_spin = QSpinBox()
    rows_layout.addWidget(inner_spin)
    for _ in range(10):
        rows_layout.addWidget(QSpinBox())
    inner = QScrollArea()
    inner.setWidgetResizable(True)
    inner.setWidget(rows)
    inner.setFixedHeight(60)
    scroll.widget().layout().insertWidget(0, inner)
    QApplication.processEvents()
    inner_bar = inner.verticalScrollBar()
    assert inner_bar.maximum() > 0

    _wheel_down(inner_spin)
    assert inner_bar.value() > 0
    assert scroll.verticalScrollBar().value() == 0

    inner_bar.setValue(inner_bar.maximum())
    _wheel_down(inner_spin)
    assert inner_spin.value() == 0
    assert scroll.verticalScrollBar().value() > 0


def test_a_window_made_from_the_page_is_its_own(page):
    """A field's file dialog, say: its lists take the wheel as anywhere."""

    scroll, combo, _ = page
    dialog = QDialog(combo)
    lst = QComboBox(dialog)
    lst.addItems(["a", "b"])
    dialog.show()
    QApplication.processEvents()

    _wheel_down(lst)

    assert lst.currentIndex() == 1
    assert scroll.verticalScrollBar().value() == 0
    dialog.close()
