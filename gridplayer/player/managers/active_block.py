from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from operator import attrgetter
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QEvent, QObject, QPoint, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QCursor, QDropEvent, QWindow
from PyQt6.QtWidgets import QApplication, QWidget

from gridplayer.models.audio_device import AudioDevice, resolve_device_id
from gridplayer.models.audio_selection import (
    AudioDefault,
    AudioDisabled,
    AudioExternal,
    AudioLanguage,
    AudioPreferred,
    AudioSelection,
    AudioTrackId,
)
from gridplayer.models.media import (
    DISABLED_TRACK,
    AudioTrack,
    MediaTrack,
    SubtitleTrack,
)
from gridplayer.models.site_subtitle import SiteSubtitle, SiteSubtitleKind
from gridplayer.models.stream import (
    STREAM_QUALITY_AUDIO_ONLY,
    STREAM_QUALITY_AUTO,
    STREAM_QUALITY_BEST,
)
from gridplayer.models.subtitle_selection import (
    SubtitleDefault,
    SubtitleDisabled,
    SubtitleExternal,
    SubtitleLanguage,
    SubtitlePreferred,
    SubtitleSelection,
    SubtitleSite,
    SubtitleTrackId,
)
from gridplayer.models.track_language import language_name
from gridplayer.mpv_player import abilities
from gridplayer.mpv_player.audio_effects import unavailable_effects
from gridplayer.mpv_player.deinterlace import unavailable_modes
from gridplayer.params.static import (
    NO_CROP_RATIO,
    OWN_ASPECT_RATIO,
    VideoDeinterlaceMode,
    is_crop_unpicked,
)
from gridplayer.player.managers.base import EventFilter, FilterScope, ManagerBase
from gridplayer.utils.players.media_libs import MediaLib
from gridplayer.utils.qt import is_modal_open, topmost, translate
from gridplayer.utils.time_txt import timed_title
from gridplayer.utils.video.bookmarks import default_bookmark_name
from gridplayer.widgets.bookmark_colors import bookmark_icon
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_guards import works_while_loading
from gridplayer.widgets.video_block_subtitles import (
    SubtitleControl,
    preferred_site_subtitle,
    site_choice,
    site_language_name,
)

# the mouse fires these continuously, so they are dropped all through a
# load as a matter of course and saying so only buries the drops that mean
# something
QUIETLY_DROPPED_COMMANDS = frozenset({"overlay_control.show", "hover.pointer_moved"})

# how often to look whether the buttons held have been let go of: a release
# that does something stops at the video, never seen here
LET_GO_CHECK_MS = 20


