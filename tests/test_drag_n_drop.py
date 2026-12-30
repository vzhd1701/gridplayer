from pathlib import Path
from types import SimpleNamespace

import pytest
from PyQt6 import sip
from PyQt6.QtCore import QEvent, QMimeData, QPoint, QPointF, Qt, QUrl
from PyQt6.QtGui import QDragMoveEvent, QDropEvent, QKeyEvent, QMouseEvent
from PyQt6.QtWidgets import QApplication, QDialog, QLineEdit, QWidget

from gridplayer.models.media_list import ListSource, MediaList
from gridplayer.models.video import Video, VideoBlockMime
from gridplayer.params.static import DropAction, ListSourceKind
from gridplayer.player.managers.drag_n_drop import DragNDropManager
from gridplayer.settings import Settings
from gridplayer.utils.drag_n_drop import drop_is_replace
from gridplayer.utils.drop_zone import DropIndicator, DropZone
from gridplayer.utils.media_lists.files import LIST_MIME, VIDEO_MIME
from gridplayer.widgets.empty_cell import EmptyCell
from tests.support.files import touch
from tests.support.managers import app_of
from tests.support.pointer import FakeCursor
from tests.support.qt import wait_until


def _mouse_move():
    return QMouseEvent(
        QEvent.Type.MouseMove,
        QPointF(1, 1),
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )


def _key_press(key, modifiers=Qt.KeyboardModifier.NoModifier):
    return QKeyEvent(QEvent.Type.KeyPress, key, modifiers)


def test_drop_is_replace_insert_default_shift():
    action = DropAction.INSERT
    modifier = Qt.KeyboardModifier.ShiftModifier
    assert drop_is_replace(Qt.KeyboardModifier.NoModifier, action, modifier) is False
    assert drop_is_replace(Qt.KeyboardModifier.ShiftModifier, action, modifier) is True
    assert (
        drop_is_replace(Qt.KeyboardModifier.ControlModifier, action, modifier) is False
    )
    assert (
        drop_is_replace(
            Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.ControlModifier,
            action,
            modifier,
        )
        is True
    )


def test_drop_is_replace_insert_ctrl_or_alt():
    action = DropAction.INSERT
    assert (
        drop_is_replace(
            Qt.KeyboardModifier.ControlModifier,
            action,
            Qt.KeyboardModifier.ControlModifier,
        )
        is True
    )
    assert (
        drop_is_replace(
            Qt.KeyboardModifier.ShiftModifier,
            action,
            Qt.KeyboardModifier.ControlModifier,
        )
        is False
    )
    assert (
        drop_is_replace(
            Qt.KeyboardModifier.AltModifier, action, Qt.KeyboardModifier.AltModifier
        )
        is True
    )
    assert (
        drop_is_replace(
            Qt.KeyboardModifier.ShiftModifier, action, Qt.KeyboardModifier.AltModifier
        )
        is False
    )


def test_drop_is_replace_replace_default_inverts_modifier():
    action = DropAction.REPLACE
    modifier = Qt.KeyboardModifier.ShiftModifier
    assert drop_is_replace(Qt.KeyboardModifier.NoModifier, action, modifier) is True
    assert drop_is_replace(Qt.KeyboardModifier.ShiftModifier, action, modifier) is False


def test_drop_is_replace_none_ignores_keys():
    assert (
        drop_is_replace(Qt.KeyboardModifier.ShiftModifier, DropAction.INSERT, None)
        is False
    )
    assert (
        drop_is_replace(Qt.KeyboardModifier.NoModifier, DropAction.REPLACE, None)
        is True
    )
    assert (
        drop_is_replace(Qt.KeyboardModifier.ControlModifier, DropAction.REPLACE, None)
        is True
    )


class _Ctx:
    def __init__(self):
        self.is_drag_ui = False


