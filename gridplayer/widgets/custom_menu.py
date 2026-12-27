from typing import Any, TypeGuard

from PyQt6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt
from PyQt6.QtGui import (
    QAction,
    QColor,
    QHideEvent,
    QIcon,
    QIconEngine,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PyQt6.QtWidgets import (
    QMenu,
    QProxyStyle,
    QStyle,
    QStyleHintReturn,
    QStyleOption,
    QStyleOptionMenuItem,
    QWidget,
)

from gridplayer.utils.theme.theme_colors import current_colors
from gridplayer.utils.there import there

ICON_SIZE = 24

# between a submenu's title and its arrow, as much as there is after the
# arrow: the style sheet's sizes leave the arrow no room, and it is drawn
# right after the title of the widest item
ARROW_GAP = 12

# A checked item says so on its icon rather than across its whole row: a
# disc at the icon's corner, ticked for a setting that is on, holed for the
# one picked out of several. A row with no icon of its own gets the tick or
# a dot alone, where the icon would be. In the icon's pixels, ICON_SIZE across.
MARK_DISC = 11
MARK_GAP = 2
MARK_HOLE = 5
MARK_DOT = 8
MARK_TICK_ON_DISC = 8
MARK_TICK_ALONE = 18

# a tick in a box 16 across, and how thick, in the box's units
_TICK = ((2.5, 8.5), (6.5, 12.5), (13.5, 4))
_TICK_STROKE_ON_DISC = 3
_TICK_STROKE_ALONE = 2

MENU_STYLE = """
QMenu {
    background-color: {background};
    color: {text};
    border: 1px solid {border};
    margin: 0;
    menu-scrollable: 1;
}
QMenu::icon { margin-left: 5px;}
QMenu::item {
    height:{icon_size}px;
    margin: 0;
    padding: 1px 15px 1px 5px;
    background: transparent;
    border: 0 solid transparent;
}
QMenu::separator { height: 1px; margin: 2px 3px; background: {border}; }
QMenu::item:selected { background-color: {background_selected}; }
QMenu::item:disabled { color: {text_disabled}; }
QMenu::item:disabled:selected { background-color: transparent; }
"""


class CustomMenu(QMenu):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        # Do not pass QApplication.style() into QProxyStyle — that transfers ownership of the
        # *application* style to the proxy. When the menu is destroyed, Qt deletes the
        # app style and the process later dies with ACCESS_VIOLATION (0xC0000005).
        # Default-constructed QProxyStyle uses the app style without taking ownership.
        style = BigMenuIcons()
        style.setParent(self)
        self.setStyle(style)
        self.setStyleSheet(_get_theme_style())

        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
        )

        # before its size is worked out, whoever shows it
        self.aboutToShow.connect(self._make_room_for_arrows)

    def _make_room_for_arrows(self) -> None:
        """Wide enough for a gap before each submenu's arrow.

        The items are all as wide as the widest, so only a submenu that is
        the widest, or nearly, has its arrow against its title.
        """

        self.setMinimumWidth(0)

        submenus = [
            a
            for a in self.actions()
            if a.menu() is not None and a.isVisible() and not a.isSeparator()
        ]
        if not submenus:
            return

        needed = max(self._item_width(a) for a in submenus) + ARROW_GAP

        # the items' width as they are, and what the menu has around them
        menu_width = self.sizeHint().width()
        items_width = self.actionGeometry(submenus[0]).width()

        if needed > items_width:
            self.setMinimumWidth(menu_width + needed - items_width)

    def _item_width(self, action: QAction) -> int:
        """An item's width on its own, as the menu works it out."""

        option = QStyleOptionMenuItem()
        self.initStyleOption(option, action)

        text_width = (
            self.fontMetrics()
            .boundingRect(
                QRect(),
                (Qt.TextFlag.TextSingleLine | Qt.TextFlag.TextShowMnemonic).value,
                action.text(),
            )
            .width()
        )
        height = max(self.fontMetrics().height(), ICON_SIZE)

        return (
            self.style()
            .sizeFromContents(
                QStyle.ContentsType.CT_MenuItem,
                option,
                QSize(text_width, height),
                self,
            )
            .width()
        )

    def setActiveAction(self, act: QAction | None) -> None:
        # QMenu stylesheets make SH_Menu_AllowActiveAndDisabled unreliable, so
        # disabled items stay highlightable/clickable unless we block them here.
        if act is not None and not act.isEnabled():
            act = None
        super().setActiveAction(act)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        action = self.actionAt(event.pos())
        if action is not None and not action.isEnabled():
            event.accept()
            return
        super().mouseReleaseEvent(event)


class BigMenuIcons(QProxyStyle):
    def pixelMetric(
        self,
        metric: QStyle.PixelMetric,
        option: QStyleOption | None = None,
        widget: QWidget | None = None,
    ) -> int:
        if metric == QStyle.PixelMetric.PM_SmallIconSize:
            return ICON_SIZE
        return super().pixelMetric(metric, option, widget)

    def styleHint(
        self,
        hint: QStyle.StyleHint,
        option: QStyleOption | None = None,
        widget: QWidget | None = None,
        returnData: QStyleHintReturn | None = None,
    ) -> int:
        if hint == QStyle.StyleHint.SH_Menu_AllowActiveAndDisabled:
            return 0
        return super().styleHint(hint, option, widget, returnData)


