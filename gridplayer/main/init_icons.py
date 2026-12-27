from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

from gridplayer.params import env


def init_icon(app: QApplication) -> None:
    icons_dir = env.RESOURCES_DIR / "icons"

    if env.IS_MACOS:
        app.setWindowIcon(QIcon(str(icons_dir / "main_ico_mac.icns")))
    elif env.IS_WINDOWS:
        app.setWindowIcon(QIcon(str(icons_dir / "main_ico_win.ico")))
    elif (screen := app.primaryScreen()) is None or screen.devicePixelRatio() == 1:
        app.setWindowIcon(QIcon(str(icons_dir / "main_ico_48.png")))
    else:
        app.setWindowIcon(QIcon(str(icons_dir / "main_ico_svg.svg")))
