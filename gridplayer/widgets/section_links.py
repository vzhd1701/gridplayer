"""A row of links to the sections of a long settings page, over what
scrolls: the one in view marked, and a click scrolls to the one clicked."""

from collections.abc import Sequence

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QScrollArea,
    QSizePolicy,
    QWidget,
)

from gridplayer.utils.qt import running_app
from gridplayer.utils.there import there
from gridplayer.widgets.settings_controls import FlowLayout, ToggleBox

LINK_PADDING = 9
LINK_HEIGHT = 22
LINK_SPACING = 6


class Pill(ToggleBox):
    """A section's name in a pill, filled in while it is the one in view."""

    padding = LINK_PADDING
    box_height = LINK_HEIGHT
    radius = None
    off_color = "base"

    def __init__(self, text: str, icon: QIcon | None = None) -> None:
        super().__init__(text, icon)
        self.setCursor(Qt.CursorShape.PointingHandCursor)


class SectionLinks(QWidget):
    """Links to the sections of the page in a scroll area.

    Made before the sections, as the page's first Tab stops, their titles
    first (None for each section) and the sections once made (set_sections).
    """

    def __init__(
        self,
        scroll: QScrollArea,
        sections: Sequence[tuple[str, QWidget | None]],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self._scroll = scroll
        self._sections = [widget for _, widget in sections]
        # the one clicked last, for when the page can't scroll as far as it
        self._picked: int | None = None
        # the one marked: told apart from the button checked, which a click
        # checks before it is gone to
        self._current = -1
        # the one gone to for the viewer (hold), marked whatever else
        # scrolls the page until they scroll it themselves
        self._held: int | None = None

        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)

        layout = FlowLayout(self, LINK_SPACING)
        for index, (title, _) in enumerate(sections):
            link = Pill(title)
            self._group.addButton(link, index)
            layout.addWidget(link)

        self._group.idClicked.connect(self.go_to)
        # by the wheel, the keys or the bar: not by the page itself
        scroll.verticalScrollBar().actionTriggered.connect(self._let_go)
        # nor by Tab, which scrolls to the box it reaches
        running_app().focusChanged.connect(self._on_focus)
        scroll.verticalScrollBar().valueChanged.connect(self._follow)
        # a section folded or unfolded, the page shorter or longer
        scroll.verticalScrollBar().rangeChanged.connect(self._follow)

        self._follow()

    @property
    def links(self) -> list[QAbstractButton]:
        return self._group.buttons()

    def _top_of(self, section: QWidget) -> int:
        return section.mapTo(self._scroll.widget(), QPoint(0, 0)).y()

    def current_index(self) -> int:
        return self._current

    def go_to(self, index: int, is_held: bool = False) -> None:
        # one held is marked whatever the end of the page: the viewer's
        # scrolling lets go of it, as of one clicked
        self._held = index if is_held else None
        self._picked = None if is_held else index
        section = there(self._sections[index], "The page has no sections")
        bar = self._scroll.verticalScrollBar()
        bar.setValue(min(self._top_of(section), bar.maximum()))
        self._follow()

    def hold(self, index: int) -> None:
        """Gone to and kept marked, as the page is scrolled to show a part
        of it (the end of a section, short of the page's): till the viewer
        scrolls, or goes to another."""

        self.go_to(index, is_held=True)

    def _let_go(self, *_: object) -> None:
        self._held = None

    def _on_focus(self, _old: QWidget | None, now: QWidget | None) -> None:
        if self._held is None or now is None:
            return

        held = self._sections[self._held]
        page = self._scroll.widget()
        is_elsewhere = page is not None and page.isAncestorOf(now)
        if is_elsewhere and held is not None and not held.isAncestorOf(now):
            self._let_go()
            self._follow()

    def set_sections(self, sections: list[QWidget]) -> None:
        """The sections, in the links' order, once made."""

        self._sections = list(sections)
        self.show_links()

    def _made(self) -> list[QWidget] | None:
        """The sections, None until they are made."""

        made = [section for section in self._sections if section is not None]
        return made if len(made) == len(self._sections) else None

    def _link(self, index: int) -> QAbstractButton:
        return there(self._group.button(index), "The section has no link")

    def show_links(self) -> None:
        """A link for each section not hidden, one hidden or shown again
        since."""

        sections = self._made()
        if sections is None:
            return

        for index, section in enumerate(sections):
            self._link(index).setHidden(section.isHidden())
        self._follow()

    def _follow(self, *_: object) -> None:
        sections = self._made()
        if sections is None:
            return

        bar = self._scroll.verticalScrollBar()

        shown = [
            index
            for index, section in enumerate(sections)
            if section.isVisibleTo(self._scroll)
        ]
        is_at_end = bar.maximum() > 0 and bar.value() >= bar.maximum()

        if self._held is not None and self._held in shown:
            current = self._held
        elif self._picked is not None and is_at_end:
            # down at the end, the one clicked rather than one above it
            current = self._picked
        elif is_at_end and shown:
            # the last can't reach the top, but it is the one being read
            self._picked = None
            current = shown[-1]
        else:
            self._picked = None
            current = shown[0] if shown else 0
            for index in shown:
                if self._top_of(sections[index]) <= bar.value():
                    current = index

        self._link(current).setChecked(True)
        self._current = current