def _make_manager():
    parent = QWidget()
    app = app_of(
        grid={
            "get_cell_at": lambda *_a, **_k: None,
            "grid_drop_mode": lambda: None,
        },
        window_state={"activate_window": lambda: None},
        active_block={
            "block": None,
            "get_video_block_under_mouse": lambda: object(),
        },
        single_mode={"is_on": False},
        pan={"is_pan_press": lambda _event: False},
        free_tiles={"is_tile_pressed": lambda: False},
        recent_list={"add_recent_videos": lambda _videos: None},
        add_videos={"add_media": lambda *_args, **_kwargs: None},
    )
    manager = DragNDropManager(context=_Ctx(), app=app, parent=parent)
    # as the video blocks' manager does
    manager.set_drag_ui.connect(
        lambda is_on: setattr(manager._ctx, "is_drag_ui", is_on)
    )
    return manager, parent


@pytest.fixture
def pointer(mocker):
    """Where the pointer is, by its `at`."""

    mocker.patch.object(FakeCursor, "at", QPoint(0, 0))
    mocker.patch("gridplayer.player.managers.drag_n_drop.QCursor", FakeCursor)
    return FakeCursor


def _left_press():
    return QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(10, 20),
        QPointF(510, 520),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.ControlModifier,
    )


def _left_move(local, screen):
    return QMouseEvent(
        QEvent.Type.MouseMove,
        QPointF(*local),
        QPointF(*screen),
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )


def _drop(mime, at):
    """The mime data is to be kept by Python: the event only points to it."""

    return QDropEvent(
        QPointF(at),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )


def test_a_left_press_is_the_start_of_moving_the_video():
    manager, _parent = _make_manager()

    manager.mousePressEvent(_left_press())

    assert manager._drag_start_position == QPoint(510, 520)


def test_a_drag_starts_once_the_pointer_has_gone_far_enough_on_the_screen(mocker):
    """A press seen at the cell, a move seen at the window: each where it
    is in its own, but the pointer gone 4 pixels."""

    manager, _parent = _make_manager()
    manager._app.active_block.block = object()
    mocker.patch(
        "gridplayer.player.managers.drag_n_drop.QApplication.startDragDistance",
        return_value=10,
    )
    manager.mousePressEvent(_left_press())

    assert not manager._is_drag_started(_left_move((214, 320), (514, 520)))
    assert manager._is_drag_started(_left_move((225, 320), (525, 520)))


def test_a_press_on_a_free_tile_is_no_drag_of_the_video():
    manager, _parent = _make_manager()
    manager._app.active_block.block = object()
    manager._app.free_tiles.is_tile_pressed = lambda: True
    manager.mousePressEvent(_left_press())

    assert not manager._is_drag_started(_left_move((60, 20), (560, 520)))


def test_a_press_that_drags_the_picture_moves_no_video():
    """A drag the picture is moved about with: see PanManager."""

    manager, _parent = _make_manager()
    manager._app.pan.is_pan_press = lambda _event: True

    manager.mousePressEvent(_left_press())

    assert manager._drag_start_position is None


class _Cell(QWidget):
    """A cell 300 wide and 100 high, what it was marked with in `shown`."""

    def __init__(self, media_list=None, video_id="it"):
        super().__init__()

        self.resize(300, 100)
        self.media_list = media_list
        self.drag_data = VideoBlockMime(id=video_id, video=Video(uri="http://a/b.mp4"))
        self.shown = []

    def set_drop_indicator(self, indicator):
        self.shown.append(indicator)

    def at(self, zone):
        """Where in it a drop is for this zone, in a grid of rows."""

        third = {DropZone.BEFORE: 0, DropZone.CENTER: 1, DropZone.AFTER: 2}[zone]
        return QPoint(50 + third * 100, 50)


@pytest.fixture
def linux_drag(mocker, delete_after):
    """A cell pressed and dragged on Linux, where a drag of Qt's own freezes
    the modifiers: `drag()` it, and what came of it. Qt's own would hold the
    test up till the mouse is let go."""

    mocker.patch("gridplayer.player.managers.drag_n_drop.env.IS_LINUX", True)
    qdrag = mocker.patch("gridplayer.player.managers.drag_n_drop.QDrag")
    manager, _parent = _make_manager()
    cell = manager._app.active_block.block = delete_after(_Cell())
    drag_ui = []
    manager.set_drag_ui.connect(drag_ui.append)

    def drag():
        manager.mousePressEvent(_left_press())
        return manager.mouseMoveEvent(_left_move((60, 20), (560, 520)))

    yield SimpleNamespace(
        manager=manager, drag=drag, qdrag=qdrag, cell=cell, drag_ui=drag_ui
    )

    # the pointer as it was, should the drag be still going
    manager.keyPressEvent(_key_press(Qt.Key.Key_Escape))