class ActiveBlockManager(ManagerBase):
    name = "active_block"

    active_block_change = pyqtSignal(VideoBlock)

    connections = (
        ("video_blocks.videos_removed", "forget_closed"),
        ("video_blocks.video_count_changed", "update_active_under_mouse"),
        ("video_blocks.videos_reloaded", "update_active_under_mouse"),
        ("grid.layout_changed", "update_active_under_mouse"),
    )

    event_filters = (
        # before drag_n_drop, which takes a drag's enter and drop: this one
        # takes nothing, the cell under the drag lit as it comes in
        EventFilter(FilterScope.PLAYER, 30),
    )

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        # typed as any: whether there is one is asked first, by a method of its
        # own, which ty doesn't see through
        self._block: Any = None

        self._let_go_timer = QTimer(self)
        self._let_go_timer.setInterval(LET_GO_CHECK_MS)
        self._let_go_timer.timeout.connect(self._check_let_go)

    @property
    def event_map(self) -> Mapping[QEvent.Type, Callable[..., object]]:
        return {
            QEvent.Type.MouseMove: self.update_active_under_mouse,
            QEvent.Type.MouseButtonPress: self.update_active_pressed,
            QEvent.Type.MouseButtonRelease: self.update_active_under_mouse,
            QEvent.Type.NonClientAreaMouseMove: self.update_active_reset,
            QEvent.Type.NonClientAreaMouseButtonPress: self.update_active_reset,
            QEvent.Type.DragEnter: self.update_active_from_drag,
            QEvent.Type.DragMove: self.update_active_from_drag,
            QEvent.Type.Drop: self.update_active_from_drag,
        }

    @property
    def does(self) -> Mapping[str, Callable[..., object]]:
        return {
            "do": self.cmd_active,
            "next": self.next_active,
            "previous": self.previous_active,
        }

    @property
    def asks(self) -> Mapping[str, Callable[..., object]]:
        return {
            "ask": self.cmd_active,
            "has_param": self.is_active_param_set_to,
            "is_crop_off": self.is_active_crop_off,
            "is_crop_custom": self.is_active_crop_custom,
            "is_crop_listed": self.is_active_crop_listed,
            "is_aspect_ratio_default": self.is_active_aspect_ratio_default,
            "has_list_aspect_ratio": self.is_active_list_aspect_ratio,
            "has_list_crop_ratio": self.is_active_list_crop_ratio,
            "get_list_aspect_ratio_title": self.active_list_aspect_ratio_title,
            "get_list_crop_ratio_title": self.active_list_crop_ratio_title,
            "is_initialized": self.is_active_initialized,
            "is_playable": self.is_active_playable,
            "is_pausable": self.is_active_pausable,
            "is_stoppable": self.is_active_stoppable,
            "is_seekable": self.is_active_seekable,
            "is_live": self.is_active_live,
            "is_still": self.is_active_still,
            "is_picture": self.is_active_picture,
            "is_multistream": self.is_active_multistream,
            "is_audio_language": self.is_active_audio_language,
            "is_audio_track": self.is_active_audio_track,
            "is_audio_device": self.is_active_audio_device,
            "is_audio_device_default": self.is_active_audio_device_default,
            "is_audio_device_missing": self.is_active_audio_device_missing,
            "is_audio_preferred": self.is_active_audio_preferred,
            "is_audio_disabled": self.is_active_audio_disabled,
            "is_audio_default": self.is_active_audio_default,
            "is_local_file": self.is_active_local_file,
            "is_playing_file": self.is_active_playing_file,
            "is_navigable": self.is_active_navigable,
            "has_audio": self.is_active_has_audio,
            "has_video": self.is_active_has_video,
            "can_deinterlace": self.is_deinterlace_mode_possible,
            "can_have_audio_effect": self.is_audio_effect_possible,
            "can_read_subtitle_file": self.is_subtitle_file_readable,
            "has_subtitles": self.is_active_has_subtitles,
            "is_subtitle_track": self.is_active_subtitle_track,
            "is_subtitle_preferred": self.is_active_subtitle_preferred,
            "is_subtitle_default": self.is_active_subtitle_default,
            "is_subtitle_disabled": self.is_active_subtitle_disabled,
            "is_subtitle_site": self.is_active_subtitle_site,
            "has_chapters": self.is_active_has_chapters,
            "is_in_chapter": self.is_active_chapter_playing,
            "can_reach_chapter": self.is_active_chapter_reachable,
            "has_bookmarks": self.is_active_has_bookmarks,
            "is_at_bookmark": self.is_active_bookmark_here,
            "can_reach_bookmark": self.is_active_bookmark_reachable,
        }

    @property
    def menus(self) -> Mapping[str, Callable[..., object]]:
        return {
            "chapters_menu": self.menu_generator_chapters,
            "bookmarks_menu": self.menu_generator_bookmarks,
            "stream_quality_menu": self.menu_generator_stream_quality,
            "video_track_menu": self.menu_generator_video_track,
            "audio_track_menu": self.menu_generator_audio_track,
            "audio_device_menu": self.menu_generator_audio_device,
            "subtitle_track_menu": self.menu_generator_subtitle_track,
        }

    @property
    def block(self) -> VideoBlock | None:
        """The video under the pointer, which the keys and its menu act on, or
        the one in sight if there is only one."""

        return self._block

    @property
    def is_no_active_block(self) -> bool:
        return self._block is None

    def cmd_active(self, command: str, *args: object) -> Any:
        if self.is_no_active_block:
            return None

        # a dotted name, "bookmarks.next", reaches a part of the block
        method = attrgetter(command)(self._block)

        if not self.is_active_playable() and not works_while_loading(method):
            if command not in QUIETLY_DROPPED_COMMANDS:
                self._log.debug(f"Dropped {command}, active video is not playable")

            return None

        return method(*args)

    def is_active_initialized(self) -> bool:
        if self.is_no_active_block:
            return False

        return self._block.is_video_initialized

    def is_active_playable(self) -> bool:
        if self.is_no_active_block:
            return False

        return self._block.is_playable

    def is_active_pausable(self) -> bool:
        if self.is_no_active_block:
            return False

        return self._block.is_pausable

    def is_active_stoppable(self) -> bool:
        if self.is_no_active_block:
            return False

        return self._block.is_stoppable

    def is_active_param_set_to(self, param_name: str, param_value: object) -> bool:
        if self.is_no_active_block:
            return False

        # a part of one, as "audio_effects.levelling", by its dotted name
        active_video_param = attrgetter(param_name)(self._block.video_params)

        return active_video_param == param_value

    def is_active_crop_off(self) -> bool:
        """Not cut at all: to no shape, by no margins, and not to its list's
        shape either."""

        if self.is_no_active_block:
            return False

        if self._block.video_params.crop_ratio == NO_CROP_RATIO:
            return True

        return self.is_active_crop_listed() and not self.is_active_list_crop_ratio()

    def is_active_crop_listed(self) -> bool:
        """Cut to no shape picked and by no margins: to its list's shape,
        where it says one."""

        if self.is_no_active_block:
            return False

        params = self._block.video_params

        return is_crop_unpicked(params.crop_ratio, params.crop)

    def is_active_aspect_ratio_default(self) -> bool:
        """Shown in the video's own shape: picked so, or nothing picked and
        nothing said by its list."""

        if self.is_no_active_block:
            return False

        picked = self._block.video_params.aspect_ratio

        if picked == OWN_ASPECT_RATIO:
            return True

        return not picked and not self.is_active_list_aspect_ratio()

    def is_active_list_aspect_ratio(self) -> bool:
        """Its list says what aspect ratio to show it in."""

        return self.is_active_has_video() and bool(self._block.list_aspect_ratio)

    def is_active_list_crop_ratio(self) -> bool:
        """Its list says what shape to cut it to."""

        return self.is_active_has_video() and bool(self._block.list_crop_ratio)

    def is_active_crop_custom(self) -> bool:
        """Cut by margins of its own, to no shape picked."""

        if self.is_no_active_block:
            return False

        params = self._block.video_params

        return not params.crop_ratio and any(params.crop)

    def active_list_aspect_ratio_title(self) -> str:
        """The aspect ratio the video's list says: "4:3 (list)"."""

        block = self._block
        ratio = "" if block is None else block.list_aspect_ratio

        #: the aspect ratio the list gives the video, as "16:9 (list)"
        return translate("Aspect Ratio", "{RATIO} (list)").format(RATIO=ratio)

    def active_list_crop_ratio_title(self) -> str:
        """The shape the video's list says to cut it to: "16:9 (list)"."""

        block = self._block
        ratio = "" if block is None else block.list_crop_ratio

        #: the crop the list gives the video, as "16:9 (list)"
        return translate("Crop", "{RATIO} (list)").format(RATIO=ratio)

    def is_active_seekable(self) -> bool:
        if not self.is_active_initialized():
            return False

        return self._block.is_seekable

    def is_active_still(self) -> bool:
        return self.is_active_initialized() and self._block.is_still

    def is_active_picture(self) -> bool:
        return self.is_active_initialized() and self._block.is_picture

    def is_active_live(self) -> bool:
        if not self.is_active_initialized():
            return False

        return self._block.is_live

    def is_active_local_file(self) -> bool:
        if not self.is_active_playable():
            return False

        return isinstance(self._block.video_params.uri, Path)

    def is_active_playing_file(self) -> bool:
        """Played from a file, not over the network: a .strm file's link is
        played over it."""

        if not self.is_active_playable():
            return False

        return self._block.opening.is_playing_file

    def is_active_navigable(self) -> bool:
        """Whether the active video has others to go on to: a file of the
        folder, or an item of its list, whatever state this one is in. A
        channel that does not answer is one to go on from."""

        if self.is_no_active_block:
            return False

        block = self._block

        if block.media_list is not None:
            return True

        return self.is_active_local_file()

    def is_active_has_audio(self) -> bool:
        if not self.is_active_initialized():
            return False

        return bool(self._block.audio.tracks)

    def is_active_has_video(self) -> bool:
        if not self.is_active_initialized():
            return False

        return bool(self._block.video_tracks)

    def is_deinterlace_mode_possible(self, mode: VideoDeinterlaceMode) -> bool:
        """Greyed out where this MPV's FFmpeg hasn't got the mode's filters.
        VLC has every mode."""

        if not self._is_active_on_mpv():
            return True

        return mode not in unavailable_modes(abilities.known())

    def is_audio_effect_possible(self, name: str) -> bool:
        """Greyed out where this MPV's FFmpeg hasn't got the effect's
        filters, by its name in AudioEffects. VLC has them all."""

        if not self._is_active_on_mpv():
            return True

        return name not in unavailable_effects(abilities.known())

    def is_subtitle_file_readable(self, file_path: Path) -> bool:
        """Greyed out where this MPV's FFmpeg can't read the file's format."""

        if not self._is_active_on_mpv():
            return True

        known = abilities.known()

        return known is None or known.reads_subtitle_file(Path(file_path))

    def _is_active_on_mpv(self) -> bool:
        if self.is_no_active_block:
            return False

        # stopped or failed, it is on none
        if not self._block.has_driver:
            return False

        return self._block.video_driver.media_lib == MediaLib.MPV

    def is_active_multistream(self) -> bool:
        if self.is_no_active_block:
            return False

        return len(self._block.streams) > 1

    def is_active_audio_language(self, language: str) -> bool:
        """Ticked only where the viewer named this language themselves.

        Following a preference that happens to land here is the preference
        being ticked, not the language.
        """

        selection = self._active_audio_selection()

        return isinstance(selection, AudioLanguage) and selection.tag == language

    def is_active_audio_track(self, track_id: int) -> bool:
        """Ticked where this track is the one that was named by hand.

        A track out of a file is named by the file, so it answers to that
        instead: the id it happens to have is nobody's choice.
        """

        selection = self._active_audio_selection()
        block = self._block

        if isinstance(selection, AudioExternal):
            if block.audio.external_tracks.get(track_id) != selection.file:
                return False

            return block.audio.external_track_ids.index(track_id) == selection.track

        return (
            isinstance(selection, AudioTrackId)
            and selection.track_in(block.audio.tracks) == track_id
        )

    def is_active_audio_device(self, device_id: str | None) -> bool:
        """Ticked on the device the sound is really going to.

        Which is not always the one that was picked: a choice found again
        by name, after the ids all changed underneath it, belongs to the
        row it landed on rather than the row it was made on.
        """

        block = self._block

        if self.is_no_active_block:
            return False

        chosen = block.video_params.audio_device

        return (
            chosen is not None
            and resolve_device_id(chosen, block.audio.devices) == device_id
        )

    def is_active_audio_device_default(self) -> bool:
        """Ticked where this video never asked for a way out of its own."""

        if self.is_no_active_block:
            return False

        return self._block.video_params.audio_device is None

    def is_active_audio_device_missing(self) -> bool:
        """Whether what this video asked for is not here to be asked for."""

        if self.is_no_active_block:
            return False

        block = self._block

        chosen = block.video_params.audio_device

        return chosen is not None and not resolve_device_id(chosen, block.audio.devices)

    def is_active_audio_preferred(self) -> bool:
        return isinstance(self._active_audio_selection(), AudioPreferred)

    def is_active_audio_default(self) -> bool:
        return isinstance(self._active_audio_selection(), AudioDefault)

    def is_active_audio_disabled(self) -> bool:
        return isinstance(self._active_audio_selection(), AudioDisabled)

    def _active_audio_selection(self) -> AudioSelection | None:
        if self.is_no_active_block:
            return None

        return self._block.video_params.audio_selection

    def is_active_has_subtitles(self) -> bool:
        if not self.is_active_initialized():
            return False

        return self._block.subtitles.has_any

    def is_active_subtitle_track(self, track_id: int) -> bool:
        """Ticked where this track is the one that was named by hand.

        A track out of a file answers to that file, and one the viewer
        picked by its language answers to the language: the id it happens
        to have is nobody's choice in either case.
        """

        selection = self._active_subtitle_selection()

        if self.is_no_active_block:
            return False

        block = self._block

        if isinstance(selection, SubtitleExternal):
            if block.subtitles.external_tracks.get(track_id) != selection.file:
                return False

            return block.subtitles.number_in_file(track_id, selection.file) == (
                selection.track
            )

        if isinstance(selection, SubtitleLanguage):
            return block.subtitles.language_key(track_id) == selection.tag

        return (
            isinstance(selection, SubtitleTrackId)
            and selection.track_in(block.subtitles.tracks) == track_id
        )

    def is_active_subtitle_preferred(self) -> bool:
        return isinstance(self._active_subtitle_selection(), SubtitlePreferred)

    def is_active_subtitle_default(self) -> bool:
        return isinstance(self._active_subtitle_selection(), SubtitleDefault)

    def is_active_subtitle_disabled(self) -> bool:
        return isinstance(self._active_subtitle_selection(), SubtitleDisabled)

    def is_active_subtitle_site(self, language: str, source: SiteSubtitleKind) -> bool:
        return self._active_subtitle_selection() == SubtitleSite(
            language=language, source=source
        )

    def _active_subtitle_selection(self) -> SubtitleSelection | None:
        if self.is_no_active_block:
            return None

        return self._block.video_params.subtitle_selection

    def is_active_has_chapters(self) -> bool:
        if not self.is_active_seekable():
            return False

        return bool(self._block.chapters.all)

    def is_active_chapter_playing(self, index: int) -> bool:
        if self.is_no_active_block:
            return False

        return self._block.chapters.playing == index

    def is_active_chapter_reachable(self, index: int) -> bool:
        """Grayed out where the loop leaves the chapter out altogether."""

        if self.is_no_active_block:
            return False

        return self._block.chapters.is_reachable(index)

    def menu_generator_chapters(self) -> list[dict[str, object] | str]:
        """Every chapter of the file, with where it starts beside its name."""

        if not self.is_active_has_chapters():
            return []

        block = self._block
        length_ms = block.video_driver.length

        return [
            {
                "title": timed_title(
                    block.chapters.name(index), chapter.start_ms, length_ms
                ),
                "icon": "empty",
                "func": ("active_block.do", "manual_seek", "chapters.seek", index),
                "check_if": ("active_block.is_in_chapter", index),
                "is_choice": True,
                "enable_if": ("active_block.can_reach_chapter", index),
                "show_if": "active_block.has_chapters",
            }
            for index, chapter in enumerate(block.chapters.all)
        ]

    def is_active_has_bookmarks(self) -> bool:
        if not self.is_active_seekable():
            return False

        return bool(self._block.bookmarks)

    def is_active_bookmark_here(self, index: int) -> bool:
        if self.is_no_active_block:
            return False

        return self._block.bookmarker.here == index

    def is_active_bookmark_reachable(self, index: int) -> bool:
        """Grayed out outside the loop, and past the end of what plays."""

        if self.is_no_active_block:
            return False

        return self._block.bookmarker.is_reachable_at(index)

    def menu_generator_bookmarks(self) -> list[dict[str, object] | str]:
        """Every bookmark of the video, its marker in its colour before its
        name, and where it is beside it."""

        if not self.is_active_has_bookmarks():
            return []

        block = self._block
        length_ms = block.video_driver.length

        return [
            {
                "title": timed_title(
                    bookmark.name or default_bookmark_name(index),
                    bookmark.time_ms,
                    length_ms,
                ),
                "icon": bookmark_icon([bookmark.color]),
                "func": ("active_block.do", "manual_seek", "bookmarker.seek", index),
                "check_if": ("active_block.is_at_bookmark", index),
                "is_choice": True,
                "enable_if": ("active_block.can_reach_bookmark", index),
                "show_if": "active_block.has_bookmarks",
            }
            for index, bookmark in enumerate(block.bookmarks)
        ]

    def menu_generator_stream_quality(self) -> list[dict[str, object] | str]:
        if self.is_no_active_block:
            return []

        standing, video_rungs, audio_rungs = stream_qualities(self._block)

        standing_items: list[dict[str, object] | str] = []
        for quality, title, _is_playing in standing:
            standing_items.append(_standing_quality_menu_item(quality, title))

            # the wait belongs with the switch that makes it matter, and
            # there is nothing for a pane to adapt to without video rungs
            if quality == STREAM_QUALITY_AUTO and video_rungs:
                standing_items.append(_quality_adapt_delay_menu_item())

        return _separated(
            standing_items,
            [_stream_menu_item(q, is_playing=p) for q, _t, p in video_rungs],
            [_stream_menu_item(q, is_playing=p) for q, _t, p in audio_rungs],
        )

    def menu_generator_video_track(self) -> list[dict[str, object] | str]:
        if self.is_no_active_block or not self._block.video_tracks:
            return []

        menu: list[dict[str, object] | str] = [
            {
                "title": translate("Actions", "Disable Video"),
                "icon": "empty",
                "func": ("active_block.do", "set_video_track", -1),
                "check_if": ("active_block.has_param", "video_track_id", -1),
                "is_choice": True,
                "show_if": "active_block.is_initialized",
            }
        ]

        menu += [
            {
                "title": track.info,
                "icon": "empty",
                "func": ("active_block.do", "set_video_track", track_id),
                "check_if": ("active_block.has_param", "video_track_id", track_id),
                "is_choice": True,
                "show_if": "active_block.is_initialized",
            }
            for track_id, track in self._block.video_tracks.items()
        ]

        return menu

    def menu_generator_audio_track(self) -> list[dict[str, object] | str]:
        """Every way this video's sound can be chosen, in one list.

        Which of them is on offer is a matter of where the choice can be
        made: a site that dubs hands VLC one track per language and the
        choice is made before it, where a file hands over all of them at
        once and the choice is made inside it. A file kept beside the video
        is a third place again, and one the video itself knows nothing of.
        """

        if self.is_no_active_block:
            return []

        external = self._external_audio_menu_items()

        if not self._block.audio.tracks:
            # a silent video has nothing to choose between, but what is
            # lying next to it is the whole point of looking
            return external

        return _separated(
            [
                _audio_default_menu_item(),
                self._preferred_audio_track_menu_item(),
                _audio_languages_menu_item(),
                {
                    "title": translate("Audio Track", "Disable Audio"),
                    "icon": "empty",
                    "func": ("active_block.do", "audio.set_track", DISABLED_TRACK),
                    "check_if": "active_block.is_audio_disabled",
                    "is_choice": True,
                    "show_if": "active_block.is_initialized",
                },
            ],
            self._audio_choice_menu_items(),
            external,
        )

    def menu_generator_audio_device(self) -> list[dict[str, object] | str]:
        """Every way out of the machine this video's sound could take.

        The machine's own heads the list, which is what a video that was
        never asked is already using. Nothing is offered until the video
        has loaded: the list belongs to the process playing it, and the
        window keeps no VLC of its own to ask.
        """

        if self.is_no_active_block:
            return []

        devices = self._block.audio.devices

        if not devices:
            return []

        return _separated(
            [_audio_device_default_menu_item()],
            [
                {
                    "title": device_title(device),
                    "icon": "empty",
                    "func": ("active_block.do", "audio.set_device", device),
                    "check_if": ("active_block.is_audio_device", device.id),
                    "is_choice": True,
                    "show_if": "active_block.has_audio",
                }
                for device in devices
            ],
            self._missing_audio_device_menu_items(),
        )

    def _missing_audio_device_menu_items(self) -> list[dict[str, object] | str]:
        """The device this video was told to use, where it is not here.

        Named rather than quietly dropped. libVLC takes an id that is no
        longer there without a word and then plays the video in silence,
        so a viewer who unplugs a headset has nothing else to go on.
        The sound falls back to the machine's own way out; picking that
        row is how the choice is cleared for good.
        """

        block = self._block

        chosen = block.video_params.audio_device

        if chosen is None or resolve_device_id(chosen, block.audio.devices):
            return []

        return [
            {
                "title": missing_device_title(chosen),
                "icon": "empty",
                "func": ("active_block.do", "audio.set_device", chosen),
                "check_if": "active_block.is_audio_device_missing",
                "is_choice": True,
                "show_if": "active_block.has_audio",
            }
        ]

    def _external_audio_menu_items(self) -> list[dict[str, object] | str]:
        """The audio kept beside this video: what is there, and how to add more.

        A file found next to the video is a name and nothing else until it
        is picked, so these sit below the tracks rather than among them.
        The one already playing is a track by now, and is listed there.

        What can be played and what can be done about it are two different
        lists, and read as two.
        """

        block = self._block

        if not block.is_local_file:
            return []

        files = self._attached_audio_menu_items() + [
            {
                "title": file_path.name,
                "icon": "empty",
                "func": ("active_block.do", "audio.play_external", str(file_path)),
                "show_if": "active_block.is_local_file",
            }
            for file_path in block.audio.offered_files
        ]

        commands: list[dict[str, object] | str] = [
            {
                "title": translate("Actions", "Add External Audio..."),
                "icon": "empty",
                "func": ("active_block.do", "audio.add_external_dialog"),
                "show_if": "active_block.is_local_file",
            }
        ]

        if block.video_params.external_audio:
            commands.append(
                {
                    "title": translate("Actions", "Remove External Audio"),
                    "icon": "empty",
                    "func": ("active_block.do", "audio.remove_external"),
                    "show_if": "active_block.is_local_file",
                }
            )

        commands.append(
            {
                "title": translate("Actions", "Detect Audio Files"),
                "icon": "empty",
                "func": (
                    "active_block.do",
                    "audio.set_external_autodiscover",
                    not block.video_params.is_external_audio_autodiscover,
                ),
                "check_if": (
                    "active_block.has_param",
                    "is_external_audio_autodiscover",
                    True,
                ),
                "show_if": "active_block.is_local_file",
            }
        )

        # the files are things to play, the rest are things to do with them
        return _separated(files, commands)

    def _attached_audio_menu_items(self) -> list[dict[str, object] | str]:
        """The file the video was opened with, a row for each track it holds.

        Most hold one. A file holding several is listed once per track,
        since which of them to play is as much a choice as which file.
        A file that brought none at all is still named, so that it does
        not look as though nothing was opened.
        """

        block = self._block

        file_path = block.audio.attached_file

        if file_path is None:
            return []

        tracks = block.audio.tracks
        playing = block.audio.track_playing

        from_file = [
            track_id
            for track_id in block.audio.external_track_ids
            if track_id in tracks
        ]

        # a file with one track in it needs no telling apart from itself
        numbers = range(1, len(from_file) + 1) if len(from_file) > 1 else [None]

        rows: list[dict[str, object] | str] = [
            {
                "title": external_track_title(file_path, tracks[track_id], number),
                "icon": "play" if track_id == playing else "empty",
                "func": ("active_block.do", "audio.set_track", track_id),
                "check_if": ("active_block.is_audio_track", track_id),
                "is_choice": True,
                "show_if": "active_block.is_local_file",
            }
            for track_id, number in zip(from_file, numbers)
        ]

        return rows or [
            {
                "title": file_path.name,
                "icon": "empty",
                "func": ("active_block.do", "audio.play_external", str(file_path)),
                "show_if": "active_block.is_local_file",
            }
        ]

    def _audio_choice_menu_items(self) -> list[dict[str, object] | str]:
        """What there is to choose between, with the one being heard marked.

        Being chosen and being heard are not the same thing: a preference
        names no track, and the row it settles on is ticked nowhere. The
        mark is the only place the pane says which one answered it, the
        same way the stream ladder marks the rung it came to.
        """

        block = self._block

        languages = block.stream.audio_language_options

        if len(languages) > 1:
            playing = block.stream.audio_language_playing

            return [
                {
                    "title": language_name(language) or language,
                    "icon": "play" if language == playing else "empty",
                    "func": ("active_block.do", "stream.set_audio_language", language),
                    "check_if": ("active_block.is_audio_language", language),
                    "is_choice": True,
                    "show_if": "active_block.is_initialized",
                }
                for language in languages
            ]

        # what came out of a file of its own is listed with that file, under
        # its own heading, rather than among the tracks the video came with
        external_ids = set(block.audio.external_track_ids)
        playing = block.audio.track_playing

        return [
            {
                "title": audio_track_title(track),
                "icon": "play" if track_id == playing else "empty",
                "func": ("active_block.do", "audio.set_track", track_id),
                "check_if": ("active_block.is_audio_track", track_id),
                "is_choice": True,
                "show_if": "active_block.is_initialized",
            }
            for track_id, track in block.audio.tracks.items()
            if track_id not in external_ids
        ]

    def menu_generator_subtitle_track(self) -> list[dict[str, object] | str]:
        """Every way this video's subtitles can be chosen, in one list.

        The same list the sound gets, read from the other end. It opens on
        "off", because that is where every video starts and going back to
        it is the commonest thing asked of this menu, and everything under
        it is a way of asking for something instead.
        """

        if self.is_no_active_block:
            return []

        block = self._block

        external = self._external_subtitle_menu_items()
        site = self._site_subtitle_menu_items()

        if not block.subtitles.tracks and not site:
            # a video carrying none is still worth looking beside, which is
            # where most subtitles live anyway
            return external

        encoding = (
            [] if block.subtitles.is_site_only else [_subtitle_encoding_menu_item()]
        )

        return _separated(
            [
                _subtitles_off_menu_item(),
                *self._subtitle_default_menu_items(),
                self._preferred_subtitle_menu_item(),
                _subtitle_languages_menu_item(),
            ],
            self._subtitle_choice_menu_items(),
            site,
            external,
            encoding,
        )

    def _site_subtitle_menu_items(self) -> list[dict[str, object] | str]:
        """The site's subtitles: its own, the speech it wrote out, and that
        auto-translated.

        Translations come in every language there is: the ones asked for, the
        app's own and the one picked are rows here, the rest are picked from
        a box, where they can be typed for.
        """

        subtitles = self._block.subtitles
        showing = subtitles.site_showing

        rows: list[dict[str, object] | str] = [
            _site_subtitle_menu_item(offer, showing)
            for offer in site_subtitle_rows(subtitles)
        ]

        if subtitles.can_translate:
            rows.append(
                {
                    "title": translate("Actions", "Auto-Translated..."),
                    "icon": "empty",
                    "func": ("active_block.do", "subtitles.translations_dialog"),
                    "show_if": "active_block.is_initialized",
                }
            )

        return rows

    def _subtitle_default_menu_items(self) -> list[dict[str, object] | str]:
        """The track the container marks, where it marks one at all.

        Left out otherwise. "Whichever one the file puts forward" reads as
        a choice only where the file put one forward, and most do not --
        the ones that do are films carrying forced captions for their
        subtitled passages, which is exactly who wants this row.
        """

        if self._block.subtitles.default_track_id is None:
            return []

        return [
            {
                "title": translate("Subtitle Track", "Default"),
                "icon": "empty",
                "func": ("active_block.do", "subtitles.apply_default"),
                "check_if": "active_block.is_subtitle_default",
                "is_choice": True,
                "show_if": "active_block.is_initialized",
            }
        ]

    def _preferred_subtitle_menu_item(self) -> dict[str, object]:
        """Going back to the languages asked for, from a track picked by hand."""

        return {
            "title": preferred_subtitle_title(self._block),
            "icon": "empty",
            "func": ("active_block.do", "subtitles.apply_preference"),
            "check_if": "active_block.is_subtitle_preferred",
            "is_choice": True,
            "show_if": "active_block.is_initialized",
        }

    def _subtitle_choice_menu_items(self) -> list[dict[str, object] | str]:
        """The tracks the video carries, with the one on screen marked.

        Being chosen and being shown are not the same thing: a preference
        names no track, and the row it settles on is ticked nowhere. The
        mark is the only place the pane says which one answered it.
        """

        block = self._block

        external_ids = set(block.subtitles.external_track_ids)
        showing = block.subtitles.track_showing

        return [
            {
                "title": subtitle_track_title(track),
                "icon": "play" if track_id == showing else "empty",
                "func": ("active_block.do", "subtitles.set_track", track_id),
                "check_if": ("active_block.is_subtitle_track", track_id),
                "is_choice": True,
                "show_if": "active_block.is_initialized",
            }
            for track_id, track in block.subtitles.tracks.items()
            if track_id not in external_ids
        ]

    def _external_subtitle_menu_items(self) -> list[dict[str, object] | str]:
        """The subtitle files beside this video: what is there, and how to add.

        A file found next to the video is a name and nothing else until it
        is picked, so these sit below the tracks rather than among them.
        One already showing is a track by now, and is listed here under the
        name of the file it came from.
        """

        block = self._block

        if not block.is_local_file:
            return []

        files = self._attached_subtitle_menu_items() + [
            {
                "title": block.subtitles.file_name(file_path),
                "icon": "empty",
                "func": ("active_block.do", "subtitles.show_external", str(file_path)),
                "enable_if": ("active_block.can_read_subtitle_file", str(file_path)),
                "show_if": "active_block.is_local_file",
            }
            for file_path in block.subtitles.offered_files
        ]

        commands: list[dict[str, object] | str] = [
            {
                "title": translate("Actions", "Add External Subtitles..."),
                "icon": "empty",
                "func": ("active_block.do", "subtitles.add_external_dialog"),
                "show_if": "active_block.is_local_file",
            }
        ]

        if block.video_params.external_subtitles:
            commands.append(
                {
                    "title": translate("Actions", "Remove External Subtitles"),
                    "icon": "empty",
                    "func": ("active_block.do", "subtitles.remove_external"),
                    "show_if": "active_block.is_local_file",
                }
            )

        commands.append(
            {
                "title": translate("Actions", "Detect Subtitle Files"),
                "icon": "empty",
                "func": (
                    "active_block.do",
                    "subtitles.set_external_autodiscover",
                    not block.video_params.is_external_subtitle_autodiscover,
                ),
                "check_if": (
                    "active_block.has_param",
                    "is_external_subtitle_autodiscover",
                    True,
                ),
                "show_if": "active_block.is_local_file",
            }
        )

        # the files are things to show, the rest are things to do with them
        return _separated(files, commands)

    def _attached_subtitle_menu_items(self) -> list[dict[str, object] | str]:
        """A row for every track the files already handed over brought."""

        block = self._block
        showing = block.subtitles.track_showing

        return [
            {
                "title": title,
                "icon": "play" if track_id == showing else "empty",
                "func": ("active_block.do", "subtitles.set_track", track_id),
                "check_if": ("active_block.is_subtitle_track", track_id),
                "is_choice": True,
                "show_if": "active_block.is_local_file",
            }
            for track_id, title in attached_subtitle_tracks(block)
        ]

    def _preferred_audio_track_menu_item(self) -> dict[str, object]:
        """Going back to the languages asked for, from a track picked by hand.

        Which track that turns out to be is not the viewer's choice, so
        the menu is the only place it is ever spelled out.
        """

        return {
            "title": preferred_audio_title(self._block),
            "icon": "empty",
            "func": ("active_block.do", "audio.apply_preference"),
            "check_if": "active_block.is_audio_preferred",
            "is_choice": True,
            "show_if": "active_block.is_initialized",
        }

    def update_active_under_mouse(self) -> None:
        if is_modal_open():
            return

        # A button held, the video it was pressed on keeps it till it is let
        # go of: the release is that video's, as is the rest of a double
        # click, though another comes under the pointer, one shown big in
        # its place, say.
        if (
            QApplication.mouseButtons() != Qt.MouseButton.NoButton
            and self._block is not None
        ):
            self._let_go_timer.start()
            return

        self._update_active_under_mouse()

    def update_active_pressed(self) -> None:
        if is_modal_open():
            return

        self._update_active_under_mouse(is_pressed=True)

    def _update_active_under_mouse(self, is_pressed: bool = False) -> None:
        under_mouse = self.get_video_block_under_mouse()
        self._update_active_block(under_mouse)
        # the one video in sight is active with the pointer off it, but its
        # overlay comes up only with the pointer on it: once it has rested
        # there (Show after a delay), or at once for a click
        if under_mouse is not None:
            self.cmd_active(
                "overlay_control.show" if is_pressed else "hover.pointer_moved"
            )

    def _check_let_go(self) -> None:
        if QApplication.mouseButtons() != Qt.MouseButton.NoButton:
            return

        self._let_go_timer.stop()
        self.update_active_under_mouse()

    def update_active_from_drag(
        self, event: QDropEvent, event_object: QObject | None
    ) -> None:
        # QCursor.pos() is stale during X11 DND from another process;
        # QDragMoveEvent.position() is filled from XdndPosition and is current.
        if is_modal_open():
            return

        # the window it comes to first, then the widget
        if not isinstance(event_object, (QWidget, QWindow)):
            return

        global_pos = event_object.mapToGlobal(event.position().toPoint())
        under_drag = self.get_video_block_at(global_pos)
        self._update_active_block(under_drag)
        if under_drag is not None:
            self.cmd_active("overlay_control.show")

    def update_active_reset(self) -> None:
        if is_modal_open():
            return

        self._update_active_block(None)

    def _ordered_blocks(self) -> list[VideoBlock]:
        return self._ctx.video_blocks.blocks_for_ids(self._app.grid.layout_order())

    def next_active(self) -> None:
        blocks = self._ordered_blocks()
        if not blocks:
            return
        if self.is_no_active_block:
            next_active = blocks[0]
        else:
            next_block_index = (blocks.index(self._block) + 1) % len(blocks)
            next_active = blocks[next_block_index]

        self._update_active_block(next_active)
        self.cmd_active("overlay_control.show")

    def previous_active(self) -> None:
        blocks = self._ordered_blocks()
        if not blocks:
            return
        if self.is_no_active_block:
            next_active = blocks[-1]
        else:
            next_block_index = (blocks.index(self._block) - 1) % len(blocks)
            next_active = blocks[next_block_index]

        self._update_active_block(next_active)
        self.cmd_active("overlay_control.show")

    def forget_closed(self, closed: list[VideoBlock]) -> None:
        """No video is active once the active one has closed, by itself or by a
        reload or a driver change: it's to be deleted, or already is. The one
        left in sight is, if there is only one. With a
        menu or a dialog open too, which leaves the active one as it is
        otherwise: what it did can have closed it."""

        if self._block in closed:
            self._block = None

            # the one video left in sight, as with the pointer off the videos
            alone = self._app.single_mode.video_shown_alone()
            if alone is not None and alone not in closed:
                # unmarked, as with the pointer off it
                self._update_active_block(None)
            else:
                self.active_block_change.emit(None)

    def _update_active_block(self, new_active_block: VideoBlock | None) -> None:
        # with the pointer on no video, or away from the window, the keys
        # still reach the one video in sight, if there is only one; it is
        # not marked as the active one, the pointer not being on it
        is_marked = new_active_block is not None
        if new_active_block is None:
            new_active_block = self._app.single_mode.video_shown_alone()

        old_active_block = self._block
        self._block = new_active_block

        # Asked at every move of the mouse: told only once, its overlay is
        # painted anew each time it is
        new_active = self._block
        if new_active is not None and new_active.is_active is not is_marked:
            new_active.is_active = is_marked

        if self._block != old_active_block:
            if old_active_block is not None:
                old_active_block.is_active = False

            self.active_block_change.emit(self._block)

    def get_video_block_under_mouse(self) -> VideoBlock | None:
        return self.get_video_block_at(QCursor.pos())

    def get_video_block_at(self, global_pos: QPoint) -> VideoBlock | None:
        visible_blocks_under_pos = (
            v
            for v in self._ctx.video_blocks
            if v.isVisible() and v.rect().contains(v.mapFromGlobal(global_pos))
        )

        # the one in front, where Free Tiles has one over another
        found = topmost(visible_blocks_under_pos)
        if found is None and self._app.single_mode.is_on:
            # the big video's place held in the Fixed Strip stands for it
            return self._app.grid.strip_held_video_at(global_pos)
        return found


