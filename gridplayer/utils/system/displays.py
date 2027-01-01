"""Displays: naming them for menus, finding one another process was told of,
and moving a window to one.

Displays are matched across processes by what each process can see of them:
the screen's name first, then its geometry, then its place in the list, and
the primary screen when none of those is there. All of it is in Qt's logical
coordinates, as QScreen and QWidget give them.

A Wayland compositor may keep a windowed window on the display it is on,
whatever Qt asks; a fullscreen window is put on the display asked for. Where
that happens the move is left to the compositor, and the menu's tick goes by
the display the window is on.
"""

import json
from collections.abc import Sequence
from typing import Any

from PyQt6.QtCore import QRect
from PyQt6.QtGui import QGuiApplication, QScreen
from PyQt6.QtWidgets import QWidget

from gridplayer.utils.qt import translate


def all_screens() -> list[QScreen]:
    """The displays Qt knows of, in its order."""

    return list(QGuiApplication.screens())


def screen_selector(screen: QScreen, screens: Sequence[QScreen] | None = None) -> str:
    """What another process is told to find this screen by."""

    known = list(screens) if screens is not None else all_screens()

    index = next(
        (i for i, s in enumerate(known) if same_screen(s, screen)),
        0,
    )
    geometry = _geometry_tuple(screen.geometry())

    return json.dumps(
        {"name": screen.name(), "geometry": list(geometry), "index": index},
        separators=(",", ":"),
    )


def screen_for_selector(
    selector: str | None,
    screens: Sequence[QScreen] | None = None,
    primary: QScreen | None = None,
) -> QScreen | None:
    """The screen a selector names: by name, then geometry, then index, and
    the primary screen when none of those is there."""

    known = list(screens) if screens is not None else all_screens()
    if not known:
        return None

    if primary is None:
        primary = QGuiApplication.primaryScreen() or known[0]

    if not selector:
        return primary

    data = _parse_selector(selector)
    if data is None:
        # a plain name, should one be given by hand
        return next((s for s in known if s.name() == selector), primary)

    name = data.get("name")
    geometry = _parse_geometry(data.get("geometry"))
    index = data.get("index")

    if isinstance(name, str) and name:
        named = [s for s in known if s.name() == name]
        if named:
            if geometry is not None:
                for screen in named:
                    if _geometry_tuple(screen.geometry()) == geometry:
                        return screen
            return named[0]

    if geometry is not None:
        for screen in known:
            if _geometry_tuple(screen.geometry()) == geometry:
                return screen

    if isinstance(index, int) and not isinstance(index, bool):
        if 0 <= index < len(known):
            return known[index]

    return primary


def screen_label(screen: QScreen, index: int, screens: Sequence[QScreen]) -> str:
    """What a menu calls a display: its name, or a number where it has none."""

    name = screen.name().strip()
    if not name:
        #: display in the Move to Display menu, {} is its number
        return translate("Actions", "Display {}").format(index + 1)

    same_name = sum(1 for s in screens if s.name().strip() == name)
    if same_name > 1:
        return f"{name} ({index + 1})"

    return name


def current_screen(window: QWidget) -> QScreen | None:
    """The display a window is on, or the primary one where Qt has none."""

    return window.screen() or QGuiApplication.primaryScreen()


def same_screen(first: QScreen | None, second: QScreen | None) -> bool:
    """Whether two QScreen wrappers are of the same display."""

    if first is None or second is None:
        return False

    return first is second or (
        first.name() == second.name() and first.geometry() == second.geometry()
    )


def clamp_geometry(geometry: QRect, area: QRect) -> QRect:
    """A window's geometry, no larger than the area and kept inside it."""

    width = min(max(geometry.width(), 0), area.width())
    height = min(max(geometry.height(), 0), area.height())

    max_x = area.x() + max(area.width() - width, 0)
    max_y = area.y() + max(area.height() - height, 0)

    x = min(max(geometry.x(), area.x()), max_x)
    y = min(max(geometry.y(), area.y()), max_y)

    return QRect(x, y, width, height)


def geometry_on_screen(geometry: QRect, source: QScreen, target: QScreen) -> QRect:
    """The geometry moved over from the source's display to the target's, as
    near the same place on it as fits."""

    source_area = source.availableGeometry()
    target_area = target.availableGeometry()

    moved = geometry.translated(
        target_area.x() - source_area.x(),
        target_area.y() - source_area.y(),
    )

    return clamp_geometry(moved, target_area)


def place_window_on_screen(window: QWidget, screen: QScreen) -> None:
    """A new window, centred on a screen and kept inside its area."""

    window.setScreen(screen)

    area = screen.availableGeometry()
    geometry = window.geometry()

    centered = QRect(0, 0, geometry.width(), geometry.height())
    centered.moveCenter(area.center())

    window.setGeometry(clamp_geometry(centered, area))


def move_window_to_screen(window: QWidget, target: QScreen) -> bool:
    """Move the window to a display, keeping it maximized or full screen as
    it was. Whether it was on another display to move from."""

    source = window.screen()
    if source is None or same_screen(source, target):
        return False

    was_fullscreen = window.isFullScreen()
    was_maximized = window.isMaximized()

    geometry = window.normalGeometry()
    if not geometry.isValid():
        geometry = window.geometry()

    if was_fullscreen or was_maximized:
        window.showNormal()

    new_geometry = geometry_on_screen(geometry, source, target)

    window.setScreen(target)

    handle = window.windowHandle()
    if handle is not None:
        handle.setScreen(target)

    window.setGeometry(new_geometry)

    if was_fullscreen:
        window.showFullScreen()
    elif was_maximized:
        window.showMaximized()

    return True


def _geometry_tuple(geometry: QRect) -> tuple[int, int, int, int]:
    return (geometry.x(), geometry.y(), geometry.width(), geometry.height())


def _parse_selector(selector: str) -> dict[str, Any] | None:
    try:
        data = json.loads(selector)
    except (TypeError, ValueError):
        return None

    return data if isinstance(data, dict) else None


def _parse_geometry(value: object) -> tuple[int, int, int, int] | None:
    if not isinstance(value, list | tuple) or len(value) != 4:
        return None

    if not all(isinstance(v, int) and not isinstance(v, bool) for v in value):
        return None

    return (value[0], value[1], value[2], value[3])
