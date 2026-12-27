import sys
from typing import NamedTuple

from pydantic.version import VERSION as PYDANTIC_VERSION
from PyQt6.QtCore import PYQT_VERSION_STR, QSize, Qt, qVersion
from PyQt6.QtGui import QFont, QIcon
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLayout,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from gridplayer.params import env
from gridplayer.params.languages import LANGUAGES
from gridplayer.version import (
    __app_bugtracker_url__,
    __app_license_url__,
    __app_url__,
    __display_name__,
    __version__,
)

PYTHON_VERSION = sys.version.split(" ")[0]
QT_VERSION = qVersion() or "Unknown"


class Attribution(NamedTuple):
    title: str
    version: str | None
    author: str
    license: str
    url: str


class AboutDialog(QDialog):
    def __init__(self, parent: QWidget | None) -> None:
        # imported here and not at the top: streamlink and yt-dlp take a
        # good third of a second to import, which startup shouldn't wait on
        from streamlink import __version__ as STREAMLINK_VERSION
        from yt_dlp.version import __version__ as YT_DLP_VERSION

        from gridplayer.utils.net.percent_re import untangle_percent_re

        # yt-dlp patches urllib3 as it is imported; see utils/net/percent_re.py
        untangle_percent_re()

        try:
            from curl_cffi import __version__ as CURL_CFFI_VERSION
        except ImportError:
            # an extra of yt-dlp's, not there where it has no wheel to install from
            CURL_CFFI_VERSION = None

        super().__init__(parent)

        self.setWindowTitle(self.tr("About"))

        self.logo = QLabel(self)
        self.logo.setFixedSize(QSize(250, 250))

        self.name = QLabel(self)
        self.name.setFont(self._name_font())
        self.name.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.version = QLabel(self)
        self.version.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.info = QLabel(self)
        self.info.setTextFormat(Qt.TextFormat.RichText)
        self.info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.info.setWordWrap(True)
        self.info.setOpenExternalLinks(True)

        self.attributions_title = QLabel(
            self.tr("This software was built using:"), self
        )
        self.attributions_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.attributions_title.setWordWrap(True)

        self.attributions_box = QTextBrowser(self)
        self.attributions_box.setMinimumSize(QSize(350, 200))
        self.attributions_box.setMaximumHeight(200)
        self.attributions_box.setOpenExternalLinks(True)

        self._ui_setup()

        logo_icon = QIcon(str(env.RESOURCES_DIR / "icons" / "main_ico_big.svg"))
        self.logo.setPixmap(logo_icon.pixmap(self.logo.size()))

        self.name.setText(__display_name__)
        self.version.setText(
            self.tr("version {APP_VERSION}").replace("{APP_VERSION}", __version__)
        )

        about_info = [
            self.tr(
                "<p>This software is licensed under "
                '<a href="{APP_LICENSE_URL}">GNU GPL</a> version 3.</p>'
            ),
            self.tr(
                '<p>Source code is available on <a href="{APP_URL}">GitHub</a>.<br/>'
            ),
            self.tr(
                "Please send any suggestions and bug reports "
                '<a href="{APP_BUGTRACKER_URL}">here</a>.</p>'
            ),
        ]
        about_info = "".join(about_info)
        about_info = about_info.replace("{APP_URL}", __app_url__)
        about_info = about_info.replace("{APP_BUGTRACKER_URL}", __app_bugtracker_url__)
        about_info = about_info.replace("{APP_LICENSE_URL}", __app_license_url__)

        self.info.setText(about_info)

        attributions = {
            "core": [
                Attribution(
                    "Python",
                    PYTHON_VERSION,
                    "Python Software Foundation",
                    "Python Software Foundation License",
                    "https://www.python.org/",
                ),
                Attribution(
                    "Qt",
                    QT_VERSION,
                    "Qt Project",
                    "GPL 2.0, GPL 3.0, and LGPL 3.0",
                    "https://www.qt.io/",
                ),
                Attribution(
                    "VLC",
                    env.VLC_VERSION,
                    "VideoLAN",
                    "GPL 2.0 or later",
                    "https://www.videolan.org/",
                ),
                # the builds shipped are mpv's GPL ones, FFmpeg's too
                Attribution(
                    "MPV",
                    env.MPV_VERSION,
                    "mpv contributors",
                    "GPL 2.0 or later",
                    "https://mpv.io/",
                ),
                Attribution(
                    "FFmpeg",
                    None,
                    "FFmpeg developers",
                    "GPL 2.0 or later",
                    "https://ffmpeg.org/",
                ),
            ],
            "python": [
                Attribution(
                    "PyQt",
                    PYQT_VERSION_STR,
                    "Riverbank Computing",
                    "Riverbank Commercial License and GPL v3",
                    "https://riverbankcomputing.com/",
                ),
                Attribution(
                    "python-vlc",
                    env.VLC_PYTHON_VERSION,
                    "Olivier Aubert",
                    "GPL 2.0 and LGPL 2.1",
                    "https://github.com/oaubert/python-vlc",
                ),
                Attribution(
                    "python-mpv",
                    env.MPV_PYTHON_VERSION,
                    "jaseg",
                    "GPL 2.0 or later, or LGPL 2.1 or later",
                    "https://github.com/jaseg/python-mpv",
                ),
                Attribution(
                    "pydantic",
                    PYDANTIC_VERSION,
                    "Samuel Colvin",
                    "MIT License",
                    "https://github.com/samuelcolvin/pydantic",
                ),
                Attribution(
                    "streamlink",
                    STREAMLINK_VERSION,
                    "Christopher Rosell, Streamlink Team",
                    "BSD-2-Clause License",
                    "https://github.com/streamlink/streamlink",
                ),
                Attribution(
                    "yt-dlp",
                    self._ytdlp_version(YT_DLP_VERSION),
                    "Contributors",
                    "Unlicense License",
                    "https://github.com/yt-dlp/yt-dlp",
                ),
            ],
            "gui": [
                Attribution(
                    "Hack Font",
                    "3.003",
                    "Source Foundry",
                    "MIT License",
                    "http://sourcefoundry.org/hack/",
                ),
                Attribution(
                    "Basic Icons",
                    None,
                    "Icongeek26",
                    "Flaticon License",
                    "https://www.flaticon.com/authors/icongeek26",
                ),
                Attribution(
                    "Suru Icons",
                    None,
                    "Sam Hewitt",
                    "Creative Commons Attribution-Share Alike 4.0",
                    "https://snwh.org/",
                ),
                Attribution(
                    "Flag Icons",
                    None,
                    "Panayiotis Lipiridis",
                    "MIT License",
                    "https://github.com/lipis/flag-icons",
                ),
            ],
            # the segments skipped and marked in YouTube videos
            "data": [
                Attribution(
                    "SponsorBlock",
                    None,
                    "Ajay Ramachandran and contributors",
                    "CC BY-NC-SA 4.0",
                    "https://sponsor.ajay.app/",
                ),
            ],
        }

        if CURL_CFFI_VERSION is not None:
            attributions["python"].append(
                Attribution(
                    "curl_cffi",
                    CURL_CFFI_VERSION,
                    "lexiforest",
                    "MIT License",
                    "https://github.com/lexiforest/curl_cffi",
                )
            )

        # tr() kept out of the f-strings, where pylupdate5 cannot see it
        attributions_txt = [
            "<style>p, h3 {text-align: center;}</style>",
            "<h3>" + self.tr("Core") + "</h3>",
            self.generate_attributions(attributions["core"]),
            "<h3>" + self.tr("Python packages") + "</h3>",
            self.generate_attributions(attributions["python"]),
            "<h3>" + self.tr("Graphics") + "</h3>",
            self.generate_attributions(attributions["gui"]),
            "<h3>" + self.tr("Data") + "</h3>",
            self.generate_attributions(attributions["data"]),
            "<h3>" + self.tr("Translations") + "</h3>",
            self.generate_attributions_translations(),
        ]

        self.attributions_box.setText("\n".join(attributions_txt))

    def _ui_setup(self) -> None:
        logo_row = QHBoxLayout()
        logo_row.addStretch()
        logo_row.addWidget(self.logo)
        logo_row.addStretch()

        layout = QVBoxLayout(self)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        layout.addLayout(logo_row)
        layout.addWidget(self.name)
        layout.addWidget(self.version)
        layout.addWidget(self.info)
        layout.addWidget(self.attributions_title)
        layout.addWidget(self.attributions_box)

    def _ytdlp_version(self, version: str) -> str:
        """Its version, and that GridPlayer downloaded it where it did."""

        from gridplayer.utils.ytdlp.ytdlp_runtime import is_from_download

        if not is_from_download():
            return version

        #: VERSION is yt-dlp's, as "2026.12.20"
        return self.tr("{VERSION}, downloaded by GridPlayer").format(VERSION=version)

    @staticmethod
    def _name_font() -> QFont:
        font = QFont()
        font.setPointSize(16)
        font.setBold(True)

        return font

    def generate_attributions(self, attributions: list[Attribution]) -> str:
        attributions_txt = []
        for a in attributions:
            app_title = f"{a.title} {a.version or ''}".strip()
            app_url = f'<a href="{a.url}">{a.author}</a>'

            attribution_txt = (
                '<p style="line-height: 130%"><b>{APP_TITLE}</b><br>{APP_URL}<br>'
                "<i>{LICENSED_UNDER}<br>{APP_LICENSE}</i></p>"
            )

            attribution_txt = attribution_txt.replace(
                "{LICENSED_UNDER}", self.tr("Licensed under")
            )
            attribution_txt = attribution_txt.replace("{APP_TITLE}", app_title)
            attribution_txt = attribution_txt.replace("{APP_URL}", app_url)
            attribution_txt = attribution_txt.replace("{APP_LICENSE}", a.license)

            attributions_txt.append(attribution_txt)

        return "\n".join(attributions_txt)

    def generate_attributions_translations(self) -> str:
        attributions_txt = []

        for language in LANGUAGES:
            if not language.authors:
                continue

            attribution_txt = (
                '<p style="line-height: 130%">'
                "<b>{language}<br>({country})</b><br>{authors}</p>".format(
                    language=language.title_native,
                    country=language.country_native,
                    authors="<br/>".join(language.author_links),
                )
            )
            attributions_txt.append(attribution_txt)

        return "\n".join(attributions_txt)