def stream_qualities(
    block: VideoBlock,
) -> tuple[
    list[tuple[str, str, bool]],
    list[tuple[str, str, bool]],
    list[tuple[str, str, bool]],
]:
    """A stream's qualities as the menu lists them, each (quality, title,
    whether it is the rung on screen): those named by what they are, then
    the video rungs and the audio-only ones, best first.

    One named by what it is stays chosen from one reload to the next, so it
    is listed even where this ladder cannot honour it: a choice left off
    while still in force looks like nothing is chosen at all. Chosen, it
    says the rung it came to, the one place the pane admits which; that
    goes double where it could not be honoured. Where there are no video
    rungs Auto, Best and Audio Only all come to the same one, so only the
    one asked for is listed.

    A dubbed video is the same ladder over again in every language, and
    only one of them is the one being played.
    """

    ladder = block.stream.ladder
    playing = block.stream.quality_playing
    chosen = block.video_params.stream_quality

    # a ladder is stored worst first, and a list of it reads the other way
    video_rungs = [
        (quality, quality, quality == playing)
        for quality in reversed(list(ladder.video_streams))
    ]
    audio_rungs = [
        (quality, quality, quality == playing)
        for quality in reversed(list(ladder.audio_only_streams))
    ]

    wanted = (
        (STREAM_QUALITY_AUTO, translate("Stream Quality", "Auto"), video_rungs),
        (STREAM_QUALITY_BEST, translate("Stream Quality", "Best"), video_rungs),
        (
            STREAM_QUALITY_AUDIO_ONLY,
            translate("Stream Quality", "Audio Only"),
            audio_rungs,
        ),
    )

    standing = []
    for quality, title, rungs in wanted:
        if not (rungs or quality == chosen):
            continue
        if quality == chosen and playing:
            title = f"{title} ({playing})"
        standing.append((quality, title, False))

    return standing, video_rungs, audio_rungs


