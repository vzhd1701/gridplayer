from PyQt6.QtCore import QRect
from PyQt6.QtWidgets import QStackedLayout


class QStackedLayoutFloating(QStackedLayout):
    """overridden setGeometry for children is not honored due to type casting inside Qt,
    need to override setGeometry in Layout to make floating windows resize with parent

    https://code.qt.io/cgit/qt/qtbase.git/tree/src/widgets/kernel/qstackedlayout.cpp#n474
    """

    def setGeometry(self, rect: QRect) -> None:
        if self.stackingMode() == QStackedLayout.StackingMode.StackOne:
            widget = self.currentWidget()
            if widget:
                widget.setGeometry(rect)
        if self.stackingMode() == QStackedLayout.StackingMode.StackAll:
            for i in range(self.count()):
                item = self.itemAt(i)
                widget = item.widget() if item else None
                if widget:
                    widget.setGeometry(rect)
