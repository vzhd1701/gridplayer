"""The colour field: its drop-down, by the mouse and by the keys, and the
system's own picker for any other colour; the row of circles in Rename."""

import pytest
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtGui import QColor
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from gridplayer.widgets.color_palette import (
    SWATCH_COLUMNS,
    QColorPalette,
    QCompactColorPicker,
)

LEFT, RIGHT = Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton
PALETTE = QColorPalette.color_palette
# the one set at first: not black, which is what no colour reads as
SET = 2
NOT_IN_PALETTE = (1, 2, 3)


@pytest.fixture
def system_picker(mocker):
    return mocker.patch(
        "gridplayer.widgets.color_palette.QtWidgets.QColorDialog.getColor",
        return_value=QColor(*NOT_IN_PALETTE),
    )


@pytest.fixture
def field(delete_after):
    field = delete_after(QCompactColorPicker())
    field.color = PALETTE[SET]
    field.told = []
    field.color_changed.connect(lambda: field.told.append(field.color.getRgb()[:3]))
    field.show()
    yield field
    if field._popup is not None:
        field._popup.hide()


def _dropped_down(field):
    QTest.mouseClick(field, LEFT)
    assert field._popup.isVisible()
    return field._popup.swatches


def _click(swatches, index, button=LEFT):
    centre = swatches._circle(index).center().toPoint()
    QTest.mouseClick(swatches, button, pos=centre)


def test_a_colour_clicked_is_the_field_s(field):
    _click(_dropped_down(field), 4)

    assert field.told == [PALETTE[4]]
    assert not field._popup.isVisible()


def test_a_click_beside_the_circles_or_another_button_picks_none(field):
    swatches = _dropped_down(field)

    QTest.mouseClick(swatches, LEFT, pos=QPoint(0, 0))
    _click(swatches, 4, RIGHT)

    assert field.told == []
    assert field._popup.isVisible()


def test_the_same_one_picked_is_no_change(field):
    _click(_dropped_down(field), SET)

    assert field.told == []


@pytest.mark.parametrize(
    "key", [Qt.Key.Key_Down, Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter]
)
def test_a_key_drops_it_down(field, key):
    QTest.keyClick(field, key)

    assert field._popup.isVisible()


def test_the_arrows_go_from_the_one_set(field):
    swatches = _dropped_down(field)

    QTest.keyClick(swatches, Qt.Key.Key_Right)
    QTest.keyClick(swatches, Qt.Key.Key_Down)
    QTest.keyClick(swatches, Qt.Key.Key_Left)
    QTest.keyClick(swatches, Qt.Key.Key_Return)

    assert field.told == [PALETTE[SET + SWATCH_COLUMNS]]


def test_up_is_a_line_up(field):
    swatches = _dropped_down(field)

    QTest.keyClick(swatches, Qt.Key.Key_Down)
    QTest.keyClick(swatches, Qt.Key.Key_Up)
    QTest.keyClick(swatches, Qt.Key.Key_Right)
    QTest.keyClick(swatches, Qt.Key.Key_Return)

    assert field.told == [PALETTE[SET + 1]]


def test_the_arrows_stop_at_the_first_and_the_last(field, system_picker):
    swatches = _dropped_down(field)

    QTest.keyClick(swatches, Qt.Key.Key_Up)
    for _ in range(SET + 1):
        QTest.keyClick(swatches, Qt.Key.Key_Left)
    QTest.keyClick(swatches, Qt.Key.Key_Space)

    assert field.told == [PALETTE[0]]

    swatches = _dropped_down(field)
    for _ in range(len(PALETTE) + 3):
        QTest.keyClick(swatches, Qt.Key.Key_Right)
    QTest.keyClick(swatches, Qt.Key.Key_Space)

    # the last is for any other
    system_picker.assert_called_once()


class TestAnyOther:
    def test_is_asked_of_the_system(self, field, system_picker):
        _click(_dropped_down(field), len(PALETTE))

        assert system_picker.call_args.args[0] == QColor(*PALETTE[SET])
        assert field.told == [NOT_IN_PALETTE]

    def test_by_the_button_too(self, field, system_picker):
        _dropped_down(field)

        QTest.mouseClick(field._popup.other, LEFT)

        assert field.told == [NOT_IN_PALETTE]

    def test_cancelled_it_stays(self, field, system_picker):
        system_picker.return_value = QColor()
        _dropped_down(field)

        QTest.mouseClick(field._popup.other, LEFT)

        assert field.told == []
        assert field.color == QColor(*PALETTE[SET])

    def test_one_set_has_a_circle_of_its_own(self, field, system_picker):
        field.color = NOT_IN_PALETTE
        field.told.clear()

        _click(_dropped_down(field), len(PALETTE))

        # it is the one there, not a question
        system_picker.assert_not_called()
        assert field.told == []


def test_it_drops_down_under_the_field_and_over_it_at_the_bottom(field):
    area = QApplication.primaryScreen().availableGeometry()

    field.move(area.topLeft() + QPoint(50, 50))
    _dropped_down(field)
    assert field._popup.y() >= field.mapToGlobal(QPoint(0, field.height())).y()
    field._popup.hide()

    field.move(area.right() - 20, area.bottom() - field.height())
    _dropped_down(field)
    assert field._popup.geometry().bottom() <= field.mapToGlobal(QPoint(0, 0)).y()
    # put 2 px further along as it is shown, by Qt's offscreen platform
    assert area.adjusted(0, 0, 2, 2).contains(field._popup.geometry())


def _shown(swatches, index, dx=0):
    centre = swatches._circle(index).center().toPoint()
    return swatches.grab().toImage().pixelColor(centre + QPoint(dx, 0))


def test_each_circle_is_its_colour_and_the_one_set_is_ringed(field):
    swatches = _dropped_down(field)

    for index, rgb in enumerate(PALETTE):
        assert _shown(swatches, index) == QColor(*rgb)

    # on the ring's own pixels, round the circle; the arrow keys are off it
    QTest.keyClick(swatches, Qt.Key.Key_Left)
    ring = round(swatches._circle(SET).width() / 2 + 3)
    assert _shown(swatches, SET, ring) != _shown(swatches, SET + 1, ring)


def test_the_circle_pointed_at_is_ringed(field):
    swatches = _dropped_down(field)
    ring = round(swatches._circle(4).width() / 2 + 3)
    before = _shown(swatches, 4, ring)

    QTest.mouseMove(swatches, swatches._circle(4).center().toPoint())

    assert _shown(swatches, 4, ring) != before


class TestTheRowOfCircles:
    @pytest.fixture
    def row(self, delete_after):
        row = delete_after(QColorPalette())
        row.show()
        return row

    def test_one_clicked_is_the_colour(self, row):
        QTest.mouseClick(row.color_widgets[PALETTE[3]], LEFT)

        assert row.color == QColor(*PALETTE[3])

    def test_one_not_among_them_goes_to_the_last(self, row):
        row.color = NOT_IN_PALETTE

        assert row.color == QColor(*NOT_IN_PALETTE)
        assert row.custom_color_widget.isChecked()

    def test_the_last_one_asks(self, row, system_picker):
        QTest.mouseClick(row.custom_color_widget, LEFT)

        assert row.color == QColor(*NOT_IN_PALETTE)

    def test_cancelled_it_stays(self, row, system_picker):
        QTest.mouseClick(row.color_widgets[PALETTE[3]], LEFT)
        system_picker.return_value = QColor()

        QTest.mouseClick(row.custom_color_widget, LEFT)

        assert row.color == QColor(*PALETTE[3])
