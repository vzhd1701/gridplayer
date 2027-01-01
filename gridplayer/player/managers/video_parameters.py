"""The Video Parameters window: opened for the video under the mouse, as
every action on a video is, then for whichever the viewer picks on its map.

It is told the map and the values of the videos picked a few times a
second, as long as it is open: cells move, open and close, and the window
follows without anything having to say so. The cells are marked meanwhile:
each with its number, the ones picked ringed (see video_block_marks.py).

What is changed in it, and Reset Picture [ALL], can be undone in it: a
slider's move as one change. While it is open, what is changed on a cell
too, by the menu, a key or the mouse: a drag or a turn of the wheel as one
change, found as the window is told the values (_note_cell_changes). Not the
track shown or deinterlacing, which are as the menu sets them.

A row's panel sets each video picked its own value, or moves them all by
the same amount: one change to undo for a slider's move.

The previews are handles too: the cell's box dragged in the position's, or
a side of it, and the margins in the crop's. A drag is worked out for the
video the preview shows, the first picked, and what it comes to given them
all, as a slider's value is; one change to undo for each drag.

Copy takes all of a video's settings; Paste and Apply to All give the groups
of them ticked (video_parameters_copy.py), as one change to undo. The zoom is
given to the others as Sync does: the same zoom and position for a video of
the same size, else the same share of the picture shown, about the same point
of it. Each card has its own reset, to a new video's settings.

The Audio tab's volume, delay and mode are undone, copied and reset as the
picture is; the rest of it is as the menu sets it (video_parameters_audio.py).
So are the Subtitles tab's delay and look; its track, languages, files and
encoding as the menu sets them (video_parameters_subtitles.py).
So are the Playback tab's speed, loop, When finished and list and stream
settings; its jumps, bookmarks and quality as the menu does them
(video_parameters_playback.py).
"""

import time
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass
from operator import attrgetter
from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import QPoint, QRect, QTimer
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QApplication, QMenu, QWidget

from gridplayer.dialogs.video_parameters import (
    PickedState,
    VideoParametersWindow,
)
from gridplayer.dialogs.video_parameters_copy import (
    ADJUST,
    ASPECT,
    AUDIO_EFFECTS,
    CROP,
    DEFAULT_COPY_GROUPS,
    DEINTERLACE,
    DELAY,
    DEVICE,
    EFFECTS,
    FINISHED,
    LIST,
    MODE,
    NETWORK,
    RANDOM_START,
    SPEED,
    SUBTITLE_DELAY,
    SUBTITLE_EFFECTS,
    SUBTITLE_LOOK,
    TURN,
    VIEW_MODE,
    VOLUME,
    ZOOM,
)
from gridplayer.dialogs.video_parameters_equalizer import band_of
from gridplayer.dialogs.video_parameters_view import (
    CUSTOM_CHOICE,
    LIST_CHOICE,
    MARGIN_FALLBACK,
    OFF_CHOICE,
    OWN_CHOICE,
    PAIR_MARGINS,
    CropFrame,
    ViewPicked,
    flipped,
    turned,
)
from gridplayer.models.subtitle_style import (
    EFFECT_NAMES,
    LOOK_NAMES,
    STYLE_FIELDS,
    SubtitleStyle,
    style_of,
)
from gridplayer.models.video import new_video_effects
from gridplayer.models.video_picture import (
    ADJUST_FIELDS,
    EFFECT_AMOUNTS,
    EFFECT_FIELDS,
    VideoPicture,
)
from gridplayer.mpv_player import abilities
from gridplayer.mpv_player.deinterlace import unavailable_modes
from gridplayer.params.static import (
    NO_CROP_RATIO,
    OWN_ASPECT_RATIO,
    SeekSyncMode,
    VideoCrop,
    VideoDeinterlace,
    VideoDeinterlaceMode,
    VideoInitialState,
    VideoShift,
    is_crop_unpicked,
)
from gridplayer.player.managers.base import ManagerBase
from gridplayer.player.managers.single_mode import video_name
from gridplayer.player.managers.video_parameters_audio import (
    NOT_LISTED,
    AudioFiles,
    SoundState,
    audio_picked,
    device_here,
    has_sound,
    is_effect_name,
    new_video_sound,
    put_sound,
    reset_sound,
    set_device,
    set_sound_of,
    set_track,
    sound_of,
    sounding,
)
from gridplayer.player.managers.video_parameters_playback import (
    EACH_DOES,
    PLAY_CARDS,
    PLAY_NUMBERS,
    SEEK_MOVES,
    SPEED_SCALE,
    UNDONE,
    PlayState,
    card_targets,
    change_play,
    change_targets,
    do_playback,
    is_any_playing,
    moves,
    new_video_play,
    play_of,
    playback_picked,
    put_play,
    reset_play,
    resettable_play,
    seekable,
    set_paused,
    set_rate,
)
from gridplayer.player.managers.video_parameters_subtitles import (
    LOOK_FIELDS,
    SHARED_TRACKS,
    SUBTITLE_EFFECT_FIELDS,
    SubtitleFiles,
    SubtitleState,
    changed_style,
    has_subtitles,
    new_video_style,
    put_subtitles,
    set_subtitles_of,
    subtitled,
    subtitles_of,
    subtitles_picked,
    takes_encoding,
)
from gridplayer.player.managers.video_parameters_subtitles import (
    set_track as set_subtitle_track,
)
from gridplayer.utils.cell_map import (
    FAILED,
    LOADING,
    PAUSED,
    PLAYING,
    STOPPED,
    CellPlace,
    map_boxes,
)
from gridplayer.utils.players.media_libs import MediaLib
from gridplayer.utils.qt import stacking_order, translate
from gridplayer.utils.there import there
from gridplayer.utils.video.aspect_calc import SyncedView
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_view import (
    ZOOM_FIELDS,
    ViewState,
    new_video_view,
)

if TYPE_CHECKING:
    # what a video has of one of KINDS
    KindState = VideoPicture | ViewState | SoundState | PlayState | SubtitleState
    # that of one kind alone, or for ALL_KINDS of each, in their order
    KindSettings = list[KindState]
    # the names of what changed in each of those
    Fields = list[frozenset[str]]
    # what a change changed, by video id: as it was, and the names
    Changed = dict[str, tuple[KindSettings, Fields]]
    # a video as last seen, see _seen_of
    Seen = tuple[tuple[object, ...], KindSettings]

REFRESH_MS = 250

# every value the window shows
SHOWN_FIELDS = (
    *ADJUST_FIELDS,
    *EFFECT_FIELDS,
    *(amount for amount, _low, _high in EFFECT_AMOUNTS.values()),
)

# between the player and the window put beside it
WINDOW_GAP = 8

# how many changes can be undone
UNDO_LIMIT = 50
# one value set again to the same videos this soon after is the same change:
# a slider being moved
SAME_CHANGE_S = 1.0

# what a change changed, for its undo: a video's picture, its view, its
# sound (SoundState), its playback (PlayState), its subtitles
# (SubtitleState), or all of them, as Paste and Apply to All give
PICTURE_KIND = "picture"
VIEW_KIND = "view"
SOUND_KIND = "sound"
PLAY_KIND = "play"
SUBTITLES_KIND = "subtitles"
ALL_KINDS = "all"
# what ALL_KINDS holds of each, in this order
KINDS = (PICTURE_KIND, VIEW_KIND, SOUND_KIND, PLAY_KIND, SUBTITLES_KIND)

