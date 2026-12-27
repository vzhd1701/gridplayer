"""What the Audio and Subtitles tabs of the Video Parameters window share:
the languages a video would rather have and the files beside it, on their
Track cards, and a delay with a slider for each video
(video_parameters_each.py)."""

from collections.abc import Callable, Sequence
from typing import Generic, Protocol, TypeVar

from PyQt6.QtCore import Qt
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
    CardsPage,
    CheckBox,
    PictureSlider,
    PictureValueBox,
    card_reset_button,
    show_check,
    show_only,
    take_check,
)
from gridplayer.dialogs.video_parameters_each import EachVideo
from gridplayer.params.theme import set_secondary
from gridplayer.utils.qt import translate
from gridplayer.utils.there import there
from gridplayer.widgets.video_block_picture import signed


class TrackPicked(Protocol):
    """What both tabs are shown of the videos picked."""

    @property
    def videos(self) -> list[tuple[object, int, str]]: ...

    @property
    def loaded_videos(self) -> list[tuple[object, int, str]]: ...

    @property
    def languages(self) -> list[str]: ...

    @property
    def detect(self) -> list[bool]: ...

    @property
    def can_add_file(self) -> bool: ...

    @property
    def can_remove_files(self) -> bool: ...


PickedT = TypeVar("PickedT", bound=TrackPicked)