def test_linux_uses_fake_drag_by_default(linux_drag):
    assert linux_drag.drag() is True

    assert QApplication.overrideCursor().shape() == Qt.CursorShape.ClosedHandCursor
    assert linux_drag.drag_ui == [True]
    assert linux_drag.cell.shown == [DropIndicator.SOURCE]
    linux_drag.qdrag.assert_not_called()


def test_linux_force_native_drag_uses_qdrag(linux_drag):
    Settings().set("internal/force_native_drag_events", True)

    linux_drag.drag()

    linux_drag.qdrag.return_value.exec.assert_called_once()
    assert QApplication.overrideCursor() is None
    # held up by it till it was let go
    assert linux_drag.drag_ui == [True, False]


def test_fake_drag_mouse_move_does_not_use_event_keyboard_modifiers(mocker):
    """A mouse event has modifiers(), not keyboardModifiers(): that used to crash."""
    manager, _parent = _make_manager()
    manager._is_fake_drag_active = True
    manager._ctx.is_drag_ui = True
    mocker.patch.object(
        QApplication,
        "queryKeyboardModifiers",
        return_value=Qt.KeyboardModifier.ShiftModifier,
    )

    assert manager.mouseMoveEvent(_mouse_move()) is True


def test_fake_drag_key_press_shift_does_not_use_event_keyboard_modifiers(mocker):
    manager, _parent = _make_manager()
    manager._is_fake_drag_active = True
    manager._ctx.is_drag_ui = True
    mocker.patch.object(
        QApplication,
        "queryKeyboardModifiers",
        return_value=Qt.KeyboardModifier.ShiftModifier,
    )

    assert (
        manager.keyPressEvent(
            _key_press(Qt.Key.Key_Shift, Qt.KeyboardModifier.ShiftModifier)
        )
        is True
    )


def test_is_replace_reads_os_keyboard_state(mocker):
    manager, _parent = _make_manager()
    mocker.patch.object(
        QApplication,
        "queryKeyboardModifiers",
        return_value=Qt.KeyboardModifier.NoModifier,
    )
    assert manager._is_replace(True) is False
    mocker.patch.object(
        QApplication,
        "queryKeyboardModifiers",
        return_value=Qt.KeyboardModifier.ShiftModifier,
    )
    assert manager._is_replace(True) is True


def test_is_replace_uses_dnd_move_action_as_shift(mocker):
    manager, _parent = _make_manager()
    mocker.patch.object(
        QApplication,
        "queryKeyboardModifiers",
        return_value=Qt.KeyboardModifier.NoModifier,
    )
    event = SimpleNamespace(
        modifiers=lambda: Qt.KeyboardModifier.NoModifier,
        proposedAction=lambda: Qt.DropAction.MoveAction,
        possibleActions=lambda: Qt.DropAction.CopyAction | Qt.DropAction.MoveAction,
        mimeData=lambda: SimpleNamespace(
            hasFormat=lambda fmt: fmt == "text/uri-list",
            hasUrls=lambda: True,
        ),
    )
    assert manager._is_replace(False, event) is True


def test_is_replace_uses_event_modifiers_when_query_empty(mocker):
    manager, _parent = _make_manager()
    mocker.patch.object(
        QApplication,
        "queryKeyboardModifiers",
        return_value=Qt.KeyboardModifier.NoModifier,
    )
    event = SimpleNamespace(modifiers=lambda: Qt.KeyboardModifier.ShiftModifier)
    assert manager._is_replace(True, event) is True
    assert manager._is_replace(True) is False