# what each group Paste and Apply to All give is, of a video's picture...
PICTURE_GROUP_FIELDS = {
    ADJUST: ADJUST_FIELDS,
    EFFECTS: (
        *EFFECT_FIELDS,
        *(amount for amount, _low, _high in EFFECT_AMOUNTS.values()),
    ),
}
# ...and of its sound (SoundState)
SOUND_GROUP_FIELDS = {
    VOLUME: ("volume", "volume_max"),
    DELAY: ("audio_delay_ms",),
    MODE: ("audio_channel_mode",),
    DEVICE: ("audio_device",),
    AUDIO_EFFECTS: ("audio_effects",),
}
# the Sound card, as its reset names it, and the Effects card
SOUND_CARD = "sound"
AUDIO_EFFECTS_CARD = "audio_effects"
# ...and of its subtitles (SubtitleState)
SUBTITLE_GROUP_FIELDS = {
    SUBTITLE_DELAY: ("subtitle_delay_ms",),
    SUBTITLE_LOOK: LOOK_FIELDS,
    SUBTITLE_EFFECTS: SUBTITLE_EFFECT_FIELDS,
}
# the Look and Effects cards, by the names in SubtitleStyle of theirs: back
# to New Videos' with their resets
SUBTITLE_STYLE_CARDS = {SUBTITLE_LOOK: LOOK_NAMES, SUBTITLE_EFFECTS: EFFECT_NAMES}
# what of the subtitles a slider or a number box sets, one change as it moves
SUBTITLE_NUMBERS = frozenset({"subtitle_delay_ms", "subtitle_size", "subtitle_margin"})
# ...and of its playback (PlayState): not the loop's times, one file's
PLAY_GROUP_FIELDS = {
    SPEED: ("rate",),
    FINISHED: ("end_action", "play_time_sec", "is_dir_recursive"),
    RANDOM_START: ("is_start_random",),
    LIST: ("list_end_action", "list_fail_action", "list_fail_wait_sec"),
    NETWORK: (
        "network_retry_mode",
        "network_retry_times",
        "auto_reload_timer_min",
    ),
}
# ...and of its view (ViewState)
VIEW_GROUP_FIELDS = {
    VIEW_MODE: ("cell_view_mode",),
    ASPECT: ("aspect_ratio",),
    TURN: ("transform",),
    CROP: ("crop_ratio", "crop"),
    ZOOM: ZOOM_FIELDS,
}

# what each card's reset puts back, by its key: the picture's...
PICTURE_CARDS = {
    "adjust": PICTURE_GROUP_FIELDS[ADJUST],
    "effects": PICTURE_GROUP_FIELDS[EFFECTS],
}
# ...and the view's, as a new video's
VIEW_CARDS = {
    "view": (
        *VIEW_GROUP_FIELDS[VIEW_MODE],
        *VIEW_GROUP_FIELDS[ASPECT],
        *VIEW_GROUP_FIELDS[TURN],
        *VIEW_GROUP_FIELDS[CROP],
    ),
    "zoom": VIEW_GROUP_FIELDS[ZOOM],
}

# what of the sound a slider or a number box sets, one change as it moves
SOUND_NUMBERS = frozenset({"volume", "audio_delay_ms", "eq_preamp"})

# what of the view a slider or a number box sets, one change as it moves
VIEW_NUMBERS = frozenset(
    {"zoom", "left", "top", "right", "bottom", "across", "down", "x", "y"}
)

# what a preview's drag sets, with whether it is the drag's first: the
# picture moved so many of the cell's pixels, zoomed about a point of the
# cell, or the margins
PREVIEW_DRAGS = frozenset({"pan", "zoom_at", "margins"})
# the Sync menu's switches in the cards' headings, by their keys: those
# turned on and off, and Seek's settings
SYNC_SWITCHES = {
    "pause": "sync.play_pause",
    "speed": "sync.speed",
    "zoom": "sync.view",
}
SYNC_MENUS = {
    "seek": ["sync.seek.off", "sync.seek.percent", "sync.seek.timecode"],
}
# what of the view the others follow, where views are synced
VIEW_SYNCED = frozenset({"zoom", "anchor", "x", "y", "shift", "zoom_at"})


# what the Audio and Subtitles tabs set alike: the languages and the files
TRACK_FILES_NAMES = frozenset({"languages", "detect", "add_file", "remove_files"})


