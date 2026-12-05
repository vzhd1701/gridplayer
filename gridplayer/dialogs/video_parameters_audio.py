"""The Audio tab of the Video Parameters window: two cards, Track and Sound.

Track: the audio track, as the menu picks it, with one video picked (each
has tracks of its own); the languages a video would rather be heard in, and
the audio files beside it, found or added. Sound: the volume with its mute,
the delay, the mode and the device, for the videos picked; the volume and
the delay with a slider for each video (video_parameters_each.py).

A video with no sound of its own keeps its Track card: a file beside it can
be its sound. The Sound card is greyed out till one plays, with a line why.
"""

from dataclasses import dataclass, field

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QToolButton,
    QWidget,
)

from gridplayer.dialogs.video_parameters_controls import (
    MIXED_TEXT,
    Card,
    CardsPage,
    CheckBox,
    MuteButton,
    PictureSlider,
    PictureValueBox,
    card_headings,
    card_reset_button,
    show_check,
    show_only,
    take_check,
)
from gridplayer.dialogs.video_parameters_each import EachRows, EachVideo
from gridplayer.dialogs.video_parameters_view import ChoiceBox
from gridplayer.params.settings_fields.choices import audio_modes
from gridplayer.params.static import (
    AUDIO_DELAY_STEP_MS,
    MAX_AUDIO_DELAY_MS,
    MIN_AUDIO_DELAY_MS,
    AudioChannelMode,
)
from gridplayer.params.theme import set_secondary
from gridplayer.utils.qt import translate
from gridplayer.widgets.video_block_picture import signed

# how far the delay's slider goes, each way: the first that holds the
# delays of the videos picked, fine at first. A box takes any delay
DELAY_RANGES_MS = (2000, 10000, MAX_AUDIO_DELAY_MS)
VOLUME_MAX = 100
VOLUME_STEP = 5


@dataclass
class AudioPicked:
    """What the Audio tab shows of the videos picked."""

    # the videos picked: their ids, numbers on the map and names; and those
    # of them loaded, the rest of it for them alone
    videos: list[tuple[object, int, str]] = field(default_factory=list)
    loaded_videos: list[tuple[object, int, str]] = field(default_factory=list)
    # one video picked: the ways its sound can be chosen, (key, name), and
    # the one taken; none with several
    tracks: list[tuple] = field(default_factory=list)
    track: object = None
    # for each video loaded
    languages: list[str] = field(default_factory=list)
    # for each with a file of its own, beside which files are looked for
    detect: list[bool] = field(default_factory=list)
    # one video picked, a file of its own: a file can be added to it
    can_add_file: bool = False
    # some picked with a file of their own were given audio files
    can_remove_files: bool = False
    # the videos picked with sound: as videos, and theirs for each
    sound_videos: list[tuple[object, int, str]] = field(default_factory=list)
    volume: list[int] = field(default_factory=list)
    muted: list[bool] = field(default_factory=list)
    delay: list[int] = field(default_factory=list)
    mode: list[AudioChannelMode] = field(default_factory=list)
    # the ways out of the machine, (key, name), and the one each takes
    devices: list[tuple] = field(default_factory=list)
    device: list = field(default_factory=list)
    # what a reset puts them back to: a new video's
    default_volume: int = VOLUME_MAX