def _standing_quality_menu_item(quality: str, title: str) -> dict[str, object]:
    """A rung asked for by what it is rather than by name."""

    return {
        "title": title,
        "icon": "empty",
        "func": ("active_block.do", "stream.switch_quality", quality),
        "check_if": ("active_block.has_param", "stream_quality", quality),
        "is_choice": True,
        "show_if": "active_block.is_multistream",
    }


def preferred_audio_title(block: VideoBlock) -> str:
    """Going back to the preference, with what it would give: "Preferred
    (English)"."""

    #: an audio choice: the preferred languages' track, "Preferred (English)"
    title = translate("Video Parameters", "Preferred")

    name = _preferred_audio_name(block)

    return f"{title} ({name})" if name else title


def _preferred_audio_name(block: VideoBlock) -> str | None:
    """What following the preference would give, spelled out.

    A language says it for a video dubbed into several, where the
    whole ladder is reloaded to change it. A file is picked from by
    track, and one language can cover several of those, so there the
    track is named the way the list below names it.
    """

    if len(block.stream.audio_language_options) > 1:
        language = block.stream.preferred_audio_language

        return language_name(language) or language

    track = _preferred_audio_track(block)

    if track is None:
        return None

    name = language_name(track.language) or track.language

    return _join_track_name(name, _track_description(track, name)) or None


