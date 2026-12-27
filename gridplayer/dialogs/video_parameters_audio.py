"""The Audio tab of the Video Parameters window: three cards, Track, Sound
and Effects.

Track: the audio track, as the menu picks it, with one video picked (each
has tracks of its own); the languages a video would rather be heard in, and
the audio files beside it, found or added. Sound: the volume with its mute,
the delay, the mode and the device, for the videos picked; the volume and
the delay with a slider for each video (video_parameters_each.py).
Effects: the volume evened out, night mode and the equalizer, its sliders
in the card (video_parameters_equalizer.py).

A video with no sound of its own keeps its Track card: a file beside it can
be its sound. The Sound card is greyed out till one plays, with a line why.
"""

from dataclasses import dataclass, field

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QWidget,
)

from gridplayer.dialogs.video_parameters_controls import (
    MIXED_TEXT,
    Card,
    MuteButton,
    PictureSlider,
    PictureValueBox,
    ShowButton,
    card_headings,
    card_reset_button,
    come_into_view,
    show_only,
)
from gridplayer.dialogs.video_parameters_each import EachRows
from gridplayer.dialogs.video_parameters_equalizer import EqualizerBands
from gridplayer.dialogs.video_parameters_tracks import TrackPage, each_videos
from gridplayer.dialogs.video_parameters_view import ChoiceBox, Choices
from gridplayer.models.audio_effects import AudioEffects
from gridplayer.params.settings_fields.choices import (
    audio_modes,
    eq_presets,
    levellings,
    volume_maximums,
)
from gridplayer.params.static import (
    AUDIO_DELAY_STEP_MS,
    MAX_AUDIO_DELAY_MS,
    MIN_AUDIO_DELAY_MS,
    VOLUME_PERCENT,
    AudioChannelMode,
)
from gridplayer.params.theme import set_secondary
from gridplayer.settings import Settings
from gridplayer.utils.qt import translate
from gridplayer.widgets.combo_box import cap_popup_height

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
    tracks: list[tuple[object, str]] = field(default_factory=list)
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
    # how loud each may be set, in percent
    volume_max: list[int] = field(default_factory=list)
    muted: list[bool] = field(default_factory=list)
    delay: list[int] = field(default_factory=list)
    mode: list[AudioChannelMode] = field(default_factory=list)
    # the ways out of the machine, (key, name), and the one each takes
    devices: list[tuple[object, str]] = field(default_factory=list)
    device: list[object] = field(default_factory=list)
    # their effects; and those their players can't do, by their names in
    # AudioEffects
    effects: list[AudioEffects] = field(default_factory=list)
    unavailable_effects: frozenset[str] = frozenset()
    # what a reset puts them back to: a new video's
    default_volume: int = VOLUME_PERCENT
    default_volume_max: int = VOLUME_PERCENT
    default_effects: AudioEffects = field(default_factory=AudioEffects)


