from PyQt6.QtCore import QSize, Qt
from PyQt6.QtWidgets import QSizePolicy, QStackedWidget, QWidget

from gridplayer.widgets.settings_page_scroll_area import PageScrollArea


def _scrolls(page: QWidget) -> bool:
    """Is, or has under its title, a page that scrolls."""

    # right under the page, where the dialog puts it: asked on every layout,
    # a search of the whole page would go through every row of a table
    return isinstance(page, PageScrollArea) or (
        page.findChild(
            PageScrollArea, options=Qt.FindChildOption.FindDirectChildrenOnly
        )
        is not None
    )


class CurrentPageStackedWidget(QStackedWidget):
    """Size to the current page's height, but keep enough width for the
    widest page so switching to a scrolling page does not clip the bar.

    *min_width* is a floor under that, not a minimum width: one set on the
    widget would be taken over the hint, and a page wider than it, with a
    larger font or a longer translation, would be cut off at the right.
    """

    def __init__(self, parent: QWidget | None = None, *, min_width: int = 0) -> None:
        super().__init__(parent)
        self._min_width = min_width
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def sizeHint(self) -> QSize:
        current = self.currentWidget()
        width = self._min_width
        for page in self._pages():
            width = max(width, page.sizeHint().width())
        height = self._page_height(current)
        return QSize(width, height)

    def minimumSizeHint(self) -> QSize:
        current = self.currentWidget()
        width = self._min_width
        for page in self._pages():
            width = max(width, page.minimumSizeHint().width())
        height = current.minimumSizeHint().height() if current is not None else 0
        return QSize(width, height)

    def hasHeightForWidth(self) -> bool:
        # The stack's own would be the tallest of all the pages at a width,
        # a page that scrolls counted unscrolled: the size grip would take
        # it as the least the dialog can be, and pull it off the screen.
        # The hints above already size it to the page shown.
        return False

    def _pages(self) -> list[QWidget]:
        pages = (self.widget(i) for i in range(self.count()))
        return [page for page in pages if page is not None]

    def _page_height(self, page: QWidget | None) -> int:
        """A page that scrolls can be any height, so it is made as tall as
        the tallest page that cannot needs to be: those all fit, and the
        long ones scroll rather than make the dialog taller. Needs rather
        than would like: what one would like has room to spare."""

        if page is None:
            return 0

        if not _scrolls(page):
            return page.sizeHint().height()

        fixed = [
            other.minimumSizeHint().height()
            for other in self._pages()
            if not _scrolls(other)
        ]

        return max(fixed, default=page.sizeHint().height())
