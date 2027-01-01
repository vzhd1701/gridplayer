"""The Playback tab of the Video Parameters window: five cards, Jump, Speed,
Loop, Source and Network Stream.

Jump: back and on by the seek steps, a frame or a share of the video, Play
and Pause, to a time or a percent typed or one at random, a chapter or a
bookmark, and the bookmarks added and managed; each one's offset where
seeks are synced by the time; done at once, for each video picked.
Speed: with a slider for each video. Loop: the stretch played over and
over, its ends as times, the chapter playing as one, and a random start
for each pass. Source: what a video does once finished, how long each is played
before the next, the file before or after in its folder or list and the subfolders, and a list's place, end and
failures. Network Stream: what comes over the network, its quality, what to
do on an error and a live one's reloads.

What applies to a video is as in the menu: a live stream has no time to
jump in, no speed or loop, and When finished only where it is on a list
(its Source card kept for its list, one made of it).
A card none of the videos picked has anything of is hidden; a row none of
them has, too, or greyed where that would move the rows under it. One some
of them have is greyed out, with a line why where it isn't plain.
"""

from dataclasses import dataclass, field

from PyQt6.QtCore import QEvent, Qt, pyqtSignal
from PyQt6.QtGui import QFocusEvent, QIcon, QKeyEvent
from PyQt6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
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
    PictureSlider,
    PictureValueBox,
    TimeValueBox,
    card_headings,
    card_reset_button,
    show_check,
    show_only,
    take_check,
    time_box_width,
)
from gridplayer.dialogs.video_parameters_each import EachRows, EachVideo
from gridplayer.dialogs.video_parameters_view import SEPARATOR, ChoiceBox
from gridplayer.params.settings_fields.choices import (
    end_actions,
    list_end_actions,
    list_fail_actions,
    network_retry_modes,
    play_times_in_window,
)
from gridplayer.params.static import (
    MAX_LIST_FAIL_WAIT_SEC,
    MAX_NETWORK_RETRIES,
    MAX_RATE,
    MAX_RELOAD_MIN,
    MIN_RATE,
    ListEndAction,
    ListFailAction,
    NetworkRetryMode,
    VideoEndAction,
)
from gridplayer.params.theme import set_secondary
from gridplayer.utils.own_keys import claims_own_key
from gridplayer.utils.qt import parent_of, translate
from gridplayer.utils.time_txt import (
    offset_txt,
    parse_offset_txt,
    parse_time_txt,
    timestamp_txt,
)
from gridplayer.utils.video.step_sizes import seek_step_txt

# the speed as the tab has it: in hundredths, 20 is 0.2x, 1200 is 12x;
# shown with two decimals
SPEED_DECIMALS = 2
SPEED_SCALE = 10**SPEED_DECIMALS
SPEED_MIN = round(MIN_RATE * SPEED_SCALE)
SPEED_MAX = round(MAX_RATE * SPEED_SCALE)
SPEED_DEFAULT = SPEED_SCALE
SPEED_STEP = 5
# where a video is, as the Time bar has it: in thousandths of it
TIME_SHARES = 1000
# the bars of the videos' own, by the arrow keys: a second
TIME_STEP = 1000
# the last of the Play for choices: any other time, asked for
OTHER_TIME = "other"
# the Offset row's steps, in ms, either way; a frame's between them
OFFSET_STEPS = (1000, 100)


@dataclass
class PlaybackPicked:
    """What the Playback tab shows of the videos picked."""

    # the videos picked: their ids, numbers on the map and names; how many
    # of them haven't loaded, and how many are live
    videos: list[tuple[object, int, str]] = field(default_factory=list)
    unloaded: int = 0
    live: int = 0
    # those loaded that aren't live: their speed, loop and bookmarks can be
    # set
    seekable_videos: list[tuple[object, int, str]] = field(default_factory=list)
    # for each of them, the speed in hundredths, and where it is and its
    # length, in ms
    speed: list[int] = field(default_factory=list)
    times: list[tuple[int, int]] = field(default_factory=list)
    # for each video picked it has a meaning for, as in the menu: one not
    # live, or one with others to go on to; the choices any of them has
    end_action: list[VideoEndAction] = field(default_factory=list)
    end_choices: list[VideoEndAction] = field(default_factory=list)
    # for each with others to go on to, of its folder or list: how long each
    # plays before the next, in seconds, 0 for the whole video
    play_time: list[int] = field(default_factory=list)
    # for each local file not on a list, which goes through its folder
    recursive: list[bool] = field(default_factory=list)
    # one video picked: its chapters, (index, name), and the one playing;
    # whether any of them has chapters
    chapters: list[tuple[int, str]] = field(default_factory=list)
    chapter: int | None = None
    has_chapters: bool = False
    # the bookmarks of the files picked, and whether there is one picked
    # to add one to or manage them of
    bookmarks: int = 0
    can_edit_bookmarks: bool = False
    # whether any of them has other files to go to: of its folder or list
    can_change_file: bool = False
    # whether any of them is playing: Play/Pause pauses them all then
    is_playing: bool = False
    # what is synced, as the Sync menu has it: the speed, seeks, play and
    # pause; all the videos follow one of them
    is_speed_synced: bool = False
    is_seek_synced: bool = False
    is_pause_synced: bool = False
    # whether seeks go by the time: the sync offset rows shown only then
    is_seek_by_time: bool = False
    # each one's offset in seeks synced by the time, in ms, as its times
    offsets: list[int] = field(default_factory=list)
    # the short and the long seek step, as the menu names them: "5s"
    seek_steps: tuple[str, str] = ("", "")
    # for each one not live: the loop's start and end, None for its ends,
    # as text; whether each starts somewhere at random
    loop_start: list[str] = field(default_factory=list)
    loop_end: list[str] = field(default_factory=list)
    random: list[bool] = field(default_factory=list)
    # for each playing a list
    list_place: str = ""
    list_end: list[ListEndAction] = field(default_factory=list)
    list_fail: list[ListFailAction] = field(default_factory=list)
    list_fail_wait: list[int] = field(default_factory=list)
    # for each coming over the network
    retry_mode: list[NetworkRetryMode] = field(default_factory=list)
    retry_times: list[int] = field(default_factory=list)
    # for each live one, its reload every so many minutes, 0 for none
    reload_min: list[int] = field(default_factory=list)
    # one video picked with qualities to choose from: they, (key, name),
    # and the one chosen
    qualities: list[tuple[object, str]] = field(default_factory=list)
    quality: object = None
    # what a reset puts the speed back to: a new video's
    default_speed: int = SPEED_DEFAULT

    @property
    def shows_timed_cards(self) -> bool:
        """Jump, Speed and Loop: shown but for live ones alone, as in the
        menu; greyed out with none picked, or none loaded."""

        return bool(self.seekable_videos) or self.unloaded > 0 or not self.videos