class VideoParametersManager(ManagerBase):
    name = "video_parameters"

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._window: VideoParametersWindow | None = None
        # where it was, for the next time it opens in this run
        self._place: QRect | None = None

        # the videos it is for, by id, in the order picked
        self._picked: list[str] = []
        self._pointed: str | None = None

        # all of the settings of the video copied, to paste onto others,
        # and what of them Paste and Apply to All gave last
        self._copied: _CopiedSettings | None = None
        self._copy_groups = DEFAULT_COPY_GROUPS

        # before each change, what it changed: its kind (one of KINDS, or
        # ALL_KINDS for all three), and by video id what
        # each video had of it and the names of what it changed (see
        # _changed_fields), put back alone: what else changed since stays
        self._undo: list[tuple[str, Changed]] = []
        self._redo: list[tuple[str, Changed]] = []
        # what the last change set and when, to tell a slider's moves
        self._last_change: tuple[str, tuple[object, ...] | None] | None = None
        self._last_change_at = 0.0
        # the previews' drags so far, each one change; what of the
        # picture's move is left over, less than a frame pixel
        self._drags = 0
        self._pan_left = (0.0, 0.0)
        # each video's picture, view and sound as last seen, by id, while
        # the window is open: a change found since was made on its cell
        self._seen: dict[str, Seen] = {}
        # the audio and subtitle files beside the video picked, for their
        # track lists
        self._audio_files = AudioFiles()
        self._subtitle_files = SubtitleFiles()

        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(REFRESH_MS)
        self._refresh_timer.timeout.connect(self._refresh)

    @property
    def does(self) -> Mapping[str, Callable[..., object]]:
        return {
            "open": self.open_for_active,
            "open_all": self.open_for_all,
            "open_view": self.open_view_for_active,
            "open_zoom": self.open_zoom_for_active,
            "open_equalizer": self.open_equalizer_for_active,
            "open_equalizer_all": self.open_equalizer_for_all,
            "reset_all_pictures": self.reset_all,
        }

    @property
    def asks(self) -> Mapping[str, Callable[..., object]]:
        return {
            "active_has_changed_picture": self.is_active_picture_changed,
            "any_has_changed_picture": self.is_any_picture_changed,
            "active_has_effect": self.is_active_effect_on,
            "can_active_have_effect": self.is_active_effect_possible,
        }

    @property
    def commands(self) -> Mapping[str, Callable[..., object]]:
        return {
            "open_video_parameters_for": self.open_for,
        }

    def is_open(self) -> bool:
        return self._window is not None and self._window.isVisible()

    def is_active_picture_changed(self) -> bool:
        block = self._app.active_block.block
        return block is not None and block.marks.is_picture_changed

    def is_active_effect_on(self, effect: str) -> bool:
        block = self._app.active_block.block
        return block is not None and block.picture.is_effect_on(effect)

    def is_active_effect_possible(self, effect: str) -> bool:
        block = self._app.active_block.block
        return block is not None and effect not in block.picture.unavailable()

    def is_any_picture_changed(self) -> bool:
        return any(block.marks.is_picture_changed for block in self._ctx.video_blocks)

    def reset_all(self) -> None:
        self._change(
            PICTURE_KIND,
            list(self._ctx.video_blocks),
            lambda block: block.set_picture(VideoPicture()),
        )

        self._refresh()

    def open_for_active(self, card: str | None = None) -> None:
        block = self._app.active_block.block
        self.open([] if block is None else [block.video_id], card)

    def open_view_for_active(self) -> None:
        """At its View card: the menu's Custom crop."""

        self.open_for_active("view")

    def open_zoom_for_active(self) -> None:
        """At its Zoom and position card: the menu's Set Position."""

        self.open_for_active("zoom")

    def open_equalizer_for_active(self) -> None:
        """At the Effects card, the equalizer's sliders shown: the menu's
        Custom."""

        self.open_for_active(AUDIO_EFFECTS_CARD)
        self._made_window.audio_page.show_bands()

    def open_equalizer_for_all(self) -> None:
        self.open_for_all(AUDIO_EFFECTS_CARD)
        self._made_window.audio_page.show_bands()

    def open_for(self, video_id: str) -> None:
        self.open([video_id])

    def open_for_all(self, card: str | None = None) -> None:
        self.open([block.video_id for block in self._cells()], card)

    def open(self, picked: list[str], card: str | None = None) -> None:
        """For these videos; scrolled to a card, one of CARDS, where one is
        asked for, else where the viewer left it."""

        if self._window is None:
            self._window = self._make_window()

        self._picked = list(picked)

        window = self._window

        if not window.isVisible():
            self._seen = {}
            # its size, with the map as it is now, for where it goes
            self._refresh()
            self._place_window(window)
            window.show()
            self._refresh_timer.start()

        # and the cells marked, now it is shown
        self._refresh()

        # none loaded: where its list's and its stream's settings are; none
        # showing a picture, left at the Video tab: at its sound
        blocks = self._picked_blocks()
        if card is None and blocks and not _loaded(blocks):
            card = "jump"
        elif card is None and blocks and not _showing(blocks):
            if window.is_tab_shown("view"):
                card = SOUND_CARD

        if card is not None:
            window.show_card(card)

        window.raise_()
        window.activateWindow()

    def _make_window(self) -> VideoParametersWindow:
        window = VideoParametersWindow(parent=self.parent())

        window.map_clicked.connect(self._on_map_clicked)
        window.map_pointed.connect(self._on_map_pointed)
        window.pick_all_asked.connect(self._pick_all)
        window.stack_asked.connect(self._stack)
        window.value_set.connect(self._set_value)
        window.effect_set.connect(self._set_value)
        window.each_set.connect(self._set_each)
        window.view_set.connect(self._set_view)
        window.deinterlace_set.connect(self._set_deinterlace)
        window.audio_set.connect(self._set_audio)
        window.subtitles_set.connect(self._set_subtitles)
        window.playback_set.connect(self._set_playback)
        # the tab shown caught up at once: its files looked for
        window.tabs.current_changed.connect(self._show_picked)
        window.copy_asked.connect(self._copy)
        window.paste_asked.connect(self._paste)
        window.apply_to_all_asked.connect(self._apply_to_all)
        window.card_reset.connect(self._reset_card)
        window.sync_toggled.connect(self._toggle_sync)
        window.sync_menu.connect(self._fill_sync_menu)
        window.sync_switched.connect(self._refresh)
        window.undo_asked.connect(self.undo)
        window.redo_asked.connect(self.redo)
        window.closed.connect(self._on_closed)

        return window

    def _place_window(self, window: VideoParametersWindow) -> None:
        """Where it was; the first time, beside the player, level with its
        middle, on the side with room, or over its right edge with none."""

        if self._place is not None:
            window.move(self._place.topLeft())
            return

        player = self.parent().window()
        frame = player.frameGeometry()
        screen = there(
            player.screen() or QGuiApplication.primaryScreen(), "There is no screen"
        )
        room = screen.availableGeometry()

        window.fit_screen(screen)
        size = window.frameGeometry().size()

        top = frame.center().y() - size.height() // 2
        right = QPoint(frame.right() + WINDOW_GAP, top)
        left = QPoint(frame.left() - WINDOW_GAP - size.width(), top)

        if right.x() + size.width() <= room.right():
            spot = right
        elif left.x() >= room.left():
            spot = left
        else:
            spot = QPoint(frame.right() - size.width() - WINDOW_GAP, top)

        spot.setY(
            min(
                max(spot.y(), room.top()),
                max(room.top(), room.bottom() - size.height()),
            )
        )
        window.move(spot)

    @property
    def _made_window(self) -> VideoParametersWindow:
        return there(self._window, "The Parameters window is not made")

    def _on_closed(self) -> None:
        self._place = self._made_window.frameGeometry()
        self._refresh_timer.stop()
        self._pointed = None
        self._seen = {}

        for block in self._ctx.video_blocks:
            block.marks.clear_window_marks()

    # what it shows -------------------------------------------------------

    def _cells(self) -> list[VideoBlock]:
        """The cells, first to last in the grid."""

        return self._ctx.video_blocks.blocks_for_ids(self._app.grid.layout_order())

    def _refresh(self) -> None:
        window = self._window
        if window is None:
            return

        cells = self._cells()
        numbers = {block.video_id: n for n, block in enumerate(cells, start=1)}

        # not while a dialog is open on the player, the delay's as it is
        # tried out: what it comes to once closed, one change
        modal = QApplication.activeModalWidget()
        if window.isVisible() and modal in {None, window}:
            self._note_cell_changes(cells)

        self._picked = [video_id for video_id in self._picked if video_id in numbers]
        if self._pointed not in numbers:
            self._pointed = None

        player = self.parent()
        places = [
            CellPlace(block.video_id, numbers[block.video_id], _place_of(block, player))
            for block in stacking_order(cells)
        ]
        boxes, aspect = map_boxes(places, (player.width(), player.height()))
        names: dict[object, str] = {
            block.video_id: video_name(block) for block in cells
        }
        states: dict[object, str] = {
            block.video_id: state
            for block in cells
            if (state := _state_of(block)) in {FAILED, LOADING}
        }

        window.show_map(boxes, aspect, names, set(self._picked), states)
        window.show_stack(*self._stackable())
        window.show_picked(self._picked_state(cells))

        if not window.isVisible():
            return

        picked = set(self._picked)
        for block in cells:
            block.marks.set_window_marks(
                numbers[block.video_id],
                block.video_id in picked,
                block.video_id == self._pointed,
            )

    def _stackable(self) -> tuple[bool, bool, bool]:
        """Whether tiles can be stacked; and whether one of the videos
        picked has its tile under another, or over another."""

        if not self._app.tiles.are_stacked():
            return False, False, False

        return (
            True,
            self._app.tiles.can_stack_any("front", self._picked),
            self._app.tiles.can_stack_any("back", self._picked),
        )

    def _picked_blocks(self, cells: list[VideoBlock] | None = None) -> list[VideoBlock]:
        by_id = {
            block.video_id: block
            for block in (self._cells() if cells is None else cells)
        }
        return [by_id[video_id] for video_id in self._picked if video_id in by_id]

    def _picked_state(self, cells: list[VideoBlock]) -> PickedState:
        numbers = {block.video_id: n for n, block in enumerate(cells, start=1)}
        blocks = self._picked_blocks(cells)
        # the picture's and the view's: of those showing one, as the menu
        # has them (a sound alone has none to change)
        shown = _showing(blocks)
        pictures = [block.video_params.picture for block in shown]
        # whose settings to copy, or give to all: one video's alone
        is_one = len(blocks) == 1

        unavailable = [block.picture.unavailable() for block in shown]
        names = {block.video_id: video_name(block) for block in blocks}
        # read once a refresh: its settings, for the speed's default and the
        # resets; and a new video's subtitle style
        new_play = new_video_play()
        new_style = new_video_style()

        state = PickedState(
            values={
                name: [getattr(p, name) for p in pictures] for name in SHOWN_FIELDS
            },
            unavailable=frozenset().union(*unavailable),
            videos=[
                (block.video_id, numbers[block.video_id], names[block.video_id])
                for block in shown
            ],
            each_unavailable=unavailable,
            can_copy=is_one,
            can_paste=bool(blocks) and self._copied is not None,
            can_apply_to_all=is_one and len(cells) > 1,
            can_undo=bool(self._undo),
            can_redo=bool(self._redo),
            copy_groups=self._copy_groups,
            copied_from=self._copied_from(numbers),
            resettable=self._resettable(blocks, new_play, new_style),
        )

        state.deinterlace = [block.video_params.deinterlace for block in shown]
        state.deinterlace_mode = [
            block.video_params.deinterlace_mode for block in shown
        ]
        if any(block.video_driver.media_lib == MediaLib.MPV for block in shown):
            state.unavailable_modes = unavailable_modes(abilities.known())

        if shown:
            state.view = _view_picked(shown)
            state.view.labels = [
                (numbers[block.video_id], names[block.video_id]) for block in shown
            ]

        state.is_zoom_synced = self._app.video_blocks.is_view_sync()
        state.playback = playback_picked(blocks, numbers, names, new_play)
        state.playback.is_speed_synced = self._app.video_blocks.is_rate_sync()
        state.playback.is_seek_synced = (
            self._app.video_blocks.seek_sync_mode() != SeekSyncMode.DISABLED
        )
        state.playback.is_seek_by_time = (
            self._app.video_blocks.seek_sync_mode() == SeekSyncMode.TIMECODE
        )
        state.playback.is_pause_synced = self._app.video_blocks.is_pause_sync()

        state.audio = audio_picked(
            blocks,
            numbers,
            names,
            self._audio_files,
            is_shown=self._window is None or self._window.is_tab_shown("track"),
        )
        state.subtitles = subtitles_picked(
            blocks,
            numbers,
            names,
            self._subtitle_files,
            new_style,
            is_shown=(
                self._window is None or self._window.is_tab_shown("subtitle_track")
            ),
        )

        state.title, state.detail = _header(blocks, numbers, names)
        state.state = _state_line(blocks)

        return state

    def _copied_from(self, numbers: dict[str, int]) -> str:
        """The video copied, by its number on the map while it is there."""

        if self._copied is None:
            return ""

        number = numbers.get(self._copied.video_id)
        if number is None:
            return self._copied.name

        #: a cell, by its number on the map
        return translate("Video Parameters", "Cell {number}").format(number=number)

    # what it does --------------------------------------------------------

    def _on_map_clicked(self, video_id: str, is_shift: bool) -> None:
        if not is_shift:
            self._picked = [video_id]
        elif video_id in self._picked:
            self._picked.remove(video_id)
        else:
            self._picked.append(video_id)

        self._refresh()

    def _on_map_pointed(self, video_id: str) -> None:
        if video_id != self._pointed:
            self._pointed = video_id
            self._refresh()

    def _stack(self, is_front: bool) -> None:
        """The tiles of the videos picked put in front of the others, or
        behind them, as one change (see TilesManager.stack_all)."""

        self._app.tiles.stack_all(self._picked, is_front)
        self._refresh()

    def _pick_all(self) -> None:
        self._picked = [block.video_id for block in self._cells()]
        self._refresh()

    def _show_picked(self) -> None:
        """The values changed shown at once; the map stays as it is."""

        if self._window is not None:
            self._window.show_picked(self._picked_state(self._cells()))

    def _set_value(self, name: str, value: int | bool) -> None:
        blocks = _showing(self._picked_blocks())

        def set_value(block: VideoBlock) -> None:
            picture = block.video_params.picture
            block.set_picture(picture.model_copy(update={name: value}))

        self._change(
            PICTURE_KIND,
            blocks,
            set_value,
            # a slider moved, not an effect switched
            same_as=(
                None
                if isinstance(value, bool)
                else (name, tuple(block.video_id for block in blocks))
            ),
        )

        self._show_picked()

    def _set_view(self, name: str, value: Any) -> None:
        blocks = _showing(self._picked_blocks())

        if name == "track":
            # as the menu picks it: not a change to undo
            for block in blocks:
                block.set_video_track(value)
            self._show_picked()
            return

        ids = tuple(block.video_id for block in blocks)
        same_as = (name, ids) if name in VIEW_NUMBERS else None

        is_drag = name in PREVIEW_DRAGS
        # a drag: one change till it is let go; else a wheel's turns
        is_held = False
        if is_drag:
            value, is_first = value
            if is_first:
                self._drags += 1
                self._pan_left = (0.0, 0.0)
            if not blocks:
                return
            is_held = is_first is not None
            same_as = (name, ids, self._drags) if is_held else (name, ids)
            name, value = self._dragged(name, value, blocks[0])

        # zoomed or moved where views are synced: by the first picked, the
        # one the preview shows, the others following it
        if self._app.video_blocks.is_view_sync() and name in VIEW_SYNCED:
            blocks = blocks[:1]

        is_changed = self._change(
            VIEW_KIND,
            blocks,
            lambda block: _set_view_of(block, name, value),
            same_as=same_as,
            is_held=is_held,
        )

        # a drag's step too small to move it, or held at an edge: the
        # preview already as it is
        if is_changed or not is_drag:
            self._show_picked()

    def _dragged(self, name: str, value: Any, first: VideoBlock) -> tuple[str, object]:
        """A preview's drag as what it comes to for the video it shows,
        the first picked: the others are given the same, as by a slider."""

        driver = first.video_driver

        if name == "pan":
            (moved_x, moved_y), (left_x, left_y) = value, self._pan_left
            shift, self._pan_left = driver.dragged_shift(
                moved_x + left_x, moved_y + left_y
            )
            return "shift", shift

        if name == "zoom_at":
            zoom, (x, y) = value
            # the same point of each one's cell
            return "zoom_at", (zoom / 100, (x / driver.width(), y / driver.height()))

        return name, value

    def _set_each(self, name: str, values: dict[str, Any]) -> None:
        """Some of the videos picked given each its own value: one of the
        picture, an effect on or off, or the zoom or offset. A slider's
        move one change to undo, as Shift's."""

        if name == "is_muted":
            # turned on and off, not undone
            for block in sounding(self._picked_blocks()):
                if block.video_id in values:
                    block.audio.set_muted(values[block.video_id])
            self._show_picked()
            return

        if name == "time":
            # moves, not changes to undo: each its own, its button off while
            # seeks are synced
            for block in seekable(self._picked_blocks()):
                if block.video_id in values:
                    block.manual_seek("seek.to", values[block.video_id])
            self._show_picked()
            return

        if name == "rate":
            tab = PLAY_KIND
            blocks = seekable(self._picked_blocks())

            def change(block: VideoBlock) -> None:
                # its own: not for the synced others to follow
                set_rate(block, values[block.video_id] / SPEED_SCALE, is_synced=False)

        elif name in VIEW_NUMBERS:
            tab = VIEW_KIND
            blocks = _showing(self._picked_blocks())

            def change(block: VideoBlock) -> None:
                # its own: not for the synced others to follow
                _set_view_of(block, name, values[block.video_id], is_synced=False)

        elif name in SoundState._fields:
            tab = SOUND_KIND
            blocks = sounding(self._picked_blocks())

            def change(block: VideoBlock) -> None:
                set_sound_of(block, name, values[block.video_id])

        elif name in SubtitleState._fields:
            tab = SUBTITLES_KIND
            blocks = subtitled(self._picked_blocks())

            def change(block: VideoBlock) -> None:
                set_subtitles_of(block, {name: values[block.video_id]})

        else:
            tab = PICTURE_KIND
            blocks = _showing(self._picked_blocks())

            def change(block: VideoBlock) -> None:
                picture = block.video_params.picture
                update = {name: values[block.video_id]}
                block.set_picture(picture.model_copy(update=update))

        blocks = [block for block in blocks if block.video_id in values]
        is_switch = any(isinstance(value, bool) for value in values.values())

        self._change(
            tab,
            blocks,
            change,
            same_as=(
                None
                if is_switch
                else ("each", name, tuple(block.video_id for block in blocks))
            ),
        )

        self._show_picked()

    def _set_deinterlace(self, name: str, value: Any) -> None:
        """As the menu sets it: not a change to undo. It may load the videos
        again."""

        for block in _showing(self._picked_blocks()):
            if name == "mode":
                block.set_deinterlace_mode(value)
            else:
                block.set_deinterlace(value)

        self._show_picked()

    def _set_audio(self, name: str, value: Any) -> None:
        """One thing of the Audio tab set for the videos picked. The volume,
        the delay and the mode as a change to undo, a slider's move as one;
        the rest as the menu sets it."""

        blocks = _loaded(self._picked_blocks())
        with_sound = sounding(blocks)

        if name in SoundState._fields or is_effect_name(name):
            ids = tuple(block.video_id for block in with_sound)
            is_number = name in SOUND_NUMBERS or band_of(name) is not None
            self._change(
                SOUND_KIND,
                with_sound,
                lambda block: set_sound_of(block, name, value),
                same_as=(name, ids) if is_number else None,
            )
        elif name == "is_muted":
            self._set_each(name, {block.video_id: value for block in with_sound})
            return
        elif name == "device":
            self._change(SOUND_KIND, with_sound, lambda block: set_device(block, value))
        elif name in TRACK_FILES_NAMES:
            self._set_track_files("audio", name, value, blocks)
        elif len(blocks) == 1 and name == "track":
            set_track(blocks[0], value)

        self._show_picked()

    def _set_track_files(
        self, part: str, name: str, value: Any, blocks: list[VideoBlock]
    ) -> None:
        """The languages and the files of the Audio or Subtitles tab, as the
        menu sets them: part names the cells' part, "audio" or "subtitles"."""

        if name == "languages":
            # typed for these, maybe others picked since
            ids, languages = value
            for block in self._cells():
                if block.video_id in ids and block.is_video_initialized:
                    getattr(block, part).set_languages(languages)
        elif name == "detect":
            for block in blocks:
                if block.is_local_file:
                    getattr(block, part).set_external_autodiscover(value)
        elif name == "add_file":
            if len(blocks) == 1:
                getattr(blocks[0], part).add_external_dialog(parent=self._window)
        elif name == "remove_files":
            for block in blocks:
                if block.is_local_file:
                    getattr(block, part).remove_external()

    def _set_subtitles(self, name: str, value: Any) -> None:
        """One thing of the Subtitles tab set for the videos picked. The
        delay and the look as a change to undo, a slider's move as one; the
        rest as the menu sets it."""

        blocks = _loaded(self._picked_blocks())

        if name in SubtitleState._fields or name == "style":
            changes = value if name == "style" else {name: value}
            with_subtitles = subtitled(blocks)
            ids = tuple(block.video_id for block in with_subtitles)
            self._change(
                SUBTITLES_KIND,
                with_subtitles,
                lambda block: set_subtitles_of(block, changes),
                same_as=(name, ids) if name in SUBTITLE_NUMBERS else None,
            )
        elif name == "track" and (len(blocks) == 1 or value in SHARED_TRACKS):
            for block in blocks:
                set_subtitle_track(block, value)
        elif name == "translation" and len(blocks) == 1:
            blocks[0].subtitles.translations_dialog(parent=self._window)
        elif name in TRACK_FILES_NAMES:
            self._set_track_files("subtitles", name, value, blocks)
        elif name == "encoding":
            # loads each again
            for block in blocks:
                if takes_encoding(block):
                    block.subtitles.set_encoding(value)

        self._show_picked()

    def _set_playback(self, name: str, value: Any) -> None:
        """One thing of the Playback tab set or done for the videos picked.
        Its settings as a change to undo, a slider's move as one; a jump,
        a bookmark, the list or the quality as the menu does it."""

        blocks = self._picked_blocks()

        if name == "play_pause":
            # all paused while any of them plays, as a half ticked box ticks
            is_paused = is_any_playing(blocks)
            for block in blocks:
                set_paused(block, is_paused)
        elif name == "ask_play_time":
            self._ask_play_time()
        elif name in UNDONE:
            targets = change_targets(blocks, name, value)
            ids = tuple(block.video_id for block in targets)
            self._change(
                PLAY_KIND,
                targets,
                lambda block: change_play(block, name, value),
                same_as=(name, ids) if name in PLAY_NUMBERS else None,
            )
        elif name in EACH_DOES:
            # each its own; a move where seeks are synced made once, by the
            # first it is for, the others following it
            if (
                name in SEEK_MOVES
                and self._app.video_blocks.seek_sync_mode() != SeekSyncMode.DISABLED
            ):
                blocks = [block for block in blocks if moves(block, name)][:1]
            for block in blocks:
                do_playback(block, name, value)
        elif name == "make_list" and len(blocks) == 1:
            # the lists' to ask about, over the window
            self._app.lists.make_list_for(blocks[0], parent=self._window)
        elif len(blocks) == 1:
            do_playback(blocks[0], name, value, window=self._window)

        self._show_picked()

    def _ask_play_time(self) -> None:
        """Another play time than the choices there are, typed in, from the
        one of the first video picked that has one."""

        blocks = change_targets(self._picked_blocks(), "play_time_sec")
        if not blocks:
            return

        seconds = self._ctx.dialogs.ask_play_time(
            self._window, blocks[0].video_params.play_time_sec
        )
        if seconds is not None:
            self._set_playback("play_time_sec", seconds)

    def _copy(self) -> None:
        """All of one video's settings: what to give is asked as they are."""

        blocks = self._picked_blocks()
        if len(blocks) != 1:
            return

        self._copied = _CopiedSettings.of(blocks[0])
        self._refresh()

    def _paste(self, groups: frozenset[str]) -> None:
        if self._copied is None:
            return

        self._copy_groups = groups
        self._give(self._picked_blocks(), self._copied, groups)

        self._refresh()

    def _apply_to_all(self, groups: frozenset[str]) -> None:
        blocks = self._picked_blocks()
        if len(blocks) != 1:
            return

        self._copy_groups = groups
        leader = blocks[0]
        others = [block for block in self._ctx.video_blocks if block is not leader]
        self._give(others, _CopiedSettings.of(leader), groups)

        self._refresh()

    def _give(
        self,
        blocks: list[VideoBlock],
        copied: "_CopiedSettings",
        groups: frozenset[str],
    ) -> None:
        """Those groups of one video's settings given to these, as one change
        to undo. The picture not to a sound alone; the view only to those
        showing a picture, from one that did; the sound to those with sound, from one with, a device only
        where their list has it; deinterlacing as the menu sets it, not
        undone."""

        picture_fields = _fields_of(groups, PICTURE_GROUP_FIELDS)
        view_fields = frozenset(_fields_of(groups, VIEW_GROUP_FIELDS))
        picture = (
            {name: getattr(copied.picture, name) for name in picture_fields}
            if copied.picture is not None
            else {}
        )
        sound = (
            {
                name: getattr(copied.sound, name)
                for name in _fields_of(groups, SOUND_GROUP_FIELDS)
            }
            if copied.sound is not None
            else {}
        )

        play = {
            name: getattr(copied.play, name)
            for name in _fields_of(groups, PLAY_GROUP_FIELDS)
        }
        subtitles = (
            {
                name: getattr(copied.subtitles, name)
                for name in _fields_of(groups, SUBTITLE_GROUP_FIELDS)
            }
            if copied.subtitles is not None
            else {}
        )

        def give(block: VideoBlock) -> None:
            if play:
                put_play(block, play_of(block)._replace(**play))
            if picture and not _is_sound_alone(block):
                block.set_picture(block.video_params.picture.model_copy(update=picture))
            if view_fields and copied.view is not None and _showing([block]):
                state, synced = copied.view
                block.view.take_view_of(state, synced, view_fields)
            given = dict(sound)
            if "audio_device" in given:
                given["audio_device"] = device_here(block, given["audio_device"])
                if given["audio_device"] is NOT_LISTED:
                    del given["audio_device"]
            if given:
                put_sound(block, sound_of(block)._replace(**given))
            if subtitles:
                put_subtitles(block, subtitles_of(block)._replace(**subtitles))

        self._change(ALL_KINDS, blocks, give)

        if DEINTERLACE in groups and copied.deinterlace is not None:
            for block in _showing(blocks):
                block.set_deinterlace_params(*copied.deinterlace)

    def _toggle_sync(self, key: str) -> None:
        """A switch of the Sync menu turned, as the menu turns it."""

        self._app.actions.by_id[SYNC_SWITCHES[key]].trigger()
        self._refresh()

    def _fill_sync_menu(self, key: str, menu: QMenu) -> None:
        """A switch's settings, as the Sync menu has them."""

        self._app.menu.fill_menu(menu, SYNC_MENUS[key])

    def _reset_card(self, card: str) -> None:
        """A card's settings as a new video has them, for the videos picked."""

        blocks = self._picked_blocks()

        if card in PLAY_CARDS:
            new_play = new_video_play()
            self._change(
                PLAY_KIND,
                card_targets(blocks, card),
                lambda block: put_play(
                    block, reset_play(play_of(block), new_play, card)
                ),
            )
        elif card in SUBTITLE_STYLE_CARDS:
            new_style = new_video_style()
            reset = {
                STYLE_FIELDS[name]: getattr(new_style, name)
                for name in SUBTITLE_STYLE_CARDS[card]
            }
            self._change(
                SUBTITLES_KIND,
                subtitled(blocks),
                lambda block: set_subtitles_of(block, reset),
            )
        elif card == SOUND_CARD:
            new_sound = new_video_sound()
            self._change(
                SOUND_KIND,
                sounding(blocks),
                lambda block: put_sound(block, reset_sound(sound_of(block), new_sound)),
            )
        elif card == AUDIO_EFFECTS_CARD:
            new_effects = new_video_effects()
            self._change(
                SOUND_KIND,
                sounding(blocks),
                lambda block: put_sound(
                    block, sound_of(block)._replace(audio_effects=new_effects)
                ),
            )
        elif card in PICTURE_CARDS:
            defaults = VideoPicture()
            reset = {name: getattr(defaults, name) for name in PICTURE_CARDS[card]}
            self._change(
                PICTURE_KIND,
                _showing(blocks),
                lambda block: block.set_picture(
                    block.video_params.picture.model_copy(update=reset)
                ),
            )
        else:
            new_view = new_video_view()
            reset = {name: getattr(new_view, name) for name in VIEW_CARDS[card]}
            shown = _showing(blocks)
            # zoomed and moved as one: the others follow the first's reset
            is_led = card == "zoom" and shown and self._app.video_blocks.is_view_sync()
            leader = shown[0] if is_led else None

            def reset_view(block: VideoBlock) -> None:
                block.view.take_state(block.view.state()._replace(**reset))
                if block is leader:
                    synced = block.view.synced()
                    if synced is not None:
                        block.sync_view.emit(synced)

            self._change(VIEW_KIND, shown, reset_view)

        self._refresh()

    def _resettable(
        self, blocks: list[VideoBlock], new_play: PlayState, new_style: SubtitleStyle
    ) -> frozenset[str]:
        """The cards whose settings some video picked has changed; new_play
        and new_style as a new video has its playback and subtitles."""

        defaults = VideoPicture()
        new = new_video_view()
        states = [block.view.state() for block in _showing(blocks)]

        cards = {
            card
            for card, names in PICTURE_CARDS.items()
            if any(
                getattr(block.video_params.picture, name) != getattr(defaults, name)
                for block in _showing(blocks)
                for name in names
            )
        }
        cards |= {
            card
            for card, names in VIEW_CARDS.items()
            if any(
                getattr(state, name) != getattr(new, name)
                for state in states
                for name in names
            )
        }

        new_sound = new_video_sound()
        sounds = [sound_of(block) for block in sounding(blocks)]
        if any(sound != reset_sound(sound, new_sound) for sound in sounds):
            cards.add(SOUND_CARD)
        new_effects = new_video_effects()
        if any(sound.audio_effects != new_effects for sound in sounds):
            cards.add(AUDIO_EFFECTS_CARD)

        changed = changed_style(
            [style_of(block.video_params) for block in subtitled(blocks)], new_style
        )
        cards |= {
            card
            for card, names in SUBTITLE_STYLE_CARDS.items()
            if not changed.isdisjoint(names)
        }

        cards |= resettable_play(blocks, new_play)

        return frozenset(cards)

    # undo ------------------------------------------------------------------

    def _change(
        self,
        tab: str,
        blocks: list[VideoBlock],
        change: Callable[[VideoBlock], object],
        same_as: tuple[object, ...] | None = None,
        is_held: bool = False,
    ) -> bool:
        """change(block) done to each block, as one change to undo; or, with
        same_as what the last change was too, a moment ago (or at any time,
        held), part of it. Whether it changed any.

        What it changed of each is kept, for the page: of its picture, or
        its view (ViewState).
        """

        # a speed, a zoom or a position set for those picked is followed at
        # once by the others, where it is synced: theirs is part of the
        # change, each put back as it was (a put back doesn't sync)
        if tab == PLAY_KIND and self._app.video_blocks.is_rate_sync():
            watched = list(self._ctx.video_blocks)
        elif tab == VIEW_KIND and self._app.video_blocks.is_view_sync():
            watched = _showing(self._ctx.video_blocks)
        else:
            watched = blocks
        before = {block: _settings_of(tab, block) for block in watched}

        for block in blocks:
            change(block)

        changed = {
            block.video_id: (settings, _changed_fields(settings, now))
            for block, settings in before.items()
            if (now := _settings_of(tab, block)) != settings
        }

        # the window's doing, and a synced video's following it
        self._see_all()

        self._record(tab, changed, same_as, is_held)

        return bool(changed)

    def _record(
        self,
        tab: str,
        changed: "Changed",
        same_as: tuple[object, ...] | None,
        is_held: bool = False,
    ) -> None:
        """What a change changed, by video id, as one to undo; or part of
        the last one, where it is the same as it, a moment ago (or at any
        time, held: a drag not let go)."""

        if not changed:
            return

        now = time.monotonic()
        is_same = (
            same_as is not None
            and (tab, same_as) == self._last_change
            and (is_held or now - self._last_change_at < SAME_CHANGE_S)
            and self._undo
        )
        if is_same:
            last = self._undo[-1][1]
            for video_id, (settings, fields) in changed.items():
                if video_id in last:
                    first, more = last[video_id]
                    last[video_id] = (first, _fields_joined(more, fields))
                else:
                    last[video_id] = (settings, fields)
        else:
            self._undo.append((tab, changed))
            del self._undo[:-UNDO_LIMIT]
        self._redo.clear()
        self._last_change, self._last_change_at = (tab, same_as), now

    def undo(self) -> None:
        self._go_back(self._undo, self._redo)

    def redo(self) -> None:
        self._go_back(self._redo, self._undo)

    def _go_back(
        self, source: list[tuple[str, "Changed"]], target: list[tuple[str, "Changed"]]
    ) -> None:
        """What the last change in source changed put back, what they had
        kept in target; a change to videos all closed since passed by."""

        self._last_change = None

        while source:
            tab, settings = source.pop()
            blocks = [b for b in self._ctx.video_blocks if b.video_id in settings]
            if not blocks:
                continue

            kept: Changed = {}
            for block in blocks:
                was, fields = settings[block.video_id]
                now = _settings_of(tab, block)
                kept[block.video_id] = (now, fields)
                _put_settings(tab, block, _with_fields(now, was, fields))
            target.append((tab, kept))
            break

        self._see_all()
        self._refresh()

    def _see_all(self) -> None:
        """Each video as it is now: what the window did is not a change on
        a cell."""

        if self._window is not None and self._window.isVisible():
            self._seen = {b.video_id: _seen_of(b) for b in self._ctx.video_blocks}

    def _note_cell_changes(self, cells: list[VideoBlock]) -> None:
        """A video's picture or view changed since last seen, not by the
        window: as a change to undo, the changes of a drag one change. One
        whose video was changed for another is passed by."""

        seen: dict[str, Seen] = {}

        for block in cells:
            now = seen[block.video_id] = _seen_of(block)
            was = self._seen.get(block.video_id)

            if was is None or was[0] != now[0]:
                continue

            # the same values changed again: the same drag or wheel
            video_id = block.video_id
            for kind, before, after in zip(KINDS, was[1], now[1], strict=True):
                if before != after:
                    fields = [_names_changed(before, after)]
                    self._record(
                        kind,
                        {video_id: ([before], fields)},
                        ("cell", video_id, fields),
                    )

        self._seen = seen