def _preferred_audio_track(block: VideoBlock) -> AudioTrack | None:
    """The track the preference settles on, out of the ones a file has.

    A file whose tracks answer to none of the languages asked for is
    left to open with its own choice, and while the preference is what
    is being followed, that choice is the answer it gave.
    """

    track = block.audio.tracks.get(block.audio.preferred_track_id)

    if track is None and isinstance(block.video_params.audio_selection, AudioPreferred):
        track = block.audio.tracks.get(block.audio.track_playing)

    return track


def device_title(device: AudioDevice) -> str:
    return device.name or device.id


def missing_device_title(device: AudioDevice) -> str:
    """A device picked but not plugged in."""

    #: an audio device picked but not plugged in; {} is its name
    return translate("Video Parameters", "{} (not connected)").format(
        device_title(device)
    )


def system_device_title() -> str:
    return translate("Video Parameters", "System Default")


def _audio_device_default_menu_item() -> dict[str, object]:
    """Whichever way out of the machine everything else is using.

    What every video gets unless it was told otherwise, and the row that
    puts one back where it started.
    """

    return {
        "title": system_device_title(),
        "icon": "empty",
        "func": ("active_block.do", "audio.set_device", None),
        "check_if": "active_block.is_audio_device_default",
        "is_choice": True,
        "show_if": "active_block.has_audio",
    }


