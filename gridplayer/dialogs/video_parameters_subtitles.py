"""The Subtitles tab of the Video Parameters window: four cards, Track,
Delay, Look and Effects.

Track: the subtitles shown, as the menu picks them; with several videos
picked, only what means the same for each (off, the file's own, the
preferred languages). A site's video has a row for the languages the site
translates into. The languages a video would rather be subtitled in, the
subtitle files beside it, found or added, and what its text files are read
as. Delay: how far the subtitles run behind the picture, with a slider for
each video (video_parameters_each.py). Look: the size, the place, the
colour, the font and the weight; Effects: the outline, the shadow and the
box. Each video's own, a new video's as New Videos has it
(models/subtitle_style.py).

A video with no subtitles of its own keeps its Track card: a file beside it
can be its subtitles. The other cards are greyed out till one shows some,
with a line why under Delay.
"""

from dataclasses import dataclass, field
from typing import Any

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QGridLayout, QHBoxLayout, QPushButton, QToolButton, QWidget

from gridplayer.dialogs.video_parameters_controls import (
    MIXED_TEXT,
    Card,
    CheckBox,
    PictureSlider,
    PictureValueBox,
    card_headings,
    card_reset_button,
    show_check,
    show_only,
    take_check,
)
from gridplayer.dialogs.video_parameters_each import EachRows
from gridplayer.dialogs.video_parameters_tracks import TrackPage, each_videos
from gridplayer.dialogs.video_parameters_view import ChoiceBox, Choices
from gridplayer.models.subtitle_style import (
    MARGIN_MAX,
    MARGIN_MIN,
    SIZE_MAX,
    SIZE_MIN,
    SubtitleStyle,
)
from gridplayer.params.settings_fields.choices import (
    font_families,
    subtitle_encodings,
    subtitle_outlines,
)
from gridplayer.params.static import (
    MAX_SUBTITLE_DELAY_MS,
    MIN_SUBTITLE_DELAY_MS,
    SUBTITLE_DELAY_STEP_MS,
    SubtitleOutline,
)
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
    tracks: list[tuple[object, str]] = field(default_factory=list)
    track: list[object] = field(default_factory=list)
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
    # the style of each showing subtitles; a new video's; and the names of
    # what some of them have other than that
    styles: list[SubtitleStyle] = field(default_factory=list)
    new_style: SubtitleStyle = field(default_factory=SubtitleStyle)
    changed: frozenset[str] = frozenset()

    def style_values(self, name: str) -> list[Any]:
        """One of the style's, of each showing subtitles; a new video's
        with none."""

        return [getattr(style, name) for style in self.styles] or [
            getattr(self.new_style, name)
        ]


