"""The Video Parameters window's tests: the cells it is opened on, and its
manager made on its own. Each tab's tests make of a cell what that tab asks of,
and leave the rest as it is here."""

from operator import attrgetter
from types import SimpleNamespace
from unittest.mock import Mock

from PyQt6.QtCore import QPoint
from PyQt6.QtWidgets import QWidget

from gridplayer.params.static import VideoInitialState
from gridplayer.player.managers.video_parameters import VideoParametersManager
from gridplayer.widgets.video_block import VideoBlock
from tests.support.blocks import StandInCell
from tests.support.managers import app_of, nothing_synced

LENGTH_MS = 60_000


class _Loop:
    def __init__(self, block):
        self._block = block

    def set_random(self, is_start_random):
        self._block.video_params.is_start_random = is_start_random

    def set_start(self):
        self.set_start_time(self._block.time)

    def set_end(self):
        self.set_end_time(self._block.time)

    def set_start_time(self, time_ms):
        params = self._block.video_params
        if None not in {params.loop_end, time_ms} and time_ms >= params.loop_end:
            return
        params.loop_start = time_ms

    def set_end_time(self, time_ms):
        params = self._block.video_params
        if None not in {params.loop_start, time_ms} and time_ms <= params.loop_start:
            return
        params.loop_end = time_ms

    def reset(self):
        self.set_start_time(None)
        self.set_end_time(None)


class _Chapters:
    def __init__(self, block, names):
        self._block = block
        self._names = list(names)
        self.all = [object() for _name in self._names]
        self.playing = 0 if self._names else None

    def name(self, index):
        return self._names[index]

    def loop(self):
        index = self.playing
        self._block.video_params.loop_start = index * 10_000
        self._block.video_params.loop_end = (index + 1) * 10_000


class _NoMarks:
    is_picture_changed = False

    def set_window_marks(self, *_args):
        pass

    def clear_window_marks(self):
        pass


class ParametersCell(StandInCell):
    """A cell playing a video, where it is in the player, `rect`: with no picture
    to view, no sound and no subtitles. Its playback is for add_playback."""

    # as the block's, by its is_live and is_still
    is_seekable = VideoBlock.is_seekable

    def __init__(self, parent, rect, video):
        self.video_params = video
        self.video_id = str(video.id)
        self._parent = parent
        self._rect = rect

        self.marks = _NoMarks()
        self.picture = SimpleNamespace(unavailable=frozenset)
        self.title = None
        self.is_video_initialized = True
        self.is_local_file = False
        self.video_tracks = {}
        self.view = SimpleNamespace(state=lambda: None, late_follows=0)
        self.audio = SimpleNamespace(
            tracks={}, attached_file=None, external_track_ids=(), devices=()
        )
        self.subtitles = no_subtitles()

    def set_picture(self, picture):
        self.video_params.picture = picture

    def isVisible(self):
        return True

    def mapTo(self, _widget, _point):
        return QPoint(self._rect[0], self._rect[1])

    def width(self):
        return self._rect[2]

    def height(self):
        return self._rect[3]

    def parent(self):
        return None


def player_window():
    """What the cells are in, 1000x400."""

    player = QWidget()
    player.resize(1000, 400)
    return player


def parameters_manager(blocks, active=None, player=None, **others):
    """The window's manager for these cells, `active` the one under the mouse,
    the first unless said; `others` as for `app_of`. With no cells, `player` is
    needed."""

    if blocks:
        active = active or blocks[0]
        player = blocks[0]._parent

    app = app_of(
        active_block={"block": active},
        grid={"layout_order": lambda: [block.video_id for block in blocks]},
        tiles={"are_stacked": lambda: False},
        video_blocks=nothing_synced(),
        **others,
    )
    return VideoParametersManager(
        context=SimpleNamespace(video_blocks=blocks), app=app, parent=player
    )


def close_parameters(manager):
    manager._window.close()
    manager.parent().deleteLater()


def pick(manager, *blocks):
    """These videos picked in the window, no other."""

    manager._picked = [block.video_id for block in blocks]
    manager._refresh()