def _audio_default_menu_item() -> dict[str, object]:
    """The track the video's own file puts forward, nothing asked of VLC.

    The preferred languages do not reach it, which is the whole point of
    having it: a standing preference is not always wanted here.
    """

    return {
        "title": translate("Audio Track", "Default"),
        "icon": "empty",
        "func": ("active_block.do", "audio.apply_default"),
        "check_if": "active_block.is_audio_default",
        "is_choice": True,
        "show_if": "active_block.is_initialized",
    }


def _audio_languages_menu_item() -> dict[str, object]:
    """The preference itself, right under the entry that follows it.

    It stays put whatever is playing: a track picked by hand is not a
    reason to hide what going back to the preference would give, and it
    is the only place the list can be read at all without the settings.
    """

    return {
        "title": "{}: %v".format(translate("Actions", "Languages")),
        "icon": "empty",
        "func": ("active_block.do", "audio.languages_dialog"),
        "value_getter": ("active_block.ask", "audio.get_languages"),
        "show_if": "active_block.is_initialized",
    }


def _subtitles_off_menu_item() -> dict[str, object]:
    """Showing none, which is what every video starts on."""

    return {
        "title": translate("Subtitle Track", "Off"),
        "icon": "empty",
        "func": ("active_block.do", "subtitles.disable"),
        "check_if": "active_block.is_subtitle_disabled",
        "is_choice": True,
        "show_if": "active_block.is_initialized",
    }


