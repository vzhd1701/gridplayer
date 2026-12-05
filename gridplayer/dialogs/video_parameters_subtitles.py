"""The Subtitles tab of the Video Parameters window: two cards, Track and
Delay.

Track: the subtitles shown, as the menu picks them; with several videos
picked, only what means the same for each (off, the file's own, the
preferred languages). A site's video has a row for the languages the site
translates into. The languages a video would rather be subtitled in, the
subtitle files beside it, found or added, and what its text files are read
as. Delay: how far the subtitles run behind the picture, with a slider for
each video (video_parameters_each.py).

A video with no subtitles of its own keeps its Track card: a file beside it
can be its subtitles. The Delay card is greyed out till one shows some, with
a line why.
"""

from dataclasses import dataclass, field

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QPushButton,
)

from gridplayer.dialogs.video_parameters_controls import (
    MIXED_TEXT,
    Card,
    card_headings,
    show_only,
)
from gridplayer.dialogs.video_parameters_each import EachRows
from gridplayer.dialogs.video_parameters_tracks import TrackPage
from gridplayer.dialogs.video_parameters_view import ChoiceBox
from gridplayer.params.settings_fields.choices import subtitle_encodings
from gridplayer.params.static import (
    MAX_SUBTITLE_DELAY_MS,
    MIN_SUBTITLE_DELAY_MS,
    SUBTITLE_DELAY_STEP_MS,
)
from gridplayer.utils.qt import translate
from gridplayer.widgets.combo_box import cap_popup_height


@dataclass
class SubtitlesPicked:
    """What the Subtitles tab shows of the videos picked."""

    # the videos picked: their ids, numbers on the map and names; and those
    # of them loaded, the rest of it for them alone
    videos: list[tuple[object, int, str]] = field(default_factory=list)
    loaded_videos: list[tuple[object, int, str]] = field(default_factory=list)
    # the ways the subtitles can be chosen, (key, name): one video's own;
    # with several, those meaning the same for each. And the one each takes
    tracks: list[tuple] = field(default_factory=list)
    track: list = field(default_factory=list)
    # one video of a site picked: whether the site translates its
    # subtitles, and the name of the language picked
    can_translate: bool = False
    translation_name: str | None = None
    # for each video loaded
    languages: list[str] = field(default_factory=list)
    # for each with a file of its own, beside which files are looked for
    detect: list[bool] = field(default_factory=list)
    # one video picked, a file of its own: a file can be added to it
    can_add_file: bool = False
    # some picked with a file of their own were given subtitle files
    can_remove_files: bool = False
    # what the text files are read as, of each with subtitles other than a
    # site's (whose are UTF-8)
    encodings: list[str] = field(default_factory=list)
    # the videos picked showing subtitles: as videos, and the delay of each
    delay_videos: list[tuple[object, int, str]] = field(default_factory=list)
    delay: list[int] = field(default_factory=list)