class AudioPage(CardsPage):
    """The Audio tab's page: its cards, their labels in one column."""

    # one thing set for the videos picked: its name, and its value
    #   track, device: a choice's key; detect: a bool;
    #   languages: the ids of the videos typed for, and the text;
    #   add_file, remove_files: None; volume: percent; is_muted: a bool;
    #   audio_delay_ms: milliseconds; audio_channel_mode: an AudioChannelMode
    audio_set = pyqtSignal(str, object)

    def __init__(self, each: EachRows, parent=None):
        super().__init__(each, parent)

        # what was shown last: what the volume's reset puts back
        self._picked = AudioPicked()

        self.track_card = self._track_card()
        self.sound_card = self._sound_card()
        self._root.addStretch(1)
        self._align_labels()

        self.show_picked(self._picked)

    def _track_card(self) -> Card:
        """The track, the languages to prefer, and the files beside it."""

        card_widget, card = self._card(card_headings()["track"])

        self.track_box = ChoiceBox(
            translate("Video Parameters", "Audio track"),
            card_widget,
            is_cut_short=True,
        )
        self.track_box.chosen.connect(lambda key: self.audio_set.emit("track", key))
        self._label(card, 0, self.track_box.accessibleName(), self.track_box)
        card.addWidget(self.track_box, 0, 1, 1, 3)

        self.track_note = QLabel(
            translate("Video Parameters", "Pick one video to choose its track."),
            card_widget,
        )
        self.track_note.setWordWrap(True)
        set_secondary(self.track_note)
        card.addWidget(self.track_note, 1, 1, 1, 3)

        self.languages_box = QLineEdit(card_widget)
        self.languages_box.setAccessibleName(translate("Video Parameters", "Languages"))
        self.languages_box.setToolTip(
            translate(
                "Video Parameters",
                "The languages to play first, as en, ja. Empty for any.",
            )
        )
        self.languages_box.editingFinished.connect(self._on_languages)
        self._label(card, 2, self.languages_box.accessibleName(), self.languages_box)
        card.addWidget(self.languages_box, 2, 1, 1, 3)

        self.detect_check = CheckBox(
            #: a switch: offers the audio files named after the video, beside it
            translate("Video Parameters", "Detect"),
            card_widget,
        )
        self.detect_check.setToolTip(
            translate("Video Parameters", "Offer the audio files beside the video")
        )
        self.detect_check.clicked.connect(
            lambda: self.audio_set.emit("detect", take_check(self.detect_check))
        )

        self.add_file_button = QPushButton(
            translate("Video Parameters", "Add File..."), card_widget
        )
        self.add_file_button.setAutoDefault(False)
        self.add_file_button.clicked.connect(
            lambda: self.audio_set.emit("add_file", None)
        )

        self.remove_files_button = QPushButton(
            #: a button: the audio files added to the videos picked taken off
            translate("Video Parameters", "Remove Files"),
            card_widget,
        )
        self.remove_files_button.setToolTip(
            translate("Video Parameters", "Play the videos with their own sound")
        )
        self.remove_files_button.setAutoDefault(False)
        self.remove_files_button.clicked.connect(
            lambda: self.audio_set.emit("remove_files", None)
        )

        files = QHBoxLayout()
        files.setSpacing(12)
        files.addWidget(self.detect_check)
        files.addWidget(self.add_file_button)
        files.addWidget(self.remove_files_button)
        files.addStretch(1)

        self._label(
            card, 3, translate("Video Parameters", "Audio files"), self.detect_check
        )
        card.addLayout(files, 3, 1, 1, 3)

        return card_widget

    def _sound_card(self) -> Card:
        """The volume and its mute, the delay, the mode and the device."""

        card_widget, card = self._card(
            card_headings()["sound"],
            "sound",
            translate("Video Parameters", "Reset the sound"),
        )

        self._volume_rows(card_widget, card)
        self._delay_rows(card_widget, card)

        # one column of boxes, as wide as the widest
        boxes = (self.volume_box, self.delay_box)
        width = max(box.width() for box in boxes)
        for box in boxes:
            box.setFixedWidth(width)

        self.mode_box = ChoiceBox(
            #: how the sound's channels are played: Stereo, Mono, Left...
            translate("Video Parameters", "Mode", "audio channels"),
            card_widget,
        )
        self.mode_box.set_choices(list(audio_modes().items()))
        self.mode_box.chosen.connect(
            lambda mode: self.audio_set.emit("audio_channel_mode", mode)
        )
        self._label(card, 5, self.mode_box.accessibleName(), self.mode_box)
        card.addWidget(self.mode_box, 5, 1, 1, 3, Qt.AlignmentFlag.AlignLeft)

        self.device_box = ChoiceBox(
            #: where a video's sound goes out: speakers, headphones...
            translate("Video Parameters", "Device"),
            card_widget,
            is_cut_short=True,
        )
        self.device_box.chosen.connect(lambda key: self.audio_set.emit("device", key))
        self._label(card, 6, self.device_box.accessibleName(), self.device_box)
        card.addWidget(self.device_box, 6, 1, 1, 3)

        # under the rows greyed out, itself not
        self.no_sound_note = QLabel(card_widget)
        self.no_sound_note.setWordWrap(True)
        set_secondary(self.no_sound_note)
        card_widget.layout().addWidget(self.no_sound_note)

        return card_widget

    def _number_row(
        self,
        card: QGridLayout,
        row: int,
        name: str,
        title: str,
        slider: PictureSlider,
        box: PictureValueBox,
        reset_to,
    ) -> QToolButton:
        """Its label, a slider and a box that follow each other, and a reset
        to what reset_to() gives; the box and the reset in their columns,
        the slider left to place."""

        reset = card_reset_button(
            card.parentWidget(),
            translate("Video Parameters", "Reset"),
            lambda: self._take(slider, box, name, reset_to()),
        )
        slider.value_changed.connect(lambda v: self._take(slider, box, name, v))
        box.valueChanged.connect(lambda v: self._take(slider, box, name, v))

        self._label(card, row, title, slider)
        card.addWidget(box, row, 2)
        card.addWidget(reset, row, 3)

        return reset

    def _volume_rows(self, card_widget: QWidget, card: QGridLayout):
        """The mute button before the volume's slider, its panel under it."""

        title = translate("Video Parameters", "Volume")

        self.mute_button = MuteButton(
            translate("Video Parameters", "Mute"), card_widget
        )
        self.mute_button.muted_set.connect(
            lambda muted: self.audio_set.emit("is_muted", muted)
        )

        self.volume_slider = PictureSlider(
            title, card_widget, 0, VOLUME_MAX, VOLUME_MAX, step=VOLUME_STEP
        )
        self.volume_box = PictureValueBox(
            title, card_widget, 0, VOLUME_MAX, unit="%", is_signed=False
        )
        self.volume_box.setSingleStep(VOLUME_STEP)
        self.volume_reset = self._number_row(
            card,
            0,
            "volume",
            title,
            self.volume_slider,
            self.volume_box,
            lambda: self._picked.default_volume,
        )

        volume = QHBoxLayout()
        volume.setSpacing(6)
        volume.addWidget(self.mute_button)
        volume.addWidget(self.volume_slider, 1)
        card.addLayout(volume, 0, 1)

        self.each.add(
            card,
            0,
            "volume",
            title,
            VOLUME_MAX,
            "%",
            is_signed=False,
            toggle="is_muted",
            step=VOLUME_STEP,
        )

    def _delay_rows(self, card_widget: QWidget, card: QGridLayout):
        """The delay's slider, its scale under it, and its panel under
        that. The box takes any delay."""

        #: how far a video's sound runs behind its picture
        title = translate("Video Parameters", "Delay")
        #: "ms" is short for milliseconds, after a number
        unit = " " + translate("Video Parameters", "ms")

        self.delay_slider = PictureSlider(
            title,
            card_widget,
            -DELAY_RANGES_MS[0],
            DELAY_RANGES_MS[0],
            step=AUDIO_DELAY_STEP_MS,
        )
        self.delay_box = PictureValueBox(
            title, card_widget, MIN_AUDIO_DELAY_MS, MAX_AUDIO_DELAY_MS, unit=unit
        )
        self.delay_box.setSingleStep(AUDIO_DELAY_STEP_MS)
        self.delay_box.setToolTip(
            translate("Video Parameters", "Above 0, the sound plays later")
        )
        self.delay_reset = self._number_row(
            card,
            2,
            "audio_delay_ms",
            title,
            self.delay_slider,
            self.delay_box,
            lambda: 0,
        )

        card.addWidget(self.delay_slider, 2, 1)
        self.delay_scale = _DelayScale(card_widget)
        card.addWidget(self.delay_scale, 3, 1)

        self.each.add(
            card,
            2,
            "audio_delay_ms",
            title,
            0,
            unit,
            step=AUDIO_DELAY_STEP_MS,
            panel_row=4,
        )

    # what it shows -------------------------------------------------------

    def show_picked(self, picked: AudioPicked):
        """Its card's reset is the window's to enable, as the others'.
        Languages typed and not yet taken go to the videos they were typed
        for, others picked meanwhile: the map takes no focus from the box."""

        ids = [video_id for video_id, _number, _name in picked.videos]
        typed = None
        if self.languages_box.isModified() and ids != self._picked_ids():
            typed = self._take_languages()

        self._picked = picked
        self._show_track(picked)
        self._show_sound(picked)

        if typed is not None:
            self.audio_set.emit("languages", typed)

    def _picked_ids(self) -> list:
        return [video_id for video_id, _number, _name in self._picked.videos]

    def _show_track(self, picked: AudioPicked):
        is_one = len(picked.videos) == 1

        self.track_card.setEnabled(bool(picked.loaded_videos))
        self.track_box.set_choices(picked.tracks)
        # blank for one whose track isn't listed yet: "mixed" only for several
        self.track_box.setPlaceholderText("" if is_one else MIXED_TEXT)
        self.track_box.set_values([picked.track] if is_one else [])
        self.track_box.setEnabled(bool(picked.tracks))
        show_only({self.track_note: len(picked.videos) > 1})

        languages = self.languages_box
        is_typing = languages.hasFocus() and languages.isModified()
        if not is_typing:
            is_mixed = len(set(picked.languages)) > 1
            text = "" if is_mixed or not picked.languages else picked.languages[0]
            if languages.text() != text:
                languages.setText(text)
            languages.setPlaceholderText(
                MIXED_TEXT
                if is_mixed
                #: an example of the languages to type: their codes, kept as they are
                else translate("Video Parameters", "en, ja")
            )

        show_check(self.detect_check, picked.detect)
        self.detect_check.setEnabled(bool(picked.detect))
        self.add_file_button.setEnabled(picked.can_add_file)
        if picked.can_add_file or not picked.loaded_videos:
            tip = ""
        elif is_one:
            tip = translate("Video Parameters", "Only for a file on this computer")
        else:
            tip = translate("Video Parameters", "Pick one video to add a file")
        self.add_file_button.setToolTip(tip)
        # as the menu's Remove External Audio: only where there are some
        show_only({self.remove_files_button: picked.can_remove_files})

    def _show_sound(self, picked: AudioPicked):
        has_sound = bool(picked.sound_videos)

        self.sound_card.body.setEnabled(has_sound)
        # none loaded: the window says so
        is_silent = bool(picked.loaded_videos) and not has_sound
        if is_silent:
            self.no_sound_note.setText(
                translate("Video Parameters", "This video has no sound.")
                if len(picked.loaded_videos) == 1
                else translate("Video Parameters", "These videos have no sound.")
            )
        show_only({self.no_sound_note: is_silent})

        self.volume_slider.set_default(picked.default_volume)
        self.each.panels["volume"].set_default(picked.default_volume)

        # with none, greyed out as a new video's
        volumes = picked.volume or [picked.default_volume]
        delays = picked.delay or [0]

        self.mute_button.set_values(picked.muted)
        self.volume_slider.set_values(volumes)
        self.volume_box.set_values(volumes)
        self.volume_slider.set_dimmed(bool(picked.muted) and all(picked.muted))
        self.volume_reset.setEnabled(
            any(volume != picked.default_volume for volume in picked.volume)
        )

        self._fit_delay_range(delays)
        self.delay_slider.set_values(delays)
        self.delay_box.set_values(delays)
        self.delay_reset.setEnabled(any(picked.delay))

        self.mode_box.set_values(picked.mode or [AudioChannelMode.UNSET])
        self.device_box.set_choices(picked.devices)
        self.device_box.set_values(picked.device)
        self.device_box.setEnabled(bool(picked.devices))

        self.each.show_videos(
            "volume",
            _each_videos(
                picked.sound_videos, picked.volume, 0, VOLUME_MAX, picked.muted
            ),
        )
        self.each.show_videos(
            "audio_delay_ms",
            _each_videos(
                picked.sound_videos,
                picked.delay,
                MIN_AUDIO_DELAY_MS,
                MAX_AUDIO_DELAY_MS,
            ),
        )

    def _fit_delay_range(self, delays: list[int]):
        """The slider's and the panel's sliders' range, wide enough for the
        delays shown: not while one is held."""

        if self.delay_slider.is_pressed:
            return

        far = max(map(abs, delays), default=0)
        reach = next((ms for ms in DELAY_RANGES_MS if far <= ms), DELAY_RANGES_MS[-1])

        self.delay_slider.set_range(-reach, reach)
        self.delay_scale.set_reach(reach)
        self.each.panels["audio_delay_ms"].set_slider_range((-reach, reach))

    # what it does --------------------------------------------------------

    def _take(self, slider: PictureSlider, box: PictureValueBox, name: str, value: int):
        """Set by its slider, its box or its reset: the others follow."""

        slider.set_values([value])
        box.set_values([value])
        self.audio_set.emit(name, value)

    def _on_languages(self):
        if self.languages_box.isModified():
            self.audio_set.emit("languages", self._take_languages())

    def _take_languages(self) -> tuple[list, str]:
        """The videos picked and the languages typed for them, taken."""

        box = self.languages_box
        box.setModified(False)
        return self._picked_ids(), box.text().strip()