def test_is_replace_internal_and_external_use_separate_defaults(mocker):
    manager, _parent = _make_manager()
    Settings().set("playlist/drop_action_internal", DropAction.REPLACE)
    Settings().set("playlist/drop_action_external", DropAction.INSERT)
    mocker.patch.object(
        QApplication,
        "queryKeyboardModifiers",
        return_value=Qt.KeyboardModifier.NoModifier,
    )
    assert manager._is_replace(True) is True
    assert manager._is_replace(False) is False


def _file_drag_event():
    return SimpleNamespace(
        mimeData=lambda: SimpleNamespace(
            hasFormat=lambda fmt: fmt == "text/uri-list",
            hasUrls=lambda: True,
            urls=lambda: [
                SimpleNamespace(
                    isLocalFile=lambda: False,
                    url=lambda: "http://example.com/video.mp4",
                )
            ],
            hasText=lambda: False,
            formats=lambda: ["text/uri-list"],
        ),
        acceptProposedAction=lambda: None,
        position=lambda: QPointF(1, 1),
        modifiers=lambda: Qt.KeyboardModifier.NoModifier,
        proposedAction=lambda: Qt.DropAction.CopyAction,
        possibleActions=lambda: Qt.DropAction.CopyAction,
    )


def test_drag_leave_ends_drag_ui_after_event_loop(pointer):
    manager, parent = _make_manager()
    manager._ctx.is_drag_ui = True
    pointer.at = parent.mapToGlobal(parent.rect().bottomRight()) + QPoint(5, 5)
    ended = []
    manager.set_drag_ui.connect(ended.append)

    manager.dragLeaveEvent(QEvent(QEvent.Type.DragLeave))

    assert ended == []
    assert manager._drag_leave_timer.isActive()

    # at once everywhere but Linux, where X11 is given a grace period
    wait_until(lambda: ended, timeout=2)

    assert ended == [False]
    assert not manager._drag_leave_timer.isActive()


def test_drag_leave_while_over_player_keeps_drag_ui(mocker, pointer):
    # on Linux, where it is during a drag isn't known
    mocker.patch("gridplayer.player.managers.drag_n_drop.env.IS_LINUX", False)
    manager, parent = _make_manager()
    manager._ctx.is_drag_ui = True
    pointer.at = parent.mapToGlobal(parent.rect().center())
    ended = []
    manager.set_drag_ui.connect(ended.append)

    manager.dragLeaveEvent(QEvent(QEvent.Type.DragLeave))
    wait_until(lambda: not manager._drag_leave_timer.isActive())

    assert ended == []


def test_drag_enter_after_leave_keeps_drag_ui():
    manager, parent = _make_manager()
    manager._ctx.is_drag_ui = True
    ended = []
    manager.set_drag_ui.connect(ended.append)

    manager.dragLeaveEvent(QEvent(QEvent.Type.DragLeave))
    assert manager._drag_leave_timer.isActive()

    assert manager.dragEnterEvent(_file_drag_event(), parent) is True
    assert not manager._drag_leave_timer.isActive()

    QApplication.processEvents()

    assert ended == []


def test_fake_drag_leave_does_not_end_drag_ui(pointer):
    manager, parent = _make_manager()
    manager._ctx.is_drag_ui = True
    manager._is_fake_drag_active = True
    pointer.at = parent.mapToGlobal(parent.rect().bottomRight()) + QPoint(5, 5)
    ended = []
    manager.set_drag_ui.connect(ended.append)

    manager.dragLeaveEvent(QEvent(QEvent.Type.DragLeave))
    QApplication.processEvents()

    assert ended == []
    assert not manager._drag_leave_timer.isActive()