class AudioPage(TrackPage[AudioPicked]):
    """The Audio tab's page: its cards, their labels in one column."""

    # one thing set for the videos picked: its name, and its value
    #   track, device: a choice's key; detect: a bool;
    #   languages: the ids of the videos typed for, and the text;
    #   add_file, remove_files: None; volume, volume_max: percent;
    #   is_muted: a bool;
    #   audio_delay_ms: milliseconds; audio_channel_mode: an AudioChannelMode
    #   levelling: a Levelling; is_night_mode: a bool; eq_preset: a key of
    #   eq_presets(); eq_preamp, eq_band_<n>: dB; eq_reset: None
    audio_set = pyqtSignal(str, object)

    DELAY_RANGES_MS = (2000, 10000, MAX_AUDIO_DELAY_MS)

    def __init__(self, each: EachRows, parent: QWidget | None = None) -> None:
        super().__init__(each, parent)

        # what was shown last: what the volume's reset puts back
        self._picked = AudioPicked()

        self.track_card = self._track_card()
        self.sound_card = self._sound_card()
        self.effects_card = self._effects_card()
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

        self._files_rows(
            card,
            2,
            translate("Video Parameters", "Audio files"),
            {
                "languages": translate(
                    "Video Parameters",
                    "The languages to play first, as en, ja. Empty for any.",
                ),
                "detect": translate(
                    "Video Parameters", "Offer the audio files beside the video"
                ),
                "remove_files": translate(
                    "Video Parameters", "Play the videos with their own sound"
                ),
            },
        )

        return card_widget

    def _sound_card(self) -> Card:
        """The volume and its mute, the delay, the mode and the device."""

        card_widget, card = self._card(
            card_headings()["sound"],
            "sound",
            translate("Video Parameters", "Reset the sound"),
        )

        self._volume_rows(card_widget, card)

        self.volume_max_box = Choices(
            translate("Video Parameters", "Maximum volume"),
            list(volume_maximums().items()),
            card_widget,
        )
        self.volume_max_box.setToolTip(
            translate(
                "Video Parameters",
                "Past 100%, quiet videos get louder and loud ones distort",
            )
        )
        self.volume_max_box.chosen.connect(
            lambda percent: self.audio_set.emit("volume_max", percent)
        )
        self.volume_max_reset = card_reset_button(
            card_widget,
            translate("Video Parameters", "Reset"),
            lambda: self.audio_set.emit("volume_max", self._picked.default_volume_max),
        )
        self._label(card, 2, self.volume_max_box.accessibleName(), self.volume_max_box)
        # its reset beside it, not out in the resets' column
        volume_max = QHBoxLayout()
        volume_max.setSpacing(6)
        volume_max.addWidget(self.volume_max_box)
        volume_max.addWidget(self.volume_max_reset)
        volume_max.addStretch(1)
        card.addLayout(volume_max, 2, 1, 1, 3)

        self._delay_rows(
            card,
            3,
            "audio_delay_ms",
            (MIN_AUDIO_DELAY_MS, MAX_AUDIO_DELAY_MS, AUDIO_DELAY_STEP_MS),
            translate("Video Parameters", "Above 0, the sound plays later"),
        )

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
        self._label(card, 6, self.mode_box.accessibleName(), self.mode_box)
        card.addWidget(self.mode_box, 6, 1, 1, 3, Qt.AlignmentFlag.AlignLeft)

        self.device_box = ChoiceBox(
            #: where a video's sound goes out: speakers, headphones...
            translate("Video Parameters", "Device"),
            card_widget,
            is_cut_short=True,
        )
        self.device_box.chosen.connect(lambda key: self.audio_set.emit("device", key))
        self._label(card, 7, self.device_box.accessibleName(), self.device_box)
        card.addWidget(self.device_box, 7, 1, 1, 3)

        self.no_sound_note = self._card_note(card_widget)

        return card_widget

    def _effects_card(self) -> Card:
        """The volume evened out, night mode, and the equalizer's preset
        with its sliders under it."""

        card_widget, card = self._card(
            card_headings()["audio_effects"],
            "audio_effects",
            translate("Video Parameters", "Reset the effects"),
        )

        self.levelling_box = Choices(
            translate("Video Parameters", "Even out volume"),
            list(levellings().items()),
            card_widget,
        )
        self.levelling_box.setToolTip(
            translate("Video Parameters", "Every video about as loud as the others")
        )
        self.levelling_box.chosen.connect(
            lambda levelling: self.audio_set.emit("levelling", levelling)
        )
        self._label(card, 0, self.levelling_box.accessibleName(), self.levelling_box)
        card.addWidget(self.levelling_box, 0, 1, 1, 3, Qt.AlignmentFlag.AlignLeft)

        self.night_box = Choices(
            translate("Video Parameters", "Night mode"),
            [
                #: a switch turned off
                (False, translate("Video Parameters", "Off", "switch")),
                #: a switch turned on
                (True, translate("Video Parameters", "On", "switch")),
            ],
            card_widget,
        )
        self.night_box.setToolTip(
            translate(
                "Video Parameters", "Sudden loud sounds quieter, speech easier to hear"
            )
        )
        self.night_box.chosen.connect(
            lambda is_on: self.audio_set.emit("is_night_mode", is_on)
        )
        self._label(card, 1, self.night_box.accessibleName(), self.night_box)
        card.addWidget(self.night_box, 1, 1, 1, 3, Qt.AlignmentFlag.AlignLeft)

        self.eq_box = ChoiceBox(translate("Video Parameters", "Equalizer"), card_widget)
        presets = list(eq_presets().items())
        self.eq_box.set_choices(presets)
        # a short list that scrolls, as the encodings' has it
        cap_popup_height(self.eq_box, len(presets))
        self.eq_box.chosen.connect(lambda key: self.audio_set.emit("eq_preset", key))
        self.eq_reset = card_reset_button(
            card_widget,
            translate("Video Parameters", "Reset"),
            lambda: self.audio_set.emit("eq_reset", None),
        )
        self._label(card, 2, self.eq_box.accessibleName(), self.eq_box)
        eq = QHBoxLayout()
        eq.setSpacing(6)
        eq.addWidget(self.eq_box)
        eq.addWidget(self.eq_reset)
        eq.addStretch(1)
        # the sliders shown or not, as last time: as a preview is
        self.eq_fold = ShowButton(
            #: a button that shows or hides the equalizer's sliders
            translate("Video Parameters", "Bands"),
            card_widget,
        )
        eq.addWidget(self.eq_fold)
        card.addLayout(eq, 2, 1, 1, 3)

        self.eq_bands = EqualizerBands(card_widget)
        self.eq_bands.moved.connect(self.audio_set.emit)
        card.addWidget(self.eq_bands, 3, 0, 1, 4)

        is_shown = Settings().get("player/equalizer_bands_shown")
        self.eq_fold.setChecked(is_shown)
        self.eq_bands.setVisible(is_shown)
        self.eq_fold.toggled.connect(self._on_eq_fold)

        self.effects_note = self._card_note(card_widget)

        return card_widget

    def show_bands(self) -> None:
        """The equalizer's sliders shown, and in view: the menu's Custom."""

        if self.eq_fold.isChecked():
            self._bands_into_view()
        else:
            self.eq_fold.setChecked(True)

    def _bands_into_view(self) -> None:
        # the Equalizer's row with them
        come_into_view(self.eq_bands, self.eq_bands.y() - self.eq_box.y())

    def _on_eq_fold(self, is_shown: bool) -> None:
        Settings().set("player/equalizer_bands_shown", is_shown)
        # laid out before it is painted, as a card's part is
        show_only({self.eq_bands: is_shown})
        if is_shown:
            self._bands_into_view()

    def _volume_rows(self, card_widget: QWidget, card: QGridLayout) -> None:
        """The mute button before the volume's slider, its panel under it."""

        title = translate("Video Parameters", "Volume")

        self.mute_button = MuteButton(
            translate("Video Parameters", "Mute"), card_widget
        )
        self.mute_button.muted_set.connect(
            lambda muted: self.audio_set.emit("is_muted", muted)
        )

        self.volume_slider = PictureSlider(
            title, card_widget, 0, VOLUME_PERCENT, VOLUME_PERCENT, step=VOLUME_STEP
        )
        self.volume_box = PictureValueBox(
            title, card_widget, 0, VOLUME_PERCENT, unit="%", is_signed=False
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
            VOLUME_PERCENT,
            "%",
            is_signed=False,
            toggle="is_muted",
            step=VOLUME_STEP,
        )

    # what it shows -------------------------------------------------------

    def _send(self, name: str, value: object) -> None:
        self.audio_set.emit(name, value)

    def _show(self, picked: AudioPicked) -> None:
        self._show_track(picked)
        self._show_sound(picked)
        self._show_effects(picked)

    def _show_track(self, picked: AudioPicked) -> None:
        is_one = len(picked.videos) == 1

        self.track_card.setEnabled(bool(picked.loaded_videos))
        self.track_box.set_choices(picked.tracks)
        # blank for one whose track isn't listed yet: "mixed" only for several
        self.track_box.setPlaceholderText("" if is_one else MIXED_TEXT)
        self.track_box.set_values([picked.track] if is_one else [])
        self.track_box.setEnabled(bool(picked.tracks))
        show_only({self.track_note: len(picked.videos) > 1})

        self._show_files(picked)

    def _show_sound(self, picked: AudioPicked) -> None:
        has_sound = bool(picked.sound_videos)

        self.sound_card.body.setEnabled(has_sound)
        # none loaded: the window says so
        self._show_note(
            self.no_sound_note,
            bool(picked.loaded_videos) and not has_sound,
            translate("Video Parameters", "This video has no sound.")
            if len(picked.loaded_videos) == 1
            else translate("Video Parameters", "These videos have no sound."),
        )

        self.volume_slider.set_default(picked.default_volume)
        self.each.panels["volume"].set_default(picked.default_volume)

        # with none, greyed out as a new video's
        volumes = picked.volume or [picked.default_volume]
        maximums = picked.volume_max or [picked.default_volume_max]

        # as far as the loudest may go: each video's own on its row
        reach = max(maximums)
        self.volume_slider.set_range(0, reach)
        self.volume_box.set_range(0, reach)
        self.volume_max_box.set_values(maximums)
        self.volume_max_reset.setEnabled(
            any(maximum != picked.default_volume_max for maximum in picked.volume_max)
        )

        self.mute_button.set_values(picked.muted)
        self.volume_slider.set_values(volumes)
        self.volume_box.set_values(volumes)
        self.volume_slider.set_dimmed(bool(picked.muted) and all(picked.muted))
        self.volume_reset.setEnabled(
            any(volume != picked.default_volume for volume in picked.volume)
        )

        self._show_delay(picked.sound_videos, picked.delay)

        self.mode_box.set_values(picked.mode or [AudioChannelMode.UNSET])
        self.device_box.set_choices(picked.devices)
        self.device_box.set_values(picked.device)
        self.device_box.setEnabled(bool(picked.devices))

        self.each.show_videos(
            "volume",
            each_videos(
                picked.sound_videos,
                picked.volume,
                0,
                picked.volume_max,
                picked.muted,
            ),
        )

    def _show_effects(self, picked: AudioPicked) -> None:
        """Greyed out as the Sound card is, for videos with no sound; a row
        their players can't do greyed out, with a line why."""

        effects = picked.effects or [picked.default_effects]
        default = picked.default_effects
        missing = picked.unavailable_effects

        self.effects_card.body.setEnabled(bool(picked.sound_videos))

        self.levelling_box.set_values([e.levelling for e in effects])
        self.night_box.set_values([e.is_night_mode for e in effects])
        self.eq_box.set_values([e.eq_preset for e in effects])
        self.eq_reset.setEnabled(
            any(
                (e.eq_preset, e.eq_preamp, e.eq_bands)
                != (default.eq_preset, default.eq_preamp, default.eq_bands)
                for e in picked.effects
            )
        )
        self.eq_bands.set_values(
            [e.eq_preamp for e in effects], [e.eq_bands for e in effects]
        )

        self.levelling_box.setEnabled("levelling" not in missing)
        self.night_box.setEnabled("is_night_mode" not in missing)
        is_eq_missing = "eq_preset" in missing
        self.eq_box.setEnabled(not is_eq_missing)
        self.eq_bands.setEnabled(not is_eq_missing)

        self._show_note(
            self.effects_note,
            bool(missing) and bool(picked.sound_videos),
            translate("Video Parameters", "Greyed out: this player can't do it."),
        )