@dataclass(frozen=True)
class _CopiedSettings:
    """All of one video's settings, to give some of to others."""

    video_id: str
    name: str
    # None for a sound alone: kept for one not loaded, as it plays then
    picture: VideoPicture | None
    # deinterlacing and the view, None for a video showing no picture
    deinterlace: tuple[VideoDeinterlace, VideoDeinterlaceMode] | None
    view: tuple[ViewState, SyncedView | None] | None
    # None for a video with no sound
    sound: SoundState | None
    play: PlayState
    # None for a video showing no subtitles
    subtitles: SubtitleState | None

    @classmethod
    def of(cls, block: VideoBlock) -> "_CopiedSettings":
        params = block.video_params
        is_showing = bool(_showing([block]))

        return cls(
            video_id=block.video_id,
            name=video_name(block),
            picture=None if _is_sound_alone(block) else params.picture,
            deinterlace=(
                (params.deinterlace, params.deinterlace_mode) if is_showing else None
            ),
            view=(block.view.state(), block.view.synced()) if is_showing else None,
            sound=sound_of(block) if has_sound(block) else None,
            play=play_of(block),
            subtitles=subtitles_of(block) if has_subtitles(block) else None,
        )


def _fields_of(
    groups: frozenset[str], fields: Mapping[str, tuple[str, ...]]
) -> list[str]:
    return [name for group in groups for name in fields.get(group, ())]