def test_fake_drag_released_moves_the_cell_it_started_on():
    """Linux drags a cell without QDrag: let go, it is put where it was
    over, the way a QDrag drop puts it."""

    manager, _parent = _make_manager()
    source, target = (
        SimpleNamespace(set_drop_indicator=lambda _indicator: None) for _ in range(2)
    )
    dropped = []
    manager._app.grid.cmd_layout_drop = lambda *args: dropped.append(args)
    manager._is_fake_drag_active = True
    manager._source_block = source
    manager._drop_block = target
    manager._drop_zone = DropZone.BEFORE
    manager._drop_is_replace = True

    manager.mouseReleaseEvent(
        QMouseEvent(
            QEvent.Type.MouseButtonRelease,
            QPointF(1, 1),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
    )

    assert dropped == [([], source, target, DropZone.BEFORE, True)]
    assert not manager._is_fake_drag_active


class TestADropFromAnotherInstance:
    """A cell dragged over from another window comes with its bookmarks,
    kept by the playlist apart from the video."""

    def _drop(self, tmp_path, is_taken, media_list=None, lists=None):
        from gridplayer.models.bookmark import Bookmark
        from gridplayer.player.managers.bookmarks import BookmarksRegistry
        from gridplayer.player.managers.lists import MediaListsRegistry

        (tmp_path / "movie.mkv").touch()
        video = Video(
            uri=tmp_path / "movie.mkv",
            list_id=None if media_list is None else media_list.id,
        )
        bookmarks = (Bookmark(time_ms=30000, name="Goal"),)
        placed = {}

        ctx = _Ctx()
        ctx.bookmarks = BookmarksRegistry()
        ctx.lists = lists if lists is not None else MediaListsRegistry()
        ctx.video_blocks = SimpleNamespace(
            by_id=lambda _id: None,
            by_video_id=lambda _id: placed.get(str(_id)),
        )

        def layout_drop(videos, *_args):
            if is_taken:
                placed[str(videos[0].id)] = object()

        # the parent kept alive while it drops
        manager, _parent = _make_manager()
        manager._ctx = ctx
        manager._app.grid.cmd_layout_drop = layout_drop

        # as it comes over: in text, from another process, its list apart
        mime_data = QMimeData()
        mime_data.setData(
            VIDEO_MIME,
            VideoBlockMime(id="other", video=video, bookmarks=bookmarks)
            .model_dump_json()
            .encode(),
        )
        if media_list is not None:
            mime_data.setData(LIST_MIME, media_list.model_dump_json().encode())

        dropped, dropped_list = manager._dropped_video(mime_data)
        manager._drop_video_block(dropped, dropped_list, None, None, False)

        self.ctx = ctx
        self.dropped = dropped

        return ctx.bookmarks, dropped.video, bookmarks

    def test_its_bookmarks_come_with_it(self, tmp_path):
        registry, video, bookmarks = self._drop(tmp_path, is_taken=True)

        assert registry.get(video.uri, video.id) == bookmarks

    def test_turned_away_by_a_full_grid_it_leaves_none(self, tmp_path):
        registry, _video, _bookmarks = self._drop(tmp_path, is_taken=False)

        assert registry.entries() == []

    def test_its_file_is_a_file_here_too(self, tmp_path):
        _registry, video, _bookmarks = self._drop(tmp_path, is_taken=True)

        assert video.uri == tmp_path / "movie.mkv"
        assert video.is_local_file

    def test_the_list_it_plays_from_comes_with_it(self, tmp_path):
        from gridplayer.models.media_list import ListItem, MediaList

        media_list = MediaList(
            name="Channels", items=[ListItem(uri=tmp_path / "movie.mkv")]
        )

        _registry, video, _bookmarks = self._drop(
            tmp_path, is_taken=True, media_list=media_list
        )

        here = self.ctx.lists.get(video.list_id)
        assert here.name == "Channels"
        assert here.items[0].uri == tmp_path / "movie.mkv"

    def test_under_an_id_of_its_own_where_it_is_taken(self, tmp_path):
        from gridplayer.models.media_list import ListItem, MediaList
        from gridplayer.player.managers.lists import MediaListsRegistry

        lists = MediaListsRegistry()
        mine = lists.add(MediaList(name="Mine"))
        theirs = MediaList(id=mine.id, name="Theirs", items=[ListItem(uri="x://y")])

        _registry, video, _bookmarks = self._drop(
            tmp_path, is_taken=True, media_list=theirs, lists=lists
        )

        assert video.list_id != mine.id
        assert lists.get(mine.id).name == "Mine"
        assert lists.get(video.list_id).name == "Theirs"

    def test_a_list_read_from_a_file_or_a_folder_comes_too(self, tmp_path):
        from gridplayer.models.media_list import ListItem, ListSource, MediaList
        from gridplayer.params.static import ListSourceKind

        media_list = MediaList(
            name="Channels",
            items=[ListItem(uri=tmp_path / "movie.mkv"), ListItem(uri="http://tv/1")],
            source=ListSource(kind=ListSourceKind.FOLDER, location=tmp_path),
            removed=(tmp_path / "gone.mkv", "http://tv/2"),
        )

        _registry, video, _bookmarks = self._drop(
            tmp_path, is_taken=True, media_list=media_list
        )

        here = self.ctx.lists.get(video.list_id)
        assert here.source.location == tmp_path
        assert here.removed == (tmp_path / "gone.mkv", "http://tv/2")
        assert [item.uri for item in here.items] == [
            tmp_path / "movie.mkv",
            "http://tv/1",
        ]

    def test_turned_away_its_list_is_not_kept(self, tmp_path):
        from gridplayer.models.media_list import MediaList

        self._drop(tmp_path, is_taken=False, media_list=MediaList(name="Channels"))

        assert self.ctx.lists.lists() == []


class TestAWindowOverThePlayer:
    """The List window, open beside the player and over a video: its mouse
    and its drops are its own."""

    @pytest.fixture
    def manager(self):
        manager, self.player = _make_manager()
        self.activated = []
        manager._app.window_state.activate_window = lambda: self.activated.append(True)
        self.window = QDialog(self.player)
        return manager

    def test_a_press_there_moves_no_video_and_keeps_its_focus(self, manager):
        field = QLineEdit(self.window)

        assert manager.eventFilter(field, _left_press()) is False

        assert manager._drag_start_position is None
        assert self.activated == []

    def test_seen_at_its_window_first_too(self, manager):
        self.window.winId()

        manager.eventFilter(self.window.windowHandle(), _left_press())

        assert manager._drag_start_position is None
        assert self.activated == []

    def test_what_is_dropped_there_is_its_own(self, manager, mocker):
        add_media = manager._app.add_videos.add_media = mocker.Mock()
        data = QMimeData()
        data.setText("http://tv/1")
        drop = _drop(data, QPoint(5, 5))

        assert manager.eventFilter(QWidget(self.window), drop) is False
        QApplication.processEvents()

        add_media.assert_not_called()
        assert not drop.isAccepted()

    def test_the_player_s_own_still_moves_the_video(self, manager):
        manager.eventFilter(QWidget(self.player), _left_press())

        assert manager._drag_start_position == QPoint(510, 520)
        assert self.activated == [True]

    def test_a_drag_gone_on_to_it_is_off_the_player(self, manager, mocker, pointer):
        mocker.patch("gridplayer.player.managers.drag_n_drop.env.IS_LINUX", False)
        self.player.setGeometry(0, 0, 4000, 4000)
        pointer.at = QPoint(500, 500)
        assert manager._is_pointer_over_player() is True

        mocker.patch.object(QApplication, "topLevelAt", return_value=self.window)

        assert manager._is_pointer_over_player() is False


def _files(*files):
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(file)) for file in files])
    return mime


