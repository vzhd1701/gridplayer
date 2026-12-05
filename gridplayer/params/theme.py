from types import MappingProxyType

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap, QTextCursor
from PyQt6.QtWidgets import (
    QApplication,
    QLabel,
    QProxyStyle,
    QStyle,
    QStyleFactory,
    QTextEdit,
    QWidget,
)

from gridplayer.main.init_icons import switch_icon_theme
from gridplayer.params import env
from gridplayer.params.static import ColorScheme
from gridplayer.utils.darkmode import (
    app_color_scheme,
    is_dark_mode,
    is_system_dark_mode,
)
from gridplayer.widgets.canvas import repaint_canvas

THEME_LIGHT = MappingProxyType(
    {
        "window": "#eeeeee",
        "base": "#ffffff",
        "alternate": "#f5f5f5",
        "text": "#000000",
        "text_disabled": "#888888",
        "text_secondary": "#505050",
        "button": "#eeeeee",
        "button_text": "#000000",
        "highlight": "#bbbbbb",
        "highlighted_text": "#000000",
        "tooltip_base": "#ffffff",
        "tooltip_text": "#000000",
        "link": "#0066cc",
        "border": "#aaaaaa",
        # a dialog's title bar on Windows 11 (utils/win32_window.py)
        "caption": "#ffffff",
        "background": "#eeeeee",
        "background_selected": "#aaaaaa",
        "scroll_handle": "#b4b4b4",
        "scroll_handle_hover": "#8c8c8c",
    }
)

THEME_DARK = MappingProxyType(
    {
        "window": "#444444",
        "base": "#3a3a3a",
        "alternate": "#4a4a4a",
        "text": "#eeeeee",
        "text_disabled": "#888888",
        "text_secondary": "#c4c4c4",
        "button": "#444444",
        "button_text": "#eeeeee",
        "highlight": "#666666",
        "highlighted_text": "#ffffff",
        "tooltip_base": "#3a3a3a",
        "tooltip_text": "#eeeeee",
        "link": "#6ab0ff",
        "border": "#888888",
        "caption": "#333333",
        "background": "#444444",
        "background_selected": "#888888",
        "scroll_handle": "#6e6e6e",
        "scroll_handle_hover": "#959595",
    }
)

_applying_theme = False

_DIALOG_ICON_ROLES = (
    QStyle.StandardPixmap.SP_DialogOkButton,
    QStyle.StandardPixmap.SP_DialogCancelButton,
    QStyle.StandardPixmap.SP_DialogHelpButton,
    QStyle.StandardPixmap.SP_DialogOpenButton,
    QStyle.StandardPixmap.SP_DialogSaveButton,
    QStyle.StandardPixmap.SP_DialogCloseButton,
    QStyle.StandardPixmap.SP_DialogApplyButton,
    QStyle.StandardPixmap.SP_DialogResetButton,
    QStyle.StandardPixmap.SP_DialogDiscardButton,
    QStyle.StandardPixmap.SP_DialogYesButton,
    QStyle.StandardPixmap.SP_DialogNoButton,
)


class AppStyle(QProxyStyle):
    """Fusion, with what the app wants of it.

    A disabled icon drawn in the disabled text's grey: Fusion blends it
    towards the window's colour, which leaves a white icon of the dark theme
    almost as it was. And on Linux, the standard OK/Cancel/etc icons its
    themes add blanked.
    """

    def standardIcon(self, element, option=None, widget=None):
        if env.IS_LINUX and element in _DIALOG_ICON_ROLES:
            return QIcon()

        return super().standardIcon(element, option, widget)

    def generatedIconPixmap(self, mode, pixmap, option):
        if mode != QIcon.Mode.Disabled or pixmap.isNull():
            return super().generatedIconPixmap(mode, pixmap, option)

        palette = option.palette if option is not None else QApplication.palette()
        grey = palette.color(
            QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText
        )

        # the icon's shape, all of it that grey
        tinted = QPixmap(pixmap.size())
        tinted.setDevicePixelRatio(pixmap.devicePixelRatio())
        tinted.fill(Qt.GlobalColor.transparent)
        painter = QPainter(tinted)
        painter.drawPixmap(0, 0, pixmap)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        painter.fillRect(tinted.rect(), grey)
        painter.end()
        return tinted


def current_colors():
    return THEME_DARK if is_dark_mode() else THEME_LIGHT


