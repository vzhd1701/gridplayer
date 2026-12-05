"""The Subtitles tab of the Video Parameters window: three cards, Track,
Delay and Look.

Track: the subtitles shown, as the menu picks them; with several videos
picked, only what means the same for each (off, the file's own, the
preferred languages). A site's video has a row for the languages the site
translates into. The languages a video would rather be subtitled in, the
subtitle files beside it, found or added, and what its text files are read
as. Delay: how far the subtitles run behind the picture, with a slider for
each video (video_parameters_each.py). Look: the size, the place and the
colour of each video's own, Settings' till changed (models/subtitle_look.py).

A video with no subtitles of its own keeps its Track card: a file beside it
can be its subtitles. The Delay and Look cards are greyed out till one shows
some, with a line why under Delay.
"""

from dataclasses import dataclass, field

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QPushButton,
)

from gridplayer.dialogs.video_parameters_controls import (
    MIXED_TEXT,
    Card,
    PictureSlider,
    PictureValueBox,
    card_headings,
    card_reset_button,
    show_only,
)
from gridplayer.dialogs.video_parameters_each import EachRows
from gridplayer.dialogs.video_parameters_tracks import TrackPage, each_videos
from gridplayer.dialogs.video_parameters_view import ChoiceBox
from gridplayer.models.subtitle_look import (
    MARGIN_MAX,
    MARGIN_MIN,
    SIZE_MAX,
    SIZE_MIN,
    SubtitleLook,
    look_from,
)
from gridplayer.params.settings_fields.choices import subtitle_encodings
from gridplayer.params.static import (
    MAX_SUBTITLE_DELAY_MS,
    MIN_SUBTITLE_DELAY_MS,
    SUBTITLE_DELAY_STEP_MS,
)
from gridplayer.params.subtitle_style import SUBTITLE_STYLE_DEFAULTS
from gridplayer.utils.qt import translate
from gridplayer.widgets.color_palette import QCompactColorPicker
from gridplayer.widgets.combo_box import cap_popup_height

# a step of the size's and the place's slider and box
LOOK_STEP = 5
# how far their sliders go: what is used, fine to set; the boxes take all
# Settings takes
SIZE_SLIDER = (50, 300)
MARGIN_SLIDER = (0, 200)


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
    # Settings' look; and of each showing subtitles its size, raise and
    # colour, Settings' where it has none of its own
    settings_look: SubtitleLook = field(
        default_factory=lambda: look_from(SUBTITLE_STYLE_DEFAULTS)
    )
    size: list[int] = field(default_factory=list)
    margin: list[int] = field(default_factory=list)
    color: list[str] = field(default_factory=list)
    # whether some of them have their own, by its name in SubtitleLook
    own_look: dict[str, bool] = field(default_factory=dict)