def _cell_mime(cell):
    """A cell dragged, as another player gets it: in text."""

    mime = QMimeData()
    mime.setData(VIDEO_MIME, cell.drag_data.model_dump_json().encode())
    return mime


class TestTheMarkOverACellPlayingAList:
    @pytest.fixture
    def files(self, tmp_path):
        return _files(*touch(tmp_path, "a.mp4", "b.mp4"))

    @pytest.fixture
    def shown(self, delete_after):
        def _shown(media_list, zone, mime, dragged=None):
            manager, _parent = _make_manager()
            cell = delete_after(_Cell(media_list))
            manager._app.grid.get_cell_at = lambda _pos: cell
            manager._ctx.video_blocks = SimpleNamespace(by_id={"here": dragged}.get)

            # kept by Python: the event only points to it
            event = QDragMoveEvent(
                cell.at(zone),
                Qt.DropAction.CopyAction,
                mime,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )
            manager.dragMoveEvent(event, cell)

            return cell.shown[-1]

        return _shown

    def test_files_in_its_middle_go_on_its_list(self, shown, files):
        assert shown(MediaList(), DropZone.CENTER, files) == (DropIndicator.ADD_TO_LIST)

    def test_at_its_edge_in_a_cell_of_their_own(self, shown, files):
        assert shown(MediaList(), DropZone.AFTER, files) == DropIndicator.ARROW_RIGHT

    def test_to_replace_its_video(self, shown, files):
        Settings().set("playlist/drop_action_external", DropAction.REPLACE)

        assert shown(MediaList(), DropZone.CENTER, files) == DropIndicator.REPLACE

    def test_not_for_a_linked_list(self, shown, files):
        linked = MediaList(
            source=ListSource(kind=ListSourceKind.URL, location="http://tv/l"),
            is_linked=True,
        )

        assert shown(linked, DropZone.CENTER, files) == DropIndicator.DOT

    def test_not_for_a_cell_from_another_player(self, shown, delete_after):
        theirs = _cell_mime(delete_after(_Cell(video_id="there")))

        assert shown(MediaList(), DropZone.CENTER, theirs) == DropIndicator.DOT

    def test_not_for_a_cell_of_this_one(self, shown, delete_after):
        ours = delete_after(_Cell(video_id="here"))

        assert (
            shown(MediaList(), DropZone.CENTER, _cell_mime(ours), dragged=ours)
            == DropIndicator.SWAP
        )