class SubtitlesPage(TrackPage):
    """The Subtitles tab's page: its cards, their labels in one column."""

    # one thing set for the videos picked: its name, and its value
    #   track: a choice's key; translation: None, the language asked;
    #   languages: the ids of the videos typed for, and the text;
    #   detect: a bool; add_file, remove_files: None;
    #   encoding: a character set's name, "" for the default;
    #   subtitle_delay_ms: milliseconds
    subtitles_set = pyqtSignal(str, object)

    DELAY_RANGES_MS = (2000, 10000, 60000, MAX_SUBTITLE_DELAY_MS)

    def __init__(self, each: EachRows, parent=None):
        super().__init__(each, parent)

        self._picked = SubtitlesPicked()

        self.track_card = self._track_card()
        self.delay_card = self._delay_card()
        self._root.addStretch(1)
        self._align_labels()

        self.show_picked(self._picked)

    def _track_card(self) -> Card:
        """The track, the site's translations, the languages to prefer, the
        files beside it, and what they are read as."""

        card_widget, card = self._card(card_headings()["subtitle_track"])

        self.track_box = ChoiceBox(
            translate("Video Parameters", "Subtitle track"),
            card_widget,
            is_cut_short=True,
        )
        self.track_box.chosen.connect(lambda key: self.subtitles_set.emit("track", key))
        self._label(card, 0, self.track_box.accessibleName(), self.track_box)
        card.addWidget(self.track_box, 0, 1, 1, 3)

        # a site translates into a hundred languages or more: picked in the
        # menu's dialog, where they are searched
        self.translation_button = QPushButton(card_widget)
        self.translation_button.setAccessibleName(
            #: the language a site's subtitles are machine translated into
            translate("Video Parameters", "Translate to")
        )
        self.translation_button.setToolTip(
            translate("Video Parameters", "Subtitles translated by the site")
        )
        self.translation_button.setAutoDefault(False)
        self.translation_button.clicked.connect(
            lambda: self.subtitles_set.emit("translation", None)
        )
        self.translation_label = self._label(
            card,
            1,
            self.translation_button.accessibleName(),
            self.translation_button,
        )
        card.addWidget(self.translation_button, 1, 1, 1, 3, Qt.AlignmentFlag.AlignLeft)

        self._files_rows(
            card,
            2,
            translate("Video Parameters", "Subtitle files"),
            {
                "languages": translate(
                    "Video Parameters",
                    "The languages to show first, as en, ja. Empty for none.",
                ),
                "detect": translate(
                    "Video Parameters", "Offer the subtitle files beside the video"
                ),
                "remove_files": translate(
                    "Video Parameters", "Show the videos' own subtitles only"
                ),
            },
        )

        self.encoding_box = ChoiceBox(
            #: the character set a subtitle text file is read as
            translate("Video Parameters", "Encoding"),
            card_widget,
            is_cut_short=True,
        )
        self.encoding_box.setToolTip(
            translate(
                "Video Parameters",
                "For a text file that isn't UTF-8. Loads the video again.",
            )
        )
        encodings = list(subtitle_encodings().items())
        self.encoding_box.set_choices(encodings)
        # a short list that scrolls, as the menu's dialog has it
        cap_popup_height(self.encoding_box, len(encodings))
        self.encoding_box.chosen.connect(
            lambda encoding: self.subtitles_set.emit("encoding", encoding)
        )
        self.encoding_label = self._label(
            card, 4, self.encoding_box.accessibleName(), self.encoding_box
        )
        card.addWidget(self.encoding_box, 4, 1, 1, 3)

        return card_widget

    def _delay_card(self) -> Card:
        """The delay's slider, its scale under it, and its panel under that.
        The box takes any delay."""

        # its one row's reset is its reset, as the Speed card's
        card_widget, card = self._card(card_headings()["subtitle_delay"])

        self._delay_rows(
            card,
            0,
            "subtitle_delay_ms",
            (MIN_SUBTITLE_DELAY_MS, MAX_SUBTITLE_DELAY_MS, SUBTITLE_DELAY_STEP_MS),
            translate("Video Parameters", "Above 0, the subtitles show later"),
        )
        self.no_subtitles_note = self._card_note(card_widget)

        return card_widget

    # what it shows -------------------------------------------------------

    def _send(self, name: str, value):
        self.subtitles_set.emit(name, value)

    def _show(self, picked: SubtitlesPicked):
        self._show_track(picked)
        self._show_delay_card(picked)

    def _show_track(self, picked: SubtitlesPicked):
        is_one = len(picked.videos) == 1

        self.track_card.setEnabled(bool(picked.loaded_videos))
        self.track_box.set_choices(picked.tracks)
        # blank for one whose track isn't listed yet: "mixed" only for several
        self.track_box.setPlaceholderText("" if is_one else MIXED_TEXT)
        self.track_box.set_values(picked.track)
        self.track_box.setEnabled(bool(picked.tracks))

        text = picked.translation_name or (
            #: a button, none picked yet: opens the list of languages to pick from
            translate("Video Parameters", "Choose...")
        )
        if self.translation_button.text() != text:
            self.translation_button.setText(text)
        show_only(
            {
                self.translation_label: picked.can_translate,
                self.translation_button: picked.can_translate,
            }
        )

        self._show_files(picked)

        # left out for a site's alone, as the menu does: its files are UTF-8
        has_encoding = bool(picked.encodings) or not picked.loaded_videos
        self.encoding_box.set_values(picked.encodings or [""])
        show_only({self.encoding_label: has_encoding, self.encoding_box: has_encoding})

    def _show_delay_card(self, picked: SubtitlesPicked):
        has_subtitles = bool(picked.delay_videos)

        self.delay_card.body.setEnabled(has_subtitles)
        # none loaded: the window says so
        self._show_note(
            self.no_subtitles_note,
            bool(picked.loaded_videos) and not has_subtitles,
            translate("Video Parameters", "This video has no subtitles.")
            if len(picked.loaded_videos) == 1
            else translate("Video Parameters", "These videos have no subtitles."),
        )

        self._show_delay(picked.delay_videos, picked.delay)