def _seen_of(block: VideoBlock) -> "Seen":
    """What of a video a change on its cell is looked for in: which video
    it is, and how many times its view followed another's late, the app's
    doing (see ViewControl.take_followed), its list, and whether it is
    stopped (stopping it clears its loop, a list taken sets When finished:
    the app's doing too); its settings of each of KINDS."""

    params = block.video_params
    return (
        (
            params.uri,
            block.view.late_follows,
            params.list_id,
            params.playback_state == VideoInitialState.STOPPED,
        ),
        _settings_of(ALL_KINDS, block),
    )


def _changed_fields(was: "KindSettings", now: "KindSettings") -> "Fields":
    """The names of what differs, of each kind."""

    return [_names_changed(w, n) for w, n in zip(was, now, strict=True)]


def _names_changed(was: "KindState", now: "KindState") -> frozenset[str]:
    """The names of what differs between two pictures, two views..."""

    if was == now:
        return frozenset()
    if isinstance(was, tuple):
        names = was._fields
    else:
        names = type(was).model_fields
    return frozenset(name for name in names if getattr(was, name) != getattr(now, name))


def _fields_joined(fields: "Fields", more: "Fields") -> "Fields":
    return [f | m for f, m in zip(fields, more, strict=True)]


def _with_fields(
    now: "KindSettings", was: "KindSettings", fields: "Fields"
) -> "KindSettings":
    """What it has of each kind now, but for these, as they were."""

    return [_with_names(n, w, f) for n, w, f in zip(now, was, fields, strict=True)]