class TestLetGoOf:
    """What a drop gives, once Qt is done with it."""

    @pytest.fixture
    def manager(self, mocker, delete_after):
        manager, manager.window = _make_manager()
        manager._ctx.is_drag_ui = True
        manager._ctx.video_blocks = SimpleNamespace(by_id={}.get)
        manager.cell = delete_after(_Cell())
        manager._app.grid.get_cell_at = lambda _pos: manager.cell
        manager._app.add_videos.add_media = mocker.Mock()
        manager._app.grid.cmd_layout_drop = mocker.Mock()
        manager.hidden = []
        manager.set_drag_ui.connect(manager.hidden.append)
        return manager

    def _drop(self, manager, mime):
        event = _drop(mime, manager.cell.at(DropZone.BEFORE))
        event.ignore()

        assert manager.dropEvent(event, manager.cell)

        # Qt is told before anything is done, which may take long
        assert event.isAccepted()
        assert manager.hidden == []
        wait_until(lambda: manager.hidden == [False])

    def test_files_go_where_they_were_over(self, manager, tmp_path):
        videos = touch(tmp_path, "a.mp4", "b.mp4")

        self._drop(manager, _files(*videos))

        (files,) = manager._app.add_videos.add_media.call_args.args
        assert [Path(file) for file in files] == videos
        assert manager._app.add_videos.add_media.call_args.kwargs == {
            "drop": (manager.cell, DropZone.BEFORE, False)
        }

    def test_a_playlist_is_opened(self, manager, tmp_path):
        opened = []
        manager.playlist_dropped.connect(opened.append)
        (playlist,) = touch(tmp_path, "list.gpls")

        self._drop(manager, _files(playlist))

        assert opened == [playlist]
        manager._app.add_videos.add_media.assert_not_called()

    def test_a_cell_of_this_player_is_moved(self, manager, delete_after):
        block = delete_after(_Cell())
        manager._ctx.video_blocks.by_id = {"it": block}.get

        self._drop(manager, _cell_mime(block))

        manager._app.grid.cmd_layout_drop.assert_called_once_with(
            [], block, manager.cell, DropZone.BEFORE, False
        )

    def test_a_cell_of_this_player_closed_meanwhile_is_not_opened_again(
        self, manager, delete_after
    ):
        block = delete_after(_Cell())
        block.media_list = None
        mime = manager._make_qdrag(block).mimeData()

        self._drop(manager, mime)

        manager._app.grid.cmd_layout_drop.assert_not_called()