def create_fusion_style() -> QProxyStyle:
    """Fusion style, as the app wants it (see AppStyle)."""

    return AppStyle(QStyleFactory.create("Fusion"))


# The shades Fusion and our borders (palette(mid)) draw with, as Windows' light
# palette has them, in either scheme: left unset, they come from the system's
# palette, which Qt 6 makes dark with the system whatever the app's scheme is
# (black borders, no checkbox outline). Active then Disabled.
_SHADES = {
    QPalette.ColorRole.Light: ("#ffffff", "#ffffff"),
    QPalette.ColorRole.Midlight: ("#e3e3e3", "#f7f7f7"),
    QPalette.ColorRole.Mid: ("#a0a0a0", "#a0a0a0"),
    QPalette.ColorRole.Dark: ("#a0a0a0", "#a0a0a0"),
    QPalette.ColorRole.Shadow: ("#696969", "#000000"),
}


def fusion_palette() -> QPalette:
    colors = current_colors()
    palette = QPalette()

    for role, (active, disabled) in _SHADES.items():
        palette.setColor(role, QColor(active))
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(disabled))

    def color(key: str) -> QColor:
        return QColor(colors[key])

    palette.setColor(QPalette.ColorRole.Window, color("window"))
    palette.setColor(QPalette.ColorRole.WindowText, color("text"))
    palette.setColor(QPalette.ColorRole.Base, color("base"))
    palette.setColor(QPalette.ColorRole.AlternateBase, color("alternate"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, color("tooltip_base"))
    palette.setColor(QPalette.ColorRole.ToolTipText, color("tooltip_text"))
    palette.setColor(QPalette.ColorRole.Text, color("text"))
    palette.setColor(QPalette.ColorRole.Button, color("button"))
    palette.setColor(QPalette.ColorRole.ButtonText, color("button_text"))
    palette.setColor(QPalette.ColorRole.BrightText, QColor("#ff4444"))
    palette.setColor(QPalette.ColorRole.Link, color("link"))
    palette.setColor(QPalette.ColorRole.LinkVisited, color("link"))
    palette.setColor(QPalette.ColorRole.Highlight, color("highlight"))
    # not the system's accent colour: the app stays grey
    palette.setColor(QPalette.ColorRole.Accent, color("highlight"))
    palette.setColor(QPalette.ColorRole.HighlightedText, color("highlighted_text"))
    palette.setColor(QPalette.ColorRole.PlaceholderText, color("text_disabled"))

    disabled_text = color("text_disabled")
    for role in (
        QPalette.ColorRole.Text,
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.ButtonText,
    ):
        palette.setColor(QPalette.ColorGroup.Disabled, role, disabled_text)
    palette.setColor(
        QPalette.ColorGroup.Disabled, QPalette.ColorRole.Highlight, QColor("#666666")
    )
    palette.setColor(
        QPalette.ColorGroup.Disabled, QPalette.ColorRole.HighlightedText, disabled_text
    )

    return palette


def selection_fill() -> QColor:
    """Same color Fusion lists/combos use. Do not read item-widget palettes."""
    return QColor(current_colors()["highlight"])


def combo_popup_stylesheet() -> str:
    colors = current_colors()
    return (
        "QComboBox QAbstractItemView {"
        f"background-color: {colors['base']};"
        f"color: {colors['text']};"
        f"selection-background-color: {colors['highlight']};"
        f"selection-color: {colors['highlighted_text']};"
        f"border: 1px solid {colors['border']};"
        "outline: 0;"
        "}"
        "QListWidget#section_index {"
        "background: transparent;"
        "border: none;"
        "outline: 0;"
        "}"
        # inside the round corners of its box, a header of square cells
        # with edges of their own looked like a box in a box
        "QWidget#rounded_box QHeaderView::section {"
        f"background-color: {colors['base']};"
        f"color: {colors['text_secondary']};"
        "border: none;"
        f"border-bottom: 1px solid {colors['highlight']};"
        "padding: 3px 6px;"
        "}" + settings_scroll_bar_stylesheet(colors)
    )


# a handle this wide, this far in from the edge of the bar on either side
SCROLL_HANDLE_WIDTH = 6
SCROLL_HANDLE_INSET = 3
SCROLL_HANDLE_MIN_LENGTH = 24


# a window's property: its scroll bars thin handles
THIN_SCROLL_BARS = "thin_scroll_bars"


def settings_scroll_bar_stylesheet(colors) -> str:
    """A thin rounded handle and nothing else, in the windows that have
    THIN_SCROLL_BARS (the settings dialogs, the Video Parameters window):
    Fusion's arrows and track sat square in the round corners of the
    boxes."""

    scope = f'*[{THIN_SCROLL_BARS}="true"]'
    extent = SCROLL_HANDLE_WIDTH + 2 * SCROLL_HANDLE_INSET
    radius = SCROLL_HANDLE_WIDTH // 2

    return (
        f"{scope} QScrollBar {{"
        "background: transparent;"
        "border: none;"
        "}"
        f"{scope} QScrollBar:vertical {{"
        f"width: {extent}px;"
        f"margin: {SCROLL_HANDLE_INSET}px 0;"
        "}"
        f"{scope} QScrollBar:horizontal {{"
        f"height: {extent}px;"
        f"margin: 0 {SCROLL_HANDLE_INSET}px;"
        "}"
        f"{scope} QScrollBar::handle {{"
        f"background: {colors['scroll_handle']};"
        f"border-radius: {radius}px;"
        "}"
        f"{scope} QScrollBar::handle:vertical {{"
        f"min-height: {SCROLL_HANDLE_MIN_LENGTH}px;"
        f"margin: 0 {SCROLL_HANDLE_INSET}px;"
        "}"
        f"{scope} QScrollBar::handle:horizontal {{"
        f"min-width: {SCROLL_HANDLE_MIN_LENGTH}px;"
        f"margin: {SCROLL_HANDLE_INSET}px 0;"
        "}"
        f"{scope} QScrollBar::handle:hover, {scope} QScrollBar::handle:pressed {{"
        f"background: {colors['scroll_handle_hover']};"
        "}"
        f"{scope} QScrollBar::add-line, {scope} QScrollBar::sub-line {{"
        "width: 0; height: 0; border: none; background: none;"
        "}"
        f"{scope} QScrollBar::add-page, {scope} QScrollBar::sub-page {{"
        "background: none;"
        "}"
    )


def secondary_text_color() -> QColor:
    """Text that says less than the text around it, and is still meant to
    be read: lighter than the text, darker than a placeholder or a disabled
    control."""

    return QColor(current_colors()["text_secondary"])


def set_secondary(widget: QWidget, is_secondary: bool = True) -> None:
    """A label in the secondary text colour, or back in the text colour;
    it follows the theme as it switches."""

    if widget.property("secondary") == is_secondary:
        return

    widget.setProperty("secondary", is_secondary)

    # a property is matched by the style sheet only as the widget is polished
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def secondary_stylesheet() -> str:
    colors = current_colors()
    return (
        f'QLabel[secondary="true"] {{ color: {colors["text_secondary"]}; }}'
        f'QLabel[secondary="true"]:disabled {{ color: {colors["text_disabled"]}; }}'
    )


def tooltip_stylesheet() -> str:
    """Qt's own tooltip, for what widgets.tooltip leaves to it (tabs, menu
    items, headers), in the same colours as ours."""

    colors = current_colors()
    return (
        "QToolTip {"
        f"background-color: {colors['tooltip_base']};"
        f"color: {colors['tooltip_text']};"
        f"border: 1px solid {colors['border']};"
        "padding: 3px 6px;"
        "}"
    )


def on_system_theme_changed(app=None) -> None:
    """Re-apply theme only when the user is following the OS."""
    if app_color_scheme() != ColorScheme.SYSTEM:
        return

    apply_theme(app)


def _recolor_document_anchors(document, color: QColor) -> None:
    block = document.begin()
    while block.isValid():
        iterator = block.begin()
        while not iterator.atEnd():
            fragment = iterator.fragment()
            fmt = fragment.charFormat()
            if fmt.isAnchor():
                fmt.setForeground(color)
                cursor = QTextCursor(document)
                cursor.setPosition(fragment.position())
                cursor.setPosition(
                    fragment.position() + fragment.length(),
                    QTextCursor.MoveMode.KeepAnchor,
                )
                cursor.mergeCharFormat(fmt)
            iterator += 1
        block = block.next()


_LINK_SRC_PROP = "gp_html_src"


def _label_html_source(widget: QLabel) -> str | None:
    stored = widget.property(_LINK_SRC_PROP)
    if stored:
        return stored

    text = widget.text()
    if "<a" not in text.lower():
        return None
    # QLabel.text() after setText() is Qt's exported document, not the source.
    if "qrichtext" in text.lower() or text.lstrip().lower().startswith("<!doctype"):
        return None

    widget.setProperty(_LINK_SRC_PROP, text)
    return text


def _html_with_link_color(html: str, color: QColor) -> str:
    return f"<style>a{{color:{color.name()}}}</style>{html}"


def set_html_with_links(label: QLabel, html: str) -> None:
    """Put HTML on a label so its links come out the theme's colour.

    A label bakes the link colour into its document as the text is set,
    so anything written after the theme was applied comes out in Qt's
    own blue, which on a dark base is barely there. Text set once at
    startup is caught by the sweep below; text written later, as a
    dialog fills itself in, has to say so here.

    The unstyled source is kept on the widget, so that sweep can colour
    the links again from scratch when the system theme switches rather
    than layering one rule over another.
    """

    label.setProperty(_LINK_SRC_PROP, html)

    label.setText(_html_with_link_color(html, QColor(current_colors()["link"])))


def _refresh_html_links(app) -> None:
    """HTML link color is baked into the document; palette Link is not enough."""
    link = QColor(current_colors()["link"])
    css = f"a {{ color: {link.name()}; }}"

    for widget in app.allWidgets():
        if isinstance(widget, QLabel):
            source = _label_html_source(widget)
            if source:
                widget.setText(_html_with_link_color(source, link))
        elif isinstance(widget, QTextEdit):
            widget.document().setDefaultStyleSheet(css)
            _recolor_document_anchors(widget.document(), link)


def apply_theme(app=None) -> None:
    """Apply Fusion palette, combo popup colors, and symbolic icon theme."""
    global _applying_theme
    if _applying_theme:
        return

    # the system may have switched since it was last asked
    is_system_dark_mode.cache_clear()

    app = app or QApplication.instance()
    if app is None:
        return

    _applying_theme = True
    try:
        _tell_qt_the_scheme(app)
        switch_icon_theme()
        _install_dialog_button_style(app)
        app.setPalette(fusion_palette())
        app.setStyleSheet(
            combo_popup_stylesheet() + tooltip_stylesheet() + secondary_stylesheet()
        )
        _refresh_html_links(app)
        # put back over by the style sheet just set, before the player's
        # title bar is coloured as its background
        repaint_canvas()
        _apply_native_window_chrome(app)
    finally:
        _applying_theme = False


# what Qt was last told, so as not to set it off again for nothing
_told_scheme: list = []


def _tell_qt_the_scheme(app) -> None:
    """Qt 6 draws some of Fusion by its colour scheme rather than by the
    palette (a check box's outline): the one the palette is of. Following the
    system on Windows and macOS, it's left to Qt, as Qt is how the system's is
    heard there: once told one, Qt says only that one. On Linux Qt doesn't
    always know the system's (darkmode.watch_system_theme): it is told the
    one the app's own watcher heard."""

    following = app_color_scheme() in {ColorScheme.SYSTEM, None}
    if following and not env.IS_LINUX:
        scheme = Qt.ColorScheme.Unknown
    else:
        scheme = Qt.ColorScheme.Dark if is_dark_mode() else Qt.ColorScheme.Light

    if _told_scheme == [scheme]:
        return

    _told_scheme[:] = [scheme]
    app.styleHints().setColorScheme(scheme)


_dialog_button_style_installed = False


def _install_dialog_button_style(app) -> None:
    """Wrap the app style so dialog buttons never get theme icons.

    The GNOME platform theme reports "buttons have icons"; QDialogButtonBox
    and QMessageBox fetch those icons from the style, so a proxy style
    removes them for every dialog at once. Installed once per process: the
    app stylesheet wraps the app style afterwards, hiding it from
    isinstance() checks.
    """
    if not env.IS_LINUX:
        return

    global _dialog_button_style_installed
    if _dialog_button_style_installed:
        return

    app.setStyle(create_fusion_style())
    _dialog_button_style_installed = True


def _apply_native_window_chrome(app) -> None:
    if env.IS_LINUX:
        from gridplayer.utils.wayland import refresh_window_frames

        refresh_window_frames()
        return

    if not env.IS_WINDOWS:
        return
    from gridplayer.utils.win32_window import apply_native_background

    for widget in app.topLevelWidgets():
        apply_native_background(widget, create=False)