class SubtitlesPage(TrackPage):
    """The Subtitles tab's page: its cards, their labels in one column."""

    # one thing set for the videos picked: its name, and its value
    #   track: a choice's key; translation: None, the language asked;
    #   languages: the ids of the videos typed for, and the text;
    #   detect: a bool; add_file, remove_files: None;
    #   encoding: a character set's name, "" for the default;
    #   subtitle_delay_ms: milliseconds; subtitle_size: percent;
    #   subtitle_margin: pixels; subtitle_color: "#rrggbb", None for Settings'
    subtitles_set = pyqtSignal(str, object)

    DELAY_RANGES_MS = (2000, 10000, 60000, MAX_SUBTITLE_DELAY_MS)

    def __init__(self, each: EachRows, parent=None):
        super().__init__(each, parent)

        self._picked = SubtitlesPicked()

        self.track_card = self._track_card()
        self.delay_card = self._delay_card()
        self.look_card = self._look_card()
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

    def _look_card(self) -> Card:
        """The size with a slider for each video, the place, the colour:
        each with its reset back to Settings', as the card's is for all."""

        card_widget, card = self._card(
            card_headings()["subtitle_look"],
            "subtitle_look",
            translate("Video Parameters", "As in Settings"),
        )
        size_title = translate("Video Parameters", "Size")
        self.size_slider, self.size_box, self.size_reset = self._look_row(
            card,
            0,
            "size",
            size_title,
            (SIZE_SLIDER, SIZE_MIN, SIZE_MAX),
            "%",
            translate("Video Parameters", "Of the usual size, which follows the video"),
        )
        panel = self.each.add(
            card,
            0,
            "subtitle_size",
            size_title,
            self._picked.settings_look.size,
            "%",
            is_signed=False,
            step=LOOK_STEP,
        )
        panel.set_slider_range(SIZE_SLIDER)

        self.margin_slider, self.margin_box, self.margin_reset = self._look_row(
            card,
            2,
            "margin",
            #: where a video's subtitles are: how far up from the bottom
            translate("Video Parameters", "Position"),
            (MARGIN_SLIDER, MARGIN_MIN, MARGIN_MAX),
            #: "px" is short for pixels, after a number
            " " + translate("Video Parameters", "px"),
            translate(
                "Video Parameters", "How far up from the bottom, in the video's pixels"
            ),
        )

        self.color_picker = QCompactColorPicker(card_widget)
        self.color_picker.setAccessibleName(translate("Video Parameters", "Color"))
        self.color_picker.color_changed.connect(self._on_color)
        self.color_reset = card_reset_button(
            card_widget,
            translate("Video Parameters", "Reset"),
            lambda: self.subtitles_set.emit("subtitle_color", None),
        )
        self._label(card, 3, self.color_picker.accessibleName(), self.color_picker)
        card.addWidget(self.color_picker, 3, 1, Qt.AlignmentFlag.AlignLeft)
        card.addWidget(self.color_reset, 3, 3)

        return card_widget

    def _look_row(
        self,
        card,
        row: int,
        name: str,
        title: str,
        limits: tuple[tuple[int, int], int, int],
        unit: str,
        tip: str,
    ) -> tuple[PictureSlider, PictureValueBox, object]:
        """One of the look's numbers: its slider, its box and its reset to
        Settings'. limits: the slider's range, the box's least and most."""

        card_widget = card.parentWidget()
        slider_range, minimum, maximum = limits
        default = getattr(self._picked.settings_look, name)

        slider = PictureSlider(
            title, card_widget, *slider_range, default, step=LOOK_STEP
        )
        box = PictureValueBox(
            title, card_widget, minimum, maximum, unit=unit, is_signed=False
        )
        box.setSingleStep(LOOK_STEP)
        box.setToolTip(tip)
        reset = self._number_row(
            card,
            row,
            f"subtitle_{name}",
            title,
            slider,
            box,
            lambda: getattr(self._picked.settings_look, name),
        )
        card.addWidget(slider, row, 1)

        return slider, box, reset

    def _on_color(self):
        color = self.color_picker.color.name(QColor.NameFormat.HexRgb)
        self.subtitles_set.emit("subtitle_color", color)

    # what it shows -------------------------------------------------------

    def _send(self, name: str, value):
        self.subtitles_set.emit(name, value)

    def _show(self, picked: SubtitlesPicked):
        self._show_track(picked)
        self._show_delay_card(picked)
        self._show_look(picked)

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

    def _show_look(self, picked: SubtitlesPicked):
        """Greyed out as the delay is, with none showing subtitles: with
        none, Settings' look."""

        settings = picked.settings_look
        own = picked.own_look

        self.look_card.body.setEnabled(bool(picked.delay_videos))

        for name, slider, box, reset, values in (
            ("size", self.size_slider, self.size_box, self.size_reset, picked.size),
            (
                "margin",
                self.margin_slider,
                self.margin_box,
                self.margin_reset,
                picked.margin,
            ),
        ):
            default = getattr(settings, name)
            shown = values or [default]
            slider.set_default(default)
            slider.set_values(shown)
            box.set_values(shown)
            reset.setEnabled(own.get(name, False))

        panel = self.each.panels["subtitle_size"]
        panel.set_default(settings.size)
        self.each.show_videos(
            "subtitle_size",
            each_videos(picked.delay_videos, picked.size, SIZE_MIN, SIZE_MAX),
        )

        colors = picked.color or [settings.color]
        is_mixed = len(set(colors)) > 1
        if self.color_picker.color != QColor(colors[0]) or not is_mixed:
            self.color_picker.blockSignals(True)
            self.color_picker.color = QColor(colors[0]).getRgb()[:3]
            self.color_picker.blockSignals(False)
        self.color_picker.set_text_instead(MIXED_TEXT if is_mixed else None)
        self.color_reset.setEnabled(own.get("color", False))