def _subtitle_languages_menu_item() -> dict[str, object]:
    """The preference itself, right under the entry that follows it."""

    return {
        "title": "{}: %v".format(translate("Actions", "Languages")),
        "icon": "empty",
        "func": ("active_block.do", "subtitles.languages_dialog"),
        "value_getter": ("active_block.ask", "subtitles.get_languages"),
        "show_if": "active_block.is_initialized",
    }


def _subtitle_encoding_menu_item() -> dict[str, object]:
    """What the subtitle text is read as, under the subtitles themselves.

    Last because it is the row nobody needs: a file written in UTF-8 is
    recognised as such on its own and nothing here touches it, so this is
    only ever reached for by somebody looking at the wrong letters. It
    opens a box rather than a submenu because forty-odd character sets is
    a list to scroll, not a column to walk. ASS and SSA are read by libass
    on its own account and are not affected either way.
    """

    return {
        #: menu item, followed by its value, as "Encoding: UTF-8"
        "title": "{}: %v".format(translate("Actions", "Encoding")),
        "icon": "empty",
        "func": ("active_block.do", "subtitles.encoding_dialog"),
        "value_getter": ("active_block.ask", "subtitles.get_encoding"),
        "show_if": "active_block.is_initialized",
    }


def preferred_subtitle_title(block: VideoBlock) -> str:
    """Going back to the languages asked for, with what it would give:
    "Preferred (English)"."""

    title = translate("Subtitle Track", "Preferred")

    name = _preferred_subtitle_name(block)

    return f"{title} ({name})" if name else title


def _preferred_subtitle_name(block: VideoBlock) -> str | None:
    """What following the preference would give, spelled out.

    Nothing at all is a real answer here, where the sound would fall
    back on whatever it could find: subtitles in a language nobody
    asked for are worse than a bare picture.
    """

    track = block.subtitles.tracks.get(block.subtitles.preferred_track_id)

    if track is None:
        site = preferred_site_subtitle(
            block.video_params.subtitle_languages, block.subtitles.site_offers
        )

        return None if site is None else site_subtitle_title(site)

    name = language_name(track.language) or track.language

    return _join_track_name(name, _track_description(track, name)) or None


