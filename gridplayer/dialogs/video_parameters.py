"""The Video Parameters window: beside the player, for the videos picked on
its map of the grid, their picture changed as the sliders move. Its Video
tab is one page of cards, scrolled: their track and shape in their cells,
their zoom and position (video_parameters_view.py), and how they look. A
pill over it for each card, as the settings' links: a click goes to it, the
one in view filled in. Opened again, it is where it was left; the menu's
Custom crop and Set Position go to their card. The window is as wide as it
needs, and as tall as the viewer makes it.

Its Playback tab, first, is a page of its own, with its own pills: the
videos' speed, what they do once finished, their chapters and bookmarks,
their loop, and their list's or stream's settings
(video_parameters_playback.py). Its Audio tab too: the videos' audio
track, volume, delay, mode and device (video_parameters_audio.py); and its
Subtitles tab, last: their subtitles, the site's translations, and the delay
(video_parameters_subtitles.py).

It shows and asks; VideoParametersManager does: it tells the window the map
and the values of the videos picked, and acts on what the window says the
viewer did. With several videos picked a slider shows a ring where each is,
and moving it sets them all to one value; an effect on for some of them is
half ticked. A button at the end of the slider's row opens one for each of
them (video_parameters_each.py).
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import repeat

from PyQt6.QtCore import QEvent, Qt, pyqtBoundSignal, pyqtSignal
from PyQt6.QtGui import (
    QAction,
    QCloseEvent,
    QIcon,
    QKeyEvent,
    QKeySequence,
    QScreen,
    QStandardItemModel,
)
from PyQt6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QMenu,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from gridplayer.dialogs.video_parameters_audio import AudioPage, AudioPicked
from gridplayer.dialogs.video_parameters_controls import (
    AUDIO_CARDS,
    CARDS,
    PLAYBACK_CARDS,
    SUBTITLE_CARDS,
    VIDEO_CARDS,
    WINDOW_WIDTH,
    Card,
    CheckBox,
    OneLineLabel,
    PagesScroll,
    PictureSlider,
    PictureValueBox,
    card_headings,
    card_reset_button,
    heading_reset,
    lay_out_up,
    new_card,
    show_check,
    show_only,
    take_check,
)
from gridplayer.dialogs.video_parameters_copy import (
    DEFAULT_COPY_GROUPS,
    GroupsCard,
)
from gridplayer.dialogs.video_parameters_each import EachRows, EachVideo
from gridplayer.dialogs.video_parameters_head import StateLine, TitleLabel
from gridplayer.dialogs.video_parameters_playback import (
    PlaybackPage,
    PlaybackPicked,
)
from gridplayer.dialogs.video_parameters_subtitles import (
    SubtitlesPage,
    SubtitlesPicked,
)
from gridplayer.dialogs.video_parameters_view import (
    ChoiceBox,
    Choices,
    ViewPage,
    ViewPicked,
    ZoomPage,
)
from gridplayer.models.video_picture import (
    ADJUST_FIELDS,
    EFFECT_AMOUNTS,
    EFFECT_FIELDS,
    PICTURE_MAX,
    PICTURE_MIN,
    VideoPicture,
)
from gridplayer.params.settings_fields.choices import (
    deinterlace_modes,
    deinterlace_states,
)
from gridplayer.params.static import VideoDeinterlace, VideoDeinterlaceMode
from gridplayer.params.theme import THIN_SCROLL_BARS, set_secondary
from gridplayer.utils.cell_map import MapBox
from gridplayer.utils.own_keys import claims_own_key, is_plain
from gridplayer.utils.qt import bold, translate
from gridplayer.utils.there import there
from gridplayer.widgets.cell_map import CellMap
from gridplayer.widgets.custom_menu import KeptOpenMenu
from gridplayer.widgets.page_tabs import UnderlineTabs
from gridplayer.widgets.section_links import SectionLinks
from gridplayer.widgets.settings_controls import fit_fields
from gridplayer.widgets.video_block_picture import picture_field_name


@dataclass
class PickedState:
    """What the window shows of the videos picked."""

    title: str = ""
    detail: str = ""
    # how the videos picked are doing: a state's sign or None, and a text
    state: list[tuple[str | None, str]] = field(default_factory=list)
    # each value of the picture, for each video picked
    values: dict[str, list[int]] = field(default_factory=dict)
    # what of the picture a video picked can't have changed: see
    # VideoFrameBase.unavailable_picture_fields
    unavailable: frozenset[str] = frozenset()
    # the videos picked that have loaded, in the order of the values: their
    # ids, numbers on the map and names; and what of the picture each can't
    # have changed
    videos: list[tuple[object, int, str]] = field(default_factory=list)
    each_unavailable: list[frozenset[str]] = field(default_factory=list)
    can_copy: bool = False
    can_paste: bool = False
    can_apply_to_all: bool = False
    # what Paste and Apply to All gave last, and whose settings were copied
    copy_groups: frozenset[str] = DEFAULT_COPY_GROUPS
    copied_from: str = ""
    # the cards with something to reset, by their keys: see CARD_RESETS
    resettable: frozenset[str] = frozenset()
    can_undo: bool = False
    can_redo: bool = False
    # deinterlacing, for each video picked with a picture, and the modes
    # one of them can't have
    deinterlace: list[VideoDeinterlace] = field(default_factory=list)
    deinterlace_mode: list[VideoDeinterlaceMode] = field(default_factory=list)
    unavailable_modes: frozenset[VideoDeinterlaceMode] = frozenset()
    # the view's: None where no video picked shows a picture
    view: ViewPicked | None = None
    # zoom and position synced: shown with or without a picture picked
    is_zoom_synced: bool = False
    audio: AudioPicked = field(default_factory=AudioPicked)
    subtitles: SubtitlesPicked = field(default_factory=SubtitlesPicked)
    playback: PlaybackPicked = field(default_factory=PlaybackPicked)

    @property
    def has_videos(self) -> bool:
        return any(self.values.values())


# around the window's contents
MARGIN = 12
# between the map and the text beside it; between the text's lines; and
# over and between the buttons under the text
HEAD_GAP = 12
HEAD_SPACING = 4
BUTTONS_GAP = 6
# kept free under the window on its screen
SCREEN_GAP = 16
# its height at first, where the screen has room
DEFAULT_HEIGHT = 720
# allowed for a title bar, before the window has one
TITLE_BAR = 40


class VideoParametersWindow(QWidget):
    # a box of the map clicked: the video's id, and whether Shift was held
    map_clicked = pyqtSignal(object, bool)
    # the video whose box is pointed at, None for none
    map_pointed = pyqtSignal(object)
    pick_all_asked = pyqtSignal()
    # the tiles of the videos picked put in front of the others, or behind:
    # True for in front
    stack_asked = pyqtSignal(bool)
    # one value of the picture set for the videos picked: its name, and it
    value_set = pyqtSignal(str, int)
    # an effect turned on or off for the videos picked
    effect_set = pyqtSignal(str, bool)
    # a value of the picture or the view set for some of the videos picked,
    # each its own: its name, and the values by video id
    each_set = pyqtSignal(str, object)
    # one thing of the view set for the videos picked: see _Page.view_set
    view_set = pyqtSignal(str, object)
    # deinterlacing set for the videos picked: "deinterlace" and a
    # VideoDeinterlace, or "mode" and a VideoDeinterlaceMode
    deinterlace_set = pyqtSignal(str, object)
    # one thing of the sound set for the videos picked: see AudioPage.audio_set
    audio_set = pyqtSignal(str, object)
    # one thing of the subtitles set for the videos picked: see
    # SubtitlesPage.subtitles_set
    subtitles_set = pyqtSignal(str, object)
    # one thing of playback set or done for the videos picked: see
    # PlaybackPage.playback_set
    playback_set = pyqtSignal(str, object)
    copy_asked = pyqtSignal()
    # with what to give: a frozenset of COPY_GROUPS
    paste_asked = pyqtSignal(object)
    apply_to_all_asked = pyqtSignal(object)
    # a card's reset: its key, one of CARD_RESETS
    card_reset = pyqtSignal(str)
    # a Sync switch clicked; one's settings asked for, to put in the menu,
    # and one of them picked
    sync_toggled = pyqtSignal(str)
    sync_menu = pyqtSignal(str, QMenu)
    sync_switched = pyqtSignal()
    undo_asked = pyqtSignal()
    redo_asked = pyqtSignal()
    closed = pyqtSignal()

    # its buttons made: their heights matched again as the style changes
    _is_built = False

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.Tool)

        self.setWindowTitle(translate("Video Parameters", "Parameters"))
        # the theme's thin scroll bars, as the settings'
        self.setProperty(THIN_SCROLL_BARS, True)

        self.map = CellMap(self)
        self.map.clicked.connect(self.map_clicked)
        self.map.pointed.connect(self.map_pointed)

        self.title = TitleLabel(self)
        bold(self.title)

        # its number, or theirs
        self.detail = OneLineLabel(self)
        set_secondary(self.detail)

        # playing, paused, failed...: why most of it may be greyed out
        self.state_line = StateLine(self)

        self.pick_all_button = QPushButton(
            translate("Video Parameters", "Pick All"), self
        )
        self.pick_all_button.setAutoDefault(False)
        self.pick_all_button.clicked.connect(self.pick_all_asked)

        # the tiles wholly under others, which can't be clicked on the map:
        # shown only while there are any
        self.hidden_button = self._tool_button(
            "tiles-hidden",
            translate("Video Parameters", "Videos whose tiles are wholly under others"),
        )
        self.hidden_button.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        self.hidden_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.hidden_menu = KeptOpenMenu(parent=self.hidden_button)
        self.hidden_button.setMenu(self.hidden_menu)
        self.hidden_menu.aboutToShow.connect(self._fill_hidden_menu)
        self.hidden_menu.hovered.connect(self._on_hidden_hovered)
        self.hidden_menu.aboutToHide.connect(lambda: self._point_hidden(None))
        self.hidden_button.hide()

        # in Free Tiles, as the menu has them
        self.front_button = self._tool_button(
            "grid-tile-front",
            translate("Video Parameters", "Bring to Front"),
            lambda: self.stack_asked.emit(True),
        )
        self.back_button = self._tool_button(
            "grid-tile-back",
            translate("Video Parameters", "Send to Back"),
            lambda: self.stack_asked.emit(False),
        )

        # Pick All, and the tiles' order beside it
        buttons_row = QHBoxLayout()
        buttons_row.setSpacing(2)
        buttons_row.addWidget(self.pick_all_button)
        buttons_row.addSpacing(BUTTONS_GAP - 2)
        buttons_row.addWidget(self.hidden_button)
        buttons_row.addSpacing(BUTTONS_GAP - 2)
        buttons_row.addWidget(self.front_button)
        buttons_row.addWidget(self.back_button)
        buttons_row.addStretch(1)
        # until the player says tiles can be stacked
        self.show_stack(False, False, False)
        self._match_buttons()
        self._is_built = True

        # the buttons under the text, at the foot of the map
        about = QVBoxLayout()
        about.setSpacing(HEAD_SPACING)
        about.addWidget(self.title)
        about.addWidget(self.detail)
        about.addWidget(self.state_line)
        about.addStretch(1)
        about.addSpacing(BUTTONS_GAP - HEAD_SPACING)
        about.addLayout(buttons_row)

        # the map as tall as the head, the boxes of tiles under others in
        # it under the map
        mapped = QVBoxLayout()
        mapped.addWidget(self.map, 0, Qt.AlignmentFlag.AlignLeft)
        mapped.addStretch(1)

        top = QHBoxLayout()
        top.setSpacing(HEAD_GAP)
        top.addLayout(mapped)
        top.addLayout(about, 1)

        # each card's reset, by its key
        self._card_resets: dict[str, QToolButton] = {}

        # the rows that open a slider for each video, on every card: one
        # open at a time
        self.each = EachRows(self)
        self.each.values_set.connect(self.each_set)

        self.sliders: dict[str, PictureSlider] = {}
        self.boxes: dict[str, PictureValueBox] = {}
        self.resets: dict[str, QToolButton] = {}
        self.labels: dict[str, QLabel] = {}
        # what each value's reset puts it back to, and how far it goes
        self._defaults: dict[str, int] = {}
        self._ranges: dict[str, tuple[int, int]] = {}

        # the tabs over the pages, each page with its pills
        self.tabs = UnderlineTabs(self)
        self.tabs.add_tab(
            #: a heading: of a video's speed, loop, list and stream, as a tab
            translate("Video Parameters", "Playback"),
            QIcon.fromTheme("page-player"),
        )
        self.tabs.add_tab(
            #: a heading: of a video's own settings, as a tab
            translate("Video Parameters", "Video"),
            QIcon.fromTheme("page-video"),
        )
        self.tabs.add_tab(
            #: a heading: of a video's sound settings, as a tab
            translate("Video Parameters", "Audio"),
            QIcon.fromTheme("page-audio"),
        )
        self.tabs.add_tab(
            #: a heading: of a video's subtitle settings, as a tab
            translate("Video Parameters", "Subtitles"),
            QIcon.fromTheme("page-subtitles"),
        )

        # Tab goes in the order things are made, as they are shown: the
        # page in the window before its pills, and they before its cards

        headings = card_headings()

        # the Playback tab's page, in a scroll of its own, under its pills
        self.playback_scroll = PagesScroll(self)
        self.playback_pages = SectionLinks(
            self.playback_scroll,
            [(headings[name], None) for name in PLAYBACK_CARDS],
            self,
        )
        self.playback_page = PlaybackPage(self.each)
        self.playback_page.playback_set.connect(self.playback_set)
        self.playback_page.card_reset.connect(self.card_reset)
        self.playback_page.sync_toggled.connect(self.sync_toggled)
        self.playback_page.sync_menu.connect(self.sync_menu)
        self.playback_page.sync_switched.connect(self.sync_switched)
        self.playback_scroll.setWidget(self.playback_page)

        self.pages_widget = QWidget()
        pages = QVBoxLayout(self.pages_widget)
        pages.setContentsMargins(0, 0, 0, 0)
        pages.setSpacing(12)
        self.video_scroll = PagesScroll(self)
        self.video_scroll.setWidget(self.pages_widget)

        # a pill for each card, over the page
        self.pages = SectionLinks(
            self.video_scroll, [(headings[name], None) for name in VIDEO_CARDS], self
        )

        self.view_page = ViewPage(self.each, self)
        self.view_page.view_set.connect(self.view_set)
        self.view_page.card_reset.connect(self.card_reset)

        self.zoom_page = ZoomPage(self.each, self)
        self.zoom_page.view_set.connect(self.view_set)
        self.zoom_page.card_reset.connect(self.card_reset)
        self.zoom_page.sync_toggled.connect(self.sync_toggled)

        self.adjust_card, card = self._card(
            card_headings()["picture"],
            "adjust",
            translate("Video Parameters", "Reset the adjustments"),
        )

        # a row for each value, and its panel's under it
        for index, name in enumerate(ADJUST_FIELDS):
            row = 1 + 2 * index
            label = QLabel(picture_field_name(name), self.adjust_card)
            label.setBuddy(self._value_row(card, row, name))
            card.addWidget(label, row, 0)
            self.labels[name] = label

        self.mixed_note = QLabel(
            translate(
                "Video Parameters",
                "A ring for each video picked. Move it to give them all one value.",
            ),
            self.adjust_card,
        )
        self.mixed_note.setWordWrap(True)
        set_secondary(self.mixed_note)
        card.addWidget(self.mixed_note, 1 + 2 * len(ADJUST_FIELDS), 0, 1, 5)

        fit_fields(self.adjust_card)

        self.effects_card = self._effects_card()
        self.deinterlace_card = self._deinterlace_card()

        # the sliders of the cards in one column
        names = [
            *self.labels.values(),
            *self.switches.values(),
            *self._deinterlace_labels,
        ]
        name_width = max(widget.sizeHint().width() for widget in names)
        for card_widget in (self.adjust_card, self.effects_card, self.deinterlace_card):
            card_widget.grid.setColumnMinimumWidth(0, name_width)

        self.picture_page = QWidget(self)
        picture = QVBoxLayout(self.picture_page)
        picture.setContentsMargins(0, 0, 0, 0)
        picture.setSpacing(12)
        picture.addWidget(self.adjust_card)
        picture.addWidget(self.effects_card)
        picture.addWidget(self.deinterlace_card)

        for page in (self.view_page, self.zoom_page, self.picture_page):
            pages.addWidget(page)
        pages.addStretch(1)

        # the Audio tab's page, in a scroll of its own, under its pills
        self.audio_scroll = PagesScroll(self)
        self.audio_pages = SectionLinks(
            self.audio_scroll, [(headings[name], None) for name in AUDIO_CARDS], self
        )
        self.audio_page = AudioPage(self.each)
        self.audio_page.audio_set.connect(self.audio_set)
        self.audio_page.card_reset.connect(self.card_reset)
        self.audio_scroll.setWidget(self.audio_page)

        # the Subtitles tab's page, in a scroll of its own, under its pills
        self.subtitles_scroll = PagesScroll(self)
        self.subtitles_pages = SectionLinks(
            self.subtitles_scroll,
            [(headings[name], None) for name in SUBTITLE_CARDS],
            self,
        )
        self.subtitles_page = SubtitlesPage(self.each)
        self.subtitles_page.subtitles_set.connect(self.subtitles_set)
        self.subtitles_page.card_reset.connect(self.card_reset)
        self.subtitles_scroll.setWidget(self.subtitles_page)

        # every card's reset, by its key
        self.card_resets = {
            **self.playback_page.card_resets,
            **self._card_resets,
            **self.view_page.card_resets,
            **self.zoom_page.card_resets,
            **self.audio_page.card_resets,
            **self.subtitles_page.card_resets,
        }

        # the cards by name, the pills' sections
        self.cards = dict(
            zip(
                CARDS,
                [
                    *self.playback_page.cards,
                    *self.view_page.cards,
                    *self.zoom_page.cards,
                    self.adjust_card,
                    self.effects_card,
                    self.deinterlace_card,
                    *self.audio_page.cards,
                    *self.subtitles_page.cards,
                ],
                strict=True,
            )
        )
        # each tab's cards, pills and page, in the tabs' order
        self._tab_pages = [
            (PLAYBACK_CARDS, self.playback_pages, self.playback_scroll),
            (VIDEO_CARDS, self.pages, self.video_scroll),
            (AUDIO_CARDS, self.audio_pages, self.audio_scroll),
            (SUBTITLE_CARDS, self.subtitles_pages, self.subtitles_scroll),
        ]
        for names, pills, _scroll in self._tab_pages:
            pills.set_sections([self.cards[name] for name in names])

        self.copy_button = self._button(
            #: a button: copies all of a video's settings, to paste on others
            translate("Video Parameters", "Copy"),
            translate("Video Parameters", "Copy all of this video's settings"),
            self.copy_asked,
        )
        self.copy_button.setIcon(QIcon.fromTheme("copy"))

        #: a button: gives the picked videos some of the settings copied
        paste = translate("Video Parameters", "Paste")
        self.paste_button = self._button(
            paste,
            translate(
                "Video Parameters", "Give the picked videos some of the settings copied"
            ),
        )
        self.paste_button.setIcon(QIcon.fromTheme("paste"))
        self.paste_card = GroupsCard(paste, self.paste_button)
        self.paste_card.chosen.connect(self.paste_asked)

        apply_to_all = translate("Video Parameters", "Apply to All")
        self.apply_to_all_button = self._button(
            apply_to_all,
            translate(
                "Video Parameters", "Give every video some of this one's settings"
            ),
        )
        self.apply_card = GroupsCard(apply_to_all, self.apply_to_all_button)
        self.apply_card.set_title(translate("Video Parameters", "Give every video"))
        self.apply_card.chosen.connect(self.apply_to_all_asked)

        self.undo_button = self._tool_button(
            "grid-undo",
            translate("Video Parameters", "Undo (Ctrl+Z)"),
            self.undo_asked,
        )
        self.redo_button = self._tool_button(
            "grid-redo",
            translate("Video Parameters", "Redo (Ctrl+Shift+Z)"),
            self.redo_asked,
        )

        buttons = QHBoxLayout()
        buttons.addWidget(self.copy_button)
        buttons.addWidget(self.paste_button)
        buttons.addWidget(self.apply_to_all_button)
        buttons.addStretch(1)
        buttons.addWidget(self.undo_button)
        buttons.addWidget(self.redo_button)

        # the scroll bar in the window's right margin: the rest kept from it
        root = QVBoxLayout(self)
        root.setContentsMargins(MARGIN, MARGIN, 0, MARGIN)
        root.setSpacing(12)
        root.addLayout(_inset(top))
        root.addSpacing(-4)
        root.addLayout(_inset(self.tabs))
        root.addSpacing(-2)
        for _names, pills, scroll in self._tab_pages:
            root.addLayout(_inset(pills))
            # the room the window has left: a short page doesn't push the
            # rest apart
            root.addWidget(scroll, 1)
        root.addLayout(_inset(buttons))

        # as wide as it needs, on any tab; as tall as the viewer makes it
        self.setFixedWidth(
            max(
                WINDOW_WIDTH,
                root.sizeHint().width(),
                *(
                    scroll.sizeHint().width() + MARGIN
                    for _names, _pills, scroll in self._tab_pages
                ),
            )
        )

        self.tabs.current_changed.connect(self._show_tab)
        self._show_tab(self.tabs.current_index())

        self.show_picked(PickedState())

    def _effects_card(self) -> Card:
        """A switch for each effect, and the amount of those that have one."""

        self.switches: dict[str, QCheckBox] = {}
        defaults = VideoPicture()

        card_widget, card = self._card(
            card_headings()["effects"],
            "effects",
            translate("Video Parameters", "Turn the effects off"),
        )

        for index, name in enumerate(EFFECT_FIELDS):
            row = 1 + 2 * index
            title = picture_field_name(name)

            switch = CheckBox(title, card_widget)
            switch.clicked.connect(lambda _checked, n=name: self._on_switch(n))
            card.addWidget(switch, row, 0)
            self.switches[name] = switch

            if name not in EFFECT_AMOUNTS:
                continue

            amount, minimum, maximum = EFFECT_AMOUNTS[name]
            self._value_row(
                card, row, amount, minimum, maximum, getattr(defaults, amount), name
            )

        fit_fields(card_widget)

        return card_widget

    def _deinterlace_card(self) -> Card:
        """Deinterlacing, and its mode."""

        card_widget, card = self._card(card_headings()["deinterlace"])

        states = deinterlace_states()
        self.deinterlace_choice = Choices(
            translate("Video Parameters", "Deinterlace"),
            [(state, states[state]) for state in VideoDeinterlace],
            card_widget,
        )
        self.deinterlace_choice.chosen.connect(
            lambda state: self.deinterlace_set.emit("deinterlace", state)
        )

        self.deinterlace_mode_box = ChoiceBox(
            #: how a video is deinterlaced: Yadif, Bob and the rest
            translate("Video Parameters", "Mode"),
            card_widget,
        )
        self.deinterlace_mode_box.chosen.connect(
            lambda mode: self.deinterlace_set.emit("mode", mode)
        )

        self._deinterlace_labels: list[QLabel] = []
        for row, widget in enumerate(
            (self.deinterlace_choice, self.deinterlace_mode_box)
        ):
            label = QLabel(widget.accessibleName(), card_widget)
            label.setBuddy(widget)
            card.addWidget(label, row, 0)
            card.addWidget(widget, row, 1, 1, 3, Qt.AlignmentFlag.AlignLeft)
            self._deinterlace_labels.append(label)

        return card_widget

    def _card(
        self, heading: str | None, reset: str | None = None, reset_tip: str = ""
    ) -> tuple[Card, QGridLayout]:
        """A card of label, slider and box rows, under a heading; a reset
        for all of it in the heading's row, where it has one."""

        card_widget, card = new_card(self, heading)
        if reset is not None:
            self._card_resets[reset] = heading_reset(
                card_widget, reset_tip, lambda: self.card_reset.emit(reset)
            )

        return card_widget, card

    def _value_row(
        self,
        card: QGridLayout,
        row: int,
        name: str,
        minimum: int = PICTURE_MIN,
        maximum: int = PICTURE_MAX,
        default: int = 0,
        switch: str | None = None,
    ) -> PictureSlider:
        """A value's slider, box and reset button, in the columns after its
        label; a button opening a slider for each video after them, in the
        row under it. An effect's amount, with the effect's name."""

        title = picture_field_name(name)
        parent = card.parentWidget()

        slider = PictureSlider(title, parent, minimum, maximum, default)
        box = PictureValueBox(title, parent, minimum, maximum)

        reset = card_reset_button(
            parent,
            translate("Video Parameters", "Reset"),
            lambda: self._take_value(name, default),
        )
        reset.setEnabled(False)

        slider.value_changed.connect(lambda value: self._take_value(name, value))
        box.valueChanged.connect(lambda value: self._take_value(name, value))

        card.addWidget(slider, row, 1)
        card.addWidget(box, row, 2)
        card.addWidget(reset, row, 3)

        self.sliders[name] = slider
        self.boxes[name] = box
        self.resets[name] = reset
        self._defaults[name] = default
        self._ranges[name] = (minimum, maximum)

        self.each.add(
            card,
            row,
            name,
            title,
            default,
            is_signed=minimum < 0,
            toggle=switch,
        )

        return slider

    def _tool_button(
        self,
        icon: str,
        tip: str,
        signal: Callable[[], object] | pyqtBoundSignal | None = None,
    ) -> QToolButton:
        button = QToolButton(self)
        button.setIcon(QIcon.fromTheme(icon))
        button.setToolTip(tip)
        button.setAccessibleName(tip)
        if signal is not None:
            button.clicked.connect(signal)
        return button

    def _button(
        self,
        text: str,
        tip: str,
        signal: Callable[[], object] | pyqtBoundSignal | None = None,
    ) -> QPushButton:
        button = QPushButton(text, self)
        button.setToolTip(tip)
        button.setAutoDefault(False)
        if signal is not None:
            button.clicked.connect(signal)
        return button

    def _show_tab(self, index: int) -> None:
        """Its pills and its page, the others' hidden."""

        show_only(
            {
                widget: tab == index
                for tab, (_names, *widgets) in enumerate(self._tab_pages)
                for widget in widgets
            }
        )

    def is_tab_shown(self, card: str) -> bool:
        """Whether the tab with this card, one of CARDS, is the one shown."""

        return card in self._tab_pages[self.tabs.current_index()][0]

    def show_card(self, name: str) -> None:
        """At its tab, scrolled to a card, one of CARDS, as its pill does:
        laid out first, where it has only just been shown."""

        tab, (names, pills, _scroll) = next(
            (tab, page) for tab, page in enumerate(self._tab_pages) if name in page[0]
        )
        self.tabs.set_current(tab)

        lay_out_up([self.cards[name]])
        # its pill marked while the window scrolls to show a part of it
        pills.hold(names.index(name))

    def fit_screen(self, screen: QScreen) -> None:
        """Its height at first: DEFAULT_HEIGHT, or the screen's room."""

        room = screen.availableGeometry().height() - TITLE_BAR - SCREEN_GAP
        height = max(min(DEFAULT_HEIGHT, room), self.minimumSizeHint().height())
        self.resize(self.width(), height)

    def show_map(
        self,
        boxes: list[MapBox],
        aspect: float,
        names: dict[object, str],
        picked: set[object],
        states: dict[object, str] | None = None,
    ) -> None:
        self.map.set_map(boxes, aspect, names, picked, states)
        self.pick_all_button.setEnabled(bool(boxes) and len(picked) < len(boxes))

        # how many, beside its eye
        count = sum(box.is_under for box in boxes)
        self.hidden_button.setText(str(count))
        self.hidden_button.setVisible(bool(count))

        # the list kept open as they are picked from it: as they are now
        if self.hidden_menu.isVisible():
            listed = [(a.data(), a.text()) for a in self.hidden_menu.actions()]
            if not count:
                self.hidden_menu.hide()
            elif listed != self.map.hidden():
                self._fill_hidden_menu()
            else:
                for action in self.hidden_menu.actions():
                    action.setChecked(self.map.is_picked(action.data()))

    def _fill_hidden_menu(self) -> None:
        """Each by its number and name, ticked where picked: clicked, picked
        as on the map, Shift adding it or taking it away; the list kept
        open, to pick one after another."""

        self.hidden_menu.clear()
        for video_id, label in self.map.hidden():
            action = self.hidden_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(self.map.is_picked(video_id))
            action.setData(video_id)
            action.triggered.connect(
                lambda _checked, video_id=video_id: self.map_clicked.emit(
                    video_id,
                    bool(
                        QApplication.keyboardModifiers()
                        & Qt.KeyboardModifier.ShiftModifier
                    ),
                )
            )

    def _on_hidden_hovered(self, action: QAction) -> None:
        self._point_hidden(action.data())

    def _point_hidden(self, video_id: object) -> None:
        """Outlined on the map and in the player, as a box pointed at."""

        self.map.point_hidden(video_id)
        self.map_pointed.emit(video_id)

    def show_stack(self, is_shown: bool, can_front: bool, can_back: bool) -> None:
        """Bring to Front and Send to Back, where tiles can be stacked: each
        greyed out where it would move none of the videos picked."""

        self.front_button.setVisible(is_shown)
        self.back_button.setVisible(is_shown)
        self.front_button.setEnabled(can_front)
        self.back_button.setEnabled(can_back)

    def show_picked(self, state: PickedState) -> None:
        self.title.set_full_text(state.title)
        self.detail.set_full_text(state.detail)
        self.state_line.set_parts(state.state)

        is_any_mixed = False

        for name in ADJUST_FIELDS:
            values = state.values.get(name, [])
            self.sliders[name].set_values(values)
            self.boxes[name].set_values(values)
            is_mixed = len(set(values)) > 1
            is_any_mixed = is_any_mixed or is_mixed
            # a changed one stands out
            set_secondary(self.labels[name], not is_mixed and not any(values))
            self._show_available(
                name in state.unavailable,
                self.labels[name],
                self.sliders[name],
                self.boxes[name],
            )
            self._sync_reset(name, values)
            self._show_each(name, state)

        for name in EFFECT_FIELDS:
            is_any_mixed = self._show_effect(name, state) or is_any_mixed

        self.adjust_card.setEnabled(state.has_videos)
        self.effects_card.setEnabled(state.has_videos)
        show_only({self.detail: bool(state.detail), self.mixed_note: is_any_mixed})
        self._show_deinterlace(state)

        self.view_page.show_picked(state.view)
        self.zoom_page.show_picked(state.view, state.is_zoom_synced)
        self.audio_page.show_picked(state.audio)
        self.subtitles_page.show_picked(state.subtitles)
        self.playback_page.show_picked(state.playback)
        # a card hidden, its pill too
        for _names, pills, _scroll in self._tab_pages:
            pills.show_links()

        for key, button in self.card_resets.items():
            button.setEnabled(key in state.resettable)

        self.copy_button.setEnabled(state.can_copy)
        self._show_why_one(len(state.playback.videos) > 1)
        self.paste_button.setEnabled(state.can_paste)
        self.apply_to_all_button.setEnabled(state.can_apply_to_all)
        self.paste_card.set_title(
            #: VIDEO is as "Cell 2": the one whose settings were copied
            translate("Video Parameters", "Paste from {video}").format(
                video=state.copied_from
            )
        )
        for card in (self.paste_card, self.apply_card):
            if card.isHidden():
                card.set_groups(state.copy_groups)
        self.undo_button.setEnabled(state.can_undo)
        self.redo_button.setEnabled(state.can_redo)

    def _show_deinterlace(self, state: PickedState) -> None:
        self.deinterlace_card.setEnabled(bool(state.deinterlace))
        self.deinterlace_choice.set_values(state.deinterlace)

        names = deinterlace_modes()
        self.deinterlace_mode_box.set_choices(list(names.items()))
        self.deinterlace_mode_box.set_values(state.deinterlace_mode)
        self.deinterlace_mode_box.setEnabled(
            any(value != VideoDeinterlace.OFF for value in state.deinterlace)
        )

        # those this MPV can't have greyed out, as in the menu
        model = self.deinterlace_mode_box.model()
        assert isinstance(model, QStandardItemModel)  # noqa: S101 - a combo box's own
        for index, mode in enumerate(names):
            item = there(model.item(index), "The list has no such choice")
            item.setEnabled(mode not in state.unavailable_modes)

    def _show_why_one(self, is_several: bool) -> None:
        """With several picked, Copy and Apply to All greyed out, and why."""

        if is_several:
            copy_tip = translate(
                "Video Parameters", "Pick one video to copy its settings"
            )
            apply_tip = translate(
                "Video Parameters", "Pick one video to give its settings to all"
            )
        else:
            copy_tip = translate(
                "Video Parameters", "Copy all of this video's settings"
            )
            apply_tip = translate(
                "Video Parameters", "Give every video some of this one's settings"
            )

        self.copy_button.setToolTip(copy_tip)
        self.apply_to_all_button.setToolTip(apply_tip)

    def _show_effect(self, name: str, state: PickedState) -> bool:
        """Whether the videos picked differ in it."""

        values = state.values.get(name, [])
        is_mixed = len(set(values)) > 1
        is_unavailable = name in state.unavailable

        switch = self.switches[name]
        show_check(switch, [bool(value) for value in values])

        if name not in EFFECT_AMOUNTS:
            self._show_available(is_unavailable, switch)
            return is_mixed

        amount = EFFECT_AMOUNTS[name][0]
        amounts = state.values.get(amount, [])
        slider = self.sliders[amount]
        box = self.boxes[amount]

        slider.set_values(amounts)
        box.set_values(amounts)

        self._show_available(is_unavailable, switch, slider, box)
        # the amount of an effect off is kept, greyed out
        is_on = any(values) and not is_unavailable
        slider.setEnabled(is_on)
        box.setEnabled(is_on)
        self._sync_reset(amount, amounts)
        self._show_each(amount, state, name)

        return is_mixed or len(set(amounts)) > 1

    def _show_each(self, name: str, state: PickedState, switch: str = "") -> None:
        """Its panel's sliders, a video's each; an effect's amount with
        the effect's switch."""

        minimum, maximum = self._ranges[name]
        values = state.values.get(name, [])
        switches = state.values.get(switch, []) if switch else []
        unavailable = state.each_unavailable

        videos = [
            EachVideo(
                video_id,
                number,
                video_name,
                value,
                minimum,
                maximum,
                is_on=None if is_on is None else bool(is_on),
                is_unavailable=(switch or name) in cannot,
            )
            for (video_id, number, video_name), value, cannot, is_on in zip(
                state.videos,
                values,
                unavailable,
                switches or repeat(None),
                strict=False,
            )
        ]
        # open for the videos that can have it, where one can't
        self.each.show_videos(
            name, videos, is_enabled=any(not v.is_unavailable for v in videos)
        )

    @staticmethod
    def _show_available(is_unavailable: bool, *widgets: QWidget) -> None:
        tip = (
            translate("Video Parameters", "Not with this video driver")
            if is_unavailable
            else ""
        )

        for widget in widgets:
            widget.setEnabled(not is_unavailable)
            widget.setToolTip(tip)

    def _on_switch(self, name: str) -> None:
        self.effect_set.emit(name, take_check(self.switches[name]))

    def _take_value(self, name: str, value: int) -> None:
        """Set by its slider, its box or its reset: the others follow."""

        self.sliders[name].set_values([value])
        self.boxes[name].set_values([value])
        self._sync_reset(name, [value])
        self.value_set.emit(name, value)

    def _sync_reset(self, name: str, values: list[int]) -> None:
        """Its reset can be clicked where a video picked has it changed."""

        is_changed = any(value != self._defaults[name] for value in values)
        self.resets[name].setEnabled(self.sliders[name].isEnabled() and is_changed)

    def _own_key(self, event: QKeyEvent) -> Callable[[], object] | None:
        """What a key does in the window, None for one it leaves alone.

        Not shortcuts: with a tool window of the player active, Qt keeps the
        player's shortcuts working, and one of them on the same key (Ctrl+Z
        is Undo Grid Change) would take it. A key the window has is claimed
        as it is pressed instead, before shortcuts are looked for (event).
        """

        if event.key() == Qt.Key.Key_Escape:
            return self.close
        if event.matches(QKeySequence.StandardKey.SelectAll):
            return self.pick_all_asked.emit
        if event.matches(QKeySequence.StandardKey.Undo):
            return self.undo_asked.emit
        # on Windows, Redo is Ctrl+Y alone
        if event.matches(QKeySequence.StandardKey.Redo) or QKeySequence(
            event.keyCombination()
        ) == QKeySequence("Ctrl+Shift+Z"):
            return self.redo_asked.emit
        return None

    def event(self, event: QEvent) -> bool:
        if claims_own_key(event, self._is_own_key):
            return True

        is_restyled = event.type() in {QEvent.Type.StyleChange, QEvent.Type.FontChange}
        if is_restyled and self._is_built:
            self._match_buttons()

        return super().event(event)

    def _match_buttons(self) -> None:
        """The buttons beside Pick All as tall as it: the row keeps its
        height as they come and go."""

        height = self.pick_all_button.sizeHint().height()
        for button in (self.hidden_button, self.front_button, self.back_button):
            button.setFixedHeight(height)

    def _is_own_key(self, event: QKeyEvent) -> bool:
        return (
            self._own_key(event) is not None
            or _is_tab(event)
            or _is_space_for(event, QApplication.focusWidget())
        )

    def keyPressEvent(self, event: QKeyEvent) -> None:
        action = self._own_key(event)
        if action is None:
            super().keyPressEvent(event)
            return

        action()

    def closeEvent(self, event: QCloseEvent) -> None:
        self.closed.emit()
        super().closeEvent(event)


def _is_tab(event: QKeyEvent) -> bool:
    """Tab or Shift+Tab, which go from control to control: the player has
    them too (Next Active, Previous Active), and its shortcuts work with a
    tool window of it active."""

    plain = event.modifiers() & ~(
        Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.KeypadModifier
    )
    return (
        event.key() in {Qt.Key.Key_Tab, Qt.Key.Key_Backtab}
        and plain == Qt.KeyboardModifier.NoModifier
    )


def _is_space_for(event: QKeyEvent, focused: QWidget | None) -> bool:
    """Space, on a button or a list with the focus, which it presses or
    opens: the player's Play/Pause is on it too. Elsewhere, on a slider,
    Space is left to the player."""

    return (
        event.key() == Qt.Key.Key_Space
        and is_plain(event)
        and isinstance(focused, (QAbstractButton, QComboBox))
    )


def _inset(item: QWidget | QLayout) -> QHBoxLayout:
    """A row of the window kept from its right edge, where the scroll bar
    is."""

    row = QHBoxLayout()
    row.setContentsMargins(0, 0, MARGIN, 0)
    if isinstance(item, QWidget):
        row.addWidget(item)
    else:
        row.addLayout(item)
    return row
