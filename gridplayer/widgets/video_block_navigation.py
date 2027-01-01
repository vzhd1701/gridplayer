"""Where a video block goes from the video it plays: along the list it
plays from, or through the folder of its file; and the list itself as the
cell plays it, its place on it and its List window.

Which list and item the cell is on is the block's to say (see
VideoBlock.media_list and VideoBlock.list_item); this is what is done with
them.
"""

import contextlib
from collections.abc import Generator
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import UUID

from PyQt6 import sip
from PyQt6.QtCore import QTimer

from gridplayer.models.media_list import (
    ItemDetails,
    ListItem,
    ListSource,
    MediaList,
    file_key,
    list_step_action,
    merged_details,
)
from gridplayer.models.video import Video
from gridplayer.models.video_uri import VideoURI
from gridplayer.params.static import (
    FOLDER_KINDS,
    NO_CROP_RATIO,
    OWN_ASPECT_RATIO,
    FolderKinds,
    ListEndAction,
    ListSourceKind,
    MediaKind,
    VideoCrop,
    VideoEndAction,
    VideoInitialState,
)
from gridplayer.utils.errors.list_errors import ReadErrorKind
from gridplayer.utils.errors.video_errors import ShownError, file_error
from gridplayer.utils.media_lists.folder_navigator import (
    FolderNavigator,
    FolderStep,
    StepBy,
)
from gridplayer.utils.media_lists.list_navigator import ListNavigator, ListPlace
from gridplayer.utils.media_lists.next_file import cell_kinds
from gridplayer.utils.qt import count_txt, translate
from gridplayer.utils.url_resolve.static import ResolvedList
from gridplayer.widgets.cell_hold import CellHold
from gridplayer.widgets.cell_phase import CellPhase
from gridplayer.widgets.video_block_guards import (
    VideoBlockPart,
    only_local_file,
    only_navigable,
    while_loading,
)

if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock


# the place, over the video, of one taken off its list while it played
NOT_ON_LIST_TXT = "\u2013"