class TimeBox(QLineEdit):
    """Where the video is, to the millisecond, following it; clicked in,
    left as it is to be typed over. Enter goes there (the page's), Esc or
    leaving it shows where the video is again. Several: blank, a dash."""

    def __init__(
        self, parent: QWidget | None = None, placeholder: str | None = None
    ) -> None:
        super().__init__(parent)

        self._is_following = True
        self._times: tuple[str, ...] = ()
        if placeholder is None:
            #: a time or a percent of the video, as one may type it
            placeholder = translate("Video Parameters", "1:05 or 50%")
        self._empty_text = placeholder
        self.setPlaceholderText(self._empty_text)

    def show_times(self, times: list[str]) -> None:
        """Those of the videos picked, while it follows them."""

        self._times = tuple(times)
        if self._is_following:
            self._show()

    def follow(self) -> None:
        """Following the videos again, as typed over: what is typed next
        replaces it."""

        self._is_following = True
        self.setModified(False)
        self._show()
        if self.hasFocus():
            self.selectAll()

    def _show(self) -> None:
        is_mixed = len(set(self._times)) > 1
        text = "" if is_mixed or not self._times else self._times[0]
        if self.text() != text:
            self.setText(text)
            if self.hasFocus():
                self.selectAll()
        placeholder = MIXED_TEXT if is_mixed else self._empty_text
        if self.placeholderText() != placeholder:
            self.setPlaceholderText(placeholder)

    def _is_editing(self, event: QKeyEvent) -> bool:
        return event.key() == Qt.Key.Key_Escape and not self._is_following

    def event(self, event: QEvent) -> bool:
        # Esc while typing puts it back, rather than closing the window
        if claims_own_key(event, self._is_editing):
            return True
        return super().event(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if self._is_editing(event):
            self.follow()
            return
        super().keyPressEvent(event)

    def focusInEvent(self, event: QFocusEvent) -> None:
        super().focusInEvent(event)
        self._is_following = False

    def focusOutEvent(self, event: QFocusEvent) -> None:
        super().focusOutEvent(event)
        self._is_following = True
        self.setModified(False)
        self._show()


class PlaybackPage(CardsPage):
    """The Playback tab's page: its cards, their labels in one column."""

    # one thing set for the videos picked: its name, and its value
    #   rate: the speed in hundredths; end_action, list_end_action,
    #   list_fail_action, network_retry_mode: a choice; is_dir_recursive,
    #   is_start_random: a bool; chapter: its index; chapter_step,
    #   bookmark_step, file_step, frame_step: -1 or 1; percent_step: -10
    #   to 10; play_pause: None, all paused while any plays, else all
    #   played; seek_step: the step,
    #   "short" or "long", and -1 or 1; go_to: ("time", ms) or ("percent",
    #   0 to 1); add_bookmark, manage_bookmarks, random_file, random_time,
    #   make_list,
    #   loop_chapter, open_list, leave_list, offset_reset: None;
    #   offset_step: ms, either way; offset_frame_step: -1 or 1; offset_set: ms;
    #   loop_start, loop_end: ms,
    #   or None for the video's end; loop_start_now, loop_end_now: None;
    #   ask_play_time: None;
    #   play_time_sec, list_fail_wait_sec, network_retry_times,
    #   auto_reload_timer_min: a number; quality: a choice's key
    playback_set = pyqtSignal(str, object)

    def __init__(self, each: EachRows, parent: QWidget | None = None) -> None:
        super().__init__(each, parent)

        self._picked = PlaybackPicked()
        self.playback_set.connect(self._let_go_of_time)

        self.jump_card = self._jump_card()
        self.speed_card = self._speed_card()
        self.loop_card = self._loop_card()
        self.source_card = self._source_card()
        self.stream_card = self._stream_card()
        self._root.addStretch(1)
        self._align_labels()

        self.show_picked(self._picked)

    # the cards -----------------------------------------------------------

    def _jump_card(self) -> Card:
        """Back and on by a step, to a time, a chapter or a bookmark: done
        at once, nothing to reset or undo."""

        card_widget, card = self._card(card_headings()["jump"])
        # the Sync menu's switches: seeks, play and pause
        #: in the Jump card's heading: the Sync menu's Seek, all the videos
        #: following a seek of one
        seek = translate("Video Parameters", "Seek")
        self.seek_sync = self._sync_chip(card_widget, "seek", seek, has_menu=True)
        play_pause = translate("Video Parameters", "Play / Pause")
        self.pause_sync = self._sync_chip(card_widget, "pause", play_pause)

        self._position_rows(card, 0)
        self._step_row(card, 3)
        self._percent_row(card, 4)

        self.chapter_box = ChoiceBox(
            translate("Video Parameters", "Chapter"), card_widget, is_cut_short=True
        )
        self.chapter_box.chosen.connect(
            lambda index: self.playback_set.emit("chapter", index)
        )
        self.chapter_back, self.chapter_on = self._steps(
            card_widget,
            "chapter",
            translate("Video Parameters", "Previous chapter"),
            translate("Video Parameters", "Next chapter"),
        )
        # the arrows first, in line with the bookmarks' under them
        chapter = QHBoxLayout()
        chapter.setSpacing(0)
        chapter.addWidget(self.chapter_back)
        chapter.addWidget(self.chapter_on)
        chapter.addSpacing(6)
        chapter.addWidget(self.chapter_box, 1)
        self.chapter_label = self._label(
            card, 5, self.chapter_box.accessibleName(), self.chapter_box
        )
        card.addLayout(chapter, 5, 1, 1, 3)

        self.bookmarks_count = QLabel(card_widget)
        self.bookmark_back, self.bookmark_on = self._steps(
            card_widget,
            "bookmark",
            translate("Video Parameters", "Previous bookmark"),
            translate("Video Parameters", "Next bookmark"),
        )
        self.add_bookmark_button = self._button(
            card_widget,
            #: a button: a bookmark where the video is
            translate("Video Parameters", "Add"),
            "add_bookmark",
        )
        self.add_bookmark_button.setToolTip(
            translate("Video Parameters", "Bookmark where the video is")
        )
        self.manage_bookmarks_button = self._button(
            card_widget, translate("Video Parameters", "Manage..."), "manage_bookmarks"
        )
        bookmarks = QHBoxLayout()
        bookmarks.setSpacing(0)
        bookmarks.addWidget(self.bookmark_back)
        bookmarks.addWidget(self.bookmark_on)
        bookmarks.addSpacing(6)
        bookmarks.addWidget(self.bookmarks_count)
        bookmarks.addSpacing(12)
        bookmarks.addWidget(self.add_bookmark_button)
        bookmarks.addSpacing(6)
        bookmarks.addWidget(self.manage_bookmarks_button)
        bookmarks.addStretch(1)
        self.bookmarks_label = self._label(
            card, 6, translate("Video Parameters", "Bookmarks"), self.bookmark_back
        )
        card.addLayout(bookmarks, 6, 1, 1, 3)

        self._offset_rows(card, 7)

        # all but Play/Pause: for a video loaded
        self._moves = [
            widget
            for widget in _widgets_in(card)
            if widget is not self.play_pause_button
        ]

        return card_widget

    def _speed_card(self) -> Card:
        """The speed, with a slider for each video: its row's reset the
        card's, none in its heading for one setting."""

        card_widget, card = self._card(card_headings()["speed"])

        title = translate("Video Parameters", "Speed")
        #: "x" after a speed, as in "1.5x"
        unit = translate("Video Parameters", "x", "speed")

        self.speed_slider = PictureSlider(
            title,
            card_widget,
            SPEED_MIN,
            SPEED_MAX,
            SPEED_DEFAULT,
            step=SPEED_STEP,
            is_log=True,
        )
        self.speed_box = PictureValueBox(
            title,
            card_widget,
            SPEED_MIN,
            SPEED_MAX,
            unit=unit,
            is_signed=False,
            decimals=SPEED_DECIMALS,
        )
        self.speed_box.setSingleStep(SPEED_STEP)
        self.speed_reset = card_reset_button(
            card_widget,
            translate("Video Parameters", "Reset"),
            lambda: self._take_speed(self._picked.default_speed),
        )
        self.speed_slider.value_changed.connect(self._take_speed)
        self.speed_box.valueChanged.connect(self._take_speed)

        self._label(card, 0, title, self.speed_slider)
        card.addWidget(self.speed_slider, 0, 1)
        card.addWidget(self.speed_box, 0, 2)
        card.addWidget(self.speed_reset, 0, 3)
        self.each.add(
            card,
            0,
            "rate",
            title,
            SPEED_DEFAULT,
            unit,
            is_signed=False,
            step=SPEED_STEP,
            decimals=SPEED_DECIMALS,
            is_log=True,
        )

        self.speed_note = self._note(card, 2)
        #: in a card's heading: turns the Sync menu's switch of what the
        #: card sets on and off, all the videos following one
        sync = translate("Video Parameters", "Sync")
        self.speed_sync = self._sync_chip(card_widget, "speed", sync)

        return card_widget

    def _file_row(self, card: QGridLayout, row: int) -> None:
        """The file before or after in its folder or list, or one at random."""

        parent = parent_of(card)

        self.file_back, self.file_on = self._steps(
            parent,
            "file",
            translate("Video Parameters", "Previous file"),
            translate("Video Parameters", "Next file"),
        )
        self.random_file_button = self._button(
            parent,
            #: a button: play a file of the folder or list picked at random
            translate("Video Parameters", "Random", "file"),
            "random_file",
        )
        self.random_file_button.setToolTip(
            translate("Video Parameters", "Play a random file")
        )
        files = QHBoxLayout()
        files.setSpacing(0)
        files.addWidget(self.file_back)
        files.addWidget(self.file_on)
        files.addSpacing(6)
        files.addWidget(self.random_file_button)
        files.addStretch(1)
        self.file_label = self._label(
            card, row, translate("Video Parameters", "File"), self.file_back
        )
        card.addLayout(files, row, 1, 1, 3)

    def _position_rows(self, card: QGridLayout, row: int) -> None:
        """The time, to the millisecond, typed over to go to another, or to
        a percent; at random. Under it, where the videos are, as the cell's
        bar: dragged or clicked, they go there; several, a ring for each,
        all sent to one place, or a bar for each in its panel."""

        parent = parent_of(card)

        #: a row's label: where the video is, to type another time over
        title = translate("Video Parameters", "Time")
        self.time_slider = PictureSlider(title, parent, 0, TIME_SHARES, step=10)
        self.time_slider.value_changed.connect(
            lambda share: self.playback_set.emit(
                "go_to", ("percent", share / TIME_SHARES)
            )
        )

        self.go_to_box = TimeBox(parent)
        self.go_to_box.setAccessibleName(translate("Video Parameters", "Go to"))
        self.go_to_box.setToolTip(
            translate("Video Parameters", "A time or a percent. Enter to go there.")
        )
        self.go_to_box.setFixedWidth(time_box_width(self.go_to_box))
        self.go_to_box.setAlignment(Qt.AlignmentFlag.AlignRight)
        # not on leaving the box: only Enter goes
        self.go_to_box.returnPressed.connect(self._on_go_to)

        # "/ 4:20.000", or "3 videos"
        self.time_length = QLabel(parent)
        set_secondary(self.time_length)

        self.random_time_button = self._button(
            parent,
            #: a button: go to a time of the video picked at random
            translate("Video Parameters", "Random", "time"),
            "random_time",
        )
        self.random_time_button.setToolTip(
            translate("Video Parameters", "Go to a random time")
        )

        times = QHBoxLayout()
        times.setSpacing(6)
        times.addWidget(self.go_to_box)
        times.addWidget(self.time_length)
        times.addSpacing(6)
        times.addWidget(self.random_time_button)
        times.addStretch(1)

        self.time_label = self._label(card, row, title, self.go_to_box)
        card.addLayout(times, row, 1, 1, 3)

        # its button in the last column, the card no wider for it
        card.addWidget(self.time_slider, row + 1, 1, 1, 2)
        self.each.add(
            card,
            row + 1,
            "time",
            title,
            is_signed=False,
            step=TIME_STEP,
            box_type=TimeValueBox,
            has_reset=False,
            button_column=3,
        )

    def _offset_rows(self, card: QGridLayout, row: int) -> None:
        """Each video's offset where seeks are synced by the time: typed
        with its reset; under it, stepped as the Step row steps, only that
        video moving. Shown only where seeks go by the time."""

        parent = parent_of(card)

        #: a row's label: how much later things happen in a video than in
        #: the others, in seeks synced by the time
        title = translate("Video Parameters", "Sync offset")
        # each one's offset, following it as the time box follows the time
        self.offset_box = TimeBox(parent, placeholder="+0:03")
        self.offset_box.setAccessibleName(title)
        self.offset_box.setFixedWidth(time_box_width(self.offset_box))
        self.offset_box.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.offset_box.returnPressed.connect(self._on_offset)

        self.offset_reset = card_reset_button(
            parent,
            translate("Video Parameters", "Reset"),
            lambda: self.playback_set.emit("offset_reset", None),
        )

        value = QHBoxLayout()
        value.setSpacing(6)
        value.addWidget(self.offset_box)
        value.addWidget(self.offset_reset)
        value.addStretch(1)

        self.offset_label = self._label(card, row, title, self.offset_box)
        card.addLayout(value, row, 1, 1, 3)
        tip = translate("Video Parameters", "Above 0, this video plays later")
        self.offset_label.setToolTip(tip)
        self.offset_box.setToolTip(tip)

        # by the step, in ms, either way; a frame between them
        self.offset_buttons: dict[int, QToolButton] = {}
        steps = QHBoxLayout()
        steps.setSpacing(4)
        for step_ms in OFFSET_STEPS:
            steps.addWidget(self._offset_button(parent, -step_ms))
        self.offset_frame_back, self.offset_frame_on = self._steps(
            parent,
            "offset_frame",
            translate("Video Parameters", "Sync offset -1 frame"),
            translate("Video Parameters", "Sync offset +1 frame"),
            icons=("previous-frame", "next-frame"),
            is_raised=False,
        )
        steps.addSpacing(6)
        steps.addWidget(self.offset_frame_back)
        steps.addWidget(self.offset_frame_on)
        steps.addSpacing(6)
        for step_ms in reversed(OFFSET_STEPS):
            steps.addWidget(self._offset_button(parent, step_ms))
        steps.addStretch(1)
        card.addLayout(steps, row + 1, 1, 1, 3)

        # hidden but where seeks go by the time: it is of no use otherwise
        self._offset_widgets = [
            self.offset_label,
            self.offset_box,
            self.offset_reset,
            self.offset_frame_back,
            self.offset_frame_on,
            *self.offset_buttons.values(),
        ]

    def _offset_button(self, parent: QWidget, step_ms: int) -> QToolButton:
        button = QToolButton(parent)
        sign = "+" if step_ms > 0 else "-"
        button.setText(f"{sign}{seek_step_txt(abs(step_ms))}")
        button.clicked.connect(lambda: self.playback_set.emit("offset_step", step_ms))
        self.offset_buttons[step_ms] = button
        return button

    def _step_row(self, card: QGridLayout, row: int) -> None:
        """Back and on by the long and the short seek step, and a frame;
        Play/Pause between the frames, as a frame step pauses."""

        parent = parent_of(card)

        # (slot, direction) of the steps, the frames between them
        self.seek_buttons: dict[tuple[str, int], QToolButton] = {}
        jumps = QHBoxLayout()
        jumps.setSpacing(4)
        for slot, direction in (("long", -1), ("short", -1)):
            jumps.addWidget(self._seek_button(parent, slot, direction))
        jumps.addSpacing(6)
        self.frame_back, self.frame_on = self._frame_buttons(parent)
        self.play_pause_button = QToolButton(parent)
        self.play_pause_button.clicked.connect(
            lambda: self.playback_set.emit("play_pause", None)
        )
        jumps.addWidget(self.frame_back)
        jumps.addWidget(self.play_pause_button)
        jumps.addWidget(self.frame_on)
        jumps.addSpacing(6)
        for slot, direction in (("short", 1), ("long", 1)):
            jumps.addWidget(self._seek_button(parent, slot, direction))
        jumps.addStretch(1)

        self.step_label = self._label(
            card,
            row,
            #: a row's label: buttons going back or on by seconds or a frame
            translate("Video Parameters", "Step"),
            self.frame_back,
        )
        card.addLayout(jumps, row, 1, 1, 3)

    def _percent_row(self, card: QGridLayout, row: int) -> None:
        """Back and on by a share of each video: the same share of a short
        one and a long one."""

        parent = parent_of(card)

        # by the percent stepped, -10 to 10
        self.percent_buttons: dict[int, QToolButton] = {}
        steps = QHBoxLayout()
        steps.setSpacing(4)
        for percent in (-10, -5, -1, 1, 5, 10):
            if percent == 1:
                steps.addSpacing(6)
            button = QToolButton(parent)
            button.setText(f"{percent:+d}%")
            button.clicked.connect(
                lambda _checked, p=percent: self.playback_set.emit("percent_step", p)
            )
            self.percent_buttons[percent] = button
            steps.addWidget(button)
        steps.addStretch(1)

        self.percent_label = self._label(
            card,
            row,
            #: a row's label: buttons going back or on by a share of the video
            translate("Video Parameters", "Step %"),
            self.percent_buttons[1],
        )
        card.addLayout(steps, row, 1, 1, 3)

    def _seek_button(self, parent: QWidget, slot: str, direction: int) -> QToolButton:
        button = QToolButton(parent)
        button.clicked.connect(
            lambda: self.playback_set.emit("seek_step", (slot, direction))
        )
        self.seek_buttons[slot, direction] = button
        return button

    def _frame_buttons(self, parent: QWidget) -> tuple[QToolButton, QToolButton]:
        return self._steps(
            parent,
            "frame",
            translate("Video Parameters", "Previous frame"),
            translate("Video Parameters", "Next frame"),
            icons=("previous-frame", "next-frame"),
            is_raised=False,
        )

    def _loop_card(self) -> Card:
        """Its start and end as times, the chapter as the loop, and a
        random start."""

        card_widget, card = self._card(
            card_headings()["loop"],
            "loop",
            translate("Video Parameters", "Loop the whole video"),
        )

        self.loop_start_box, self.loop_start_now, self.loop_start_clear = (
            self._time_row(
                card, 0, translate("Video Parameters", "Start"), "loop_start"
            )
        )
        self.loop_end_box, self.loop_end_now, self.loop_end_clear = self._time_row(
            card, 1, translate("Video Parameters", "End"), "loop_end"
        )
        self.loop_note = self._note(card, 2)

        self.loop_chapter_button = self._button(
            card_widget, translate("Video Parameters", "Loop Chapter"), "loop_chapter"
        )
        self.loop_chapter_button.setToolTip(
            translate("Video Parameters", "Loop the chapter playing")
        )
        card.addWidget(self.loop_chapter_button, 3, 1, 1, 3, Qt.AlignmentFlag.AlignLeft)

        self.random_check = CheckBox(
            translate("Video Parameters", "Start each pass at random"), card_widget
        )
        self.random_check.clicked.connect(
            lambda: self.playback_set.emit(
                "is_start_random", take_check(self.random_check)
            )
        )
        card.addWidget(self.random_check, 4, 1, 1, 3)

        return card_widget

    def _source_card(self) -> Card:
        """What comes once finished, and how long till then; the file before or after in its folder
        or list, and the subfolders; a list's place, its end and its
        failures."""

        card_widget, card = self._card(
            card_headings()["source"],
            "source",
            translate("Video Parameters", "Reset When finished and the list settings"),
        )

        self.end_box = ChoiceBox(
            #: what a video does once it gets to its end: play the next file...
            translate("Video Parameters", "When finished"),
            card_widget,
        )
        self.end_box.set_choices(list(end_actions().items()))
        self.end_box.chosen.connect(
            lambda action: self.playback_set.emit("end_action", action)
        )
        self.end_label = self._row(card, 0, self.end_box)

        self.play_time_box = ChoiceBox(
            #: how long each video plays before the next one: "Play for 1 minute"
            translate("Video Parameters", "Play for"),
            card_widget,
        )
        self.play_time_box.setToolTip(
            translate(
                "Video Parameters", "How long each video plays before the next one"
            )
        )
        self.play_time_box.chosen.connect(self._take_play_time)
        self.play_time_label = self._row(card, 1, self.play_time_box)

        self._file_row(card, 2)
        self.recursive_check = CheckBox(
            translate("Video Parameters", "Include subfolders"), card_widget
        )
        self.recursive_check.setToolTip(
            translate(
                "Video Parameters", "Go through the folders inside its folder too"
            )
        )
        self.recursive_check.clicked.connect(
            lambda: self.playback_set.emit(
                "is_dir_recursive", take_check(self.recursive_check)
            )
        )
        card.addWidget(self.recursive_check, 3, 1, 1, 3)

        self.list_place = QLabel(card_widget)
        self.open_list_button = self._button(
            card_widget, translate("Video Parameters", "List..."), "open_list"
        )
        self.leave_list_button = self._button(
            card_widget, translate("Video Parameters", "Leave"), "leave_list"
        )
        self.leave_list_button.setToolTip(
            translate("Video Parameters", "Play this video alone, off its list")
        )
        # one playing a video alone: a list made of it, or of its folder
        self.make_list_button = self._button(
            card_widget, translate("Video Parameters", "Make List..."), "make_list"
        )
        self.make_list_button.setToolTip(
            translate("Video Parameters", "Make this cell play a list")
        )
        place = QHBoxLayout()
        place.setSpacing(6)
        place.addWidget(self.list_place)
        place.addSpacing(6)
        place.addWidget(self.open_list_button)
        place.addWidget(self.leave_list_button)
        place.addWidget(self.make_list_button)
        place.addStretch(1)
        self.list_label = self._label(
            card, 4, translate("Video Parameters", "List"), self.open_list_button
        )
        card.addLayout(place, 4, 1, 1, 3)

        self.list_end_box = ChoiceBox(
            translate("Video Parameters", "At the end"), card_widget
        )
        self.list_end_box.set_choices(list(list_end_actions().items()))
        self.list_end_box.chosen.connect(
            lambda action: self.playback_set.emit("list_end_action", action)
        )
        self.list_end_label = self._row(card, 5, self.list_end_box)

        self.list_fail_box = ChoiceBox(
            translate("Video Parameters", "If one fails"), card_widget
        )
        self.list_fail_box.set_choices(list(list_fail_actions().items()))
        self.list_fail_box.chosen.connect(
            lambda action: self.playback_set.emit("list_fail_action", action)
        )
        #: after "Play next": how long to wait first
        self.fail_after = QLabel(translate("Video Parameters", "after"), card_widget)
        #: "s" is short for seconds, after a number
        seconds = " " + translate("Video Parameters", "s")
        self.fail_wait_box = PictureValueBox(
            translate("Video Parameters", "Play next after"),
            card_widget,
            0,
            MAX_LIST_FAIL_WAIT_SEC,
            unit=seconds,
            is_signed=False,
        )
        self.fail_wait_box.valueChanged.connect(
            lambda sec: self.playback_set.emit("list_fail_wait_sec", sec)
        )
        fail = QHBoxLayout()
        fail.setSpacing(6)
        fail.addWidget(self.list_fail_box)
        fail.addWidget(self.fail_after)
        fail.addWidget(self.fail_wait_box)
        fail.addStretch(1)
        self.list_fail_label = self._label(
            card, 6, self.list_fail_box.accessibleName(), self.list_fail_box
        )
        card.addLayout(fail, 6, 1, 1, 3)

        return card_widget

    def _take_play_time(self, choice: object) -> None:
        if choice == OTHER_TIME:
            self.playback_set.emit("ask_play_time", None)
        else:
            self.playback_set.emit("play_time_sec", choice)

    def _stream_card(self) -> Card:
        """What comes over the network: its quality, what to do on an error,
        and a live one's reloads."""

        card_widget, card = self._card(
            card_headings()["stream"],
            "stream",
            translate("Video Parameters", "Reset the network settings"),
        )

        self.quality_box = ChoiceBox(
            translate("Video Parameters", "Quality"), card_widget, is_cut_short=True
        )
        self.quality_box.chosen.connect(
            lambda key: self.playback_set.emit("quality", key)
        )
        self.quality_label = self._label(
            card, 0, self.quality_box.accessibleName(), self.quality_box
        )
        card.addWidget(self.quality_box, 0, 1, 1, 3)

        self.retry_box = ChoiceBox(
            translate("Video Parameters", "Network error"), card_widget
        )
        self.retry_box.set_choices(list(network_retry_modes().items()))
        self.retry_box.chosen.connect(
            lambda mode: self.playback_set.emit("network_retry_mode", mode)
        )
        self.retry_times_box = PictureValueBox(
            #: after "Reload a few times": how many
            translate("Video Parameters", "Times"),
            card_widget,
            1,
            MAX_NETWORK_RETRIES,
            is_signed=False,
        )
        self.retry_times_box.valueChanged.connect(
            lambda times: self.playback_set.emit("network_retry_times", times)
        )
        self.retry_times_text = QLabel(
            #: after a number of reloads, as in "3 times"
            translate("Video Parameters", "times"),
            card_widget,
        )
        retry = QHBoxLayout()
        retry.setSpacing(6)
        retry.addWidget(self.retry_box)
        retry.addWidget(self.retry_times_box)
        retry.addWidget(self.retry_times_text)
        retry.addStretch(1)
        # as tall as the number shown beside it with Reload a few times: the
        # row doesn't grow as it comes
        self.retry_box.setMinimumHeight(self.retry_times_box.sizeHint().height())
        self.retry_label = self._label(
            card, 1, self.retry_box.accessibleName(), self.retry_box
        )
        card.addLayout(retry, 1, 1, 1, 3)

        self.reload_check = CheckBox(
            #: a switch: a live stream reloaded every so many minutes
            translate("Video Parameters", "Every"),
            card_widget,
        )
        self.reload_check.setToolTip(
            translate("Video Parameters", "Reload a live stream every so often")
        )
        self.reload_check.clicked.connect(self._on_reload_check)
        #: "min" is short for minutes, after a number
        minutes = " " + translate("Video Parameters", "min")
        self.reload_box = PictureValueBox(
            translate("Video Parameters", "Auto reload"),
            card_widget,
            1,
            MAX_RELOAD_MIN,
            unit=minutes,
            is_signed=False,
        )
        self.reload_box.valueChanged.connect(
            lambda minutes: self.playback_set.emit("auto_reload_timer_min", minutes)
        )
        reload = QHBoxLayout()
        reload.setSpacing(6)
        reload.addWidget(self.reload_check)
        reload.addWidget(self.reload_box)
        reload.addStretch(1)
        self.reload_label = self._label(
            card, 2, self.reload_box.accessibleName(), self.reload_check
        )
        card.addLayout(reload, 2, 1, 1, 3)

        return card_widget

    # the rows --------------------------------------------------------------

    def _row(self, card: QGridLayout, row: int, box: ChoiceBox) -> QLabel:
        """A choice's label, and it in the columns after it."""

        label = self._label(card, row, box.accessibleName(), box)
        card.addWidget(box, row, 1, 1, 3, Qt.AlignmentFlag.AlignLeft)
        return label

    def _button(self, parent: QWidget, text: str, name: str) -> QPushButton:
        button = QPushButton(text, parent)
        button.setAutoDefault(False)
        button.clicked.connect(lambda: self.playback_set.emit(name, None))
        return button

    def _steps(
        self,
        parent: QWidget,
        name: str,
        back_tip: str,
        on_tip: str,
        icons: tuple[str, str] = ("chevron-left", "chevron-right"),
        is_raised: bool = True,
    ) -> tuple[QToolButton, QToolButton]:
        """The buttons going to the one before, and the one after (a
        chapter, a bookmark, a frame), as chevrons: name_step said, -1 or
        1."""

        buttons = []
        for icon, tip, step in ((icons[0], back_tip, -1), (icons[1], on_tip, 1)):
            button = QToolButton(parent)
            button.setIcon(QIcon.fromTheme(icon))
            button.setAutoRaise(is_raised)
            button.setToolTip(tip)
            button.setAccessibleName(tip)
            button.clicked.connect(
                lambda _checked, s=step: self.playback_set.emit(f"{name}_step", s)
            )
            buttons.append(button)
        return buttons[0], buttons[1]

    def _time_row(
        self, card: QGridLayout, row: int, title: str, name: str
    ) -> tuple[QLineEdit, QPushButton, QToolButton]:
        """A time typed, taken on Enter; Set to Now; and a clear, for the
        video's own end."""

        parent = parent_of(card)

        box = QLineEdit(parent)
        box.setAccessibleName(title)
        box.setAlignment(Qt.AlignmentFlag.AlignRight)
        box.setFixedWidth(time_box_width(box))
        box.setToolTip(translate("Video Parameters", "A time, as 1:05 or 1:05.5"))
        box.returnPressed.connect(lambda: self._on_time(box, name))

        now = self._button(
            parent, translate("Video Parameters", "Set to Now"), f"{name}_now"
        )
        now.setToolTip(translate("Video Parameters", "Where the video is now"))

        clear = card_reset_button(
            parent,
            translate("Video Parameters", "Clear"),
            lambda: self.playback_set.emit(name, None),
        )

        times = QHBoxLayout()
        times.setSpacing(6)
        times.addWidget(box)
        times.addWidget(now)
        times.addWidget(clear)
        times.addStretch(1)

        self._label(card, row, title, box)
        card.addLayout(times, row, 1, 1, 3)

        return box, now, clear

    # what it shows -------------------------------------------------------

    def show_picked(self, picked: PlaybackPicked) -> None:
        """Its cards' resets are the window's to enable, as the others'."""

        self._picked = picked
        self._show_jump(picked)
        self._show_speed(picked)
        self._show_loop(picked)
        self._show_source(picked)
        self._show_stream(picked)

    def _show_jump(self, picked: PlaybackPicked) -> None:
        """Its rows for what isn't live; one some have greyed rather than
        hidden, so the rows stay put going from one file to another."""

        has_time = bool(picked.seekable_videos)
        is_one = len(picked.videos) == 1

        # none loaded: all but Play greyed out, which loads them again
        show_only({self.jump_card: picked.shows_timed_cards})
        # its heading's switches kept: they are the playlist's
        self.jump_card.body.setEnabled(bool(picked.videos))
        for widget in self._moves:
            widget.setEnabled(has_time)

        for (slot, direction), button in self.seek_buttons.items():
            step = picked.seek_steps[slot == "long"]
            text = f"+{step}" if direction > 0 else f"-{step}"
            if button.text() != text:
                button.setText(text)

        self._show_times(picked)

        self._show_play_pause(picked.is_playing)
        self.seek_sync.show_on(
            picked.is_seek_synced,
            translate("Video Parameters", "Seeks are synced: all videos follow."),
        )
        self.pause_sync.show_on(
            picked.is_pause_synced,
            translate("Video Parameters", "Play/Pause is synced: all videos follow."),
        )

        self.chapter_box.set_choices(picked.chapters)
        if not picked.has_chapters:
            chapter_text = translate("Video Parameters", "No chapters")
        else:
            chapter_text = "" if is_one else MIXED_TEXT
        self.chapter_box.setPlaceholderText(chapter_text)
        self.chapter_box.set_values([] if picked.chapter is None else [picked.chapter])
        self.chapter_box.setEnabled(bool(picked.chapters))
        for button in (self.chapter_back, self.chapter_on):
            button.setEnabled(picked.has_chapters)

        self.bookmarks_count.setText(str(picked.bookmarks))
        for button in (self.bookmark_back, self.bookmark_on):
            button.setEnabled(picked.bookmarks > 0)
        for button in (self.add_bookmark_button, self.manage_bookmarks_button):
            button.setEnabled(picked.can_edit_bookmarks)

        show_only(dict.fromkeys(self._offset_widgets, picked.is_seek_by_time))
        self.offset_box.show_times([offset_txt(offset) for offset in picked.offsets])
        self.offset_reset.setEnabled(any(picked.offsets))

    def _show_play_pause(self, is_playing: bool) -> None:
        """Pause while any of them plays, else Play."""

        button = self.play_pause_button
        if button.property("is_playing") == is_playing:
            return

        button.setProperty("is_playing", is_playing)
        button.setIcon(QIcon.fromTheme("pause" if is_playing else "play"))
        tip = (
            translate("Video Parameters", "Pause")
            if is_playing
            else translate("Video Parameters", "Play", "button")
        )
        button.setToolTip(tip)
        button.setAccessibleName(tip)

    def _show_speed(self, picked: PlaybackPicked) -> None:
        has_speed = bool(picked.seekable_videos)

        show_only({self.speed_card: picked.shows_timed_cards})
        self.speed_card.body.setEnabled(has_speed)

        speeds = picked.speed or [picked.default_speed]
        self.speed_slider.set_default(picked.default_speed)
        self.speed_slider.set_values(speeds)
        self.speed_box.set_values(speeds)
        self.speed_reset.setEnabled(
            any(speed != picked.default_speed for speed in picked.speed)
        )
        self.each.panels["rate"].set_default(picked.default_speed)
        self.each.show_videos(
            "rate",
            [
                EachVideo(*video, speed, SPEED_MIN, SPEED_MAX)
                for video, speed in zip(
                    picked.seekable_videos, picked.speed, strict=True
                )
            ],
            # one speed for them all: none of its own
            is_enabled=not picked.is_speed_synced,
        )
        self.speed_sync.show_on(
            picked.is_speed_synced,
            translate("Video Parameters", "Speeds are synced: all videos follow."),
        )
        # some of them live: theirs isn't set
        self._show_note(
            self.speed_note,
            has_speed and picked.live > 0,
            translate("Video Parameters", "A live stream plays at its own speed.")
            if picked.live == 1
            else translate("Video Parameters", "Live streams play at their own speed."),
        )

    def _show_loop(self, picked: PlaybackPicked) -> None:
        show_only({self.loop_card: picked.shows_timed_cards})
        self.loop_card.body.setEnabled(bool(picked.seekable_videos))

        is_mixed = False
        for box, values, clear in (
            (self.loop_start_box, picked.loop_start, self.loop_start_clear),
            (self.loop_end_box, picked.loop_end, self.loop_end_clear),
        ):
            is_mixed = is_mixed or len(set(values)) > 1
            self._show_time(box, values)
            clear.setEnabled(any(values))

        self._show_note(
            self.loop_note,
            is_mixed,
            translate(
                "Video Parameters", "Each its own. Set to Now: each where it is."
            ),
        )

        self.loop_chapter_button.setEnabled(picked.has_chapters)
        show_check(self.random_check, picked.random)

    def _show_time(self, box: QLineEdit, values: list[str]) -> None:
        """The time of the videos picked: the end's, blank; mixed, a dash.
        Not while one typed waits for Enter."""

        if box.hasFocus() and box.isModified():
            return

        is_mixed = len(set(values)) > 1
        text = "" if is_mixed or not values else values[0]
        if box.text() != text:
            box.setText(text)
        box.setPlaceholderText(MIXED_TEXT if is_mixed else "")

    def _show_source(self, picked: PlaybackPicked) -> None:
        """When finished with the choices of the videos picked; it, the play
        time, the file steps and the subfolders greyed where none has them, so the rows
        stay put (a live stream off a list: its list to make); a list's rows
        where one plays a list."""

        has_list = bool(picked.list_end)

        self.source_card.setEnabled(bool(picked.videos))

        choices = end_actions()
        self.end_box.set_choices(
            [
                (action, text)
                for action, text in choices.items()
                if action in picked.end_choices or not picked.videos
            ]
        )
        self.end_box.set_values(picked.end_action)
        # none of them ends that way: a live stream off a list
        self.end_box.setEnabled(bool(picked.end_choices) or not picked.videos)

        self.play_time_box.set_choices(play_time_choices(picked.play_time))
        self.play_time_box.set_values(picked.play_time)
        self.play_time_box.setEnabled(bool(picked.play_time))

        for button in (self.file_back, self.file_on, self.random_file_button):
            button.setEnabled(picked.can_change_file)
        # greyed rather than hidden for a list or a URL: the card keeps its
        # size going from one to a file
        show_check(self.recursive_check, picked.recursive)
        self.recursive_check.setEnabled(bool(picked.recursive))

        self.list_place.setText(picked.list_place)
        self.open_list_button.setEnabled(has_list and len(picked.videos) == 1)
        # none of them on a list: one, alone, can be made to play one
        self.make_list_button.setEnabled(len(picked.videos) == 1)
        show_only(
            {
                self.list_label: bool(picked.videos),
                self.make_list_button: not has_list,
            }
        )
        self.list_end_box.set_values(picked.list_end)
        self.list_fail_box.set_values(picked.list_fail)
        self.fail_wait_box.set_values(picked.list_fail_wait)
        self.fail_wait_box.setEnabled(ListFailAction.PLAY_NEXT in picked.list_fail)
        self.fail_after.setEnabled(self.fail_wait_box.isEnabled())
        show_only(
            dict.fromkeys(
                (
                    self.list_place,
                    self.open_list_button,
                    self.leave_list_button,
                    self.list_end_label,
                    self.list_end_box,
                    self.list_fail_label,
                    self.list_fail_box,
                    self.fail_after,
                    self.fail_wait_box,
                ),
                has_list,
            )
        )

    def _show_stream(self, picked: PlaybackPicked) -> None:
        """Its quality where there is one to choose, what to do on a network
        error, and a live one's reloads."""

        has_network = bool(picked.retry_mode)

        show_only({self.stream_card: has_network})

        self.quality_box.set_choices(picked.qualities)
        self.quality_box.set_values([] if picked.quality is None else [picked.quality])
        show_only(
            dict.fromkeys(
                (self.quality_label, self.quality_box), bool(picked.qualities)
            )
        )

        self.retry_box.set_values(picked.retry_mode)
        self.retry_times_box.set_values(picked.retry_times)
        is_times = NetworkRetryMode.TIMES in picked.retry_mode
        show_only(
            dict.fromkeys((self.retry_times_box, self.retry_times_text), is_times)
        )

        has_live = bool(picked.reload_min)
        is_on = [minutes > 0 for minutes in picked.reload_min]
        show_check(self.reload_check, is_on)
        self.reload_box.set_values([m for m in picked.reload_min if m] or [30])
        self.reload_box.setEnabled(any(is_on))
        show_only(
            dict.fromkeys(
                (self.reload_label, self.reload_check, self.reload_box), has_live
            )
        )

    # what it does --------------------------------------------------------

    def _take_speed(self, speed: int) -> None:
        """Set by its slider, its box or its reset: the others follow."""

        self.speed_slider.set_values([speed])
        self.speed_box.set_values([speed])
        self.playback_set.emit("rate", speed)

    def _on_time(self, box: QLineEdit, name: str) -> None:
        """A time typed, taken: one that isn't a time, the box shown as
        it was."""

        if not box.isModified():
            return
        box.setModified(False)

        text = box.text().strip()
        if not text:
            self.playback_set.emit(name, None)
            return

        time_ms = parse_time_txt(text)
        if time_ms is None:
            box.setText("")
            self._show_loop(self._picked)
            return

        self.playback_set.emit(name, time_ms)

    def _show_times(self, picked: PlaybackPicked) -> None:
        times = picked.times
        self.time_slider.set_values(
            [
                round(now / length * TIME_SHARES) if length else 0
                for now, length in times
            ]
        )
        self.go_to_box.show_times(
            [timestamp_txt(now, length, is_precise=True) for now, length in times]
        )

        if len(times) > 1:
            #: how many cells: as "3 cells"
            text = translate("Video Parameters", "{count} cells").format(
                count=len(times)
            )
        elif times:
            length = times[0][1]
            text = f"/ {timestamp_txt(length, length, is_precise=True)}"
        else:
            text = ""
        if self.time_length.text() != text:
            self.time_length.setText(text)

        self.each.show_videos(
            "time",
            [
                EachVideo(*video, now, 0, length)
                for video, (now, length) in zip(
                    picked.seekable_videos, times, strict=True
                )
            ],
            # one place for them all: none of its own
            is_enabled=bool(times) and not picked.is_seek_synced,
        )

    def _let_go_of_time(self, name: str, _value: object) -> None:
        """Anything asked of the videos by another control (a jump by a
        button that takes no focus): the time typed over left, for it to
        follow them again. Not its own Enter, to type another."""

        if name != "go_to" and self.go_to_box.hasFocus():
            self.go_to_box.clearFocus()

    def _on_go_to(self) -> None:
        """A time or a percent typed, gone to; anything else, taken away:
        the box follows the video again either way."""

        go_to = go_to_of(self.go_to_box.text())
        self.go_to_box.follow()
        if go_to is not None:
            self.playback_set.emit("go_to", go_to)

    def _on_offset(self) -> None:
        """An offset typed, set for each video picked; anything else, taken
        away: the box follows the videos again either way."""

        offset_ms = parse_offset_txt(self.offset_box.text())
        self.offset_box.follow()
        if offset_ms is not None:
            self.playback_set.emit("offset_set", offset_ms)

    def _on_reload_check(self) -> None:
        is_on = take_check(self.reload_check)
        self.playback_set.emit(
            "auto_reload_timer_min", self.reload_box.value() if is_on else 0
        )


def go_to_of(text: str) -> tuple[str, float] | None:
    """Where a text typed in Go to is: ("percent", 0 to 1) for 50%, ("time",
    ms) for 1:05; None for anything else."""

    text = text.strip()

    if text.endswith("%"):
        try:
            percent = float(text[:-1].strip().replace(",", "."))
        except ValueError:
            return None
        if not 0 <= percent <= 100:
            return None
        return "percent", percent / 100

    time_ms = parse_time_txt(text)
    if time_ms is None:
        return None
    return "time", time_ms


def loop_time_txt(time_ms: int | None) -> str:
    """A loop's end as its box shows it, as it may be typed: 1:05, 1:05.5,
    1:02:03; blank for the video's own."""

    if time_ms is None:
        return ""

    is_precise = time_ms % 1000 != 0
    text = timestamp_txt(time_ms, 0, is_precise=is_precise)
    # the milliseconds without their trailing zeros: .5, not .500
    return text.rstrip("0") if is_precise else text


def _widgets_in(layout: QLayout) -> list[QWidget]:
    """The widgets of a layout and of those in it."""

    widgets: list[QWidget] = []
    for index in range(layout.count()):
        item = layout.itemAt(index)
        if item is None:
            continue
        widget, inner = item.widget(), item.layout()
        if widget is not None:
            widgets.append(widget)
        elif inner is not None:
            widgets += _widgets_in(inner)
    return widgets


def play_time_choices(taken: list[int]) -> list[tuple[object, str]]:
    """The menu's times, with those of the videos picked it has no item for
    among them, "1:45", and last any other."""

    times = {
        **{seconds: timestamp_txt(seconds * 1000, 0) for seconds in taken},
        **play_times_in_window(),
    }
    return [
        *sorted(times.items()),
        SEPARATOR,
        (OTHER_TIME, translate("Play Time", "Other…")),
    ]
