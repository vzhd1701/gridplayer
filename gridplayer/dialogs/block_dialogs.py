"""The windows a video block and its parts open, asked for through the context
(`ctx.dialogs`): dialogs are a layer above them, not theirs to import. So are the
questions asked of one video and of all of them alike."""

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtWidgets import QFileDialog, QWidget

from gridplayer.dialogs.audio_delay import SetAudioDelayDialog
from gridplayer.dialogs.bookmark_rename_dialog import QBookmarkRenameDialog
from gridplayer.dialogs.bookmarks import BookmarksDialog
from gridplayer.dialogs.error_details import ErrorDetailsDialog
from gridplayer.dialogs.input_dialog import (
    QCustomSpinboxInput,
    QCustomSpinboxTimeInput,
    QCustomTextInput,
)
from gridplayer.dialogs.rename_dialog import QVideoRenameDialog
from gridplayer.dialogs.site_translation import PickTranslationDialog
from gridplayer.dialogs.subtitle_delay import SetSubtitleDelayDialog
from gridplayer.dialogs.subtitle_encoding import SetSubtitleEncodingDialog
from gridplayer.dialogs.sync_offset import SetSyncOffsetDialog
from gridplayer.params.static import (
    MAX_LIST_FAIL_WAIT_SEC,
    MAX_PICTURE_TIME_SEC,
    MAX_PLAY_TIME_SEC,
    MAX_RELOAD_MIN,
)
from gridplayer.utils.errors.video_errors import DetailRows, ShownError
from gridplayer.utils.qt import translate
from gridplayer.widgets.messagebox import QCustomMessageBox

if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock


class BlockDialogs:
    """Each over the parent given. What asks gives None on Cancel, never what
    it started at: that would be set as if chosen."""

    # what to ask is the caller's

    def ask_number(
        self,
        parent: QWidget | None,
        title: str,
        value: int,
        at_least: int,
        at_most: int,
        special_text: str | None = None,
    ) -> int | None:
        """special_text: what the least is called, as "Disabled" for 0."""

        return QCustomSpinboxInput.get_int(
            parent=parent,
            title=title,
            special_text=special_text,
            initial_value=value,
            _min=at_least,
            _max=at_most,
        )

    def ask_text(
        self,
        parent: QWidget | None,
        title: str,
        text: str,
        placeholder: str | None = None,
    ) -> str | None:
        return QCustomTextInput.get_text(
            parent=parent, title=title, initial_value=text, placeholder=placeholder
        )

    def ask_files(
        self, parent: QWidget | None, title: str, folder: Path, files_filter: str
    ) -> list[Path] | None:
        file_names, _ = QFileDialog.getOpenFileNames(
            parent, title, str(folder), files_filter
        )

        return [Path(file_name) for file_name in file_names] or None

    def warn(self, parent: QWidget | None, text: str, info: str = "") -> None:
        QCustomMessageBox.warning(parent, "GridPlayer", text, info=info)

    # asked of one video and of all of them

    def ask_timecode(self, parent: QWidget | None) -> int | None:
        """A time to go to, in ms."""

        return QCustomSpinboxTimeInput.get_time_ms_int(
            parent, translate("Dialog - Enter timecode", "Enter timecode", "Header")
        )

    def ask_auto_reload(self, parent: QWidget | None, minutes: int) -> int | None:
        return self.ask_number(
            parent,
            translate(
                "Dialog - Set auto reload timer", "Set auto reload timer", "Header"
            ),
            minutes,
            at_least=0,
            at_most=MAX_RELOAD_MIN,
            special_text=translate("Auto Reload Timer", "Disabled"),
        )

    def ask_fail_wait(self, parent: QWidget | None, seconds: int) -> int | None:
        """How long after a failure the next of the list plays."""

        return self.ask_number(
            parent,
            translate("When Video Fails", "Play next after (sec)"),
            seconds,
            at_least=0,
            at_most=MAX_LIST_FAIL_WAIT_SEC,
            #: value of "Next after" at 0: the next video plays without waiting
            special_text=translate("When Video Fails", "At once"),
        )

    def ask_picture_time(self, parent: QWidget | None, seconds: int) -> int | None:
        return self.ask_number(
            parent,
            translate("Show Pictures For", "Show pictures for (sec)"),
            seconds,
            at_least=0,
            at_most=MAX_PICTURE_TIME_SEC,
            #: value of "Show pictures for" at 0: a picture stays until you move on
            special_text=translate("Show Pictures For", "Keep showing"),
        )

    def ask_play_time(self, parent: QWidget | None, seconds: int) -> int | None:
        return self.ask_number(
            parent,
            translate("Play Time", "Play each video for (sec)"),
            seconds,
            at_least=0,
            at_most=MAX_PLAY_TIME_SEC,
            #: value of "Play each video for" at 0: a video plays to its end
            special_text=translate("Play Time", "Whole video"),
        )

    # one video's own

    def ask_video_name(
        self,
        parent: QWidget | None,
        name: str,
        default_name: str,
        color: tuple[int, int, int],
    ) -> tuple[str, str] | None:
        """The name and the colour, as hex."""

        return QVideoRenameDialog.get_edits(
            parent=parent,
            title=translate("Dialog - Rename video", "Rename video", "Header"),
            orig_title=default_name,
            cur_title=name,
            cur_color=color,
        )

    def ask_bookmark_name(
        self, parent: QWidget | None, name: str, default_name: str, color: str | None
    ) -> tuple[str, str | None] | None:
        """The name, empty for the default one, and the colour, None for the
        bookmarks' own."""

        return QBookmarkRenameDialog.get_edits(
            parent=parent,
            title=translate("Dialog - Rename bookmark", "Rename bookmark", "Header"),
            name=name,
            placeholder=default_name,
            color=color,
        )

    def ask_subtitle_encoding(
        self, parent: QWidget | None, encoding: str
    ) -> str | None:
        return SetSubtitleEncodingDialog.get_encoding(encoding=encoding, parent=parent)

    def ask_translation(
        self,
        parent: QWidget | None,
        languages: Iterable[tuple[str, str]],
        current: str | None,
    ) -> str | None:
        """The tag of a language, of these (tag, name)."""

        return PickTranslationDialog.get_language(
            languages, current=current, parent=parent
        )

    def ask_sync_offset(self, parent: QWidget | None, offset_ms: int) -> int | None:
        return SetSyncOffsetDialog.get_offset_ms(offset_ms, parent=parent)

    # these change the video as they go, Cancel putting it back

    def set_audio_delay(self, parent: QWidget | None, block: "VideoBlock") -> None:
        SetAudioDelayDialog.for_video_block(block, parent=parent).exec()

    def set_subtitle_delay(self, parent: QWidget | None, block: "VideoBlock") -> None:
        SetSubtitleDelayDialog.for_video_block(block, parent=parent).exec()

    def bookmarks_manager(
        self, parent: QWidget | None, block: "VideoBlock", selected: Iterable[int]
    ) -> BookmarksDialog:
        """Made, not shown yet: the video closes it as it closes."""

        return BookmarksDialog(block, selected=selected, parent=parent)

    def show_error_details(
        self,
        parent: QWidget | None,
        error: ShownError,
        rows: DetailRows,
        try_again: Callable[[], None],
    ) -> None:
        dialog = ErrorDetailsDialog(error, rows, parent=parent)
        dialog.try_again.connect(try_again)
        dialog.exec()
        dialog.deleteLater()