class TestACellClosedInADrag:
    """By itself, its video over: it's deleted, and nothing may touch it."""

    def test_the_one_under_the_pointer_is_forgotten(self, delete_after):
        manager, _parent = _make_manager()
        manager._ctx.is_drag_ui = True
        closed, other = delete_after(_Cell()), delete_after(_Cell())
        manager._set_hover(closed, DropZone.BEFORE, False, False, False)
        marks = list(closed.shown)

        closed.is_closing = True
        manager._set_hover(other, DropZone.BEFORE, False, False, False)

        assert closed.shown == marks
        assert other.shown == [DropIndicator.ARROW_LEFT]

    def test_an_empty_one_under_the_pointer_made_anew(self, delete_after):
        """As the grid is, a cell in it closed."""

        manager, _parent = _make_manager()
        empty, other = EmptyCell(parent=None), delete_after(_Cell())
        manager._set_hover(empty, DropZone.CENTER, False, False, False)

        sip.delete(empty)
        manager._set_hover(other, DropZone.BEFORE, False, False, False)

        assert other.shown == [DropIndicator.ARROW_LEFT]

    def test_the_one_dragged_ends_a_drag_of_ours(self, linux_drag):
        linux_drag.drag()

        linux_drag.manager.forget_closed([linux_drag.cell])

        assert QApplication.overrideCursor() is None
        assert linux_drag.drag_ui == [True, False]
        assert linux_drag.cell.shown == [DropIndicator.SOURCE]
        # let go of over another video, it is no click on it
        release = QMouseEvent(
            QEvent.Type.MouseButtonRelease,
            QPointF(1, 1),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        assert linux_drag.manager.handle_fake_drag_click(release)

    def test_the_one_dragged_leaves_one_of_qts_to_end_as_it_is_let_go(self, linux_drag):
        Settings().set("internal/force_native_drag_events", True)
        cell, manager = linux_drag.cell, linux_drag.manager
        linux_drag.qdrag.return_value.exec.side_effect = lambda: manager.forget_closed(
            [cell]
        )

        linux_drag.drag()

        assert linux_drag.drag_ui == [True, False]
        assert cell.shown == [DropIndicator.SOURCE]

    def test_the_one_dragged_can_be_dropped_nowhere(self, delete_after):
        manager, _parent = _make_manager()
        manager._ctx.video_blocks = SimpleNamespace(by_id={}.get)
        closed, other = delete_after(_Cell()), delete_after(_Cell())
        manager._app.grid.get_cell_at = lambda _pos: other
        drag = manager._make_qdrag(closed)

        manager.dragMoveEvent(
            QDragMoveEvent(
                other.at(DropZone.CENTER),
                Qt.DropAction.CopyAction,
                drag.mimeData(),
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            ),
            other,
        )

        assert other.shown == []


def test_escape_ends_a_drag_and_nothing_is_moved(mocker, delete_after):
    manager, _parent = _make_manager()
    manager._app.grid.cmd_layout_drop = mocker.Mock()
    manager._ctx.is_drag_ui = True
    manager._is_fake_drag_active = True
    manager._source_block = manager._drop_block = delete_after(_Cell())
    shown = []
    manager.set_drag_ui.connect(shown.append)

    assert manager.keyPressEvent(_key_press(Qt.Key.Key_Escape))

    assert shown == [False]
    assert not manager._is_fake_drag_active
    # a key is the drag's no more
    assert manager.keyPressEvent(_key_press(Qt.Key.Key_Escape)) is None
    manager._app.grid.cmd_layout_drop.assert_not_called()


def test_no_video_drag_in_single_mode():
    manager, _parent = _make_manager()
    manager._app.single_mode.is_on = True
    manager._app.active_block.block = object()
    manager._drag_start_position = QPoint(0, 0)
    move = QMouseEvent(
        QEvent.Type.MouseMove,
        QPointF(40, 40),
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )

    assert not manager._is_drag_started(move)