class TrackPage(CardsPage, Generic[PickedT]):
    """A tab of a part with tracks: its languages and files rows, its delay
    row, and what they do. What is set goes out by _send, as the tab's own
    signal; what it shows of the videos picked, besides, by _show.

    PickedT is what it is shown of them: AudioPicked, or SubtitlesPicked."""

    # how far the delay's slider goes, each way: the first that holds the
    # delays of the videos picked, fine at first. A box takes any delay
    DELAY_RANGES_MS: tuple[int, ...] = (2000,)

    # what it was shown last
    _picked: PickedT

    def _send(self, name: str, value: object) -> None:
        """One thing set for the videos picked: its name, and its value."""

        raise NotImplementedError

    def _show(self, picked: PickedT) -> None:
        """What it shows of the videos picked."""

        raise NotImplementedError

    # its rows -------------------------------------------------------------

    def _files_rows(
        self,
        card: QGridLayout,
        row: int,
        files_title: str,
        tips: dict[str, str],
    ) -> None:
        """The languages to prefer, and under them the files: found beside
        the video, added, taken off. tips: of the languages, "detect" and
        "remove_files"."""

        card_widget = card.parentWidget()

        self.languages_box = QLineEdit(card_widget)
        self.languages_box.setAccessibleName(translate("Video Parameters", "Languages"))
        self.languages_box.setToolTip(tips["languages"])
        self.languages_box.editingFinished.connect(self._on_languages)
        self._label(card, row, self.languages_box.accessibleName(), self.languages_box)
        card.addWidget(self.languages_box, row, 1, 1, 3)

        self.detect_check = CheckBox(
            #: a switch: offers the audio or subtitle files named after the video, beside it
            translate("Video Parameters", "Detect"),
            card_widget,
        )
        self.detect_check.setToolTip(tips["detect"])
        self.detect_check.clicked.connect(
            lambda: self._send("detect", take_check(self.detect_check))
        )

        self.add_file_button = QPushButton(
            translate("Video Parameters", "Add File..."), card_widget
        )
        self.add_file_button.setAutoDefault(False)
        self.add_file_button.clicked.connect(lambda: self._send("add_file", None))

        self.remove_files_button = QPushButton(
            #: a button: the audio or subtitle files added to the videos picked taken off
            translate("Video Parameters", "Remove Files"),
            card_widget,
        )
        self.remove_files_button.setToolTip(tips["remove_files"])
        self.remove_files_button.setAutoDefault(False)
        self.remove_files_button.clicked.connect(
            lambda: self._send("remove_files", None)
        )

        files = QHBoxLayout()
        files.setSpacing(12)
        files.addWidget(self.detect_check)
        files.addWidget(self.add_file_button)
        files.addWidget(self.remove_files_button)
        files.addStretch(1)

        self._label(card, row + 1, files_title, self.detect_check)
        card.addLayout(files, row + 1, 1, 1, 3)

    def _number_row(
        self,
        card: QGridLayout,
        row: int,
        name: str,
        title: str,
        slider: PictureSlider,
        box: PictureValueBox,
        reset_to: Callable[[], int],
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

    def _delay_rows(
        self,
        card: QGridLayout,
        row: int,
        name: str,
        limits: tuple[int, int, int],
        tip: str,
    ) -> None:
        """The delay's slider, its scale under it, and its panel under that.
        limits: the least, the most and the step; the box takes any."""

        card_widget = card.parentWidget()
        minimum, maximum, step = limits
        reach = self.DELAY_RANGES_MS[0]
        self._delay_name = name

        #: how far a video's sound or subtitles run behind its picture
        title = translate("Video Parameters", "Delay")
        #: "ms" is short for milliseconds, after a number
        unit = " " + translate("Video Parameters", "ms")

        self.delay_slider = PictureSlider(title, card_widget, -reach, reach, step=step)
        self.delay_box = PictureValueBox(
            title, card_widget, minimum, maximum, unit=unit
        )
        self.delay_box.setSingleStep(step)
        self.delay_box.setToolTip(tip)
        self.delay_reset = self._number_row(
            card, row, name, title, self.delay_slider, self.delay_box, lambda: 0
        )

        card.addWidget(self.delay_slider, row, 1)
        self.delay_scale = DelayScale(card_widget)
        card.addWidget(self.delay_scale, row + 1, 1)

        self.each.add(card, row, name, title, 0, unit, step=step, panel_row=row + 2)
        self._delay_limits = (minimum, maximum)

    def _card_note(self, card_widget: QWidget) -> QLabel:
        """A line under a card's rows: why they are greyed out, itself not."""

        note = QLabel(card_widget)
        note.setWordWrap(True)
        set_secondary(note)
        note.hide()
        there(card_widget.layout(), "The card has no layout").addWidget(note)
        return note

    # what it shows -------------------------------------------------------

    def show_picked(self, picked: PickedT) -> None:
        """Its card's reset is the window's to enable, as the others'.
        Languages typed and not yet taken go to the videos they were typed
        for, others picked meanwhile: the map takes no focus from the box."""

        ids = [video_id for video_id, _number, _name in picked.videos]
        typed = None
        if self.languages_box.isModified() and ids != self._picked_ids():
            typed = self._take_languages()

        self._picked = picked
        self._show(picked)

        if typed is not None:
            self._send("languages", typed)

    def _picked_ids(self) -> list[object]:
        return [video_id for video_id, _number, _name in self._picked.videos]

    def _show_files(self, picked: TrackPicked) -> None:
        """The languages and files rows."""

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
        elif len(picked.videos) == 1:
            tip = translate("Video Parameters", "Only for a file on this computer")
        else:
            tip = translate("Video Parameters", "Pick one video to add a file")
        if self.add_file_button.toolTip() != tip:
            self.add_file_button.setToolTip(tip)
        # as the menu's Remove External...: only where there are some
        show_only({self.remove_files_button: picked.can_remove_files})

    def _show_delay(
        self, videos: list[tuple[object, int, str]], delays: list[int]
    ) -> None:
        """The delay of each of these videos; with none, greyed out as a new
        video's."""

        shown = delays or [0]

        self._fit_delay_range(shown)
        self.delay_slider.set_values(shown)
        self.delay_box.set_values(shown)
        self.delay_reset.setEnabled(any(delays))

        self.each.show_videos(
            self._delay_name, each_videos(videos, delays, *self._delay_limits)
        )

    def _fit_delay_range(self, delays: list[int]) -> None:
        """The slider's and the panel's sliders' range, wide enough for the
        delays shown: not while one is held."""

        if self.delay_slider.is_pressed:
            return

        reach = delay_reach(delays, self.DELAY_RANGES_MS)

        self.delay_slider.set_range(-reach, reach)
        self.delay_scale.set_reach(reach)
        self.each.panels[self._delay_name].set_slider_range((-reach, reach))

    # what it does --------------------------------------------------------

    def _take(
        self, slider: PictureSlider, box: PictureValueBox, name: str, value: int
    ) -> None:
        """Set by its slider, its box or its reset: the others follow."""

        slider.set_values([value])
        box.set_values([value])
        self._send(name, value)

    def _on_languages(self) -> None:
        if self.languages_box.isModified():
            self._send("languages", self._take_languages())

    def _take_languages(self) -> tuple[list[object], str]:
        """The videos picked and the languages typed for them, taken."""

        box = self.languages_box
        box.setModified(False)
        return self._picked_ids(), box.text().strip()


def each_videos(
    videos: list[tuple[object, int, str]],
    values: list[int],
    minimum: int,
    maximum: int | list[int],
    muted: list[bool] | None = None,
) -> list[EachVideo]:
    """A panel's rows: the videos, each with its value, and its maximum
    when each has its own."""

    mutes: Sequence[bool | None] = muted or [None] * len(values)
    maximums = maximum if isinstance(maximum, list) else [maximum] * len(values)
    return [
        EachVideo(*video, value, minimum, most, is_muted=is_muted)
        for video, value, most, is_muted in zip(
            videos, values, maximums, mutes, strict=True
        )
    ]


def delay_reach(delays: list[int], ranges: tuple[int, ...]) -> int:
    """How far a delay's slider goes each way: the first of its ranges that
    holds these delays, else its widest."""

    far = max(map(abs, delays), default=0)
    return next((ms for ms in ranges if far <= ms), ranges[-1])


class DelayScale(QWidget):
    """Under a delay's slider: its ends and its middle."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)

        self._ends: list[QLabel] = []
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

    def set_reach(self, reach_ms: int) -> None:
        if reach_ms == self._reach:
            return

        self._reach = reach_ms
        #: SECONDS is a number of seconds, as "-2" or "+2"
        seconds = translate("Video Parameters", "{seconds} s")
        left, _middle, right = self._ends
        left.setText(seconds.format(seconds=signed(-reach_ms // 1000)))
        right.setText(seconds.format(seconds=signed(reach_ms // 1000)))