class NavigationControl(VideoBlockPart):
    def __init__(self, block: "VideoBlock") -> None:
        super().__init__(block)

        # the next, previous or a random file of the folder, to put in this
        # one's place
        self._folder_navigator = FolderNavigator(
            video=lambda: block.video_params if block.has_video else None,
            switch=self.switch_video,
            tell=block.info_change.emit,
            tell_next=self._tell_once_loaded,
            stay=self._stay_on_file,
            hold_end=self._hold_end,
            open_elsewhere=self._files_open_elsewhere,
        )
        # a word to say once the next file is on show, the overlay being
        # hidden while it loads
        self._notice_once_loaded: str | None = None

        # the item of its list the video was put in by, to know it by its
        # key when the list is edited: the same file may be on it more than
        # once; and by its link then, to know when its source gave it a new
        # one
        self.held_item: ListItem | None = None

        # the next, previous or a random item of the list, for a cell that
        # plays one instead of going through its folder
        self._list_navigator = ListNavigator(
            video=lambda: block.video_params if block.has_video else None,
            media_list=lambda: block.media_list,
            item_key=lambda: None if self.held_item is None else self.held_item.key,
            switch=self.play_list_item,
            end_of_list=self._end_list,
            open_elsewhere=self._uris_open_elsewhere,
        )

        # the List window is open on the cell, and plays in it
        self._is_list_window_shown = False

        # its file gone as the playlist opened, waiting for its list to be
        # read again to go on along it from there
        self.is_waiting_for_list_read = False

        # going to another video by itself, not asked to by the viewer: paused
        # meanwhile, it stays so
        self._is_by_itself = False

        # the file deleted, by its key, that the cell goes on from: closed
        # where there is nothing else to go on to
        self._deleted_key = None

        # what the viewer asked for last while the next video was on its way,
        # its folders looked through or the file before it being deleted
        self._asked_meanwhile: VideoInitialState | None = None
        # the next video was asked for by the viewer with the window minimized,
        # by a media key: it plays, unseen
        self._is_asked_while_away = False

        # shared with other cells, the list may change in any of them
        block.ctx.lists.changed.connect(self._list_changed)
        block.ctx.lists.reading_changed.connect(self._on_list_reading)

    def closing(self) -> None:
        """The cell closed: its folders are no longer looked through for it,
        and its lists, shared and kept on, no longer its own to follow. Not on
        a cleanup alone, which leaves a cell that failed open, to go on from
        there."""

        self._folder_navigator.close()

        lists = self._block.ctx.lists

        with contextlib.suppress(TypeError):
            lists.changed.disconnect(self._list_changed)

        with contextlib.suppress(TypeError):
            lists.reading_changed.disconnect(self._on_list_reading)

    def place(self) -> ListPlace | None:
        """Where the video playing is on the cell's list, None where it
        plays none."""

        return self._list_navigator.place()

    def take_notice(self) -> str | None:
        """The word to say now that the next file is on show, once."""

        notice = self._notice_once_loaded
        self._notice_once_loaded = None

        return notice

    def set_list_end_action(self, list_end_action: ListEndAction) -> None:
        """What to do once the list has been played through. Kept for a
        cell with no list too, for when it has one."""

        self._block.video_params.list_end_action = list_end_action

    @property
    def _navigator(self) -> FolderNavigator | ListNavigator:
        """The way to the next video: along the list, for a cell that plays
        one, or through the folder of the file."""

        if self._block.media_list is not None:
            return self._list_navigator

        return self._folder_navigator

    @while_loading
    @only_navigable
    def previous(self, by: StepBy = StepBy.VIEWER) -> None:
        self._step_begins(by)

        # where files come at random, the one before is the one played before
        if self._block.video_params.end_action == VideoEndAction.SHUFFLE_FILE:
            self._navigator.step(FolderStep.BACK, by=by)
        else:
            self._navigator.step(FolderStep.PREVIOUS, by=by)

    @while_loading
    @only_navigable
    def next(self, by: StepBy = StepBy.VIEWER) -> None:
        self._step_begins(by)
        self._go_on(by)

    def _go_on(self, by: StepBy = StepBy.VIEWER) -> None:
        if self._block.video_params.end_action == VideoEndAction.SHUFFLE_FILE:
            self._navigator.step(FolderStep.RANDOM, by=by)
        else:
            self._navigator.step(FolderStep.NEXT, by=by)

    @property
    def has_others(self) -> bool:
        """Whether Previous and Next have anything to go to: another item
        of its list; for a file, its folder, not looked into ahead of time
        (on a network share that may take a while)."""

        if not self._block.has_video:
            return False

        if self._block.media_list is not None:
            return self._block.recovery.can_skip

        return self._block.is_local_file

    @while_loading
    @only_navigable
    def shuffle(self, by: StepBy = StepBy.VIEWER) -> None:
        self._step_begins(by)
        self._navigator.step(FolderStep.RANDOM, by=by)

    def go_on_from_deleted(self) -> None:
        """Its file deleted: the next one in its place, as Next would put
        it there, but paused or stopped if asked to be meanwhile; the cell
        closed where there is none."""

        self._deleted_key = file_key(self._block.video_params.uri)

        if self._block.is_navigable:
            self._go_on()

    def _hold_end(self, by: StepBy) -> bool:
        """Whether the video stays where it is for now, its folders looked
        through for the next one since its end, or its time was up."""

        if by is StepBy.TIME:
            return self._block.rotation.hold_step()

        return self._block.ending.hold_for_questions()

    @property
    def is_next_on_its_way(self) -> bool:
        """Its folders being looked through for it, or the file before it being
        deleted."""

        return self._folder_navigator.is_waiting or self._block.is_file_let_go

    def note_asked(self, state: VideoInitialState) -> None:
        """The viewer asked for the video to play, or be paused or stopped:
        said of the next one too, if it is on its way."""

        if not self.is_next_on_its_way:
            return

        # a pause leaves a stopped one stopped
        if (
            state is VideoInitialState.PAUSED
            and self._asked_meanwhile is VideoInitialState.STOPPED
        ):
            return

        self._asked_meanwhile = state

    def _step_begins(self, by: StepBy) -> None:
        """Another video asked for, to play whatever was asked before; but the
        end of this one come to again is the same step, still on its way."""

        is_viewers = by is StepBy.VIEWER

        if is_viewers or not self._folder_navigator.is_waiting:
            self.forget_asked()
            self._is_asked_while_away = (
                is_viewers and CellHold.AWAY in self._block.holds
            )

    def forget_asked(self) -> None:
        self._asked_meanwhile = None
        self._is_asked_while_away = False

    def _is_going_on_from_deleted(self) -> bool:
        """Whether the cell is still on the file deleted, going on from
        it: another video put in its place some other way meanwhile
        leaves the deleted one behind."""

        if self._deleted_key is None:
            return False

        if file_key(self._block.video_params.uri) != self._deleted_key:
            self._deleted_key = None
            return False

        return True

    def _close_if_deleted(self) -> bool:
        """Whether the cell is closed for having nothing to go on to from
        the file deleted."""

        if not self._is_going_on_from_deleted():
            return False

        self._deleted_key = None

        block = self._block

        def close() -> None:
            # gone meanwhile, with the playlist closed
            if not sip.isdeleted(block):
                # nothing to open again either
                block.close(can_reopen=False)

        QTimer.singleShot(0, close)

        return True

    def cancel_steps(self) -> None:
        """Take no step for the end of the video still on its way: the
        viewer did something else with it meanwhile."""

        self._deleted_key = None
        self._folder_navigator.cancel()
        # its file still being deleted, the next one is to come all the same
        if not self._block.is_file_let_go:
            self.forget_asked()
        self._block.recovery.stop_skip()

    def cancel_time_step(self) -> None:
        """Take no step for the play time still on its way: it was changed."""

        self._folder_navigator.cancel(StepBy.TIME)

    def steps_changed(self) -> None:
        """What the cell goes by to its next video was changed: a step still
        on its way is not taken. A cell with nothing to play till it takes
        one, its file deleted or gone, goes on by what is set now."""

        is_deleted = self._is_going_on_from_deleted()
        asked = self._asked_meanwhile

        self.cancel_steps()

        if is_deleted:
            self._asked_meanwhile = asked
            self.go_on_from_deleted()
        elif self.is_waiting_for_list_read and self._block.phase is CellPhase.WAITING:
            self._block.opening.start()

    def link_was_a_list(self, resolved: ResolvedList) -> None:
        """The link leads to a list of videos rather than to one: the cell
        plays the list from its first video, and an item of a list that is
        one has the list's videos take its place on it.

        After the resolver is done telling: putting a video in the cell's
        place starts the resolver over.
        """

        QTimer.singleShot(0, lambda: self._play_link_as_list(resolved))

    def _play_link_as_list(self, resolved: ResolvedList) -> None:
        if self._block.is_closing or not self._block.has_video:
            return

        media_list = self._block.media_list
        place = self.place()

        if media_list is not None and place is not None and place.is_found:
            index = place.index

            self._block.ctx.lists.put(
                media_list.model_copy(
                    update={
                        "items": media_list.items[:index]
                        + resolved.items
                        + media_list.items[index + 1 :]
                    }
                )
            )

            with self._by_itself():
                self.play_list_item(index)
            return

        url = self._block.video_params.uri

        source = ListSource(kind=ListSourceKind.URL, location=url)

        new_list = self._block.ctx.lists.add(
            MediaList.read_from(
                self._block.video_params.title or resolved.title, resolved.items, source
            )
        )

        self.play_read_list(new_list.id, 0)

    def play_read(self, uri: Path | str) -> None:
        """Play the one file or link that what the cell waited for turned
        out to be: a link to a stream rather than a list, or a folder with
        one video in it."""

        if self._is_waiting_under(uri):
            self._block.opening.start()
            return

        with self._by_itself():
            self.switch_to(uri)

    def play_read_list(self, list_id: UUID, index: int) -> None:
        """Play the list the cell waited for, from the item at that place."""

        self.take_list(list_id, index)

        # several files added in one cell wait under the first of them
        if self.held_item is not None and self._is_waiting_under(self.held_item.uri):
            self._block.opening.start()
            return

        with self._by_itself():
            self.play_list_item(index)

    def _is_waiting_under(self, uri: Path | str) -> bool:
        """What the cell is on already, with nothing opened of it yet."""

        return (
            uri == self._block.video_params.uri
            and self._block.phase is CellPhase.WAITING
        )

    @contextlib.contextmanager
    def _by_itself(self) -> Generator[None]:
        self._is_by_itself = True

        try:
            yield
        finally:
            self._is_by_itself = False

    def _is_paused(self) -> bool:
        """To be paused once it is up, not stopped."""

        return self._block.video_params.playback_state == VideoInitialState.PAUSED

    def _take_play(self, asked: VideoInitialState | None) -> None:
        """What is put in the cell plays, but where it goes there by itself, or
        its list goes on past an item that failed, as it is to be paused; or
        does what was asked as it was on its way."""

        if asked is not None:
            self._block.video_params.playback_state = asked
            return

        is_by_itself = self._is_by_itself or self._block.recovery.is_skipping

        if not (is_by_itself and self._is_paused()):
            self._block.video_params.playback_state = VideoInitialState.PLAYING

    def take_list(self, list_id: UUID, index: int) -> None:
        """Play from a list from now on, the video playing being the item
        at that place on it.

        Its name goes with it onto the list, where a cell playing a list
        keeps the names; and it goes along the list at its end, unless it is
        set to already.
        """

        params = self._block.video_params

        params.list_id = list_id
        params.list_index = index
        params.title = None

        params.end_action = list_step_action(params.end_action)

        media_list = self._block.media_list
        item = None if media_list is None else media_list.items[index]
        self.held_item = item

        self._block.ctx.lists.take_up(list_id)

        # An item that is not the video yet is put in its place next: its
        # place is told then. Looked for now, the video would be looked for
        # all along the list, which a channel list makes a long look.
        if item is None or file_key(item.uri) == file_key(params.uri):
            self._show_list_state()

        self.steps_changed()

    def play_list_item(self, index: int | None, by: StepBy = StepBy.VIEWER) -> None:
        """Put an item of the cell's list in the cell, by its place on it."""

        media_list = self._block.media_list

        if media_list is None:
            return

        # none to play, every one around gone
        if index is None or not 0 <= index < len(media_list.items):
            # its time up, the one playing plays on
            if by is StepBy.TIME:
                return

            if self._close_if_deleted():
                return

            self._block.status.last_error = ShownError(
                title=translate("Lists", "Nothing on the list to play")
            )
            self._block.error()
            return

        item = media_list.items[index]

        self.held_item = item
        self._block.video_params.list_index = index

        # the same file played again stays: its place is told here. Another
        # put in its place tells its own, once it is the video
        if file_key(item.uri) == file_key(self._block.video_params.uri):
            self.show_list_place()

        self.switch_to(item.uri, by=by)

    def show_list_window(self) -> None:
        """The List window on the cell's list, which item of it it plays
        clicked over the video."""

        if self._block.media_list is not None:
            self._block.ctx.commands.list_window_for(self._block)

    @property
    def is_list_window_shown(self) -> bool:
        return self._is_list_window_shown

    def set_list_window_shown(self, is_shown: bool) -> None:
        """The List window open on the cell, beside the player, playing what
        is picked in it here: the overlay stays up while it is, saying so
        under the title, for the cell to be found among the others; unless
        there is to be none."""

        self._is_list_window_shown = is_shown

        self._block.overlay.set_list_window_shown(is_shown)

        if is_shown:
            self._block.overlay_control.hide_timer.stop()

        # up as long as the window is, and gone after the usual while once
        # it is closed
        self._block.overlay_control.show()

    def tell_added_to_list(self, count: int) -> None:
        """Files dropped on the cell put on its list: said under its title
        for a moment, nothing else showing that they were."""

        self._block.overlay_control.show()
        self._block.info_change.emit(
            #: shown on the cell: how many videos were put on the list it plays
            translate("Lists", "Added to the list: {COUNT}").format(
                COUNT=count_txt(count)
            )
        )

    def leave_list(self) -> None:
        """Play the item it is on as a video of its own from now on: Next
        goes through its folder again, as for any file.

        The name the item had on the list stays the cell's. The list stays
        for any other cell playing it, and goes when the playlist is saved
        if none does.
        """

        if not self._block.has_video or self._block.video_params.list_id is None:
            return

        params = self._block.video_params

        item = self._block.list_item

        # and the shapes it said to show it in, as the cell's own
        self._keep_list_shape(params)

        params.title = None if item is None else item.title
        params.list_id = None
        params.list_index = None
        self.held_item = None

        # and what the list said to fetch it with
        if item is not None:
            params.http_headers = item.http_headers

        self._show_list_state()

        self.steps_changed()

    def _keep_list_shape(self, params: Video) -> None:
        """The aspect ratio and the crop shape the list says, where none is
        picked, picked: the picture stays as it is once off the list. Its
        own shape and no crop, picked over the list's, are nothing picked
        without it."""

        aspect_ratio = _kept_off_the_list(
            params.aspect_ratio, OWN_ASPECT_RATIO, self._block.list_aspect_ratio
        )
        crop_ratio = (
            None
            if any(params.crop)
            else _kept_off_the_list(
                params.crop_ratio, NO_CROP_RATIO, self._block.list_crop_ratio
            )
        )
        picked = {}

        if aspect_ratio is not None:
            params.aspect_ratio = aspect_ratio
            picked["aspect_ratio"] = aspect_ratio

        if crop_ratio is not None:
            params.crop_ratio = crop_ratio
            picked.update(crop=VideoCrop(0, 0, 0, 0), crop_ratio=crop_ratio)

        if self._block.has_driver:
            self._block.video_driver.forget_list_ratios(**picked)

    def loaded(self) -> None:
        """How long an item turned out to be, where its list did not say:
        the list says from now on, for its window to show."""

        media_list = self._block.media_list
        item = self._block.list_item

        if media_list is None or item is None:
            return

        if item.duration_ms is not None or self._block.is_live:
            return

        length = self._block.video_driver.length

        if not length or length <= 0:
            return

        self._block.ctx.lists.update_item(
            media_list.id, item.key, duration_ms=int(length)
        )

    def learn_item_details(self, details: ItemDetails | None) -> None:
        """What the site said of the item as it was looked up to be played:
        its list says it from now on, when it was put up to the second
        rather than as near as the list page said it, and its views as
        they are now."""

        media_list = self._block.media_list
        item = self._block.list_item

        if media_list is None or item is None or details is None:
            return

        learned = merged_details(item.details, details)

        if learned != item.details:
            self._block.ctx.lists.update_item(media_list.id, item.key, details=learned)

    def show_list_place(self) -> None:
        """Say over the video which item of its list the cell plays."""

        self._block.list_place_change.emit(self.list_place_txt)
        self._block.overlay.set_can_step(self.has_others)

    @property
    def list_place_txt(self) -> str:
        """Which item of its list the cell plays, "3/12"; empty where it
        plays no list."""

        media_list = self._block.media_list

        if media_list is None:
            return ""

        place = self._list_navigator.place()
        count = len(media_list.items)

        # the video playing taken off the list meanwhile
        if place is None or not place.is_found:
            return f"{NOT_ON_LIST_TXT}/{count}"

        return f"{place.index + 1}/{count}"

    def _end_list(self, list_end_action: ListEndAction) -> None:
        """The list has been played through, and this is what is done."""

        if list_end_action == ListEndAction.PAUSE:
            self._block.ending.pause_at_start()
        elif list_end_action == ListEndAction.STOP:
            self._block.stop_playback()
        elif list_end_action == ListEndAction.CLOSE:
            QTimer.singleShot(0, self._block.close)

    def _list_changed(self, list_id: UUID) -> None:
        """The list edited, in this cell or another one playing from it."""

        if not self._block.has_video or list_id != self._block.video_params.list_id:
            return

        self._follow_new_link()

        media_list = self._block.media_list
        place = self._list_navigator.place()

        if media_list is None or place is None:
            return

        # where it is on the list now, for the playlist to say
        if place.is_found:
            self._block.video_params.list_index = place.index
            self.held_item = media_list.items[place.index]

        self._show_list_state()

    def _show_list_state(self) -> None:
        """Where the cell is on its list, and its name as the item is now
        called: renamed on the list, maybe in another cell."""

        self.show_list_place()

        self._block.refresh_title()

    @property
    def is_list_file_gone(self) -> bool:
        """Whether the cell plays a list and the file it is on is gone."""

        params = self._block.video_params

        if params.list_id is None or not isinstance(params.uri, Path):
            return False

        try:
            return not params.uri.is_file()
        except OSError:
            return True

    def go_on_from_gone_file(self) -> None:
        """The file the cell is on gone, its drive not plugged in: the next
        item there is on its list in its place.

        A linked list still to be read again as the playlist opens is
        waited for, having only the items cells play until then; one that
        could not be read is not gone along, and the cell says the file is
        not there.
        """

        list_id = self._block.video_params.list_id

        if list_id is None:
            return

        if self._block.ctx.lists.is_read_expected(list_id):
            self.is_waiting_for_list_read = True
            self._block.present_waiting()
            return

        if self._block.ctx.lists.is_as_saved(list_id):
            self._block.present_gone_file()
            return

        with self._by_itself():
            self._list_navigator.step(FolderStep.NEXT)

    def _on_list_reading(self, list_id: UUID) -> None:
        """Its list read again as the playlist opened, or not: the cell
        waiting for it goes on."""

        if (
            not self.is_waiting_for_list_read
            or not self._block.has_video
            or list_id != self._block.video_params.list_id
            or self._block.ctx.lists.is_read_expected(list_id)
        ):
            return

        self._block.opening.start()

    def _follow_new_link(self) -> None:
        """Its item read again from the source with a new link, the same
        item still: a channel provider gives out new links each time, a new
        token in each. The stream playing goes on; a reload takes the new
        link, and so does the playlist."""

        held = self.held_item
        media_list = self._block.media_list

        if held is None or media_list is None:
            return

        item = media_list.item_by_key(held.key)

        if item is None or item.uri == held.uri:
            return

        # gone on to another video meanwhile
        if file_key(held.uri) != file_key(self._block.video_params.uri):
            return

        self._block.video_params.uri = item.uri
        self.held_item = item

    def _uris_open_elsewhere(self) -> list[VideoURI]:
        return [
            block.video_params.uri
            for block in self._block.ctx.video_blocks
            if block is not self._block and block.has_video
        ]

    @only_local_file
    def toggle_dir_recursive(self) -> None:
        self.set_dir_recursive(not self._block.video_params.is_dir_recursive)

    def set_dir_recursive(self, is_dir_recursive: bool) -> None:
        """Look for the next, previous or a random file in the subfolders as
        well, or only in the folder of the file playing.

        The subfolders are the ones under the folder of the file playing
        now, and stay so until they are left out again. Kept for a video
        stopped or still loading too, and for a URL, which has no folder
        to go through.
        """

        params = self._block.video_params

        if is_dir_recursive == params.is_dir_recursive:
            return

        params.is_dir_recursive = is_dir_recursive

        if is_dir_recursive and params.is_local_file:
            params.dir_root = Path(params.uri).parent
        else:
            params.dir_root = None

        self.steps_changed()

    def set_folder_kinds(self, kinds: FolderKinds) -> None:
        """Which files of the folder next, previous and random files are.
        Kept for a video stopped or still loading too, and for a URL."""

        self._block.video_params.folder_kinds = kinds

    def toggle_folder_kind(self, kind: MediaKind) -> None:
        """Files of this kind too, or not any more: the same kind as the
        file playing if none is left. Of the same kind, ticked as well as
        the kind playing."""

        params = self._block.video_params

        if params.folder_kinds == FolderKinds.SAME and params.is_local_file:
            kinds = cell_kinds(FolderKinds.SAME, Path(params.uri)) | {kind}
        else:
            kinds = FOLDER_KINDS.get(params.folder_kinds, frozenset()) ^ {kind}

        self.set_folder_kinds(
            next(
                (picked for picked, its in FOLDER_KINDS.items() if its == kinds),
                FolderKinds.SAME,
            )
        )

    def is_folder_kind(self, kind: MediaKind) -> bool:
        """Files of this kind picked, of the same kind or not."""

        return kind in FOLDER_KINDS.get(
            self._block.video_params.folder_kinds, frozenset()
        )

    def _tell_once_loaded(self, notice: str) -> None:
        self._notice_once_loaded = notice

    def _stay_on_file(self, why: str, by: StepBy) -> None:
        """No other file to go to. One deleted, and there again since, is
        opened, nothing else being on its way to the cell."""

        if self._is_going_on_from_deleted() and self._block.phase is CellPhase.WAITING:
            self._tell_once_loaded(why)
            self._block.opening.start()
        # the time would say it again and again
        elif by is not StepBy.TIME:
            self._block.info_change.emit(why)

        self._deleted_key = None
        self.forget_asked()

    def _files_open_elsewhere(self) -> list[Path]:
        return [
            Path(block.video_params.uri)
            for block in self._block.ctx.video_blocks
            if block is not self._block
            and block.has_video
            and block.video_params.is_local_file
        ]

    @only_local_file
    def switch_video(self, new_video: Path | None, by: StepBy = StepBy.VIEWER) -> None:
        # If single file in the dir and was removed, highly unlikely but still
        if new_video is None:
            if by is StepBy.TIME:
                return

            if self._close_if_deleted():
                return

            self._block.status.last_error = file_error(
                ReadErrorKind.MISSING, self._block.video_params.uri
            )
            self._block.error()
            return

        self.switch_to(new_video, asked=self._asked_meanwhile, by=by)

    def switch_to(
        self,
        new_video: Path | str,
        asked: VideoInitialState | None = None,
        by: StepBy = StepBy.VIEWER,
    ) -> None:
        """Put another file or link in the cell's place, the one after
        this one or before it, in the folder or on the list; the cell's
        settings stay as they are, but for what was set to fit the file
        that was here: its loop, its sync offset, its sound's and its
        subtitles' delays and the files added to it.

        asked: to play, or be paused or stopped, as asked while it was on
        its way."""

        is_asked_while_away = self._is_asked_while_away

        self._put_in(new_video, asked, by)

        # once it is in, not for the one before it to be heard
        if is_asked_while_away:
            self._block.let_go(CellHold.AWAY)

    def _put_in(
        self, new_video: Path | str, asked: VideoInitialState | None, by: StepBy
    ) -> None:
        # the file deleted all there was: none other found
        if (
            self._is_going_on_from_deleted()
            and file_key(new_video) == self._deleted_key
        ):
            self._close_if_deleted()
            return

        # along its list too
        if self._is_going_on_from_deleted():
            asked = self._asked_meanwhile
        # picked by the viewer, to play whatever was asked before
        elif asked is None:
            self.forget_asked()

        if new_video == self._block.video_params.uri:
            # the only one there is plays on, rather than from its start
            if by is StepBy.TIME:
                return

            if self._block.is_video_initialized:
                self._block.seek.to_loop_start()
                return

            if self._block.is_error:
                # its list has nothing else: tried again by itself, it could
                # be for ever
                if self._block.recovery.is_skipping:
                    return

                # tried again, from its start as another would be played
                self._block.video_params.current_position = 0
                self._block.video_params.playback_state = (
                    VideoInitialState.PLAYING if asked is None else asked
                )
                self._block.reload()
                return

            # one loading already plays once it is up
            self._block.set_own_pause(asked is VideoInitialState.PAUSED)
            return

        self._block.bookmarker.close_manager()

        self.cancel_steps()

        self._block.loop.reset()
        self._block.sync.forget_offset()
        self._block.video_params.current_position = self._block.rotation.swap_position(
            new_video
        )
        self._forget_files_of_previous_video()
        # set to fit that file, and the files added to it, gone with it:
        # kept, the next one would be out of step with nothing to say so
        self._block.video_params.audio_delay_ms = 0
        self._block.video_params.subtitle_delay_ms = 0
        # its bookmarks, if it has any, come with the file: see bookmarks
        self._block.video_params.uri = new_video
        self._take_play(asked)
        self._block.forget_title()

        self._block.set_video(self._block.video_params)

    def _forget_files_of_previous_video(self) -> None:
        """Leave the audio and subtitle files picked for the video that was
        here behind with it.

        They were picked for that one; files of the next one's own are found
        again where they are looked for by themselves.
        """

        self._block.audio.drop_external()
        self._block.subtitles.drop_external()


def _kept_off_the_list(picked: str, over_list: str, listed: str) -> str | None:
    """What a shape picked becomes once off the list: the list's, where
    none was picked; nothing, where the list's was picked against; None to
    stay as it is."""

    if picked == over_list:
        return ""

    if not picked and listed:
        return listed

    return None
