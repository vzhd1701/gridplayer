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
    card_headings,
    card_reset_button,
    show_only,
)
from gridplayer.dialogs.video_parameters_each import EachRows
from gridplayer.dialogs.video_parameters_tracks import TrackPage, each_videos
from gridplayer.dialogs.video_parameters_view import ChoiceBox, Choices
from gridplayer.params.settings_fields.choices import audio_modes, volume_maximums
from gridplayer.params.static import (
    AUDIO_DELAY_STEP_MS,
    MAX_AUDIO_DELAY_MS,
    MIN_AUDIO_DELAY_MS,
    VOLUME_PERCENT,
    AudioChannelMode,
)
from gridplayer.params.theme import set_secondary
from gridplayer.utils.qt import translate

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
    # how loud each may be set, in percent
    volume_max: list[int] = field(default_factory=list)
    muted: list[bool] = field(default_factory=list)
    delay: list[int] = field(default_factory=list)
    mode: list[AudioChannelMode] = field(default_factory=list)
    # the ways out of the machine, (key, name), and the one each takes
    devices: list[tuple] = field(default_factory=list)
    device: list = field(default_factory=list)
    # what a reset puts them back to: a new video's
    default_volume: int = VOLUME_PERCENT
    default_volume_max: int = VOLUME_PERCENT


class AudioPage(TrackPage):
    """The Audio tab's page: its cards, their labels in one column."""

    # one thing set for the videos picked: its name, and its value
    #   track, device: a choice's key; detect: a bool;
    #   languages: the ids of the videos typed for, and the text;
    #   add_file, remove_files: None; volume, volume_max: percent;
    #   is_muted: a bool;
    #   audio_delay_ms: milliseconds; audio_channel_mode: an AudioChannelMode
    audio_set = pyqtSignal(str, object)

    DELAY_RANGES_MS = (2000, 10000, MAX_AUDIO_DELAY_MS)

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

    def _send(self, name: str, value):
        self.audio_set.emit(name, value)

    def _show(self, picked: AudioPicked):
        self._show_track(picked)
        self._show_sound(picked)

    def _show_track(self, picked: AudioPicked):
        is_one = len(picked.videos) == 1

        self.track_card.setEnabled(bool(picked.loaded_videos))
        self.track_box.set_choices(picked.tracks)
        # blank for one whose track isn't listed yet: "mixed" only for several
        self.track_box.setPlaceholderText("" if is_one else MIXED_TEXT)
        self.track_box.set_values([picked.track] if is_one else [])
        self.track_box.setEnabled(bool(picked.tracks))
        show_only({self.track_note: len(picked.videos) > 1})

        self._show_files(picked)

    def _show_sound(self, picked: AudioPicked):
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
