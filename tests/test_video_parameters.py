"""The Video Parameters window: its map of the grid, its sliders, the videos
it is for and what it does to them; and the cells' marks while it is open,
and of a picture changed."""

from functools import partial
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QEvent, QPoint, QPointF, QRect, QSettings, QSize, Qt
from PyQt6.QtGui import QImage, QKeyEvent, QMouseEvent, QWheelEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QAbstractButton, QApplication, QPushButton, QWidget

from gridplayer.dialogs.video_parameters import (
    DEFAULT_HEIGHT,
    SCREEN_GAP,
    TITLE_BAR,
    PickedState,
    VideoParametersWindow,
)
from gridplayer.dialogs.video_parameters_controls import (
    MIXED_TEXT,
    VIDEO_CARDS,
    CheckBox,
    PictureSlider,
    PictureValueBox,
)
from gridplayer.dialogs.video_parameters_copy import COPY_GROUPS
from gridplayer.dialogs.video_parameters_each import (
    SHOWN_VIDEOS,
    EachPanel,
    EachVideo,
)
from gridplayer.dialogs.video_parameters_head import StateLine, two_lines
from gridplayer.dialogs.video_parameters_view import ViewPicked
from gridplayer.models.video import Video
from gridplayer.models.video_picture import VideoPicture
from gridplayer.params.static import VideoInitialState
from gridplayer.player.managers.video_parameters import (
    RUN_DASH,
    VideoParametersManager,
    _runs,
)
from gridplayer.settings import Settings
from gridplayer.utils.cell_map import (
    FAILED,
    LOADING,
    MIN_BOX,
    PAUSED,
    PLAYING,
    CellPlace,
    MapBox,
    boxes_at,
    map_boxes,
)
from gridplayer.utils.media_libs import MediaLib
from gridplayer.widgets.cell_map import MAP_MAX, MAP_MIN, CellMap
from gridplayer.widgets.settings_controls import has_keyboard_focus
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_load import VideoLoad
from gridplayer.widgets.video_block_marks import CellMarks
from gridplayer.widgets.video_block_picture import PICTURE_STEP, PictureControl
from gridplayer.widgets.video_block_view import new_video_view
from gridplayer.widgets.video_overlay import OverlayBlock, OverlayMode
from tests.conftest import (
    StandInCell,
    app_of,
    nothing_synced,
    opening_part_of,
    wheel_over,
)
from tests.fake_playback import add_playback, grid_of, no_subtitles

URI = "http://example.com/a.mp4"


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    settings = Settings()
    real_settings = settings.settings

    settings.settings = QSettings(
        str(tmp_path / "test.ini"), QSettings.Format.IniFormat
    )

    yield

    settings.settings = real_settings


def _rounded(rect):
    return tuple(round(v, 3) for v in rect)


class TestTheMap:
    def test_each_cell_where_it_is(self):
        places = [
            CellPlace("a", 1, (0, 0, 500, 400)),
            CellPlace("b", 2, (500, 0, 500, 400)),
        ]

        boxes, aspect = map_boxes(places, (1000, 400))

        assert aspect == 0.4
        assert [_rounded(box.rect) for box in boxes] == [
            (0, 0, 0.5, 1),
            (0.5, 0, 0.5, 1),
        ]
        assert not any(box.is_under or box.is_dim for box in boxes)

    def test_a_tiny_tile_is_still_a_box_to_hit(self):
        boxes, _ = map_boxes([CellPlace("a", 1, (995, 395, 2, 2))], (1000, 400))

        x, y, w, h = boxes[0].rect

        assert w == h == MIN_BOX
        # kept inside the map
        assert x + w <= 1
        assert y + h <= 1

    def test_a_tile_wholly_under_others_is_under(self):
        places = [
            CellPlace("hidden", 1, (100, 100, 100, 100)),
            CellPlace("left", 2, (0, 0, 150, 400)),
            CellPlace("right", 3, (150, 0, 150, 400)),
        ]

        boxes, _ = map_boxes(places, (1000, 400))

        assert [box.is_under for box in boxes] == [True, False, False]

    def test_one_partly_under_is_on_the_map(self):
        places = [
            CellPlace("behind", 1, (100, 100, 100, 100)),
            CellPlace("front", 2, (0, 0, 150, 400)),
        ]

        boxes, _ = map_boxes(places, (1000, 400))

        assert not boxes[0].is_under

    def test_with_some_out_of_sight_an_even_grid_the_one_shown_framed(self):
        places = [
            CellPlace("a", 2, None),
            CellPlace("b", 1, (0, 0, 1000, 400)),
            CellPlace("c", 3, None),
        ]

        boxes, _ = map_boxes(places, (1000, 400))

        assert [box.number for box in boxes] == [1, 2, 3]
        assert [(box.is_shown, box.is_dim) for box in boxes] == [
            (True, False),
            (False, True),
            (False, True),
        ]

    def test_where_boxes_overlap_the_top_one_first(self):
        boxes = [
            MapBox("back", 1, (0, 0, 0.6, 0.6)),
            MapBox("front", 2, (0.4, 0.4, 0.6, 0.6)),
            MapBox("under", 3, (0.45, 0.45, 0.1, 0.1), is_under=True),
        ]

        assert [box.video_id for box in boxes_at(boxes, (0.5, 0.5))] == [
            "front",
            "back",
        ]
        assert boxes_at(boxes, (0.9, 0.1)) == []

    def test_nothing_open_is_no_boxes(self):
        assert map_boxes([], (1000, 400)) == ([], 0.4)


def _press(widget, pos: QPointF, shift=False):
    modifiers = (
        Qt.KeyboardModifier.ShiftModifier if shift else Qt.KeyboardModifier.NoModifier
    )
    widget.mousePressEvent(
        QMouseEvent(
            QEvent.Type.MouseButtonPress,
            pos,
            widget.mapToGlobal(pos),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            modifiers,
        )
    )