def _with_names(
    now: "KindState", was: "KindState", fields: frozenset[str]
) -> "KindState":
    """A picture, a view... as it is now, but for these, as they were."""

    if not fields:
        return now
    values = {name: getattr(was, name) for name in fields}
    if isinstance(now, tuple):
        return now._replace(**values)
    return now.model_copy(update=values)


def _settings_of(tab: str, block: VideoBlock) -> "KindSettings":
    kinds = KINDS if tab == ALL_KINDS else (tab,)
    return [_state_in(kind, block) for kind in kinds]


def _state_in(kind: str, block: VideoBlock) -> "KindState":
    if kind == VIEW_KIND:
        return block.view.state()

    if kind == SOUND_KIND:
        return sound_of(block)

    if kind == PLAY_KIND:
        return play_of(block)

    if kind == SUBTITLES_KIND:
        return subtitles_of(block)

    return block.video_params.picture


def _put_settings(tab: str, block: VideoBlock, settings: "KindSettings") -> None:
    for state in settings:
        if isinstance(state, ViewState):
            # among all of them, a view only for a picture shown
            if tab != ALL_KINDS or _showing([block]):
                block.view.take_state(state)
        elif isinstance(state, SoundState):
            put_sound(block, state)
        elif isinstance(state, PlayState):
            put_play(block, state)
        elif isinstance(state, SubtitleState):
            put_subtitles(block, state)
        else:
            block.set_picture(state)