class SubtitlesPage(TrackPage[SubtitlesPicked]):
    """The Subtitles tab's page: its cards, their labels in one column."""

    # one thing set for the videos picked: its name, and its value
    #   track: a choice's key; translation: None, the language asked;
    #   languages: the ids of the videos typed for, and the text;
    #   detect: a bool; add_file, remove_files: None;
    #   encoding: a character set's name, "" for the default;
    #   subtitle_delay_ms: milliseconds; subtitle_size: percent;
    #   subtitle_margin: pixels; subtitle_font: a family, "" for the
    #   player's own pick; subtitle_outline: a SubtitleOutline; the colours
    #   "#rrggbb"; bold, shadow and background a bool;
    #   style: several of these, {"subtitle_<name>": value}, as a reset sets
    #   them
    subtitles_set = pyqtSignal(str, object)

    DELAY_RANGES_MS = (2000, 10000, 60000, MAX_SUBTITLE_DELAY_MS)

    def __init__(self, each: EachRows, parent: QWidget | None = None) -> None:
        super().__init__(each, parent)

        self._picked = SubtitlesPicked()

        self.track_card = self._track_card()
        self.delay_card = self._delay_card()
        self.look_card = self._look_card()
        self.effects_card = self._effects_card()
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
        """The size with a slider for each video, the place, the colour,
        the font, bold: each with its reset back to a new video's, as the
        card's is for all."""

        card_widget, card = self._card(
            card_headings()["subtitle_look"],
            "subtitle_look",
            translate("Video Parameters", "Reset the look"),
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
            self._picked.new_style.size,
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

        self.color_picker = self._color_picker(
            card_widget, "subtitle_color", translate("Video Parameters", "Color")
        )
        self.color_reset = self._reset(card_widget, "color")
        self._label(card, 3, self.color_picker.accessibleName(), self.color_picker)
        card.addWidget(self.color_picker, 3, 1, Qt.AlignmentFlag.AlignLeft)
        card.addWidget(self.color_reset, 3, 3)

        # a script the usual font hasn't got: a font of the video's own
        self.font_box = ChoiceBox(
            translate("Video Parameters", "Font"), card_widget, is_cut_short=True
        )
        self._fonts = list(font_families().items())
        self._listed_fonts = {key for key, _text in self._fonts}
        # those shown that this machine hasn't got, listed after its own
        self._missing_fonts: tuple[str, ...] = ()
        self.font_box.set_choices(self._fonts)
        cap_popup_height(self.font_box, len(self._fonts))
        self.font_box.chosen.connect(
            lambda font: self.subtitles_set.emit("subtitle_font", font)
        )
        self.font_reset = self._reset(card_widget, "font")
        self._label(card, 4, self.font_box.accessibleName(), self.font_box)
        card.addWidget(self.font_box, 4, 1, 1, 2)
        card.addWidget(self.font_reset, 4, 3)

        self.bold_check = self._check(card_widget, "subtitle_bold")
        self.bold_reset = self._reset(card_widget, "bold")
        self._label(card, 5, translate("Video Parameters", "Bold"), self.bold_check)
        card.addWidget(self.bold_check, 5, 1, Qt.AlignmentFlag.AlignLeft)
        card.addWidget(self.bold_reset, 5, 3)

        return card_widget

    def _effects_card(self) -> Card:
        """The outline and its colour; the shadow, the box, each switched
        on or off with its colour beside: each row with its reset back to
        a new video's, as the card's is for all."""

        card_widget, card = self._card(
            card_headings()["subtitle_effects"],
            "subtitle_effects",
            translate("Video Parameters", "Reset the effects"),
        )

        outline_title = translate("Video Parameters", "Outline")
        self.outline_choices = Choices(
            outline_title, list(subtitle_outlines().items()), card_widget
        )
        self.outline_choices.chosen.connect(
            lambda outline: self.subtitles_set.emit("subtitle_outline", outline)
        )
        self.outline_reset = self._reset(card_widget, "outline")
        self._label(card, 0, outline_title, self.outline_choices)
        card.addWidget(self.outline_choices, 0, 1, 1, 2, Qt.AlignmentFlag.AlignLeft)
        card.addWidget(self.outline_reset, 0, 3)

        self.outline_color_picker = self._color_picker(
            card_widget,
            "subtitle_outline_color",
            translate("Video Parameters", "Outline color"),
        )
        self.outline_color_reset = self._reset(card_widget, "outline_color")
        card.addWidget(self.outline_color_picker, 1, 1, Qt.AlignmentFlag.AlignLeft)
        card.addWidget(self.outline_color_reset, 1, 3)

        self.shadow_check, self.shadow_color_picker, self.shadow_reset = (
            self._switch_row(
                card,
                2,
                "shadow",
                translate("Video Parameters", "Shadow"),
                translate("Video Parameters", "Shadow color"),
            )
        )
        (
            self.background_check,
            self.background_color_picker,
            self.background_reset,
        ) = self._switch_row(
            card,
            3,
            "background",
            translate("Video Parameters", "Background box"),
            translate("Video Parameters", "Background color"),
        )
        self.background_check.setToolTip(
            translate(
                "Video Parameters", "Text on a solid box, readable over any picture"
            )
        )

        return card_widget

    def _switch_row(
        self, card: QGridLayout, row: int, name: str, title: str, color_title: str
    ) -> tuple[CheckBox, QCompactColorPicker, QToolButton]:
        """A switch and its colour beside it, one reset for both."""

        card_widget = card.parentWidget()
        check = self._check(card_widget, f"subtitle_{name}")
        picker = self._color_picker(card_widget, f"subtitle_{name}_color", color_title)

        reset_button = self._reset(card_widget, name, f"{name}_color")

        self._label(card, row, title, check)
        line = QHBoxLayout()
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(check)
        line.addWidget(picker)
        line.addStretch(1)
        card.addLayout(line, row, 1, 1, 2)
        card.addWidget(reset_button, row, 3)

        return check, picker, reset_button

    def _check(self, parent: QWidget | None, name: str) -> CheckBox:
        check = CheckBox(parent=parent)
        check.clicked.connect(lambda: self.subtitles_set.emit(name, take_check(check)))
        return check

    def _color_picker(
        self, parent: QWidget | None, name: str, title: str
    ) -> QCompactColorPicker:
        picker = QCompactColorPicker(parent)
        picker.setAccessibleName(title)
        picker.color_changed.connect(
            lambda: self.subtitles_set.emit(
                name, picker.color.name(QColor.NameFormat.HexRgb)
            )
        )
        return picker

    def _reset(self, parent: QWidget | None, *names: str) -> QToolButton:
        """A row's reset, back to a new video's: of the style, by name."""

        def reset() -> None:
            new = self._picked.new_style
            self.subtitles_set.emit(
                "style", {f"subtitle_{name}": getattr(new, name) for name in names}
            )

        return card_reset_button(parent, translate("Video Parameters", "Reset"), reset)

    def _look_row(
        self,
        card: QGridLayout,
        row: int,
        name: str,
        title: str,
        limits: tuple[tuple[int, int], int, int],
        unit: str,
        tip: str,
    ) -> tuple[PictureSlider, PictureValueBox, QToolButton]:
        """One of the look's numbers: its slider, its box and its reset to
        a new video's. limits: the slider's range, the box's least and
        most."""

        card_widget = card.parentWidget()
        slider_range, minimum, maximum = limits
        default = getattr(self._picked.new_style, name)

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
            lambda: getattr(self._picked.new_style, name),
        )
        card.addWidget(slider, row, 1)

        return slider, box, reset

    # what it shows -------------------------------------------------------

    def _send(self, name: str, value: object) -> None:
        self.subtitles_set.emit(name, value)

    def _show(self, picked: SubtitlesPicked) -> None:
        self._show_track(picked)
        self._show_delay_card(picked)
        self._show_look(picked)
        self._show_effects(picked)

    def _show_track(self, picked: SubtitlesPicked) -> None:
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

    def _show_delay_card(self, picked: SubtitlesPicked) -> None:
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

    def _show_look(self, picked: SubtitlesPicked) -> None:
        """Greyed out as the delay is, with none showing subtitles: with
        none, a new video's look."""

        new = picked.new_style
        changed = picked.changed

        self.look_card.body.setEnabled(bool(picked.delay_videos))

        for name, slider, box, reset in (
            ("size", self.size_slider, self.size_box, self.size_reset),
            ("margin", self.margin_slider, self.margin_box, self.margin_reset),
        ):
            default = getattr(new, name)
            shown = picked.style_values(name)
            slider.set_default(default)
            slider.set_values(shown)
            box.set_values(shown)
            reset.setEnabled(name in changed)

        panel = self.each.panels["subtitle_size"]
        panel.set_default(new.size)
        self.each.show_videos(
            "subtitle_size",
            each_videos(
                picked.delay_videos,
                [style.size for style in picked.styles],
                SIZE_MIN,
                SIZE_MAX,
            ),
        )

        _show_color(self.color_picker, picked.style_values("color"))
        self.color_reset.setEnabled("color" in changed)

        fonts = picked.style_values("font")
        # one this machine hasn't got (a playlist made elsewhere) as itself,
        # not as several different
        missing = tuple(sorted(set(fonts) - self._listed_fonts))
        if missing != self._missing_fonts:
            self._missing_fonts = missing
            self.font_box.set_choices([*self._fonts, *((f, f) for f in missing)])
        self.font_box.set_values(fonts)
        self.font_reset.setEnabled("font" in changed)

        show_check(self.bold_check, picked.style_values("bold"))
        self.bold_reset.setEnabled("bold" in changed)

    def _show_effects(self, picked: SubtitlesPicked) -> None:
        """A colour greyed out where none of them draws what it is of."""

        changed = picked.changed

        self.effects_card.body.setEnabled(bool(picked.delay_videos))

        outlines = picked.style_values("outline")
        self.outline_choices.set_values(outlines)
        self.outline_reset.setEnabled("outline" in changed)
        _show_color(self.outline_color_picker, picked.style_values("outline_color"))
        self.outline_color_picker.setEnabled(
            any(outline != SubtitleOutline.NONE for outline in outlines)
        )
        self.outline_color_reset.setEnabled("outline_color" in changed)

        for name, check, picker, reset in (
            (
                "shadow",
                self.shadow_check,
                self.shadow_color_picker,
                self.shadow_reset,
            ),
            (
                "background",
                self.background_check,
                self.background_color_picker,
                self.background_reset,
            ),
        ):
            values = picked.style_values(name)
            show_check(check, values)
            _show_color(picker, picked.style_values(f"{name}_color"))
            picker.setEnabled(any(values))
            reset.setEnabled(not changed.isdisjoint({name, f"{name}_color"}))


def _show_color(picker: QCompactColorPicker, colors: list[str]) -> None:
    """The colour of the videos picked: "mixed" where they differ."""

    is_mixed = len(set(colors)) > 1
    if picker.color != QColor(colors[0]) or not is_mixed:
        picker.blockSignals(True)
        picker.color = QColor(colors[0]).getRgb()[:3]
        picker.blockSignals(False)
    picker.set_text_instead(MIXED_TEXT if is_mixed else None)