def _each_videos(
    videos: list[tuple], values: list[int], minimum: int, maximum: int, muted=None
) -> list[EachVideo]:
    """The panel's rows: the videos with sound, each with its value."""

    muted = muted or [None] * len(values)
    return [
        EachVideo(*video, value, minimum, maximum, is_muted=is_muted)
        for video, value, is_muted in zip(videos, values, muted, strict=True)
    ]


class _DelayScale(QWidget):
    """Under the delay's slider: its ends and its middle."""

    def __init__(self, parent=None):
        super().__init__(parent)

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)

        self._ends = []
        for alignment in (
            Qt.AlignmentFlag.AlignLeft,
            Qt.AlignmentFlag.AlignHCenter,
            Qt.AlignmentFlag.AlignRight,
        ):
            label = QLabel("0", self)
            font = QFont(label.font())
            font.setPointSizeF(font.pointSizeF() * 0.85)
            label.setFont(font)
            set_secondary(label)
            row.addWidget(label, 1, alignment)
            self._ends.append(label)

        self._reach = 0
        self.set_reach(DELAY_RANGES_MS[0])

    def set_reach(self, reach_ms: int):
        if reach_ms == self._reach:
            return

        self._reach = reach_ms
        #: SECONDS is a number of seconds, as "-2" or "+2"
        seconds = translate("Video Parameters", "{seconds} s")
        left, _middle, right = self._ends
        left.setText(seconds.format(seconds=signed(-reach_ms // 1000)))
        right.setText(seconds.format(seconds=signed(reach_ms // 1000)))