def _move(widget, pos: QPointF):
    widget.mouseMoveEvent(
        QMouseEvent(
            QEvent.Type.MouseMove,
            pos,
            widget.mapToGlobal(pos),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
    )


@pytest.fixture
def cell_map():
    widget = CellMap()
    widget.set_map(
        [
            MapBox("back", 1, (0, 0, 0.6, 0.6)),
            MapBox("front", 2, (0.4, 0.4, 0.6, 0.6)),
            MapBox("under", 3, (0.1, 0.1, 0.1, 0.1), is_under=True),
        ],
        0.5,
        {"back": "back.mp4", "front": "front.mp4"},
        set(),
    )
    clicked = []
    pointed = []
    widget.clicked.connect(lambda video_id, shift: clicked.append((video_id, shift)))
    widget.pointed.connect(pointed.append)
    return widget, clicked, pointed


def _on_map(widget, x, y) -> QPointF:
    """A point of the player's window, as a share across and down, where
    it is on the map."""

    area = widget._window
    return QPointF(area.left() + area.width() * x, area.top() + area.height() * y)


class TestTheMapWidget:
    def test_a_click_picks_the_top_one(self, cell_map):
        widget, clicked, _ = cell_map

        _press(widget, _on_map(widget, 0.5, 0.5))

        assert clicked == [("front", False)]

    def test_again_on_the_same_spot_the_one_under_it(self, cell_map):
        widget, clicked, _ = cell_map
        spot = _on_map(widget, 0.5, 0.5)

        _press(widget, spot)
        _press(widget, spot)
        _press(widget, spot)

        assert [video_id for video_id, _ in clicked] == ["front", "back", "front"]

    def test_shift_is_said(self, cell_map):
        widget, clicked, _ = cell_map

        _press(widget, _on_map(widget, 0.1, 0.9), shift=True)
        _press(widget, _on_map(widget, 0.2, 0.2), shift=True)

        assert clicked == [("back", True)]

    def test_one_under_others_cant_be_clicked(self, cell_map):
        widget, clicked, _ = cell_map

        _press(widget, _on_map(widget, 0.15, 0.15))

        assert clicked == [("back", False)]

    def test_pointing_at_a_box_names_its_video(self, cell_map):
        widget, _, pointed = cell_map

        _move(widget, _on_map(widget, 0.9, 0.9))
        _move(widget, _on_map(widget, 0.95, 0.95))

        assert pointed == ["front"]
        assert widget.toolTip() == "2 · front.mp4"

        _move(widget, _on_map(widget, 0.9, 0.1))

        assert pointed == ["front", None]
        assert widget.toolTip() == ""


def _wheel(turn: int) -> QWheelEvent:
    return QWheelEvent(
        QPointF(5, 5),
        QPointF(5, 5),
        QPoint(),
        QPoint(0, turn),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )


class TestTheSlider:
    def test_moved_by_the_viewer_it_says_so(self):
        slider = PictureSlider("Gamma")
        said = []
        slider.value_changed.connect(said.append)

        for key in (Qt.Key.Key_Right, Qt.Key.Key_PageUp, Qt.Key.Key_Down):
            slider.keyPressEvent(
                QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier)
            )
        slider.mouseDoubleClickEvent(None)

        assert said == [1, 11, 10, 0]

    @pytest.mark.parametrize("turn", [120, -120, 15, -15])
    def test_a_wheel_or_a_touchpad_steps_either_way(self, turn):
        """A touchpad's small turns add up to a wheel's notch."""

        slider = PictureSlider("Gamma")
        slider.hasFocus = lambda: True
        said = []
        slider.value_changed.connect(said.append)

        for _ in range(120 // abs(turn)):
            slider.wheelEvent(_wheel(turn))

        assert said == [2 if turn > 0 else -2]

    def test_told_it_says_nothing(self):
        slider = PictureSlider("Gamma")
        said = []
        slider.value_changed.connect(said.append)

        slider.set_values([20])

        assert slider.value == 20
        assert said == []

    def test_several_different_are_mixed(self):
        slider = PictureSlider("Gamma")

        slider.set_values([0, 20, 20])

        assert slider.is_mixed

    def test_moved_while_mixed_they_all_get_it(self):
        slider = PictureSlider("Gamma")
        said = []
        slider.value_changed.connect(said.append)
        slider.set_values([0, 20])

        slider.keyPressEvent(
            QKeyEvent(
                QEvent.Type.KeyPress, Qt.Key.Key_Right, Qt.KeyboardModifier.NoModifier
            )
        )

        assert said == [1]
        assert not slider.is_mixed

    def test_not_told_while_held(self):
        slider = PictureSlider("Gamma")
        slider.resize(200, 20)
        _press(slider, QPointF(150, 10))
        held = slider.value

        slider.set_values([-50])

        assert slider.value == held


@pytest.mark.parametrize(
    ("key", "modifiers", "is_its"),
    [
        (Qt.Key.Key_Right, Qt.KeyboardModifier.NoModifier, True),
        (Qt.Key.Key_PageUp, Qt.KeyboardModifier.NoModifier, True),
        (Qt.Key.Key_Home, Qt.KeyboardModifier.NoModifier, True),
        (Qt.Key.Key_Right, Qt.KeyboardModifier.ControlModifier, False),
        (Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier, False),
    ],
)
def test_the_slider_s_keys_are_its_own_not_the_player_s(key, modifiers, is_its):
    """Left and Right seek, Page Up and Down go to another file: not while a
    slider has the focus."""

    slider = PictureSlider("Brightness")
    event = QKeyEvent(QEvent.Type.ShortcutOverride, key, modifiers)

    slider.event(event)

    assert event.isAccepted() == is_its


class TestTheValueBox:
    def test_signed(self):
        box = PictureValueBox("Gamma")

        box.set_values([20])
        assert box.text() == "+20"

        box.set_values([-5])
        assert box.text() == "-5"

        box.set_values([0])
        assert box.text() == "0"

    def test_a_dash_for_different_ones(self):
        box = PictureValueBox("Gamma")

        box.set_values([0, 20])

        assert box.text() == MIXED_TEXT

    def test_the_first_ones_value_typed_over_the_dash_is_said(self):
        box = PictureValueBox("Gamma")
        box.set_values([10, 30])
        taken = []
        box.valueChanged.connect(taken.append)

        box.lineEdit().setText("10")
        box.editingFinished.emit()

        assert taken == [10]
        assert box.text() == "+10"

    def test_another_value_typed_over_the_dash_is_said_once(self):
        box = PictureValueBox("Gamma")
        box.set_values([10, 30])
        taken = []
        box.valueChanged.connect(taken.append)

        box.lineEdit().setText("20")
        box.interpretText()
        box.editingFinished.emit()

        assert taken == [20]

    def test_the_dash_left_as_it_is_says_nothing(self):
        box = PictureValueBox("Gamma")
        box.set_values([10, 30])
        taken = []
        box.valueChanged.connect(taken.append)

        box.editingFinished.emit()

        assert taken == []

    def test_typed_and_taken_it_follows_the_slider_again(self):
        """+20 typed where +20 is written: Enter changes no text, and an
        undo after must still show in it."""

        box = PictureValueBox("Gamma")
        box.set_values([20])
        box.lineEdit().setModified(True)

        box.editingFinished.emit()

        assert not box.lineEdit().isModified()

    def test_typed_with_its_sign(self):
        box = PictureValueBox("Gamma")

        assert box.valueFromText("+30") == 30
        assert box.valueFromText("-30") == -30


class _Marks:
    """A cell's marks, as the manager tells them."""

    def __init__(self, block):
        self._block = block
        self.window_marks = (None, False, False)

    @property
    def is_picture_changed(self):
        return self._block.video_params.picture.is_changed

    def set_window_marks(self, number, is_picked, is_pointed):
        self.window_marks = (number, is_picked, is_pointed)

    def clear_window_marks(self):
        self.window_marks = (None, False, False)


class _Picture:
    """A cell's picture part, as the manager asks it."""

    def __init__(self, block):
        self._block = block
        # what its player can't do
        self.lacking = frozenset()

    def unavailable(self):
        return self.lacking

    def is_effect_on(self, effect):
        return getattr(self._block.video_params.picture, effect)


class _View:
    """The view part, kept as a state alone: the View and Zoom pages are in
    test_video_parameters_view.py."""

    late_follows = 0

    def __init__(self):
        self._state = new_video_view()

    def state(self):
        return self._state

    def take_state(self, state):
        self._state = state

    def synced(self):
        return None

    def take_view_of(self, state, _synced, fields):
        self._state = self._state._replace(
            **{name: getattr(state, name) for name in fields}
        )


class _Block(StandInCell):
    # as the block's, by its is_live and is_still
    is_seekable = VideoBlock.is_seekable

    def __init__(self, parent: QWidget, rect):
        self.video_params = Video(uri=URI)
        self.video_id = str(self.video_params.id)
        self._parent = parent
        self._rect = rect
        self.marks = _Marks(self)
        self.picture = _Picture(self)
        self.title = None
        # loaded, with a picture to change: the View and Zoom pages are in
        # test_video_parameters_view.py
        self.is_video_initialized = True
        self.video_tracks = {0: SimpleNamespace(video_dimensions=(1920, 1080))}
        self.view = _View()
        self.video_driver = SimpleNamespace(media_lib=MediaLib.VLC)
        # no sound: the Audio tab is in test_video_parameters_audio.py
        self.is_local_file = False
        self.audio = SimpleNamespace(
            tracks={}, attached_file=None, external_track_ids=(), devices=()
        )
        self.subtitles = no_subtitles()
        # playing a file: the Playback tab is in test_video_parameters_playback.py
        add_playback(self)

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


class _Blocks(list):
    def blocks_for_ids(self, ids):
        by_id = {block.video_id: block for block in self}
        return [by_id[i] for i in ids if i in by_id]


@pytest.fixture
def setup(monkeypatch):
    # the View and Zoom pages left out: they are in test_video_parameters_view.py
    monkeypatch.setattr(
        "gridplayer.player.managers.video_parameters._view_picked",
        lambda _blocks: ViewPicked(),
    )
    player = QWidget()
    player.resize(1000, 400)
    blocks = _Blocks(
        [
            _Block(player, (0, 0, 500, 400)),
            _Block(player, (500, 0, 500, 200)),
            _Block(player, (500, 200, 500, 200)),
        ]
    )
    ctx = SimpleNamespace(
        video_blocks=blocks,
    )
    app = app_of(
        active_block={"block": blocks[1]},
        grid=grid_of(blocks),
        tiles={"are_stacked": lambda: False},
        video_blocks=nothing_synced(),
    )
    manager = VideoParametersManager(context=ctx, app=app, parent=player)
    manager.open_for_active("picture")

    yield manager, blocks, ctx

    manager._window.close()


def _window(manager) -> VideoParametersWindow:
    return manager._window


class TestTheWindow:
    def test_opened_for_the_video_under_the_mouse(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)

        assert manager._picked == [blocks[1].video_id]
        assert window.title.text() == blocks[1].video_params.uri_name
        assert window.detail.text() == "Cell 2"
        assert window.isVisible()

    @pytest.mark.parametrize(
        ("player_x", "side"),
        [(100, "right"), (1800, "left"), (0, "over")],
        ids=["right", "left", "over"],
    )
    def test_opened_level_with_the_player_s_middle(self, setup, player_x, side):
        manager, _, _ = setup
        window = _window(manager)
        player = manager.parent()
        width = 2900 if side == "over" else 1000
        player.setGeometry(player_x, 600, width, 400)
        room = QRect(0, 0, 3000, 2000)
        player.screen = lambda: SimpleNamespace(availableGeometry=lambda: room)
        manager._place = None

        manager._place_window(window)

        frame = window.frameGeometry()
        assert abs(frame.center().y() - player.frameGeometry().center().y()) <= 1
        is_right = frame.left() > player.frameGeometry().right()
        is_left = frame.right() < player.frameGeometry().left()
        assert {
            "right": is_right,
            "left": is_left,
            "over": not is_right and not is_left,
        }[side]

    def test_level_with_the_player_but_on_the_screen(self, setup):
        manager, _, _ = setup
        window = _window(manager)
        player = manager.parent()
        player.setGeometry(100, 0, 1000, 200)
        room = QRect(0, 0, 3000, 2000)
        player.screen = lambda: SimpleNamespace(availableGeometry=lambda: room)
        manager._place = None

        manager._place_window(window)

        assert window.frameGeometry().top() == room.top()

    def test_the_cells_are_numbered_and_the_one_picked_ringed(self, setup):
        _, blocks, _ = setup

        assert [b.marks.window_marks for b in blocks] == [
            (1, False, False),
            (2, True, False),
            (3, False, False),
        ]

    def test_a_value_goes_to_the_videos_picked_alone(self, setup):
        manager, blocks, _ = setup

        _window(manager).sliders["gamma"]._set_by_viewer(40)

        assert [b.video_params.picture.gamma for b in blocks] == [0, 40, 0]

    def test_shift_click_adds_and_takes_away(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)

        window.map_clicked.emit(blocks[0].video_id, True)
        assert manager._picked == [blocks[1].video_id, blocks[0].video_id]
        assert window.title.text() == "2 cells"
        # in their order on the map, whatever the order picked
        assert window.detail.text() == "Cells 1, 2"

        window.map_clicked.emit(blocks[1].video_id, True)
        assert manager._picked == [blocks[0].video_id]

        window.map_clicked.emit(blocks[2].video_id, False)
        assert manager._picked == [blocks[2].video_id]

    def test_several_set_to_one_value(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        blocks[0].set_picture(VideoPicture(hue=10))
        window.pick_all_asked.emit()

        window.sliders["hue"]._set_by_viewer(-30)

        assert [b.video_params.picture.hue for b in blocks] == [-30, -30, -30]

    def test_copy_and_paste(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        blocks[1].set_picture(VideoPicture(brightness=20))
        manager._refresh()

        window.copy_button.click()
        window.map_clicked.emit(blocks[2].video_id, False)
        window.paste_card.give()

        assert blocks[2].video_params.picture == VideoPicture(brightness=20)
        assert blocks[0].video_params.picture == VideoPicture()

    def test_with_several_picked_nothing_to_copy_or_apply(self, setup):
        manager, _, _ = setup
        window = _window(manager)

        # alike or not: whose settings they are is the question
        window.pick_all_asked.emit()

        assert not window.copy_button.isEnabled()
        assert not window.apply_to_all_button.isEnabled()
        assert window.copy_button.toolTip().startswith("Pick one video")
        assert window.apply_to_all_button.toolTip().startswith("Pick one video")

    def test_pasted_onto_several(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        blocks[1].set_picture(VideoPicture(hue=15))
        manager._refresh()
        window.copy_button.click()

        window.pick_all_asked.emit()

        assert window.paste_button.isEnabled()
        window.paste_card.give()
        assert {b.video_params.picture for b in blocks} == {VideoPicture(hue=15)}

    def test_one_picked_again_they_are_back(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        window.pick_all_asked.emit()

        window.map_clicked.emit(blocks[0].video_id, False)

        assert window.copy_button.isEnabled()
        assert window.apply_to_all_button.isEnabled()
        assert window.copy_button.toolTip() == "Copy all of this video's settings"

    def test_apply_to_all(self, setup):
        manager, blocks, _ = setup
        blocks[1].set_picture(VideoPicture(contrast=-10))
        manager._refresh()

        _window(manager).apply_card.give()

        assert {b.video_params.picture for b in blocks} == {VideoPicture(contrast=-10)}

    def test_a_long_name_leaves_its_width_alone(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        width = window.width()

        blocks[1].title = "a video with a very long name " * 8
        manager._refresh()
        window.layout().activate()

        assert window.width() == width
        # two lines, the second cut short in the middle: its end kept
        first, second = window.title.text().splitlines()
        assert blocks[1].title.startswith(first)
        assert "…" in second
        assert blocks[1].title.endswith(second.rsplit("…", 1)[1])
        assert window.title.toolTip() == blocks[1].title

    def test_a_short_name_is_shown_whole(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)

        blocks[1].title = "short.mp4"
        manager._refresh()

        assert window.title.text() == "short.mp4"
        assert not window.title.toolTip()

    def test_each_value_put_back_alone(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        blocks[1].set_picture(VideoPicture(brightness=20, contrast=-30))
        manager._refresh()

        assert window.resets["brightness"].isEnabled()
        assert not window.resets["gamma"].isEnabled()

        window.resets["brightness"].click()

        assert blocks[1].video_params.picture == VideoPicture(contrast=-30)
        assert window.boxes["brightness"].text() == "0"
        assert not window.resets["brightness"].isEnabled()

    def test_one_reset_gives_all_picked_as_it_was(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        blocks[0].set_picture(VideoPicture(hue=10))
        manager._on_map_clicked(blocks[0].video_id, True)

        window.resets["hue"].click()

        assert [b.video_params.picture.hue for b in blocks] == [0, 0, 0]

    def test_a_card_reset_for_the_picked(self, setup):
        manager, blocks, _ = setup
        for block in blocks:
            block.set_picture(VideoPicture(gamma=10, invert=True))
        manager._refresh()
        window = _window(manager)

        assert window.card_resets["adjust"].isEnabled()
        window.card_resets["adjust"].click()

        assert [b.video_params.picture.gamma for b in blocks] == [10, 0, 10]
        # the effects left as they are
        assert blocks[1].video_params.picture.invert
        assert not window.card_resets["adjust"].isEnabled()
        assert window.card_resets["effects"].isEnabled()

    def test_the_effects_card_reset(self, setup):
        manager, blocks, _ = setup
        blocks[1].set_picture(VideoPicture(gamma=10, sepia=True, sepia_amount=80))
        manager._refresh()

        _window(manager).card_resets["effects"].click()

        assert blocks[1].video_params.picture == VideoPicture(gamma=10)

    def test_paste_gives_the_groups_ticked(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        blocks[1].set_picture(VideoPicture(gamma=10, invert=True))
        manager._refresh()
        window.copy_button.click()
        window.map_clicked.emit(blocks[2].video_id, False)

        window.paste_card.boxes["effects"].setChecked(False)
        window.paste_card.give()

        assert blocks[2].video_params.picture == VideoPicture(gamma=10)

    def test_the_ticks_kept_for_next_time(self, setup):
        manager, _, _ = setup
        window = _window(manager)
        window.copy_button.click()

        window.paste_card.boxes["crop"].setChecked(False)
        window.paste_card.give()
        manager._refresh()

        assert not window.apply_card.boxes["crop"].isChecked()
        assert window.apply_card.boxes["adjust"].isChecked()

    def test_deinterlace_left_out_at_first(self, setup):
        manager, _, _ = setup

        boxes = _window(manager).paste_card.boxes

        assert not boxes["deinterlace"].isChecked()
        assert boxes["zoom"].isChecked()

    def test_nothing_ticked_nothing_to_give(self, setup):
        manager, _, _ = setup
        menu = _window(manager).paste_card

        for box in menu.boxes.values():
            box.setChecked(False)

        assert not menu.button.isEnabled()

    def test_pasted_from_the_video_copied(self, setup):
        manager, _, _ = setup
        window = _window(manager)

        window.copy_button.click()

        assert window.paste_card.title.text() == "Paste from Cell 2"

    def test_a_cell_closed_is_picked_no_more(self, setup):
        manager, blocks, _ = setup

        blocks.pop(1)
        manager._refresh()

        assert manager._picked == []
        assert _window(manager).title.text() == "No cell picked"
        assert not _window(manager).adjust_card.isEnabled()

    def test_pointing_at_a_box_outlines_its_cell(self, setup):
        manager, blocks, _ = setup

        _window(manager).map_pointed.emit(blocks[2].video_id)

        assert blocks[2].marks.window_marks == (3, False, True)

    def test_closed_the_cells_are_marked_no_more(self, setup):
        manager, blocks, _ = setup

        _window(manager).close()

        assert all(b.marks.window_marks == (None, False, False) for b in blocks)
        assert not manager.is_open()

    def test_reset_all(self, setup):
        manager, blocks, _ctx = setup
        for block in blocks:
            block.set_picture(VideoPicture(saturation=-100))
        manager._app.active_block.block = blocks[0]

        assert manager.is_any_picture_changed()
        assert manager.is_active_picture_changed()

        manager.reset_all()

        assert not manager.is_any_picture_changed()


class TestTheEffects:
    def test_a_switch_turns_one_on_for_the_videos_picked(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)

        window.switches["sepia"].click()

        assert [b.video_params.picture.sepia for b in blocks] == [False, True, False]
        assert window.switches["sepia"].isChecked()

    def test_its_amount_greyed_out_while_it_is_off(self, setup):
        manager, _, _ = setup
        window = _window(manager)

        assert not window.sliders["sharpen_amount"].isEnabled()

        window.switches["sharpen"].click()

        assert window.sliders["sharpen_amount"].isEnabled()
        assert window.boxes["sharpen_amount"].isEnabled()

    def test_an_amount_goes_to_the_videos_picked(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        window.switches["posterize"].click()

        window.sliders["posterize_levels"]._set_by_viewer(3)

        assert blocks[1].video_params.picture.posterize_levels == 3
        assert window.boxes["posterize_levels"].text() == "3"

    def test_amounts_stay_on_their_scale(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        window.switches["posterize"].click()

        window.sliders["posterize_levels"]._set_by_viewer(500)

        assert blocks[1].video_params.picture.posterize_levels == 16

    def test_an_amount_put_back_to_where_it_starts(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        window.switches["posterize"].click()
        window.sliders["posterize_levels"]._set_by_viewer(3)

        window.resets["posterize_levels"].click()

        picture = blocks[1].video_params.picture
        assert picture.posterize
        assert picture.posterize_levels == VideoPicture().posterize_levels

    def test_an_amount_off_has_no_reset(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        blocks[1].set_picture(VideoPicture(posterize_levels=3))
        manager._refresh()

        assert not window.resets["posterize_levels"].isEnabled()

    def test_an_amount_starts_where_the_model_does(self, setup):
        manager, _, _ = setup

        slider = _window(manager).sliders["sepia_amount"]

        assert slider.value == VideoPicture().sepia_amount

    def test_on_for_some_it_is_half_ticked(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        blocks[0].set_picture(VideoPicture(invert=True))

        window.pick_all_asked.emit()

        switch = window.switches["invert"]
        assert switch.checkState() == Qt.CheckState.PartiallyChecked
        assert window.mixed_note.isVisible()

    def test_half_ticked_a_click_turns_it_on_for_all(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        blocks[0].set_picture(VideoPicture(invert=True))
        window.pick_all_asked.emit()

        window.switches["invert"].click()

        assert all(b.video_params.picture.invert for b in blocks)
        assert window.switches["invert"].checkState() == Qt.CheckState.Checked

    def test_greyed_out_where_a_video_picked_cant(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        blocks[2].picture.lacking = frozenset({"sharpen", "hue"})

        window.map_clicked.emit(blocks[2].video_id, True)

        assert not window.switches["sharpen"].isEnabled()
        assert not window.sliders["sharpen_amount"].isEnabled()
        assert not window.sliders["hue"].isEnabled()
        assert window.sliders["gamma"].isEnabled()
        assert window.switches["sepia"].isEnabled()

        window.map_clicked.emit(blocks[1].video_id, False)

        assert window.switches["sharpen"].isEnabled()
        assert window.sliders["hue"].isEnabled()

    def test_the_menu_ticks_and_greys_out(self, setup):
        manager, blocks, _ctx = setup
        blocks[1].set_picture(VideoPicture(grayscale=True))
        blocks[1].picture.lacking = frozenset({"sharpen"})

        assert manager.is_active_effect_on("grayscale")
        assert not manager.is_active_effect_on("invert")
        assert not manager.is_active_effect_possible("sharpen")
        assert manager.is_active_effect_possible("sepia")

        manager._app.active_block.block = None
        assert not manager.is_active_effect_on("grayscale")


def _part_block(picture=None):
    block = Mock(spec=VideoBlock)
    block.video_params = Video(uri=URI, picture=picture or VideoPicture())
    block.set_picture = lambda p: setattr(block.video_params, "picture", p)
    block.info_change = Mock()
    return block


class TestStepsOnACell:
    def test_a_step_at_a_time(self):
        block = _part_block()
        part = PictureControl(block)

        part.step("brightness", 1)
        part.step("brightness", 1)
        part.step("contrast", -1)

        assert block.video_params.picture == VideoPicture(
            brightness=2 * PICTURE_STEP, contrast=-PICTURE_STEP
        )
        block.info_change.emit.assert_called_with(f"Contrast -{PICTURE_STEP}")

    def test_never_past_the_end(self):
        block = _part_block(VideoPicture(brightness=98))
        part = PictureControl(block)

        part.step("brightness", 1)

        assert block.video_params.picture.brightness == 100

    def test_reset(self):
        block = _part_block(VideoPicture(hue=40, sepia=True, sepia_amount=80))
        part = PictureControl(block)

        part.reset()

        assert block.video_params.picture == VideoPicture()

    def test_an_effect_on_and_off(self):
        block = _part_block(VideoPicture(sharpen_amount=70))
        part = PictureControl(block)

        part.toggle("sharpen")
        assert part.is_effect_on("sharpen")
        block.info_change.emit.assert_called_with("Sharpen on")

        part.toggle("sharpen")
        assert not part.is_effect_on("sharpen")
        block.info_change.emit.assert_called_with("Sharpen off")
        # its amount kept, for the next time
        assert block.video_params.picture.sharpen_amount == 70

    def test_what_its_player_cant_do(self):
        block = _part_block()
        block.video_driver = Mock()
        block.video_driver.unavailable_picture_fields.return_value = frozenset({"hue"})

        assert PictureControl(block).unavailable() == {"hue"}

        block.has_driver = False
        assert PictureControl(block).unavailable() == frozenset()


class TestCellMarks:
    def _marks(self, picture=None):
        block = _part_block(picture)
        block.overlay = Mock()
        return CellMarks(block), block

    def test_nothing_to_show(self):
        marks, block = self._marks()

        marks.sync()

        assert not marks.is_kept
        block.overlay.set_cell_marks.assert_called_with(None, False, False, False)
        block.keep_overlay_marks.assert_called_once()

    def test_a_picture_changed_is_marked_with_the_controls_alone(self):
        marks, block = self._marks(VideoPicture(gamma=5))

        marks.sync()

        # said, for the tag under the title, but no overlay kept up for it
        assert not marks.is_kept
        block.overlay.set_cell_marks.assert_called_with(None, False, False, True)

    def test_the_windows_marks(self):
        marks, block = self._marks()

        marks.set_window_marks(4, True, False)
        marks.set_window_marks(4, True, False)

        assert marks.is_kept
        block.overlay.set_cell_marks.assert_called_once_with(4, True, False, False)

        marks.clear_window_marks()
        assert not marks.is_kept


def _overlay_block(is_kept=True, is_shown=False, marks_only=False):
    block = Mock()
    block.marks.is_kept = is_kept
    block.isVisible.return_value = True
    block.ctx.is_drag_ui = False
    block.ctx.is_overlay_suppressed = False
    block._is_layout_drag = False
    block.overlay.is_shown = is_shown
    block._is_overlay_trace = marks_only
    # worked out as the block does, from the two above
    type(block).is_overlay_up = VideoBlock.is_overlay_up
    block.view.is_zoom_ui.return_value = False
    # nothing else to stay of it: no line, marks of its own or border
    block.overlay.has_trace.return_value = False
    for name in (
        "put_overlay_away",
        "keep_overlay_marks",
        "_set_overlay_trace",
        "sync_overlay_chrome",
    ):
        setattr(block, name, partial(getattr(VideoBlock, name), block))
    return block


class TestTheOverlayKeptForMarks:
    def test_put_away_it_stays_with_the_marks_alone(self):
        block = _overlay_block()

        block.put_overlay_away()

        block.overlay.show.assert_called_once()
        block.overlay.hide.assert_not_called()
        block.overlay.set_is_chrome_visible.assert_called_once_with(False)

    def test_with_no_marks_it_goes(self):
        block = _overlay_block(is_kept=False)

        block.put_overlay_away()

        block.overlay.hide.assert_called_once()
        block.overlay.show.assert_not_called()

    def test_not_while_something_is_dragged(self):
        block = _overlay_block()
        block.ctx.is_drag_ui = True

        block.put_overlay_away()

        block.overlay.hide.assert_called_once()

    def test_marks_coming_show_it(self):
        block = _overlay_block()

        block.keep_overlay_marks()

        block.overlay.show.assert_called_once()

    def test_marks_coming_leave_its_controls_as_they_are(self):
        block = _overlay_block(is_shown=True)

        block.keep_overlay_marks()

        block.overlay.show.assert_not_called()
        block.overlay.hide.assert_not_called()

    def test_marks_gone_it_goes(self):
        block = _overlay_block(is_kept=False, is_shown=True, marks_only=True)

        block.keep_overlay_marks()

        block.overlay.hide.assert_called_once()

    @pytest.mark.parametrize("drag", ["_is_layout_drag", "is_drag_ui"])
    def test_left_as_it_is_while_something_is_dragged(self, drag):
        block = _overlay_block(is_kept=False, is_shown=True, marks_only=True)
        setattr(block.ctx if drag == "is_drag_ui" else block, drag, True)

        block.keep_overlay_marks()

        block.overlay.hide.assert_not_called()
        block.overlay.show.assert_not_called()


class TestAPictureChangedWhileOpening:
    def _block(self, opened_with, now):
        block = Mock()
        block.video_params.picture = now
        block.load = VideoLoad(picture=opened_with)
        opening_part_of(block)
        block.video_tracks = {0: "video"}
        return block

    def test_sent_once_the_video_is_up(self):
        block = self._block(VideoPicture(), VideoPicture(brightness=20))

        block.opening._send_picture_changed_while_opening()

        block.video_driver.set_picture.assert_called_once_with(
            VideoPicture(brightness=20)
        )

    def test_not_sent_again_if_unchanged(self):
        block = self._block(VideoPicture(invert=True), VideoPicture(invert=True))

        block.opening._send_picture_changed_while_opening()

        block.video_driver.set_picture.assert_not_called()

    def test_noted_as_the_player_gets_it(self):
        """A file or a stream: each goes through send."""

        block = self._block(None, VideoPicture(gamma=10))
        sent = Mock()
        sent.video.picture = VideoPicture(gamma=10)

        block.opening.send(sent)

        assert block.load.picture == VideoPicture(gamma=10)
        block.load_video.emit.assert_called_once_with(sent)

    def test_not_for_sound_alone(self):
        block = self._block(VideoPicture(), VideoPicture(brightness=20))
        block.video_tracks = {}

        block.opening._send_picture_changed_while_opening()

        block.video_driver.set_picture.assert_not_called()


class TestOnTheOverlay:
    @pytest.fixture
    def overlay(self):
        overlay = OverlayBlock()
        overlay.resize(400, 250)
        overlay.show()
        yield overlay
        overlay.hide()

    def test_none_shows_nothing(self, overlay):
        overlay.set_cell_marks(None, False, False, False)

        assert not overlay.cell_marks.isVisible()
        assert not overlay.label_cell_tag.isVisible()

    def test_with_the_controls_the_tag_says_them(self, overlay):
        overlay.set_cell_marks(3, True, False, True)

        assert overlay.label_cell_tag.isVisible()
        # the ring stays on the cell, the number and the mark go on the tag
        assert overlay.cell_marks.isVisible()
        assert not overlay.cell_marks.is_badges_shown

    def test_without_them_one_box_in_the_top_left_corner_does(self, overlay):
        overlay.set_cell_marks(3, False, False, True)

        overlay.set_is_chrome_visible(False)

        assert overlay.cell_marks.isVisible()
        assert overlay.cell_marks.is_badges_shown
        box = overlay.cell_marks._badge_rect()
        assert box.topLeft() == QPoint(14, 14)
        # wide enough for the number and the mark side by side
        assert box.width() > box.height()
        drawn = _drawn(overlay.cell_marks)
        assert drawn(16, 16)
        assert not drawn(overlay.width() - 15, 15)

    def test_the_mark_alone_isnt_shown_without_the_controls(self, overlay):
        overlay.set_cell_marks(None, False, False, True)

        overlay.set_is_chrome_visible(False)

        assert not overlay.cell_marks.isVisible()

    def test_the_mark_alone_is_on_the_tag_with_the_controls(self, overlay):
        overlay.set_cell_marks(None, False, False, True)

        assert overlay.label_cell_tag.isVisible()

    def test_a_cell_pointed_at_has_its_corners_alone(self, overlay):
        overlay.set_cell_marks(None, False, True, False)

        drawn = _drawn(overlay.cell_marks)
        width, height = overlay.width(), overlay.height()

        for x, y in ((8, 8), (width - 9, 8), (8, height - 9), (width - 9, height - 9)):
            assert drawn(x, y), (x, y)
        # not along the middle of the sides
        assert not drawn(width // 2, 8)
        assert not drawn(8, height // 2)

    def test_picked_and_pointed_at_the_whole_ring(self, overlay):
        overlay.set_cell_marks(None, True, True, False)

        assert _drawn(overlay.cell_marks)(overlay.width() // 2, 8)

    def test_a_ring_is_only_a_ring(self, overlay):
        overlay.set_cell_marks(None, True, False, False)

        drawn = _drawn(overlay.cell_marks)

        assert drawn(8, 125)
        assert not drawn(200, 125)


def _drawn(widget):
    """Whether the widget paints at a point, on nothing."""

    image = QImage(widget.size(), QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    widget.render(image)

    return lambda x, y: image.pixelColor(x, y).alpha() > 0


class TestTheGearOnTheCell:
    @pytest.fixture
    def overlay(self):
        overlay = OverlayBlock()
        overlay.resize(640, 360)
        overlay.show()
        yield overlay
        overlay.hide()

    def _is_shown(self, overlay) -> bool:
        return not overlay.parameters_button.isHidden()

    @pytest.mark.parametrize(
        "mode",
        [
            OverlayMode.VIDEO,
            OverlayMode.STOPPED,
            OverlayMode.LOADING,
            OverlayMode.ERROR,
        ],
    )
    def test_on_every_cell_as_the_close_button(self, overlay, mode):
        overlay.set_mode(mode)

        assert self._is_shown(overlay)

    def test_beside_the_close_button(self, overlay):
        overlay.set_cell_size_controls(True, True)
        row = overlay.title_bar

        gear = row.indexOf(overlay.parameters_button)

        assert gear == row.indexOf(overlay.exit_button) - 1
        assert row.indexOf(overlay.cell_size_button) < gear

    def test_a_click_says_so(self, overlay):
        clicked = Mock()
        overlay.parameters_clicked.connect(clicked)

        overlay.parameters_button.clicked.emit()

        clicked.assert_called_once()

    def test_it_goes_before_the_close_button_in_a_narrow_cell(self, overlay):

        for width in range(640, 20, -4):
            overlay.resize(width, 360)
            if overlay.exit_button.isHidden():
                break
            if not self._is_shown(overlay):
                return

        pytest.fail("the gear stayed as long as the close button")


class TestTheGearOpensTheWindow:
    def test_for_its_video(self, setup):
        manager, blocks, _ = setup

        manager.open_for(blocks[2].video_id)

        assert manager._picked == [blocks[2].video_id]
        assert _window(manager).detail.text() == "Cell 3"

    def test_the_block_asks_for_itself(self):
        block = Mock(spec=VideoBlock)
        block.video_id = "abc"
        block.ctx = Mock()

        VideoBlock.open_parameters(block)

        block.ctx.commands.open_video_parameters_for.assert_called_once_with("abc")


@pytest.fixture
def card_window():
    window = VideoParametersWindow()
    window.show_picked(
        PickedState(can_copy=True, can_paste=True, can_apply_to_all=True)
    )
    window.show()
    yield window
    window.hide()
    window.deleteLater()


def _link(card, text):
    return next(
        button for button in card.findChildren(QAbstractButton) if button.text() == text
    )


class TestThePasteCard:
    def test_its_button_opens_it_over_the_buttons_across_the_window(self, card_window):
        window = card_window

        window.paste_button.click()

        card = window.paste_card
        assert card.isVisible()
        assert window.paste_button.isChecked()
        button_top = window.paste_button.mapTo(window, QPoint(0, 0)).y()
        assert card.geometry().bottom() < button_top + 12
        assert card.geometry().top() >= 0
        assert card.geometry().left() < 12
        assert card.geometry().right() > window.width() - 12

    def test_its_button_closes_it(self, card_window):
        window = card_window
        window.paste_button.click()

        window.paste_button.click()

        assert window.paste_card.isHidden()
        assert not window.paste_button.isChecked()

    def test_one_at_a_time(self, card_window):
        window = card_window
        window.paste_button.click()

        window.apply_to_all_button.click()

        assert window.paste_card.isHidden()
        assert not window.paste_button.isChecked()
        assert window.apply_card.isVisible()

    def test_a_click_elsewhere_closes_it(self, card_window):
        window = card_window
        window.paste_button.click()

        QTest.mousePress(window.tabs, Qt.MouseButton.LeftButton)

        assert window.paste_card.isHidden()

    def test_a_click_inside_keeps_it(self, card_window):
        window = card_window
        window.paste_button.click()

        QTest.mouseClick(window.paste_card.boxes["crop"], Qt.MouseButton.LeftButton)

        assert window.paste_card.isVisible()
        assert not window.paste_card.boxes["crop"].isChecked()

    def test_esc_closes_it_not_the_window(self, card_window):
        window = card_window
        window.paste_button.click()

        QTest.keyClick(window.paste_card, Qt.Key.Key_Escape)

        assert window.paste_card.isHidden()
        assert window.isVisible()

    def test_esc_on_the_window_closes_it_first(self, card_window):
        window = card_window
        window.paste_button.click()

        QTest.keyClick(window, Qt.Key.Key_Escape)

        assert window.paste_card.isHidden()
        assert window.isVisible()

    def test_all_and_none(self, card_window):
        card = card_window.paste_card

        _link(card, "None").click()
        assert card.groups() == frozenset()
        assert not card.button.isEnabled()

        _link(card, "All").click()
        assert card.groups() == frozenset(COPY_GROUPS)

    def test_giving_closes_it(self, card_window):
        window = card_window
        given = []
        window.paste_asked.connect(given.append)
        window.paste_button.click()

        window.paste_card.button.click()

        assert given
        assert window.paste_card.isHidden()

    def test_closed_as_its_button_greys_out(self, card_window):
        window = card_window
        window.paste_button.click()

        window.show_picked(PickedState(can_copy=True, can_apply_to_all=True))

        assert window.paste_card.isHidden()


def test_parameters_is_above_close_in_the_cells_menu():
    from gridplayer.params.menu import SECTIONS

    menu = SECTIONS["video_active"]

    assert menu.index("picture.parameters") == menu.index("video.close") - 1


def _pick_all(manager):
    _window(manager).pick_all_asked.emit()


def _release(widget, pos: QPointF):
    widget.mouseReleaseEvent(
        QMouseEvent(
            QEvent.Type.MouseButtonRelease,
            pos,
            widget.mapToGlobal(pos),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
    )


def _open_each(manager, name: str):
    window = _window(manager)
    window.each.buttons[name].click()
    return window.each.panels[name]


class TestEachVideo:
    """A row's button opens a slider for each video picked."""

    def test_its_button_only_with_two_or_more_picked(self, setup):
        manager, _, _ = setup
        window = _window(manager)
        button = window.each.buttons["brightness"]

        assert not button.isVisibleTo(window)

        _pick_all(manager)

        assert button.isVisibleTo(window)

    def test_a_slider_for_each_video_in_the_map_s_order(self, setup):
        manager, blocks, _ = setup
        blocks[2].set_picture(VideoPicture(brightness=-20))
        _pick_all(manager)

        panel = _open_each(manager, "brightness")

        assert panel.isVisibleTo(_window(manager))
        assert list(panel.sliders) == [b.video_id for b in blocks]
        assert [s.value for s in panel.sliders.values()] == [0, 0, -20]
        assert [box.value() for box in panel.boxes.values()] == [0, 0, -20]

    def test_one_open_at_a_time(self, setup):
        manager, _, _ = setup
        window = _window(manager)
        _pick_all(manager)

        _open_each(manager, "brightness")
        _open_each(manager, "contrast")

        assert not window.each.panels["brightness"].isVisibleTo(window)
        assert not window.each.buttons["brightness"].isChecked()
        assert window.each.panels["contrast"].isVisibleTo(window)

    def test_a_closed_one_is_left_as_it_was(self, setup):
        """Filled in only as it opens: not made again for each pick."""

        manager, _, _ = setup
        window = _window(manager)
        _pick_all(manager)
        panel = window.each.panels["gamma"]

        assert panel.sliders == {}

        _open_each(manager, "gamma")

        assert len(panel.sliders) == 3

    def test_its_button_closes_it(self, setup):
        manager, _, _ = setup
        window = _window(manager)
        _pick_all(manager)

        _open_each(manager, "brightness")
        window.each.buttons["brightness"].click()

        assert not window.each.panels["brightness"].isVisibleTo(window)

    def test_closed_with_one_picked_again(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        _pick_all(manager)
        _open_each(manager, "brightness")

        window.map_clicked.emit(blocks[0].video_id, False)

        assert not window.each.buttons["brightness"].isVisibleTo(window)
        assert not window.each.panels["brightness"].isVisibleTo(window)

    def test_its_rows_follow_the_videos_picked(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        window.map_clicked.emit(blocks[0].video_id, False)
        window.map_clicked.emit(blocks[2].video_id, True)

        panel = _open_each(manager, "brightness")
        window.map_clicked.emit(blocks[1].video_id, True)

        assert list(panel.sliders) == [
            blocks[0].video_id,
            blocks[2].video_id,
            blocks[1].video_id,
        ]

    def test_a_video_s_slider_sets_it_alone(self, setup):
        manager, blocks, _ = setup
        _pick_all(manager)
        panel = _open_each(manager, "brightness")

        panel.sliders[blocks[1].video_id]._set_by_viewer(25)

        assert [b.video_params.picture.brightness for b in blocks] == [0, 25, 0]
        # the row's own slider shows a ring for each
        assert _window(manager).sliders["brightness"].is_mixed

    def test_a_video_s_box_and_reset(self, setup):
        manager, blocks, _ = setup
        _pick_all(manager)
        panel = _open_each(manager, "brightness")
        video_id = blocks[2].video_id

        panel.boxes[video_id].setValue(-40)
        assert blocks[2].video_params.picture.brightness == -40
        assert panel.resets[video_id].isEnabled()

        panel.resets[video_id].click()
        assert blocks[2].video_params.picture.brightness == 0

    def test_the_row_s_slider_still_gives_them_one_value(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        _pick_all(manager)
        panel = _open_each(manager, "brightness")
        panel.sliders[blocks[0].video_id]._set_by_viewer(25)

        window.sliders["brightness"]._set_by_viewer(10)

        assert {b.video_params.picture.brightness for b in blocks} == {10}
        assert [s.value for s in panel.sliders.values()] == [10, 10, 10]

    def test_shift_moves_them_all_each_held_at_its_end(self, setup):
        manager, blocks, _ = setup
        blocks[0].set_picture(VideoPicture(brightness=95))
        blocks[2].set_picture(VideoPicture(brightness=-30))
        _pick_all(manager)
        panel = _open_each(manager, "brightness")

        QTest.keyClick(panel.shift_slider, Qt.Key.Key_PageUp)

        assert [b.video_params.picture.brightness for b in blocks] == [100, 10, -20]
        # a key moves them once: back to the middle
        assert panel.shift_slider.value == 0
        assert panel.shift_text.text() == "±0"

    def test_shift_dragged_goes_from_where_they_were(self, setup):
        manager, blocks, _ = setup
        blocks[0].set_picture(VideoPicture(brightness=50))
        _pick_all(manager)
        panel = _open_each(manager, "brightness")
        slider = panel.shift_slider
        slider.resize(410, 20)
        middle = slider.width() / 2

        _press(slider, QPointF(middle, 10))
        assert blocks[0].video_params.picture.brightness == 50

        # about a tenth of the track: 40 of the 400 it spans
        _move(slider, QPointF(middle + 20, 10))
        _move(slider, QPointF(middle + 40, 10))
        offset = slider.value

        assert offset > 0
        assert [b.video_params.picture.brightness for b in blocks] == [
            min(50 + offset, 100),
            offset,
            offset,
        ]
        assert panel.shift_text.text() == f"+{offset}"

        _release(slider, QPointF(middle + 40, 10))

        assert slider.value == 0
        assert panel.shift_text.text() == "±0"
        assert blocks[1].video_params.picture.brightness == offset

    def test_a_shift_drag_is_one_change(self, setup):
        manager, blocks, _ = setup
        _pick_all(manager)
        panel = _open_each(manager, "brightness")
        slider = panel.shift_slider
        slider.resize(410, 20)
        middle = slider.width() / 2

        _press(slider, QPointF(middle, 10))
        for step in range(1, 6):
            _move(slider, QPointF(middle + 10 * step, 10))
        _release(slider, QPointF(middle + 50, 10))
        manager.undo()

        assert {b.video_params.picture.brightness for b in blocks} == {0}
        assert not _window(manager).undo_button.isEnabled()

    def test_a_video_s_slider_moved_is_one_change(self, setup):
        manager, blocks, _ = setup
        _pick_all(manager)
        panel = _open_each(manager, "brightness")
        blocks[0].set_picture(VideoPicture(brightness=5))
        manager._refresh()

        for value in (10, 20, 30):
            panel.sliders[blocks[1].video_id]._set_by_viewer(value)
        manager.undo()

        assert [b.video_params.picture.brightness for b in blocks] == [5, 0, 0]

    def test_an_effect_s_amount_with_a_box_for_each(self, setup):
        manager, blocks, _ = setup
        blocks[0].set_picture(VideoPicture(sepia=True, sepia_amount=40))
        _pick_all(manager)
        panel = _open_each(manager, "sepia_amount")
        switches = list(panel.toggles.values())

        assert [s.isChecked() for s in switches] == [True, False, False]
        # the amount of an effect off is greyed out
        assert [s.isEnabled() for s in panel.sliders.values()] == [True, False, False]

        switches[2].click()

        assert [b.video_params.picture.sepia for b in blocks] == [True, False, True]
        assert list(panel.sliders.values())[2].isEnabled()

    def test_shift_leaves_an_effect_off_alone(self, setup):
        manager, blocks, _ = setup
        blocks[0].set_picture(VideoPicture(sepia=True, sepia_amount=40))
        blocks[1].set_picture(VideoPicture(sepia_amount=30))
        _pick_all(manager)
        panel = _open_each(manager, "sepia_amount")

        QTest.keyClick(panel.shift_slider, Qt.Key.Key_PageUp)

        assert [b.video_params.picture.sepia_amount for b in blocks] == [50, 30, 50]

    def test_shift_greyed_out_with_the_effect_off_for_all(self, setup):
        manager, _, _ = setup
        _pick_all(manager)
        panel = _open_each(manager, "sepia_amount")

        assert not panel.shift_slider.isEnabled()

    def test_a_video_whose_player_can_t_greyed_out(self, setup):
        manager, blocks, _ = setup
        blocks[1].picture.lacking = frozenset({"gamma"})
        _pick_all(manager)
        panel = _open_each(manager, "gamma")

        assert [s.isEnabled() for s in panel.sliders.values()] == [True, False, True]

        QTest.keyClick(panel.shift_slider, Qt.Key.Key_PageUp)

        assert [b.video_params.picture.gamma for b in blocks] == [10, 0, 10]

    def test_opened_it_is_scrolled_into_view(self, setup):
        manager, _, _ = setup
        window = _window(manager)
        window.show()
        window.resize(window.width(), 560)
        QApplication.processEvents()
        _pick_all(manager)
        window.show_card("view")
        page = window.video_scroll

        window.each.buttons["gamma"].click()
        QApplication.processEvents()

        panel = window.each.panels["gamma"]
        top = panel.mapTo(page.widget(), QPoint(0, 0)).y()
        bottom = top + panel.height()
        bar = page.verticalScrollBar()
        assert bar.value() <= top
        assert bottom <= bar.value() + page.viewport().height()

    def test_the_wheel_over_it_stays_with_it_at_its_end(self):
        panel = EachPanel("Brightness")
        panel.set_videos(
            [EachVideo(i, i + 1, f"{i}.mp4", 0, -100, 100) for i in range(16)]
        )
        panel.show()
        rows = panel._scroll
        rows.verticalScrollBar().setValue(rows.verticalScrollBar().maximum())
        event = _wheel(-120)

        rows.wheelEvent(event)

        assert event.isAccepted()

    def test_its_height_stops_growing_past_a_few_videos(self):
        def height(count):
            panel = EachPanel("Brightness")
            panel.set_videos(
                [EachVideo(i, i + 1, f"{i}.mp4", 0, -100, 100) for i in range(count)]
            )
            return panel.sizeHint().height()

        assert height(2) < height(SHOWN_VIDEOS) < height(SHOWN_VIDEOS + 1)
        assert height(SHOWN_VIDEOS + 1) == height(16)

    def test_tab_goes_through_it_in_the_map_s_order(self, setup):
        manager, _, _ = setup
        window = _window(manager)
        _pick_all(manager)
        panel = _open_each(manager, "brightness")
        button = window.each.buttons["brightness"]

        # the widgets Tab stops at, from the button on
        chain = [button]
        at = button
        for _ in range(200):
            at = at.nextInFocusChain()
            is_stop = at.focusPolicy() & Qt.FocusPolicy.TabFocus
            if not (is_stop and at.isVisibleTo(window) and at.isEnabled()):
                continue
            # a box's own line edit is it
            widget = at
            if isinstance(at.parentWidget(), PictureValueBox):
                widget = at.parentWidget()
            if widget is not chain[-1]:
                chain.append(widget)
            if len(chain) == 7:
                break

        sliders, boxes = list(panel.sliders.values()), list(panel.boxes.values())
        assert chain[1:7] == [
            panel.shift_slider,
            sliders[0],
            boxes[0],
            sliders[1],
            boxes[1],
            sliders[2],
        ]

    def test_space_opens_it(self, setup):
        manager, _, _ = setup
        window = _window(manager)
        _pick_all(manager)
        button = window.each.buttons["hue"]

        QTest.keyClick(button, Qt.Key.Key_Space)

        assert window.each.panels["hue"].isVisibleTo(window)


class TestCheckBox:
    def test_a_click_on_its_words_ticks_it(self):
        box = CheckBox("Invert")
        box.resize(box.sizeHint())

        QTest.mouseClick(
            box,
            Qt.MouseButton.LeftButton,
            pos=QPoint(box.width() - 4, box.height() // 2),
        )

        assert box.isChecked()

    @pytest.mark.parametrize(
        "state",
        [
            Qt.CheckState.Unchecked,
            Qt.CheckState.PartiallyChecked,
            Qt.CheckState.Checked,
        ],
    )
    def test_it_paints_each_state(self, state):
        box = CheckBox("Sepia")
        box.setTristate(True)
        box.setCheckState(state)
        box.resize(box.sizeHint())

        assert not box.grab().isNull()

    @pytest.mark.parametrize(
        ("reason", "is_ring"),
        [
            (Qt.FocusReason.ShortcutFocusReason, True),
            (Qt.FocusReason.MouseFocusReason, False),
        ],
    )
    def test_its_ring_only_for_the_keyboard(self, reason, is_ring):
        window = QWidget()
        other = QPushButton("Other", window)
        box = CheckBox("Grain", window)
        window.show()
        window.activateWindow()
        assert QTest.qWaitForWindowActive(window)
        other.setFocus(Qt.FocusReason.MouseFocusReason)

        box.setFocus(reason)

        assert has_keyboard_focus(box) is is_ring
        window.close()

    def test_the_window_s_boxes_are_its_own(self, setup):
        manager, _, _ = setup
        window = _window(manager)

        assert all(isinstance(box, CheckBox) for box in window.switches.values())
        assert isinstance(window.zoom_page.zoom_to_cursor, CheckBox)
        assert isinstance(window.zoom_page.past_edges, CheckBox)


class TestFoldingAndScrolling:
    def test_a_heading_folds_its_card_to_it(self, setup):
        manager, _, _ = setup
        window = _window(manager)
        card = window.adjust_card

        card.heading.click()

        assert card.is_folded
        assert not window.sliders["brightness"].isVisibleTo(window)
        # its reset still at hand
        assert window.card_resets["adjust"].isVisibleTo(window)

        card.heading.click()

        assert window.sliders["brightness"].isVisibleTo(window)

    def test_a_click_along_its_row_folds_it(self, setup):
        manager, _, _ = setup
        window = _window(manager)
        window.show()
        QApplication.processEvents()
        heading = window.effects_card.heading
        reset = window.card_resets["effects"]

        # its row, from its words up to the reset
        assert heading.width() > heading.sizeHint().width() * 2
        assert heading.geometry().right() < reset.geometry().left()

        QTest.mouseClick(
            heading,
            Qt.MouseButton.LeftButton,
            pos=QPoint(heading.width() - 5, heading.height() // 2),
        )

        assert window.effects_card.is_folded

    def test_space_folds_it(self, setup):
        manager, _, _ = setup
        card = _window(manager).effects_card

        QTest.keyClick(card.heading, Qt.Key.Key_Space)

        assert card.is_folded

    def test_every_card_s_reset_at_its_edge(self, setup):
        manager, _, _ = setup
        window = _window(manager)
        window.show()
        _pick_all(manager)
        QApplication.processEvents()

        def right_of(widget):
            return widget.mapTo(window, widget.rect().topRight()).x()

        # on each tab, those shown
        edges = set()
        for tab in range(len(window.tabs.buttons)):
            window.tabs.set_current(tab)
            QApplication.processEvents()
            edges |= {
                right_of(reset)
                for reset in window.card_resets.values()
                if reset.isVisible()
            }
        assert len(edges) == 1

    @pytest.mark.parametrize("card", ["adjust_card", "effects_card"])
    def test_unfolded_at_the_bottom_it_is_laid_out_at_once(self, setup, card):
        """Before a paint: not a frame of the card squeezed into the page
        as it was, the page sized by its scroll area an event later."""

        manager, _, _ = setup
        window = _window(manager)
        window.show()
        window.resize(window.width(), 500)
        card = getattr(window, card)
        card.set_folded(True)
        QApplication.processEvents()
        bar = window.video_scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

        card.set_folded(False)

        assert card.height() == card.sizeHint().height()
        page = window.pages_widget
        assert page.height() == page.sizeHint().height()

    def test_its_height_is_the_viewer_s(self, setup):
        manager, _, _ = setup
        window = _window(manager)
        window.show()
        window.resize(window.width(), 560)
        window.layout().activate()

        assert window.height() == 560
        assert window.video_scroll.verticalScrollBar().maximum() > 0

        window.resize(window.width(), 700)

        assert window.height() == 700

    def test_it_opens_as_tall_as_the_screen_has_room_for(self, setup):
        manager, _, _ = setup
        window = _window(manager)
        screen = window.screen()

        window.fit_screen(screen)

        room = screen.availableGeometry().height()
        assert window.height() == min(DEFAULT_HEIGHT, room - TITLE_BAR - SCREEN_GAP)

    def test_all_sections_on_one_page(self, setup):
        manager, _, _ = setup
        window = _window(manager)

        for page in (window.view_page, window.zoom_page, window.picture_page):
            assert page.isVisibleTo(window)

    def test_a_pill_scrolls_to_its_section(self, setup):
        manager, _, _ = setup
        window = _window(manager)
        window.show()
        window.resize(window.width(), 560)
        QApplication.processEvents()
        bar = window.video_scroll.verticalScrollBar()

        pills = window.pages.links
        assert [pill.text() for pill in pills] == [
            "View",
            "Zoom and position",
            "Picture",
            "Effects",
            "Deinterlace",
        ]

        pills[1].click()

        card = window.zoom_page.cards[0]
        top = card.mapTo(window.pages_widget, QPoint(0, 0)).y()
        assert bar.value() == min(top, bar.maximum())
        assert pills[1].isChecked()

        pills[4].click()

        assert pills[4].isChecked()

    def test_the_pill_of_the_section_in_view_is_filled_in(self, setup):
        manager, _, _ = setup
        window = _window(manager)
        window.show()
        window.resize(window.width(), 560)
        QApplication.processEvents()
        bar = window.video_scroll.verticalScrollBar()

        # as the viewer scrolls: past a pill the window was opened at
        bar.setSliderPosition(
            window.zoom_page.mapTo(window.pages_widget, QPoint(0, 0)).y()
        )

        assert window.pages.current_index() == 1

        bar.setSliderPosition(0)

        assert window.pages.current_index() == 0

    def test_a_card_asked_for_is_scrolled_to_as_it_opens(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)

        manager.open([blocks[0].video_id], "deinterlace")

        assert window.video_scroll.verticalScrollBar().value() > 0
        assert window.pages.links[4].isChecked()

    def test_opened_again_it_is_where_it_was_left(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        manager.open([blocks[0].video_id])
        bar = window.video_scroll.verticalScrollBar()
        bar.setValue(bar.maximum() // 2)
        left_at = bar.value()

        # from the menu while open, and closed and opened again
        manager.open([blocks[1].video_id])
        assert bar.value() == left_at

        window.close()
        manager.open([blocks[1].video_id])
        QApplication.processEvents()

        assert bar.value() == left_at

    @pytest.mark.parametrize("field", ["slider", "box"])
    def test_the_wheel_over_a_field_on_its_way_past_scrolls(self, setup, field):
        """Not clicked, it leaves the wheel to the page."""

        manager, _, _ = setup
        window = _window(manager)
        window.show()
        window.resize(window.width(), 560)
        QApplication.processEvents()
        widget = {"slider": window.sliders, "box": window.boxes}[field]["gamma"]
        bar = window.video_scroll.verticalScrollBar()

        wheel_over(widget, -120)

        assert bar.value() > 0
        assert window.sliders["gamma"].value == 0

    def test_a_panel_s_slider_too(self, setup):
        """Made as it opens, after the page."""

        manager, _, _ = setup
        window = _window(manager)
        _pick_all(manager)
        window.show()
        window.resize(window.width(), 560)
        QApplication.processEvents()
        _open_each(manager, "gamma")
        QApplication.processEvents()
        panel = window.each.panels["gamma"]
        slider = next(iter(panel.sliders.values()))
        bar = window.video_scroll.verticalScrollBar()
        bar.setValue(0)

        wheel_over(slider, -120)

        assert bar.value() > 0
        assert slider.value == 0

    @pytest.mark.parametrize(
        ("key", "modifiers"),
        [
            (Qt.Key.Key_Tab, Qt.KeyboardModifier.NoModifier),
            (Qt.Key.Key_Backtab, Qt.KeyboardModifier.ShiftModifier),
        ],
    )
    def test_tab_is_the_window_s_not_the_player_s(self, setup, key, modifiers):
        """The player's Next Active and Previous Active are on Tab and
        Shift+Tab, and its shortcuts work with the window active."""

        manager, _, _ = setup
        window = _window(manager)
        event = QKeyEvent(QEvent.Type.ShortcutOverride, key, modifiers)

        window.event(event)

        assert event.isAccepted()

    @pytest.mark.parametrize(
        ("focused", "is_its"),
        [("button", True), ("heading", True), ("check", True), ("slider", False)],
    )
    def test_space_is_the_window_s_on_a_button(self, setup, focused, is_its):
        """The player's Play/Pause is on Space: a button presses with it, a
        slider leaves it to the player."""

        from gridplayer.dialogs.video_parameters import _is_space_for

        manager, _, _ = setup
        window = _window(manager)
        widget = {
            "button": window.copy_button,
            "heading": window.effects_card.heading,
            "check": window.switches["invert"],
            "slider": window.sliders["gamma"],
        }[focused]
        event = QKeyEvent(
            QEvent.Type.ShortcutOverride,
            Qt.Key.Key_Space,
            Qt.KeyboardModifier.NoModifier,
        )

        assert _is_space_for(event, widget) is is_its

    @pytest.mark.parametrize(
        "key",
        [Qt.Key.Key_PageUp, Qt.Key.Key_PageDown, Qt.Key.Key_Up, Qt.Key.Key_Down],
    )
    def test_a_box_s_keys_are_its_own_not_the_player_s(self, setup, key):
        manager, _, _ = setup
        box = _window(manager).boxes["gamma"]
        event = QKeyEvent(
            QEvent.Type.ShortcutOverride, key, Qt.KeyboardModifier.NoModifier
        )

        box.event(event)

        assert event.isAccepted()

    def test_ctrl_tab_is_left_to_the_player(self, setup):
        manager, _, _ = setup
        window = _window(manager)
        event = QKeyEvent(
            QEvent.Type.ShortcutOverride,
            Qt.Key.Key_Tab,
            Qt.KeyboardModifier.ControlModifier,
        )
        event.ignore()

        window.event(event)

        assert not event.isAccepted()

    def test_tab_goes_down_the_window(self, setup):
        manager, _, _ = setup
        window = _window(manager)
        window.show_card("view")
        stops = []
        at = window.pick_all_button
        for _ in range(2000):
            at = at.nextInFocusChain()
            if at is window.pick_all_button:
                break
            stops.append(at)

        # each where Tab stops, a box once for its line edit
        stops = [
            at
            for at in stops
            if at.focusPolicy() & Qt.FocusPolicy.TabFocus
            and at.isVisible()
            and not isinstance(at.parentWidget(), PictureValueBox)
        ]
        cards = [window.cards[name] for name in VIDEO_CARDS]
        bottom = [
            window.copy_button,
            window.paste_button,
            window.apply_to_all_button,
            window.undo_button,
            window.redo_button,
        ]

        # the tabs, the pills, the cards from the top, the buttons under them
        tabs = len(window.tabs.buttons)
        assert stops[: tabs + 5] == [*window.tabs.buttons, *window.pages.links]
        headings = [stops.index(card.heading) for card in cards]
        assert headings == sorted(headings)
        assert stops.index(window.view_page.track_box) < headings[1]
        assert headings[2] < stops.index(window.sliders["brightness"]) < headings[3]
        assert stops.index(window.sliders["gamma"]) < stops.index(bottom[0])
        assert [stop for stop in stops if stop in bottom] == bottom
        assert window.video_scroll.focusPolicy() == Qt.FocusPolicy.NoFocus


class TestUndo:
    @pytest.fixture
    def clock(self, monkeypatch):
        """The time the manager sees, moved on by hand."""

        now = [100.0]
        monkeypatch.setattr(
            "gridplayer.player.managers.video_parameters.time.monotonic",
            lambda: now[0],
        )
        return now

    def test_nothing_to_undo_at_first(self, setup):
        manager, _, _ = setup
        window = _window(manager)

        assert not window.undo_button.isEnabled()
        assert not window.redo_button.isEnabled()

    def test_apply_to_all_undone_and_redone(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        blocks[0].set_picture(VideoPicture(gamma=10))
        blocks[1].set_picture(VideoPicture(contrast=-10))
        manager._refresh()

        window.apply_card.give()
        window.undo_button.click()

        assert [b.video_params.picture for b in blocks] == [
            VideoPicture(gamma=10),
            VideoPicture(contrast=-10),
            VideoPicture(),
        ]
        assert window.redo_button.isEnabled()

        window.redo_button.click()

        assert {b.video_params.picture for b in blocks} == {VideoPicture(contrast=-10)}

    def test_a_slider_moved_is_one_change(self, setup, clock):
        manager, blocks, _ = setup
        window = _window(manager)

        for value in (5, 10, 20):
            window.sliders["brightness"]._set_by_viewer(value)
            clock[0] += 0.05

        window.undo_button.click()

        assert blocks[1].video_params.picture.brightness == 0
        assert not window.undo_button.isEnabled()

    def test_moved_again_later_is_another(self, setup, clock):
        manager, blocks, _ = setup
        window = _window(manager)

        window.sliders["brightness"]._set_by_viewer(10)
        clock[0] += 5
        window.sliders["brightness"]._set_by_viewer(30)

        window.undo_button.click()

        assert blocks[1].video_params.picture.brightness == 10

    def test_two_sliders_are_two_changes(self, setup, clock):
        manager, blocks, _ = setup
        window = _window(manager)

        window.sliders["brightness"]._set_by_viewer(10)
        window.sliders["contrast"]._set_by_viewer(10)

        window.undo_button.click()

        assert blocks[1].video_params.picture == VideoPicture(brightness=10)

    def test_an_effect_switched(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)

        window.switches["invert"].click()
        window.undo_button.click()

        assert not blocks[1].video_params.picture.invert

    def test_a_new_change_forgets_what_was_undone(self, setup):
        manager, _, _ = setup
        window = _window(manager)

        window.switches["invert"].click()
        window.undo_button.click()
        window.switches["sepia"].click()

        assert not window.redo_button.isEnabled()

    def test_nothing_changed_is_nothing_to_undo(self, setup):
        manager, _, _ = setup
        window = _window(manager)

        manager._reset_card("adjust")

        assert not window.undo_button.isEnabled()

    def test_reset_all_from_the_menu_too(self, setup):
        manager, blocks, _ = setup
        blocks[2].set_picture(VideoPicture(hue=40))

        manager.reset_all()
        manager.undo()

        assert blocks[2].video_params.picture == VideoPicture(hue=40)

    def test_a_change_to_videos_closed_since_is_passed_by(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        window.switches["invert"].click()
        manager._on_map_clicked(blocks[2].video_id, False)
        window.switches["sepia"].click()

        blocks.pop(2)
        manager.undo()

        assert not blocks[1].video_params.picture.invert

    @pytest.mark.parametrize(
        ("key", "modifiers", "signal"),
        [
            (Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier, "undo_asked"),
            (
                Qt.Key.Key_Z,
                Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier,
                "redo_asked",
            ),
            (Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier, "pick_all_asked"),
        ],
    )
    def test_its_keys_are_its_own(self, setup, key, modifiers, signal):
        """Claimed before the player's shortcuts on the same keys."""

        manager, _, _ = setup
        window = _window(manager)
        asked = Mock()
        getattr(window, signal).connect(asked)

        override = QKeyEvent(QEvent.Type.ShortcutOverride, key, modifiers)
        override.ignore()
        window.event(override)
        window.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, key, modifiers))

        assert override.isAccepted()
        asked.assert_called_once()

    def test_other_keys_left_to_the_player(self, setup):
        manager, _, _ = setup
        window = _window(manager)

        override = QKeyEvent(
            QEvent.Type.ShortcutOverride, Qt.Key.Key_S, Qt.KeyboardModifier.NoModifier
        )
        override.ignore()
        window.event(override)

        assert not override.isAccepted()


class TestSoundAlone:
    def test_its_picture_greyed_out_and_left_as_it_is(self, setup):
        manager, blocks, _ = setup
        blocks[1].video_tracks = {}
        manager._refresh()
        window = _window(manager)

        assert not window.adjust_card.isEnabled()
        manager._set_value("brightness", 30)
        assert blocks[1].video_params.picture.brightness == 0

    def test_with_a_video_the_video_alone_gets_it(self, setup):
        manager, blocks, _ = setup
        blocks[0].video_tracks = {}
        manager._picked = [blocks[0].video_id, blocks[1].video_id]
        manager._refresh()

        assert _window(manager).adjust_card.isEnabled()
        manager._set_value("brightness", 30)
        assert blocks[0].video_params.picture.brightness == 0
        assert blocks[1].video_params.picture.brightness == 30

    def test_given_no_picture_nor_gives_one(self, setup):
        manager, blocks, _ = setup
        blocks[0].video_tracks = {}
        blocks[0].set_picture(VideoPicture(contrast=-10))
        blocks[1].set_picture(VideoPicture(hue=30))
        manager._refresh()

        # from the sound: nothing of the picture
        _window(manager).apply_card.give()
        assert blocks[1].video_params.picture == VideoPicture(hue=30)

        # to the sound: nothing either
        window = _window(manager)
        window.map_clicked.emit(blocks[1].video_id, False)
        window.apply_card.give()
        assert blocks[0].video_params.picture == VideoPicture(contrast=-10)
        assert blocks[2].video_params.picture == VideoPicture(hue=30)

    def test_opened_where_the_picture_was_it_is_at_its_sound(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        window.show_card("picture")
        window.close()
        blocks[1].video_tracks = {}

        manager.open_for_active()

        assert window.is_tab_shown("sound")


class TestNotLoaded:
    def test_its_picture_greyed_out(self, setup):
        manager, blocks, _ = setup
        window = _window(manager)
        blocks[1].is_video_initialized = False

        manager._refresh()

        assert not window.adjust_card.isEnabled()
        assert not window.effects_card.isEnabled()
        assert window.detail.text() == "Cell 2"
        assert window.state_line.text().startswith("Loading")

    def test_its_picture_left_as_it_is_with_others(self, setup):
        manager, blocks, _ = setup
        blocks[1].is_video_initialized = False
        _pick_all(manager)

        _window(manager).sliders["gamma"]._set_by_viewer(40)

        assert [b.video_params.picture.gamma for b in blocks] == [40, 0, 40]
        assert _window(manager).state_line.text().startswith("2 playing · 1 loading")

    def test_several_not_loaded(self, setup):
        manager, blocks, _ = setup
        for block in blocks:
            block.is_video_initialized = False

        _pick_all(manager)

        assert _window(manager).detail.text() == f"Cells 1{RUN_DASH}3"
        assert _window(manager).state_line.text().startswith("3 loading")


class TestTheHead:
    def test_numbers_in_runs(self):
        assert _runs([1, 2, 3, 5, 7, 8]) == f"1{RUN_DASH}3, 5, 7, 8"
        assert _runs([6, 7, 8, 9, 10]) == f"6{RUN_DASH}10"

    def test_one_video_s_state(self, setup):
        manager, blocks, _ = setup
        block = blocks[1]
        block.video_params.is_muted = True
        block.is_live = True
        # loaded, with no video track
        block.video_tracks = {}

        manager._refresh()

        assert _window(manager).state_line.parts() == [
            (PLAYING, "Playing"),
            (None, "Muted"),
            (None, "Live"),
            (None, "Audio only"),
        ]

    def test_one_failed(self, setup):
        manager, blocks, _ = setup
        blocks[1].is_error = True
        blocks[1].is_video_initialized = False

        manager._refresh()

        window = _window(manager)
        assert window.state_line.parts() == [(FAILED, "Failed")]
        assert window.map._states == {blocks[1].video_id: FAILED}

    def test_several_counted(self, setup):
        manager, blocks, _ = setup
        for block in blocks:
            block.video_params.is_muted = False
        blocks[0].video_params.playback_state = VideoInitialState.PAUSED
        blocks[2].is_video_initialized = False
        _pick_all(manager)

        window = _window(manager)
        assert window.state_line.text() == "1 playing · 1 paused · 1 loading"
        # loading: its box dashed
        assert window.map._states == {blocks[2].video_id: LOADING}

    def test_a_long_state_line_wraps(self):
        line = StateLine()
        line.set_parts([(PLAYING, "27 playing"), (PAUSED, "1 paused")])
        one = line.heightForWidth(1000)

        assert line.heightForWidth(60) == 2 * one


class TestTwoLines:
    def _metrics(self):
        return QWidget().fontMetrics()

    def test_one_line_where_it_fits(self):
        metrics = self._metrics()

        assert two_lines("a.mp4", metrics, 200) == ["a.mp4"]

    def test_broken_at_a_space_or_after_a_dash(self):
        metrics = self._metrics()
        width = metrics.horizontalAdvance("Family trip-")

        assert two_lines("Family trip-drone.mp4", metrics, width) == [
            "Family trip-",
            "drone.mp4",
        ]
        assert two_lines("Family trip drone.mp4", metrics, width) == [
            "Family trip",
            "drone.mp4",
        ]

    def test_the_second_cut_in_the_middle_its_end_kept(self):
        metrics = self._metrics()
        width = metrics.horizontalAdvance("Holiday 2024 day")

        first, second = two_lines(
            "Holiday 2024 day 3 beach walk at sunset edited.mp4", metrics, width
        )

        assert first == "Holiday 2024 day"
        assert "…" in second
        assert second.endswith(".mp4")


class TestTheMapSize:
    def _map(self, boxes, aspect=9 / 16):
        widget = CellMap()
        widget.set_map(boxes, aspect, {}, set())
        return widget

    def _box(self, widget, video_id):
        box = next(b for b in widget._boxes if b.video_id == video_id)
        return widget._box_rect(box).adjusted(-1.5, -1.5, 1.5, 1.5)

    def test_a_wide_window_as_wide_as_it_goes(self):
        widget = self._map([MapBox("a", 1, (0, 0, 1, 1))])

        assert widget.sizeHint() == QSize(160, 90)
        assert self._box(widget, "a").toRect() == QRect(0, 0, 160, 90)

    def test_a_tall_window_as_tall_as_it_goes_and_no_wider(self):
        widget = self._map([MapBox("a", 1, (0, 0, 1, 1))], aspect=16 / 9)

        assert widget.sizeHint() == QSize(54, 96)

    def test_never_a_sliver(self):
        widget = self._map([MapBox("a", 1, (0, 0, 1, 1))], aspect=10)

        assert widget.sizeHint() == QSize(MAP_MIN.width(), MAP_MAX.height())

    def test_the_room_around_the_tiles_left_out(self):
        # two small tiles side by side in the middle of the window
        widget = self._map(
            [
                MapBox("a", 1, (0.4, 0.4, 0.1, 0.1)),
                MapBox("b", 2, (0.5, 0.4, 0.1, 0.1)),
            ]
        )

        a, b = self._box(widget, "a"), self._box(widget, "b")

        assert round(a.left()) == 0
        assert round(b.right()) == widget.sizeHint().width() == MAP_MAX.width()
        # at the window's shape
        assert a.height() == pytest.approx(a.width() * 9 / 16)
        assert round(a.bottom()) == widget.sizeHint().height()

    def test_a_click_finds_the_tile_where_it_is_drawn(self):
        widget = self._map(
            [
                MapBox("a", 1, (0.4, 0.4, 0.1, 0.1)),
                MapBox("b", 2, (0.5, 0.4, 0.1, 0.1)),
            ]
        )
        clicked = []
        widget.clicked.connect(lambda video_id, _shift: clicked.append(video_id))

        _press(widget, self._box(widget, "b").center())

        assert clicked == ["b"]


class TestStacking:
    @pytest.fixture
    def stacked(self, setup):
        manager, blocks, _ctx = setup
        # front to back as the player has them: 3 over 2 over 1
        order = [b.video_id for b in blocks]
        under = {order[0]: True, order[1]: True, order[2]: False}
        stacked = []

        def stack(video_ids, is_front):
            stacked.append((list(video_ids), is_front))

        tiles = manager._app.tiles
        tiles.are_stacked = lambda: True
        tiles.can_stack_any = lambda where, video_ids: any(
            under[video_id] if where == "front" else not under[video_id]
            for video_id in video_ids
        )
        tiles.stack_all = stack
        manager._refresh()
        return manager, blocks, stacked

    def test_hidden_where_tiles_cant_be_stacked(self, setup):
        manager, _, _ = setup
        window = _window(manager)

        assert window.front_button.isHidden()
        assert window.back_button.isHidden()

    def test_greyed_where_it_would_move_none_picked(self, stacked):
        manager, blocks, _ = stacked
        window = _window(manager)
        manager._picked = [blocks[2].video_id]
        manager._refresh()

        assert not window.front_button.isHidden()
        assert not window.front_button.isEnabled()
        assert window.back_button.isEnabled()

    def test_the_picked_stacked_as_one(self, stacked):
        manager, blocks, stacked_now = stacked
        ids = [b.video_id for b in blocks]
        _pick_all(manager)

        _window(manager).front_button.click()
        _window(manager).back_button.click()

        assert stacked_now == [(ids, True), (ids, False)]


class TestHidden:
    BOXES = [
        MapBox("back", 1, (0, 0, 0.6, 0.6)),
        MapBox("front", 2, (0.4, 0.4, 0.6, 0.6)),
        MapBox("under", 3, (0.1, 0.1, 0.1, 0.1), is_under=True),
    ]
    NAMES = {"back": "back.mp4", "front": "front.mp4", "under": "under.mp4"}

    @pytest.fixture
    def window(self, setup):
        manager, _, _ = setup
        window = _window(manager)
        # the map as each test shows it, not as the player has it
        window.map_pointed.disconnect()
        window.map_clicked.disconnect()
        return window

    def test_shown_only_while_a_tile_is_under_others(self, window):
        window.show_map(self.BOXES[:2], 0.5, self.NAMES, set())
        assert window.hidden_button.isHidden()

        window.show_map(self.BOXES, 0.5, self.NAMES, set())

        assert not window.hidden_button.isHidden()
        assert window.hidden_button.text() == "1"

    def test_listed_by_number_and_name_picked_as_on_the_map(self, window):
        clicked = []
        window.map_clicked.connect(lambda *args: clicked.append(args))
        window.show_map(self.BOXES, 0.5, self.NAMES, {"under"})

        window._fill_hidden_menu()
        (action,) = window.hidden_menu.actions()

        assert action.text() == "3 · under.mp4"
        assert action.isChecked()

        action.trigger()

        assert clicked == [("under", False)]

    def test_pointed_at_outlined_on_the_map(self, window):
        pointed = []
        window.map_pointed.connect(pointed.append)
        window.show_map(self.BOXES, 0.5, self.NAMES, set())
        window._fill_hidden_menu()

        window._on_hidden_hovered(window.hidden_menu.actions()[0])
        window.hidden_menu.aboutToHide.emit()

        assert pointed == ["under", None]

    def test_kept_open_its_ticks_following_the_picks(self, window):
        window.show_map(self.BOXES, 0.5, self.NAMES, set())
        window._fill_hidden_menu()
        menu = window.hidden_menu
        menu.popup(QPoint(0, 0))
        (action,) = menu.actions()

        QTest.mouseClick(
            menu, Qt.MouseButton.LeftButton, pos=menu.actionGeometry(action).center()
        )

        assert menu.isVisible()
        window.show_map(self.BOXES, 0.5, self.NAMES, {"under"})
        assert action.isChecked()

        # uncovered: the list closed
        window.show_map(self.BOXES[:2], 0.5, self.NAMES, set())
        assert not menu.isVisible()

    def test_the_buttons_as_tall_as_pick_all(self, window):
        height = window.pick_all_button.sizeHint().height()

        for button in (window.hidden_button, window.front_button, window.back_button):
            assert button.height() == height
