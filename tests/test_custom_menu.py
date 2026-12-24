import pytest
from PyQt6.QtCore import QEvent, QSize
from PyQt6.QtGui import QAction, QColor, QIcon, QPixmap
from PyQt6.QtWidgets import QApplication, QWidget

from gridplayer.main.init_resources import init_resources
from gridplayer.player.managers.actions import QDynamicAction
from gridplayer.utils.theme_colors import (
    current_colors,
)
from gridplayer.widgets.custom_menu import (
    ARROW_GAP,
    ICON_SIZE,
    CustomMenu,
    checked_icon,
)

RED = QColor("#ff0000")


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window():
    window = QWidget()

    yield window

    window.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _red_icon():
    pixmap = QPixmap(ICON_SIZE, ICON_SIZE)
    pixmap.fill(RED)

    return QIcon(pixmap)


def _image(icon, state, mode=QIcon.Mode.Normal):
    return icon.pixmap(QSize(ICON_SIZE, ICON_SIZE), mode, state).toImage()


def _pixels(image):
    return [
        image.pixelColor(x, y)
        for x in range(image.width())
        for y in range(image.height())
    ]


def _text():
    return QColor(current_colors()["text"])


def test_custom_menu_does_not_activate_disabled_actions():
    menu = CustomMenu()
    disabled = QAction("Save Playlist", menu)
    disabled.setEnabled(False)
    enabled = QAction("About", menu)
    menu.addAction(disabled)
    menu.addAction(enabled)

    menu.setActiveAction(disabled)
    assert menu.activeAction() is None

    menu.setActiveAction(enabled)
    assert menu.activeAction() is enabled


def test_custom_menu_leaves_a_checked_row_unfilled():
    """Checked is told by the icon's mark; a filled row is hover alone."""

    assert ":checked" not in CustomMenu().styleSheet()


@pytest.mark.parametrize("is_choice", [False, True])
def test_checked_icon_is_the_icon_itself_while_unchecked(is_choice):
    image = _image(checked_icon(_red_icon(), is_choice=is_choice), QIcon.State.Off)

    assert all(color == RED for color in _pixels(image))


def test_checked_setting_has_a_ticked_disc_cut_into_its_icons_corner():
    image = _image(checked_icon(_red_icon(), is_choice=False), QIcon.State.On)

    # the icon is left as it is away from the corner
    assert image.pixelColor(3, 3) == RED
    # a gap round the disc, the row showing through
    assert image.pixelColor(11, 18).alpha() < 16
    # the disc
    assert image.pixelColor(18, 14) == _text()
    # the tick is a hole through it
    assert image.pixelColor(17, 20).alpha() < 128


def test_checked_choice_has_a_holed_disc_cut_into_its_icons_corner():
    image = _image(checked_icon(_red_icon(), is_choice=True), QIcon.State.On)

    assert image.pixelColor(3, 3) == RED
    assert image.pixelColor(11, 18).alpha() < 16
    assert image.pixelColor(18, 14) == _text()
    # the hole in the middle of the disc
    assert image.pixelColor(18, 18).alpha() == 0


def test_checked_item_without_an_icon_gets_the_mark_alone():
    tick = checked_icon(QIcon(), is_choice=False)
    dot = checked_icon(QIcon(), is_choice=True)

    for icon in (tick, dot):
        assert all(
            color.alpha() == 0 for color in _pixels(_image(icon, QIcon.State.Off))
        )

    # a dot in the middle for a choice, a tick round it for a setting
    assert _image(dot, QIcon.State.On).pixelColor(11, 11) == _text()
    assert _image(tick, QIcon.State.On).pixelColor(11, 11).alpha() == 0
    assert any(color == _text() for color in _pixels(_image(tick, QIcon.State.On)))


def test_themes_empty_icon_counts_as_none():
    """The menus keep their rows lined up with a blank icon called empty;
    the mark goes where its picture would be, not in its corner."""

    init_resources()

    theme = QIcon.themeName()
    QIcon.setThemeName("dark")

    try:
        empty = QIcon.fromTheme("empty")
        assert not empty.isNull()

        image = _image(checked_icon(empty, is_choice=True), QIcon.State.On)
    finally:
        QIcon.setThemeName(theme)

    assert image.pixelColor(11, 11) == _text()
    assert image.pixelColor(18, 14).alpha() == 0


def test_mark_of_a_disabled_item_is_greyed_with_its_text():
    image = _image(
        checked_icon(QIcon(), is_choice=True), QIcon.State.On, QIcon.Mode.Disabled
    )

    assert image.pixelColor(11, 11) == QColor(current_colors()["text_disabled"])


@pytest.mark.parametrize("is_choice", [False, True])
def test_checked_menu_item_carries_the_mark_of_its_kind(window, is_choice):
    action = QDynamicAction(title="Fit Cells", icon_id=None, parent=window)
    action.check_if = lambda: True
    action.is_choice = is_choice

    menu = CustomMenu(parent=window)
    proxy = action.to_menu_action(menu)

    assert proxy.isChecked()

    middle = _image(proxy.icon(), QIcon.State.On).pixelColor(11, 11)

    if is_choice:
        assert middle == _text()
    else:
        assert middle.alpha() == 0


def _shown(menu):
    menu.popup(menu.pos())
    QApplication.processEvents()


def _submenu(menu, title, icon=None):
    sub = CustomMenu(parent=menu)
    sub.setTitle(title)
    sub.addAction("Inside")
    if icon is not None:
        sub.setIcon(icon)
    menu.addMenu(sub)
    return sub.menuAction()


@pytest.mark.parametrize("is_submenu", [False, True])
@pytest.mark.parametrize("has_icon", [False, True])
def test_an_items_width_is_worked_out_as_the_menu_does(window, is_submenu, has_icon):
    menu = CustomMenu(parent=window)
    menu.setMinimumWidth(0)
    icon = _red_icon() if has_icon else None
    if is_submenu:
        action = _submenu(menu, "Save Snapshot", icon)
        # as Qt has it, with no room made for the arrow
        menu.aboutToShow.disconnect()
    else:
        action = menu.addAction("Save Snapshot")
        if icon is not None:
            action.setIcon(icon)

    _shown(menu)

    assert menu.actionGeometry(action).width() == menu._item_width(action)
    menu.close()


def test_a_submenu_the_widest_has_a_gap_before_its_arrow(window):
    menu = CustomMenu(parent=window)
    action = _submenu(menu, "Save Snapshot")

    _shown(menu)

    assert menu.actionGeometry(action).width() >= (menu._item_width(action) + ARROW_GAP)
    menu.close()


def test_a_menu_wider_for_another_item_is_left_as_it_is(window):
    menu = CustomMenu(parent=window)
    wide = menu.addAction("A plain item much longer than the submenu beside it")
    _submenu(menu, "Sub")

    _shown(menu)

    assert menu.minimumWidth() == 0
    assert menu.actionGeometry(wide).width() == menu._item_width(wide)
    menu.close()