def site_subtitle_rows(subtitles: SubtitleControl) -> list[SiteSubtitle]:
    """The site's subtitles a list offers: its own by name, those it wrote
    out of the speech, and the translations most likely wanted."""

    offers = subtitles.site_offers

    own = sorted(
        (offer for offer in offers if offer.kind == SiteSubtitleKind.OWN),
        key=lambda offer: site_language_name(offer).casefold(),
    )
    auto = [offer for offer in offers if offer.kind == SiteSubtitleKind.AUTO]

    return [*own, *auto, *subtitles.quick_translations]


def attached_subtitle_tracks(block: VideoBlock) -> list[tuple[int, str]]:
    """(track id, title) for every track the files handed over brought.

    Most files hold one, and the name they were saved under is the
    whole answer. One holding several is listed once per track, since
    which of them to show is as much a choice as which file: a VobSub
    index off a DVD can carry a dozen languages, and it says which
    each of them is. The site's files are rows of their own.
    """

    subtitles = block.subtitles

    by_track = {
        track_id: file_path
        for track_id, file_path in subtitles.external_tracks.items()
        if file_path not in subtitles.site_files
    }

    tracks_per_file = Counter(by_track.values())
    seen_in_file: Counter[Path] = Counter()

    rows = []

    for track_id, file_path in by_track.items():
        if track_id not in subtitles.tracks:
            continue

        number = None

        # a file with one track in it needs no telling apart from itself
        if tracks_per_file[file_path] > 1:
            seen_in_file[file_path] += 1
            number = seen_in_file[file_path]

        rows.append(
            (
                track_id,
                external_subtitle_title(
                    subtitles.file_name(file_path),
                    subtitles.external_track_name(track_id),
                    number,
                ),
            )
        )

    return rows


def _site_subtitle_menu_item(
    offer: SiteSubtitle, showing: SubtitleSite | None
) -> dict[str, object]:
    """A row for one of the site's subtitles; showing, the one on screen."""

    return {
        "title": site_subtitle_title(offer),
        "icon": "play" if site_choice(offer) == showing else "empty",
        "func": ("active_block.do", "subtitles.show_site", offer.language, offer.kind),
        "check_if": ("active_block.is_subtitle_site", offer.language, offer.kind),
        "is_choice": True,
        "show_if": "active_block.is_initialized",
    }


def site_subtitle_title(offer: SiteSubtitle) -> str:
    name = site_language_name(offer)

    if offer.kind == SiteSubtitleKind.AUTO:
        #: subtitles the site wrote out of the speech; LANGUAGE is its name, as "English"
        return translate("Subtitle Track", "{LANGUAGE} (auto-generated)").format(
            LANGUAGE=name
        )

    if offer.kind == SiteSubtitleKind.TRANSLATED:
        #: those machine translated; LANGUAGE is the name of the one they are in
        return translate("Subtitle Track", "{LANGUAGE} (auto-translated)").format(
            LANGUAGE=name
        )

    return name


def subtitle_track_title(track: SubtitleTrack) -> str:
    """Name a subtitle by its language and by what the container called it.

    Without the codec the sound tracks carry: how many channels a dub has
    is worth knowing before picking it, where one line of text is much
    like another. The codec stands in only where there is nothing else.
    """

    return _track_name(track) or track.codec


def external_subtitle_title(
    label: str, track_name: str | None = None, number: int | None = None
) -> str:
    """Name a subtitle by the file it came in, and by whatever tells it apart.

    The file's own name is the whole answer for the ones holding a single
    track. A file holding several usually says which language each of them
    is; where it does not, their place in it is all there is to go on.
    """

    told_apart = track_name

    if not told_apart and number is not None:
        told_apart = f"#{number}"

    return _join_track_name(label, told_apart)


def external_track_title(
    file_path: Path, track: AudioTrack, number: int | None = None
) -> str:
    """Name a track by the file it came in, and by whatever tells it apart.

    Most files hold one track, and the name they were saved under is the
    whole answer -- the audio inside says nothing about which of several
    dubs it is. One holding several has to say which is which: by language
    or by the name the file gave them where there is one, and by their
    place in the file where there is nothing else to go on.
    """

    told_apart = _track_name(track)

    if not told_apart and number is not None:
        told_apart = f"#{number}"

    return f"{_join_track_name(file_path.name, told_apart)}, {track.codec_info}"


def audio_track_title(track: AudioTrack) -> str:
    """Name a track by its language and by what the container called it.

    libVLC passes on whatever was written into the file, which is a three
    letter code more often than anything a viewer would recognise. Several
    tracks in one language is ordinary -- rival dubs, a commentary, the
    original kept alongside them -- and where that happens the name the
    container gave a track is the only thing telling them apart.
    """

    titled = _track_name(track)

    return f"{titled}, {track.codec_info}" if titled else track.codec_info


def _track_name(track: MediaTrack) -> str:
    """What the track itself has to go by, where it has anything at all."""

    name = language_name(track.language) or track.language

    return _join_track_name(name, _track_description(track, name))


def _join_track_name(name: str | None, described: str | None) -> str:
    """Language first, then what the container called the track."""

    return " \u2014 ".join(part for part in (name, described) if part)


def _track_description(track: MediaTrack, language_name_: str | None) -> str | None:
    """What the container called this track, when that adds anything.

    Plenty of files just repeat the language there, which is already the
    first thing the entry says.
    """

    description = (track.description or "").strip()

    if not description:
        return None

    said_already = {
        value.casefold() for value in (language_name_, track.language) if value
    }

    return None if description.casefold() in said_already else description


def _separated(
    *groups: Sequence[dict[str, object] | str],
) -> list[dict[str, object] | str]:
    """The groups that have anything in them, with a line between them."""

    menu: list[dict[str, object] | str] = []

    for group in groups:
        if not group:
            continue

        if menu:
            menu.append("---")

        menu += group

    return menu


def _quality_adapt_delay_menu_item() -> dict[str, object]:
    """Setting the wait belongs next to the switch that makes it matter."""

    return {
        "title": "{}: %v".format(translate("Actions", "Adapt after")),
        "icon": "empty",
        "func": ("active_block.do", "stream.adapt_delay_dialog"),
        "value_getter": ("active_block.ask", "stream.get_adapt_delay"),
        "show_if": (
            "active_block.has_param",
            "stream_quality",
            STREAM_QUALITY_AUTO,
        ),
    }


def _stream_menu_item(quality: str, is_playing: bool = False) -> dict[str, object]:
    """One rung of the ladder, marked where it is the one on screen.

    Being chosen and being played are not the same thing here, and the
    menu shows them apart: the choice is the row with the background
    behind it, and this is the row it came to. A standing choice names
    no rung, so without this the list has nothing to say about which of
    them answered it.
    """

    return {
        "title": quality,
        "icon": "play" if is_playing else "empty",
        "func": ("active_block.do", "stream.switch_quality", quality),
        "check_if": ("active_block.has_param", "stream_quality", quality),
        "is_choice": True,
        "show_if": "active_block.is_multistream",
    }