def _header(
    blocks: list[VideoBlock], numbers: dict[str, int], names: dict[str, str]
) -> tuple[str, str]:
    """The window's title and the line under it: the video's name and its
    number; or how many, their numbers."""

    if not blocks:
        return (
            translate("Video Parameters", "No cell picked"),
            translate(
                "Video Parameters", "Click a box to pick a cell. Shift-click for more."
            ),
        )

    if len(blocks) == 1:
        block = blocks[0]
        #: a cell, by its number on the map
        return names[block.video_id], translate(
            "Video Parameters", "Cell {number}"
        ).format(number=numbers[block.video_id])

    #: how many cells: as "3 cells"
    title = translate("Video Parameters", "{count} cells").format(count=len(blocks))
    listed = _runs(sorted(numbers[block.video_id] for block in blocks))
    #: NUMBERS is as "1, 3, 6-10" (with an en dash): the cells' numbers on the map
    detail = translate("Video Parameters", "Cells {numbers}").format(numbers=listed)
    return title, detail


# between the first and last of numbers in a row
RUN_DASH = "\u2013"


def _runs(numbers: list[int]) -> str:
    """As "1, 3, 6-10" (an en dash): three or more in a row joined."""

    runs: list[list[int]] = []
    for number in numbers:
        if runs and number == runs[-1][-1] + 1:
            runs[-1].append(number)
        else:
            runs.append([number])

    return ", ".join(
        f"{run[0]}{RUN_DASH}{run[-1]}" if len(run) > 2 else ", ".join(map(str, run))
        for run in runs
    )


def _state_of(block: VideoBlock) -> str:
    if block.is_error:
        return FAILED
    if block.video_params.is_stopped:
        return STOPPED
    if not block.is_video_initialized:
        return LOADING
    if block.is_paused:
        return PAUSED
    return PLAYING


def _state_line(blocks: list[VideoBlock]) -> list[tuple[str | None, str]]:
    """How the videos picked are doing: one's state, and whether it is
    muted, live or has no picture; or how many of them are in each state."""

    if not blocks:
        return []

    states = [_state_of(block) for block in blocks]
    # of those not failed: the rest is of no use till they play
    muted = sum(
        block.video_params.is_muted
        for block, state in zip(blocks, states, strict=True)
        if state != FAILED
    )

    if len(blocks) == 1:
        block, state = blocks[0], states[0]
        line = [(state, _state_name(state))]
        if state == FAILED:
            # the rest is of no use till it plays
            return line
        if muted:
            #: the video picked: its sound off
            line.append((None, translate("Video Parameters", "Muted")))
        if block.is_live:
            #: the video picked: a live stream
            line.append((None, translate("Video Parameters", "Live")))
        if _is_sound_alone(block):
            #: the video picked: sound with no picture
            line.append((None, translate("Video Parameters", "Audio only")))
        return line

    line: list[tuple[str | None, str]] = [
        (state, _state_count(state, states.count(state)))
        for state in (PLAYING, PAUSED, STOPPED, LOADING, FAILED)
        if state in states
    ]
    if muted:
        #: COUNT is how many of the videos picked: as "2 muted"
        text = translate("Video Parameters", "{count} muted").format(count=muted)
        line.append((None, text))
    return line


def _state_name(state: str) -> str:
    names = {
        #: the state of the video picked
        PLAYING: translate("Video Parameters", "Playing"),
        #: the state of the video picked
        PAUSED: translate("Video Parameters", "Paused"),
        #: the state of the video picked
        STOPPED: translate("Video Parameters", "Stopped"),
        #: the state of the video picked
        LOADING: translate("Video Parameters", "Loading"),
        #: the state of the video picked: it could not be opened or played
        FAILED: translate("Video Parameters", "Failed"),
    }
    return names[state]


def _state_count(state: str, count: int) -> str:
    texts = {
        #: COUNT is how many of the videos picked: as "4 playing"
        PLAYING: translate("Video Parameters", "{count} playing"),
        #: COUNT is how many of the videos picked: as "1 paused"
        PAUSED: translate("Video Parameters", "{count} paused"),
        #: COUNT is how many of the videos picked: as "2 stopped"
        STOPPED: translate("Video Parameters", "{count} stopped"),
        #: COUNT is how many of the videos picked: as "3 loading"
        LOADING: translate("Video Parameters", "{count} loading"),
        #: COUNT is how many of the videos picked: as "1 failed"
        FAILED: translate("Video Parameters", "{count} failed"),
    }
    return texts[state].format(count=count)


def _loaded(blocks: list[VideoBlock]) -> list[VideoBlock]:
    """Those loaded: the tabs set for them alone, as the menu, but for what
    a list or a stream does on failing or finishing."""

    return [block for block in blocks if block.is_video_initialized]


def _showing(blocks: Iterable[VideoBlock]) -> list[VideoBlock]:
    """Those with a picture to show: a view to change."""

    return [
        block for block in blocks if block.is_video_initialized and block.video_tracks
    ]


def _is_sound_alone(block: VideoBlock) -> bool:
    """Loaded, with no picture: none to change."""

    return block.is_video_initialized and not block.video_tracks