def checked_icon(icon: QIcon, is_choice: bool) -> QIcon:
    """This icon for a checkable item, marked while the item is checked.

    A menu asks a checked item's icon for its On state and draws no tick of
    its own beside an icon, so the mark is all there is to tell it by. An
    icon that is nothing, or the theme's "empty" that only keeps the rows
    lined up, gets the mark alone.
    """

    is_blank = icon.isNull() or icon.name() == "empty"

    return QIcon(_CheckedIconEngine(icon, is_choice=is_choice, is_blank=is_blank))


class _CheckedIconEngine(QIconEngine):
    """An icon with the mark of being checked in its corner, in the On state.

    The gap round the disc, the hole in a choice's disc and the tick on a
    setting's are holes in the picture rather than paint: what shows through
    them is the row, as it is, hovered or not.
    """

    def __init__(self, icon: QIcon, is_choice: bool, is_blank: bool) -> None:
        super().__init__()

        self._icon = QIcon(icon)
        self._is_choice = is_choice
        self._is_blank = is_blank

    def paint(
        self, painter: QPainter, rect: QRect, mode: QIcon.Mode, state: QIcon.State
    ) -> None:
        # drawn apart first, or the holes would go through whatever the
        # painter already holds
        device = there(painter.device(), "The icon has nothing to be drawn on")
        ratio = device.devicePixelRatioF()

        pixmap = self.pixmap(rect.size() * ratio, mode, state)
        pixmap.setDevicePixelRatio(ratio)

        painter.drawPixmap(rect, pixmap)

    def pixmap(self, size: QSize, mode: QIcon.Mode, state: QIcon.State) -> QPixmap:
        pixmap = QPixmap(size)
        pixmap.fill(Qt.GlobalColor.transparent)

        rect = QRect(QPoint(0, 0), size)

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        if not self._is_blank:
            self._icon.paint(
                painter, rect, Qt.AlignmentFlag.AlignCenter, mode, QIcon.State.Off
            )

        if state == QIcon.State.On:
            colors = current_colors()
            color = QColor(
                colors["text_disabled" if mode == QIcon.Mode.Disabled else "text"]
            )

            scale = size.height() / ICON_SIZE

            if self._is_blank:
                _draw_mark_alone(painter, rect, scale, color, self._is_choice)
            else:
                _draw_mark_on_icon(painter, rect, scale, color, self._is_choice)

        painter.end()

        return pixmap

    def clone(self) -> QIconEngine:
        return _CheckedIconEngine(self._icon, self._is_choice, self._is_blank)


def _draw_mark_on_icon(
    painter: QPainter, rect: QRect, scale: float, color: QColor, is_choice: bool
) -> None:
    radius = MARK_DISC / 2 * scale
    center = QPointF(
        rect.x() + rect.width() - radius, rect.y() + rect.height() - radius
    )

    _cut_circle(painter, center, radius + MARK_GAP * scale)

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawEllipse(center, radius, radius)

    if is_choice:
        _cut_circle(painter, center, MARK_HOLE / 2 * scale)
        return

    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
    _draw_tick(
        painter,
        center,
        MARK_TICK_ON_DISC * scale,
        _TICK_STROKE_ON_DISC,
        Qt.GlobalColor.black,
    )
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)


def _draw_mark_alone(
    painter: QPainter, rect: QRect, scale: float, color: QColor, is_choice: bool
) -> None:
    center = QRectF(rect).center()

    if is_choice:
        radius = MARK_DOT / 2 * scale

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawEllipse(center, radius, radius)
        return

    _draw_tick(painter, center, MARK_TICK_ALONE * scale, _TICK_STROKE_ALONE, color)


def _cut_circle(painter: QPainter, center: QPointF, radius: float) -> None:
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(Qt.GlobalColor.black)
    painter.drawEllipse(center, radius, radius)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)


def _draw_tick(
    painter: QPainter,
    center: QPointF,
    box: float,
    stroke: float,
    color: QColor | Qt.GlobalColor,
) -> None:
    unit = box / 16
    left = center.x() - box / 2
    top = center.y() - box / 2

    path = QPainterPath()
    for index, (x, y) in enumerate(_TICK):
        point = QPointF(left + x * unit, top + y * unit)
        if index == 0:
            path.moveTo(point)
        else:
            path.lineTo(point)

    pen = QPen(
        color,
        stroke * unit,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )

    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(path)


def _get_theme_style() -> str:
    colors = current_colors()
    style = MENU_STYLE

    for c_key, c_value in colors.items():
        style = style.replace(f"{{{c_key}}}", c_value)

    return style.replace("{icon_size}", str(ICON_SIZE))


class KeptOpenMenu(CustomMenu):
    """A menu whose items are clicked one after another: it stays open as
    one is, until clicked away from or Esc. A click is a press and a
    release on it: a release after a press elsewhere (dragged on from the
    button that opened it) goes as in any menu."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._is_pressed = False

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self._is_pressed = self.rect().contains(event.position().toPoint())
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        is_click, self._is_pressed = self._is_pressed, False
        action = self.actionAt(event.position().toPoint())
        if is_click and _is_item(action):
            action.trigger()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def hideEvent(self, event: QHideEvent) -> None:
        self._is_pressed = False
        super().hideEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        action = self.activeAction()
        is_enter = event.key() in {Qt.Key.Key_Return, Qt.Key.Key_Enter}
        if is_enter and _is_item(action):
            action.trigger()
            event.accept()
            return
        super().keyPressEvent(event)


def _is_item(action: QAction | None) -> TypeGuard[QAction]:
    """An item to trigger: there, enabled, and no submenu."""

    return action is not None and action.isEnabled() and not action.menu()