def add_playback(
    block,
    is_live: bool = False,
    is_list: bool = False,
    is_local: bool | None = None,
    chapters: tuple = (),
    bookmarks: tuple = (),
    time_ms: int = 0,
):
    """The block given the parts and the state the tab reads."""

    params = block.video_params

    block.is_live = is_live
    block.is_still = False
    if not hasattr(block, "is_error"):
        # not failed: playing, paused, stopped or loading
        block.is_error = False
    if is_local is not None:
        block.is_local_file = is_local
    # as VideoBlock's: one with other files to go to, of its folder or list
    block.is_navigable = is_list or block.is_local_file
    # a file, local or not, unless live: a stream
    block.opening = SimpleNamespace(is_playing_file=not is_live)
    # its list, as the tab only asks whether there is one
    block.media_list = object() if is_list else None
    block.streams = ()
    block.bookmarks = tuple(bookmarks)
    block.time = time_ms
    if getattr(block, "video_driver", None) is None:
        block.video_driver = SimpleNamespace()
    try:
        block.video_driver.length = LENGTH_MS
    except AttributeError:
        # a frame of the real kind, its length its own
        pass

    block.sync_rate = Mock()
    block.sync_pause = Mock()

    # its offset in seeks synced by the time, a frame 40 ms
    def set_offset(offset_ms):
        params.sync_offset_ms = offset_ms

    block.sync = SimpleNamespace(
        set_offset=set_offset,
        shift_offset=lambda step: set_offset(params.sync_offset_ms + step),
        shift_offset_frames=lambda n: set_offset(params.sync_offset_ms + 40 * n),
        reset_offset=lambda: set_offset(0),
    )

    def set_pause(is_paused):
        params.playback_state = (
            VideoInitialState.PAUSED if is_paused else VideoInitialState.PLAYING
        )

    block.set_pause = set_pause

    def play_pause():
        is_paused = not params.is_paused
        set_pause(is_paused)
        block.sync_pause.emit(is_paused)

    block.play_pause = play_pause
    block.follow_rate = lambda rate: setattr(params, "rate", rate)

    def manual_rate(command, *args):
        attrgetter(command)(block)(*args)
        if block.is_video_initialized and not block.is_live:
            block.sync_rate.emit(params.rate)

    block.manual_rate = manual_rate
    block.ending = SimpleNamespace(
        set_action=lambda action: setattr(params, "end_action", action)
    )
    block.rotation = SimpleNamespace(
        set_time=lambda sec: setattr(params, "play_time_sec", sec)
    )
    # what was asked as the menu asks it, (command, *args)
    block.seeks = []
    block.manual_seek = lambda command, *args: block.seeks.append((command, *args))

    block.loop = _Loop(block)
    block.chapters = _Chapters(block, chapters)
    block.bookmarker = Mock()
    block.navigation = SimpleNamespace(
        set_dir_recursive=lambda on: setattr(params, "is_dir_recursive", on),
        set_list_end_action=lambda a: setattr(params, "list_end_action", a),
        list_place_txt="3/12" if is_list else "",
        leave_list=Mock(),
        show_list_window=Mock(),
        next=Mock(),
        previous=Mock(),
        shuffle=Mock(),
    )

    def set_retry_times(times):
        params.network_retry_times = times

    block.recovery = SimpleNamespace(
        set_fail_action=lambda a: setattr(params, "list_fail_action", a),
        set_fail_wait=lambda sec: setattr(params, "list_fail_wait_sec", sec),
        set_retry_mode=lambda mode: setattr(params, "network_retry_mode", mode),
        set_retry_times=set_retry_times,
    )

    stream = getattr(block, "stream", None) or SimpleNamespace()
    stream.set_reload_timer = lambda m: setattr(params, "auto_reload_timer_min", m)
    stream.switch_quality = Mock()
    stream.ladder = SimpleNamespace(video_streams={}, audio_only_streams={})
    stream.quality_playing = None
    block.stream = stream

    return block


def no_subtitles():
    """A cell's subtitles part for one showing none, with no site's, for
    the tests of the window's other tabs: the Subtitles tab is in
    test_video_parameters_subtitles.py."""

    return SimpleNamespace(
        has_any=False,
        tracks={},
        track_showing=None,
        default_track_id=None,
        preferred_track_id=None,
        external_track_ids=(),
        external_tracks={},
        attached_files=[],
        offered_files=[],
        site_offers=(),
        site_files=frozenset(),
        quick_translations=[],
        can_translate=False,
        is_site_only=False,
        translation_choices=[],
        picked_translation=None,
        has_files_or_tracks_of_its_own=False,
    )