def _set_view_of(
    block: VideoBlock, name: str, value: Any, is_synced: bool = True
) -> None:
    """One thing of a video's view set, as the View or Zoom page says (see
    _Page.view_set). A zoom or a move as one made on the cell, for the
    others to follow where views are synced; not where it is the video's
    own (is_synced False), one of several each given theirs."""

    view = block.view

    def manual_view(command: str, *args: object) -> None:
        if is_synced:
            block.manual_view(command, *args)
        else:
            attrgetter(command)(block)(*args)

    transform = block.video_params.transform

    if name == "view_mode":
        if value != block.video_params.cell_view_mode:
            view.set_cell_view_mode(value)
    elif name == "turn":
        block.set_transform(turned(transform, value))
    elif name == "flip":
        block.set_transform(flipped(transform, value))
    elif name == "zoom_to_cursor":
        view.set_zoom_to_cursor(value)
    elif name == "aspect":
        if value == OWN_CHOICE:
            value = OWN_ASPECT_RATIO if block.list_aspect_ratio else ""
        view.set_aspect_ratio(value, is_silent=True)
    elif name == "crop":
        _set_crop_choice(block, value)
    elif name in {"left", "top", "right", "bottom", "margins", *PAIR_MARGINS}:
        # a side, a pair as one, or a preview's {side: margin}
        if name != "margins":
            value = dict.fromkeys(PAIR_MARGINS.get(name, (name,)), value)
        margins = {side.capitalize(): margin for side, margin in value.items()}
        was = view.shown_crop()
        crop = was._replace(**margins)
        if name == "margins":
            moved = {
                side for side, margin in margins.items() if getattr(was, side) != margin
            }
            crop = _kept_some(crop, moved, view.crop_frame()[0])
        view.set_crop(crop, is_silent=True)
    elif name == "transform":
        block.set_transform(value)
    elif name == "zoom":
        manual_view("view.set_scale", value / 100, True)
    elif name == "anchor":
        manual_view("view.set_anchor", value)
    elif name in {"x", "y"}:
        shift = block.video_params.shift._replace(**{name.upper(): value})
        manual_view("view.set_shift", _held_shift(block, shift), True)
    elif name == "shift":
        manual_view("view.set_shift", _held_shift(block, value), True)
    elif name == "zoom_at":
        scale, (along_x, along_y) = value
        driver = block.video_driver
        focus = (along_x * driver.width(), along_y * driver.height())
        manual_view("view.place", scale, driver.zoomed_shift(scale, focus))
    elif name == "past_edges":
        manual_view("view.set_shift_past_edges", value)


def _kept_some(
    crop: VideoCrop, held: Collection[str], frame_size: tuple[int, int]
) -> VideoCrop:
    """A preview's margins, of the first picked's frame, kept within this
    one's: the sides moved give up what is past it, some of it kept."""

    width, height = frame_size
    if not width or not height:
        return crop

    for sides, whole in ((("Left", "Right"), width), (("Top", "Bottom"), height)):
        moved = [side for side in sides if side in held]
        over = sum(getattr(crop, side) for side in sides) - (whole - 1)
        if moved and over > 0:
            cut = -(-over // len(moved))
            crop = crop._replace(
                **{side: max(getattr(crop, side) - cut, 0) for side in moved}
            )

    return crop


def _held_shift(block: VideoBlock, shift: VideoShift) -> VideoShift:
    """As far as it can go, each way."""

    lowest, highest = block.video_driver.shift_range()
    return VideoShift(
        min(max(shift.X, lowest.X), highest.X),
        min(max(shift.Y, lowest.Y), highest.Y),
    )


def _set_crop_choice(block: VideoBlock, choice: str) -> None:
    view = block.view

    if choice == OFF_CHOICE:
        if block.list_crop_ratio:
            view.set_crop_ratio(NO_CROP_RATIO, is_silent=True)
        else:
            view.set_crop(VideoCrop(0, 0, 0, 0), is_silent=True)
    elif choice == LIST_CHOICE:
        view.set_crop(VideoCrop(0, 0, 0, 0), is_silent=True)
    elif choice == CUSTOM_CHOICE:
        # the margins it is cut by, now its own
        view.set_crop(view.shown_crop(), is_silent=True)
    else:
        view.set_crop_ratio(choice, is_silent=True)


def _aspect_choice(block: VideoBlock) -> str:
    """As the menu ticks it: Default where it is the video's own."""

    picked = block.video_params.aspect_ratio

    if picked == OWN_ASPECT_RATIO or (not picked and not block.list_aspect_ratio):
        return OWN_CHOICE

    return picked


def _crop_choice(block: VideoBlock) -> str:
    params = block.video_params

    if params.crop_ratio == NO_CROP_RATIO:
        return OFF_CHOICE

    if is_crop_unpicked(params.crop_ratio, params.crop):
        return LIST_CHOICE if block.list_crop_ratio else OFF_CHOICE

    return params.crop_ratio or CUSTOM_CHOICE


def _list_title(context: str, ratios: set[str]) -> str:
    """LIST_CHOICE's name: "16:9 (list)" for one, else "The list's"."""

    if not ratios:
        return ""

    if len(ratios) > 1:
        if context == "Crop":
            return translate("Crop", "The list's")
        return translate("Aspect Ratio", "The list's")

    (ratio,) = ratios
    if context == "Crop":
        #: the crop the list gives the video, as "16:9 (list)"
        return translate("Crop", "{RATIO} (list)").format(RATIO=ratio)
    #: the aspect ratio the list gives the video, as "16:9 (list)"
    return translate("Aspect Ratio", "{RATIO} (list)").format(RATIO=ratio)


def _track_of(block: VideoBlock) -> int | None:
    """The video track shown: the first where none was picked."""

    track_id = block.video_params.video_track_id
    if track_id is None:
        return next(iter(block.video_tracks), None)
    return track_id


def _view_picked(blocks: list[VideoBlock]) -> ViewPicked:
    """What the View and Zoom pages show of these, each with a picture."""

    params = [block.video_params for block in blocks]
    crops = [block.view.shown_crop() for block in blocks]
    frames = [block.view.crop_frame() for block in blocks]
    ranges = [block.video_driver.shift_range() for block in blocks]

    sizes = [size for size, _shape in frames if all(size)]
    limits = (
        (min(w for w, _h in sizes), min(h for _w, h in sizes))
        if sizes
        else (MARGIN_FALLBACK, MARGIN_FALLBACK)
    )

    first = blocks[0]
    size, pixel_shape = frames[0]
    driver = first.video_driver

    return ViewPicked(
        key=tuple(block.video_id for block in blocks),
        tracks=(
            [(track_id, track.info) for track_id, track in first.video_tracks.items()]
            if len(blocks) == 1
            else []
        ),
        track=[_track_of(block) for block in blocks],
        view_mode=[p.cell_view_mode for p in params],
        aspect=[_aspect_choice(block) for block in blocks],
        aspect_list_title=_list_title(
            "Aspect Ratio",
            {b.list_aspect_ratio for b in blocks if b.list_aspect_ratio},
        ),
        crop=[_crop_choice(block) for block in blocks],
        crop_list_title=_list_title(
            "Crop", {b.list_crop_ratio for b in blocks if b.list_crop_ratio}
        ),
        margins={
            "left": [crop.Left for crop in crops],
            "top": [crop.Top for crop in crops],
            "right": [crop.Right for crop in crops],
            "bottom": [crop.Bottom for crop in crops],
        },
        margin_limits=limits,
        transform=[p.transform for p in params],
        zoom=[round(p.scale * 100) for p in params],
        zoom_to_cursor=[p.is_zoom_to_cursor for p in params],
        anchor=[p.anchor for p in params],
        shift={"x": [p.shift.X for p in params], "y": [p.shift.Y for p in params]},
        shift_each_ranges={
            "x": [(low.X, high.X) for low, high in ranges],
            "y": [(low.Y, high.Y) for low, high in ranges],
        },
        past_edges=[p.is_shift_past_edges for p in params],
        crop_frame=(CropFrame(size, pixel_shape, crops[0]) if all(size) else None),
        pane=(driver.width(), driver.height()),
        picture=driver.picture_rect(),
    )


def _place_of(block: VideoBlock, player: QWidget) -> tuple[int, int, int, int] | None:
    """Where a cell is in the player's window, None out of sight."""

    if not block.isVisible():
        return None

    corner = block.mapTo(player, QPoint(0, 0))
    return corner.x(), corner.y(), block.width(), block.height()
