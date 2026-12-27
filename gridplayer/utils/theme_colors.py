"""The theme's colours, light and dark. What is made with them, and put on the
app, is in params/theme.py."""

from types import MappingProxyType

from gridplayer.utils.system.darkmode import is_dark_mode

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
        # a dialog's title bar on Windows 11 (utils/system/win32_window.py)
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


def current_colors() -> MappingProxyType[str, str]:
    return THEME_DARK if is_dark_mode() else THEME_LIGHT
