import logging

from PyQt6.QtCore import QLibraryInfo, QLocale, QTranslator
from PyQt6.QtWidgets import QApplication

from gridplayer.params import env
from gridplayer.settings import Settings


def init_translator(app: QApplication) -> None:
    log = logging.getLogger(__name__)

    lang = Settings().get("player/language")
    if lang == "en_US":
        return

    log.debug(f"Loading translation for {lang}")

    if env.IS_PYINSTALLER and env.IS_WINDOWS:
        qt_translations_path = str(
            env.PYINSTALLER_LIB_ROOT / "PyQt6" / "Qt6" / "translations"
        )
    else:
        qt_translations_path = QLibraryInfo.path(
            QLibraryInfo.LibraryPath.TranslationsPath
        )
    log.debug(f"QT translations path: {qt_translations_path}")

    translator_qt = QTranslator(app)
    if translator_qt.load(QLocale(lang), "qtbase_", "", qt_translations_path):
        app.installTranslator(translator_qt)
    else:
        log.warning(f"Failed to load QT translation for {lang}")

    translator = QTranslator(app)
    if translator.load(lang, str(env.RESOURCES_DIR / "translations")):
        app.installTranslator(translator)
    else:
        log.warning(f"Failed to load translation for {lang}")
