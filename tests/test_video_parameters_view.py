"""The Video Parameters window's View and Zoom pages: the track, fit,
shape, crop, turn, zoom and position of the videos picked, over real
frames' geometry; and deinterlacing, on its Picture page."""

from operator import attrgetter
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest
from PyQt6.QtCore import QEvent, QObject, QPoint, QPointF, QSettings, Qt
from PyQt6.QtGui import QMouseEvent, QPalette
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QAbstractSpinBox, QApplication, QWidget

from gridplayer.dialogs.video_parameters import PickedState
from gridplayer.dialogs.video_parameters_copy import (
    ADJUST,
    ASPECT,
    CROP,
    DEINTERLACE,
    TURN,
    VIEW_MODE,
    ZOOM,
)
from gridplayer.dialogs.video_parameters_view import (
    CUSTOM_CHOICE,
    FLIP_ACROSS,
    FLIP_UP_DOWN,
    LIST_CHOICE,
    NO_TRACK,
    OFF_CHOICE,
    OWN_CHOICE,
    TRANSFORM_PARTS,
    CropFrame,
    _cut,
    _on_canvas,
    crop_sizes,
    flipped,
    transform_of,
    turned,
)
from gridplayer.models.media import VideoTrack
from gridplayer.models.video import Video
from gridplayer.models.video_picture import VideoPicture
from gridplayer.params import theme
from gridplayer.params.settings_fields.choices import deinterlace_modes
from gridplayer.params.static import (
    NO_CROP_RATIO,
    OWN_ASPECT_RATIO,
    VideoAnchor,
    VideoCellViewMode,
    VideoCrop,
    VideoDeinterlace,
    VideoDeinterlaceMode,
    VideoShift,
    VideoTransform,
    ViewParams,
)
from gridplayer.player.managers.video_parameters import VideoParametersManager
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.utils.theme import theme_colors
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_view import ViewControl, ViewState
from gridplayer.widgets.video_frame_vlc_hw_sp import VideoFrameVLCHWSP
from tests.conftest import StandInCell, app_of, nothing_synced, wheel_over
from tests.fake_playback import add_playback, grid_of, no_subtitles

URI = "http://example.com/a.mp4"
NO_CROP = VideoCrop(0, 0, 0, 0)
NO_SHIFT = VideoShift(0, 0)


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    settings = Settings()
    real_settings = settings.settings

    settings.settings = QSettings(
        str(tmp_path / "test.ini"), QSettings.Format.IniFormat
    )

    yield

    settings.settings = real_settings


class _StubFrame(VideoFrameVLCHWSP):
    # a minute long, as the Playback tab's fake cells
    length = 60_000

    def driver_setup(self, vlc_options):
        return MagicMock()


def _track(size=(1920, 1080), orientation=VideoTransform.NONE, sar=None):
    return VideoTrack(
        codec="h264",
        bitrate=0,
        language=None,
        description=None,
        video_dimensions=size,
        fps=None,
        orientation=orientation,
        sar=sar,
    )


class _Marks:
    is_picture_changed = False

    def set_window_marks(self, *_args):
        pass

    def clear_window_marks(self):
        pass


class _Block(StandInCell):
    """A cell, its view part real, over a real frame of a video playing.

    In a 900x900 cell, the picture fitted: a 1920x1080 video is 900x506.25
    of it, 420 frame pixels of room up or down from the middle.
    """

    # as the block's, by its is_live and is_still
    is_seekable = VideoBlock.is_seekable

    def __init__(self, parent: QWidget, rect, size=(1920, 1080), pane=(900, 900)):
        self.video_params = Video(uri=URI, cell_view_mode=VideoCellViewMode.FIT)
        self.video_id = str(self.video_params.id)
        self._parent = parent
        self._rect = rect

        self.marks = _Marks()
        self.picture = SimpleNamespace(unavailable=frozenset)
        self.title = None
        self.info_change = Mock()
        self.sync_view = Mock()
        self.ctx = SimpleNamespace(synced_view=None)
        self.overlay_control = Mock()

        self.is_video_initialized = True
        self.list_aspect_ratio = ""
        self.list_crop_ratio = ""

        track = _track(size)
        self.video_tracks = {0: track}
        self.video_params.video_track_id = 0

        self.video_driver = _StubFrame(vlc_options=[])
        self.video_driver.resize(*pane)
        self.video_driver.media = MagicMock(is_audio_only=False)
        self.video_driver.media.cur_video_track = track
        self.video_driver._view = ViewParams(cell_view_mode=VideoCellViewMode.FIT)

        self.view = ViewControl(self)
        # no sound: the Audio tab is in test_video_parameters_audio.py
        self.is_local_file = False
        self.audio = SimpleNamespace(
            tracks={}, attached_file=None, external_track_ids=(), devices=()
        )
        self.subtitles = no_subtitles()
        # playing a file: the Playback tab is in test_video_parameters_playback.py
        add_playback(self)

    @property
    def shown_aspect_ratio(self):
        return self.video_params.aspect_ratio or self.list_aspect_ratio

    # as VideoBlock does them

    def set_transform(self, transform):
        self.video_params.transform = transform
        self.video_driver.set_transform(transform)

    def set_picture(self, picture):
        self.video_params.picture = picture

    def set_video_track(self, track_id):
        self.video_params.video_track_id = track_id

    def set_deinterlace(self, deinterlace):
        self.video_params.deinterlace = deinterlace

    def set_deinterlace_mode(self, mode):
        self.video_params.deinterlace_mode = mode

    def set_deinterlace_params(self, deinterlace, mode):
        self.video_params.deinterlace = deinterlace
        self.video_params.deinterlace_mode = mode

    def manual_view(self, command, *args):
        result = attrgetter(command)(self)(*args)
        self.sync_view.emit(self.view.synced())
        return result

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
def setup():
    player = QWidget()
    player.resize(1000, 400)
    blocks = _Blocks(
        [
            _Block(player, (0, 0, 500, 400)),
            _Block(player, (500, 0, 500, 200)),
            # half the size, in a cell half the size: the same picture
            _Block(player, (500, 200, 500, 200), (960, 540), (450, 450)),
        ]
    )
    ctx = SimpleNamespace(
        video_blocks=blocks,
    )
    app = app_of(
        active_block={"block": blocks[0]},
        grid=grid_of(blocks),
        tiles={"are_stacked": lambda: False},
        video_blocks=nothing_synced(),
    )
    manager = VideoParametersManager(context=ctx, app=app, parent=player)
    manager.open_view_for_active()

    yield manager, blocks, ctx

    manager._window.close()
    player.deleteLater()


def _page(manager):
    manager._window.show_card("view")
    return manager._window.view_page


def _zoom(manager):
    manager._window.show_card("zoom")
    return manager._window.zoom_page


def _pick(manager, *blocks):
    window = manager._window
    window.map_clicked.emit(blocks[0].video_id, False)
    for block in blocks[1:]:
        window.map_clicked.emit(block.video_id, True)


class TestOpened:
    def test_the_menu_s_custom_crop_opens_it_on_the_view_page(self, setup):
        manager, blocks, _ = setup
        window = manager._window

        assert window.pages.current_index() == 0
        assert manager._picked == [blocks[0].video_id]

    def test_set_position_opens_it_on_the_zoom_page(self, setup):
        manager, _, _ = setup
        window = manager._window

        manager.open_zoom_for_active()

        # the Zoom and position card's pill
        assert window.pages.current_index() == 1

    def test_its_tabs_and_pages(self, setup):
        manager, _, _ = setup
        window = manager._window

        assert [tab.text() for tab in window.tabs.buttons] == [
            "Playback",
            "Video",
            "Audio",
            "Subtitles",
        ]
        assert [pill.text() for pill in window.pages.links] == [
            "View",
            "Zoom and position",
            "Picture",
            "Effects",
            "Deinterlace",
        ]

    def test_it_opens_on_the_view_page_at_first(self):
        player = QWidget()
        ctx = SimpleNamespace(
            video_blocks=_Blocks([]),
        )
        app = app_of(
            active_block={"block": None},
            grid=grid_of([]),
            tiles={"are_stacked": lambda: False},
            video_blocks=nothing_synced(),
        )
        manager = VideoParametersManager(context=ctx, app=app, parent=player)

        manager.open_for_all()

        assert manager._window.pages.current_index() == 0
        manager._window.close()
        player.deleteLater()

    def test_it_shows_how_the_video_is_shown(self, setup):
        manager, _, _ = setup
        page = _page(manager)

        assert page.track_box.currentText() == "h264, 1920x1080"
        assert page.view_mode_choice.currentText() == "Fit"
        assert page.aspect_box.currentText() == "Default"
        assert page.crop_box.currentText() == "Off"
        assert page.turn_choice.currentText() == "0°"
        assert not any(b.isChecked() for b in page.flip_buttons.values())
        assert page.margin_boxes["left"].maximum() == 1920
        assert page.margin_boxes["top"].maximum() == 1080
        assert not page.custom_crop.isVisibleTo(page)

    def test_it_shows_how_near_and_where(self, setup):
        manager, _, _ = setup
        page = _zoom(manager)

        assert page.zoom_box.text() == "100%"
        assert not page.zoom_to_cursor.isChecked()
        assert page.anchor_buttons[VideoAnchor.CENTER].isChecked()
        assert page.shift_boxes["y"].minimum() == -420
        assert not page.shift_boxes["x"].isEnabled()
        assert not page.shift_sliders["x"].isEnabled()
        assert not page.position_preview.isVisibleTo(page)

    @pytest.mark.parametrize("is_on", [True, False])
    def test_a_preview_switched_never_painted_half_laid_out(self, setup, is_on):
        """The card painted only at its new height, not its rows spread over
        the old one."""

        manager, _, _ = setup
        qapp = QApplication.instance()
        page = _zoom(manager)
        button = page.position_preview_button
        card = button.parentWidget()
        manager._window.show()
        if not is_on:
            button.click()
        qapp.processEvents()

        heights = []

        class _Paints(QObject):
            def eventFilter(self, obj, event):
                if obj is card and event.type() == QEvent.Type.Paint:
                    heights.append(card.height())
                return False

        paints = _Paints()
        qapp.installEventFilter(paints)
        old_height = card.height()
        button.click()
        for _ in range(5):
            qapp.processEvents()
        qapp.removeEventFilter(paints)

        assert heights
        assert set(heights) == {card.height()} != {old_height}

    def test_the_picture_page_again(self, setup):
        manager, _, _ = setup
        window = manager._window

        window.show_card("picture")

        assert window.picture_page.isVisibleTo(window)
        assert window.copy_button.toolTip() == "Copy all of this video's settings"

    def test_none_of_them_showing_a_picture_it_is_greyed_out(self, setup):
        manager, blocks, _ = setup
        blocks[0].is_video_initialized = False

        manager._refresh()

        assert not _page(manager).isEnabled()
        assert not manager._window.card_resets["view"].isEnabled()


class TestTheThemeSwitched:
    def test_the_number_boxes_follow_it(self, setup, monkeypatch):
        """The theme's style sheet, set after its palette, puts back each
        box's fill of the old theme: the cards fill them again after."""

        app = QApplication.instance()
        style_sheet, palette = app.styleSheet(), app.palette()
        manager, _, _ = setup
        window = manager._window
        try:
            for module in (theme, theme_colors):
                monkeypatch.setattr(module, "is_dark_mode", lambda: False)
            theme.apply_theme(app)
            window.show()
            QApplication.processEvents()

            for module in (theme, theme_colors):
                monkeypatch.setattr(module, "is_dark_mode", lambda: True)
            theme.apply_theme(app)
            QApplication.processEvents()

            boxes = window.findChildren(QAbstractSpinBox)
            assert boxes
            for box in boxes:
                fill = box.palette().color(
                    QPalette.ColorGroup.Active, QPalette.ColorRole.Base
                )
                assert fill.lightness() < 128
        finally:
            app.setStyleSheet(style_sheet)
            app.setPalette(palette)


class TestTheVideo:
    def test_its_tracks_and_none(self, setup):
        manager, blocks, _ = setup
        box = _page(manager).track_box

        assert [box.itemText(n) for n in range(box.count())] == [
            "h264, 1920x1080",
            "Off",
        ]

        box.chosen.emit(NO_TRACK)

        assert blocks[0].video_params.video_track_id == NO_TRACK

    def test_several_have_tracks_of_their_own(self, setup):
        manager, blocks, _ = setup

        _pick(manager, blocks[0], blocks[1])

        assert not _page(manager).track_box.isEnabled()

    def test_how_it_fits_its_cell(self, setup):
        manager, blocks, _ = setup

        _page(manager).view_mode_choice.chosen.emit(VideoCellViewMode.FILL)

        assert blocks[0].video_params.cell_view_mode is VideoCellViewMode.FILL
        assert _page(manager).view_mode_choice.currentText() == "Fill"


class TestTheTurn:
    def _transform(self, setup):
        _, blocks, _ = setup
        return blocks[0].video_params.transform

    def test_turned(self, setup):
        manager, _, _ = setup

        _page(manager).turn_choice.chosen.emit(90)

        assert self._transform(setup) is VideoTransform.ROTATE_90
        assert _page(manager).turn_choice.currentText() == "90°"

    def test_flipped_and_back(self, setup):
        manager, _, _ = setup
        button = _page(manager).flip_buttons[FLIP_ACROSS]

        button.click()
        assert self._transform(setup) is VideoTransform.HFLIP
        assert button.isChecked()

        button.click()
        assert self._transform(setup) is VideoTransform.NONE
        assert not button.isChecked()

    def test_turned_then_flipped_is_flipped_as_shown(self, setup):
        manager, _, _ = setup
        page = _page(manager)

        page.turn_choice.chosen.emit(90)
        page.flip_buttons[FLIP_ACROSS].click()

        assert self._transform(setup) is VideoTransform.TRANSPOSE
        assert page.turn_choice.currentText() == "90°"
        assert page.flip_buttons[FLIP_ACROSS].isChecked()

    def test_flipped_then_half_turned_shows_as_set(self, setup):
        """Flipped across after half a turn is flipped up and down: kept
        showing as it was set."""

        manager, _, _ = setup
        page = _page(manager)

        page.flip_buttons[FLIP_ACROSS].click()
        page.turn_choice.chosen.emit(180)
        manager._refresh()

        assert self._transform(setup) is VideoTransform.VFLIP
        assert page.turn_choice.currentText() == "180°"
        assert page.flip_buttons[FLIP_ACROSS].isChecked()
        assert not page.flip_buttons[FLIP_UP_DOWN].isChecked()

    def test_flipped_both_ways_is_half_a_turn(self, setup):
        manager, _, _ = setup
        page = _page(manager)

        page.flip_buttons[FLIP_ACROSS].click()
        page.flip_buttons[FLIP_UP_DOWN].click()

        assert self._transform(setup) is VideoTransform.ROTATE_180
        assert page.turn_choice.currentText() == "180°"

    def test_several_each_turned_keeping_its_flip(self, setup):
        manager, blocks, _ = setup
        blocks[0].set_transform(VideoTransform.HFLIP)
        _pick(manager, blocks[0], blocks[1])

        assert _page(manager).turn_choice.currentText() == "0°"
        assert not _page(manager).flip_buttons[FLIP_ACROSS].isChecked()

        _page(manager).turn_choice.chosen.emit(90)

        assert blocks[0].video_params.transform is VideoTransform.TRANSPOSE
        assert blocks[1].video_params.transform is VideoTransform.ROTATE_90

    def test_several_each_flipped(self, setup):
        manager, blocks, _ = setup
        blocks[0].set_transform(VideoTransform.ROTATE_90)
        _pick(manager, blocks[0], blocks[1])

        _page(manager).flip_buttons[FLIP_UP_DOWN].click()

        assert blocks[0].video_params.transform is VideoTransform.ANTITRANSPOSE
        assert blocks[1].video_params.transform is VideoTransform.VFLIP

    @pytest.mark.parametrize("transform", list(VideoTransform))
    def test_each_transform_is_a_turn_and_a_flip(self, transform):
        assert transform_of(*TRANSFORM_PARTS[transform]) is transform

        for flip in (FLIP_ACROSS, FLIP_UP_DOWN):
            assert flipped(flipped(transform, flip), flip) is transform

        assert turned(turned(transform, 90), TRANSFORM_PARTS[transform][0]) is (
            transform
        )


class TestTheShape:
    def test_custom_shows_its_margins_none_set_yet(self, setup):
        manager, blocks, _ = setup
        page = _page(manager)

        page.crop_box.chosen.emit(CUSTOM_CHOICE)

        assert blocks[0].video_params.crop == NO_CROP
        assert page.crop_box.currentText() == "Custom"
        assert page.custom_crop.isVisibleTo(page)

    def test_custom_is_forgotten_for_another_video(self, setup):
        manager, blocks, _ = setup
        _page(manager).crop_box.chosen.emit(CUSTOM_CHOICE)

        _pick(manager, blocks[1])

        assert _page(manager).crop_box.currentText() == "Off"
        assert not _page(manager).custom_crop.isVisibleTo(_page(manager))

    def test_a_margin_goes_to_the_video_picked_alone(self, setup):
        manager, blocks, _ = setup
        _page(manager).crop_box.chosen.emit(CUSTOM_CHOICE)

        _page(manager).margin_boxes["left"].setValue(100)

        assert blocks[0].video_params.crop == VideoCrop(100, 0, 0, 0)
        assert blocks[1].video_params.crop == NO_CROP
        assert _page(manager).crop_box.currentText() == "Custom"

    def test_a_shape_s_margins_shown(self, setup):
        manager, _, _ = setup
        page = _page(manager)

        assert not page.custom_crop.isVisibleTo(page)

        page.crop_box.chosen.emit("1:1")

        assert page.custom_crop.isVisibleTo(page)
        # a 1920x1080 frame cut square
        assert page.margin_boxes["left"].value() == 420
        assert page.margin_boxes["right"].value() == 420
        assert page.margin_boxes["top"].value() == 0

    def test_a_shape_s_margin_changed_makes_it_custom_from_them(self, setup):
        manager, blocks, _ = setup
        page = _page(manager)
        page.crop_box.chosen.emit("1:1")

        page.margin_boxes["left"].setValue(400)

        assert blocks[0].video_params.crop == VideoCrop(400, 0, 420, 0)
        assert blocks[0].video_params.crop_ratio == ""
        assert page.crop_box.currentText() == "Custom"

    def test_off_no_margins(self, setup):
        manager, _, _ = setup
        page = _page(manager)
        page.crop_box.chosen.emit("1:1")
        page.crop_box.chosen.emit(OFF_CHOICE)

        assert not page.custom_crop.isVisibleTo(page)

    def test_its_preview_when_asked_for(self, setup):
        manager, blocks, _ = setup
        page = _page(manager)
        blocks[0].view.set_crop(VideoCrop(100, 0, 0, 0))
        manager._refresh()

        assert not page.crop_preview.isVisibleTo(page)

        page.crop_preview_button.click()

        assert page.crop_preview.isVisibleTo(page)
        assert page.crop_size.text() == "1820x1080 of 1920x1080"

    def test_linked_the_other_side_follows(self, setup):
        manager, blocks, _ = setup
        page = _page(manager)
        page.crop_box.chosen.emit(CUSTOM_CHOICE)
        page.margin_boxes["left"].setValue(100)

        page.link_buttons["across"].click()
        assert blocks[0].video_params.crop == VideoCrop(100, 0, 100, 0)

        page.margin_boxes["right"].setValue(40)
        assert blocks[0].video_params.crop == VideoCrop(40, 0, 40, 0)

        page.margin_boxes["top"].setValue(10)
        assert blocks[0].video_params.crop == VideoCrop(40, 10, 40, 0)

    def test_linked_one_change_to_undo(self, setup):
        manager, blocks, _ = setup
        page = _page(manager)
        page.crop_box.chosen.emit(CUSTOM_CHOICE)
        page.link_buttons["down"].click()

        page.margin_boxes["top"].setValue(30)
        manager.undo()

        assert blocks[0].video_params.crop == NO_CROP

    def test_a_shape_is_kept_as_picked(self, setup):
        manager, blocks, _ = setup

        _page(manager).crop_box.chosen.emit("4:3")

        assert blocks[0].video_params.crop_ratio == "4:3"
        assert _page(manager).crop_box.currentText() == "4:3"

    def test_custom_keeps_the_shape_s_margins(self, setup):
        manager, blocks, _ = setup
        _page(manager).crop_box.chosen.emit("4:3")

        _page(manager).crop_box.chosen.emit(CUSTOM_CHOICE)

        assert blocks[0].video_params.crop_ratio == ""
        assert blocks[0].video_params.crop == VideoCrop(240, 0, 240, 0)
        assert _page(manager).margin_boxes["left"].value() == 240

    def test_no_crop(self, setup):
        manager, blocks, _ = setup
        _page(manager).crop_box.chosen.emit("4:3")

        _page(manager).crop_box.chosen.emit(OFF_CHOICE)

        assert blocks[0].video_params.crop == NO_CROP
        assert blocks[0].video_params.crop_ratio == ""

    def test_several_get_one_margin_each_keeping_the_rest(self, setup):
        manager, blocks, _ = setup
        for block in blocks:
            block.view.set_crop(VideoCrop(0, 0, 0, 1))
        blocks[1].view.set_crop(VideoCrop(0, 30, 0, 1))
        _pick(manager, blocks[0], blocks[1], blocks[2])

        page = _page(manager)
        assert page.margin_boxes["top"].text() == "—"
        # as far as the smallest frame goes
        assert page.margin_boxes["left"].maximum() == 960

        page.margin_boxes["left"].setValue(50)

        assert [b.video_params.crop for b in blocks] == [
            VideoCrop(50, 0, 0, 1),
            VideoCrop(50, 30, 0, 1),
            VideoCrop(50, 0, 0, 1),
        ]

    def test_an_aspect_ratio(self, setup):
        manager, blocks, _ = setup

        _page(manager).aspect_box.chosen.emit("4:3")

        assert blocks[0].video_params.aspect_ratio == "4:3"

    def test_different_ones_show_none(self, setup):
        manager, blocks, _ = setup
        blocks[1].view.set_aspect_ratio("4:3")

        _pick(manager, blocks[0], blocks[1])

        assert _page(manager).aspect_box.currentIndex() == -1


class TestTheList:
    """A video whose list says the shape to cut it to."""

    def _listed(self, setup):
        manager, blocks, _ = setup
        blocks[0].list_crop_ratio = "4:3"
        blocks[0].video_driver._view = blocks[0].video_driver._view._replace(
            crop_ratio="4:3", is_crop_ratio_listed=True
        )
        manager._refresh()
        return manager, blocks[0]

    def test_it_is_offered_by_its_shape(self, setup):
        manager, _block = self._listed(setup)
        page = _page(manager)

        assert page.crop_box.currentText() == "4:3 (list)"
        assert page.margin_boxes["left"].value() == 240

    def test_its_margins_changed_are_its_own(self, setup):
        manager, block = self._listed(setup)

        _page(manager).margin_boxes["left"].setValue(250)

        assert block.video_params.crop == VideoCrop(250, 0, 240, 0)

    def test_off_is_off_whatever_the_list_says(self, setup):
        manager, block = self._listed(setup)

        _page(manager).crop_box.chosen.emit(OFF_CHOICE)

        assert block.video_params.crop_ratio == NO_CROP_RATIO

    def test_the_list_s_again(self, setup):
        manager, block = self._listed(setup)
        _page(manager).crop_box.chosen.emit(OFF_CHOICE)

        _page(manager).crop_box.chosen.emit(LIST_CHOICE)

        assert block.video_params.crop_ratio == ""
        assert block.video_params.crop == NO_CROP

    def test_default_is_its_own_over_the_list_s(self, setup):
        manager, blocks, _ = setup
        blocks[0].list_aspect_ratio = "4:3"
        manager._refresh()

        assert _page(manager).aspect_box.currentText() == "4:3 (list)"

        _page(manager).aspect_box.chosen.emit(OWN_CHOICE)

        assert blocks[0].video_params.aspect_ratio == OWN_ASPECT_RATIO


class TestZoomAndPosition:
    def test_zoomed(self, setup):
        manager, blocks, _ = setup

        _zoom(manager).zoom_slider._set_by_viewer(150)

        assert blocks[0].video_params.scale == 1.5
        assert blocks[1].video_params.scale == 1.0
        assert _zoom(manager).zoom_box.text() == "150%"
        # as a zoom on the cell, for the others where views are synced
        blocks[0].sync_view.emit.assert_called()

    def test_typed_with_its_unit_or_without(self, setup):
        manager, _, _ = setup
        box = _zoom(manager).zoom_box

        assert box.valueFromText("250%") == 250
        assert box.valueFromText("250") == 250

    def test_to_the_pointer(self, setup):
        manager, blocks, _ = setup

        _zoom(manager).zoom_to_cursor.click()

        assert blocks[0].video_params.is_zoom_to_cursor

    def test_aligned(self, setup):
        manager, blocks, _ = setup
        page = _zoom(manager)

        page.anchor_buttons[VideoAnchor.TOP].click()

        assert blocks[0].video_params.anchor is VideoAnchor.TOP
        assert page.anchor_buttons[VideoAnchor.TOP].isChecked()
        assert not page.anchor_buttons[VideoAnchor.CENTER].isChecked()
        # nowhere to go but down
        assert page.shift_boxes["y"].minimum() == 0
        assert page.shift_boxes["y"].maximum() == 840

    def test_moved_by_its_slider_and_back(self, setup):
        manager, blocks, _ = setup

        _zoom(manager).shift_sliders["y"]._set_by_viewer(100)
        assert blocks[0].video_params.shift == VideoShift(0, 100)
        assert _zoom(manager).shift_boxes["y"].value() == 100

        _zoom(manager).shift_reset.click()
        assert blocks[0].video_params.shift == NO_SHIFT

    def test_moved_by_its_box(self, setup):
        manager, blocks, _ = setup

        _zoom(manager).shift_boxes["y"].setValue(-100)

        assert blocks[0].video_params.shift == VideoShift(0, -100)

    def test_several_moved_each_within_its_own_room(self, setup):
        manager, blocks, _ = setup
        _pick(manager, blocks[0], blocks[2])

        # the bigger one's room
        assert _zoom(manager).shift_boxes["y"].minimum() == -420

        _zoom(manager).shift_boxes["y"].setValue(-300)

        assert blocks[0].video_params.shift == VideoShift(0, -300)
        assert blocks[2].video_params.shift == VideoShift(0, -210)

    def test_past_the_edges(self, setup):
        manager, blocks, _ = setup

        _zoom(manager).past_edges.click()

        assert blocks[0].video_params.is_shift_past_edges
        assert _zoom(manager).shift_boxes["x"].isEnabled()

    def test_the_preview_is_the_first_one_s_cell(self, setup):
        manager, _, _ = setup
        page = _zoom(manager)

        page.position_preview_button.click()

        assert page.position_preview.isVisibleTo(page)
        assert page.position_preview.pane == (900, 900)
        assert page.position_preview.picture.height() == pytest.approx(506.25)


class TestZoomSynced:
    """Where views are synced (the Sync menu's Zoom and Position), one
    zoom and position for all: the card says so, and gives none their own."""

    def test_said_and_none_its_own(self, setup):
        manager, blocks, _ctx = setup
        zoom = _zoom(manager)
        _pick(manager, blocks[0], blocks[1])
        assert not zoom.sync_chip.is_on
        assert zoom.each.buttons["zoom"].isEnabled()

        PlaylistSettings().set("playlist/view_sync", True)
        manager._refresh()

        assert zoom.sync_chip.is_on
        assert not zoom.each.buttons["zoom"].isEnabled()
        assert not zoom.each.buttons["x"].isEnabled()

    def test_said_with_no_picture_picked(self, setup):
        manager, blocks, _ctx = setup
        PlaylistSettings().set("playlist/view_sync", True)
        blocks[0].is_video_initialized = False

        _pick(manager, blocks[0])

        assert _zoom(manager).sync_chip.is_on

    def test_no_two_rows_in_one_place(self, setup):
        manager, _, _ = setup

        for page in (_zoom(manager), _page(manager)):
            for card in page.cards:
                grid = card.grid
                places = [grid.getItemPosition(i)[:2] for i in range(grid.count())]
                assert len(places) == len(set(places)), card

    def test_turned_on_and_off_with_its_switch(self, setup):
        """As the Sync menu's Zoom and Position does it."""

        manager, _, _ctx = setup
        actions = {
            "sync.view": Mock(
                trigger=lambda: PlaylistSettings().set(
                    "playlist/view_sync",
                    not PlaylistSettings().get("playlist/view_sync"),
                )
            )
        }
        manager._app.actions = SimpleNamespace(by_id=actions)
        zoom = _zoom(manager)
        chip = zoom.sync_chip

        chip.click()

        assert PlaylistSettings().get("playlist/view_sync")
        assert chip.is_on
        assert chip.toolTip() == "Zoom and position are synced: all videos follow."
        assert not zoom.each.buttons["zoom"].isEnabled()

        chip.click()

        # each its own zoom again
        assert not chip.is_on
        assert zoom.each.buttons["zoom"].isEnabled()

    def test_zoomed_by_the_first_the_others_following(self, setup):
        manager, blocks, _ctx = setup
        PlaylistSettings().set("playlist/view_sync", True)
        _pick(manager, blocks[0], blocks[1])
        followed = []
        blocks[0].sync_view.emit.side_effect = lambda synced: followed.append(synced)

        _zoom(manager).zoom_slider._set_by_viewer(150)

        assert blocks[0].video_params.scale == 1.5
        # not zoomed itself: Sync's to give it the first's
        assert blocks[1].video_params.scale == 1.0
        assert len(followed) == 1
        blocks[1].sync_view.emit.assert_not_called()

    def test_the_followers_undone_with_it(self, setup):
        manager, blocks, _ctx = setup
        PlaylistSettings().set("playlist/view_sync", True)

        def follow(_synced):
            # as Sync does: the others to the leader's zoom
            for block in blocks[1:]:
                block.video_params.scale = blocks[0].video_params.scale

        blocks[0].sync_view.emit.side_effect = follow

        _zoom(manager).zoom_slider._set_by_viewer(150)
        assert [b.video_params.scale for b in blocks] == [1.5] * 3

        manager.undo()

        assert [b.video_params.scale for b in blocks] == [1.0] * 3

    def test_its_reset_followed(self, setup):
        manager, blocks, _ctx = setup
        PlaylistSettings().set("playlist/view_sync", True)

        def follow(_synced):
            for block in blocks[1:]:
                block.video_params.scale = blocks[0].video_params.scale

        blocks[0].sync_view.emit.side_effect = follow
        _zoom(manager).zoom_slider._set_by_viewer(150)

        _zoom(manager).card_resets["zoom"].click()

        # not the first alone: all of them
        assert [b.video_params.scale for b in blocks] == [1.0] * 3


class TestEachVideosZoom:
    def test_a_video_s_zoom_alone(self, setup):
        manager, blocks, _ = setup
        zoom = _zoom(manager)
        _pick(manager, blocks[0], blocks[1])
        zoom.each.buttons["zoom"].click()
        panel = zoom.each.panels["zoom"]

        assert zoom.each.buttons["zoom"].isVisibleTo(zoom)
        assert panel.isVisibleTo(zoom)

        panel.boxes[blocks[1].video_id].setValue(150)

        assert blocks[0].video_params.scale == 1
        assert blocks[1].video_params.scale == 1.5
        assert panel.shift_text.text() == "±0%"

    def test_each_its_own_not_followed_where_views_are_synced(self, setup):
        """Synced views follow a zoom on one cell; a zoom given each video
        of its own is not one for them to follow."""

        manager, blocks, _ = setup
        zoom = _zoom(manager)
        _pick(manager, blocks[0], blocks[1])
        for block in blocks:
            block.sync_view.reset_mock()
        zoom.each.buttons["zoom"].click()

        zoom.each.panels["zoom"].boxes[blocks[1].video_id].setValue(150)

        assert blocks[1].video_params.scale == 1.5
        for block in blocks:
            block.sync_view.emit.assert_not_called()

    def test_a_row_with_nowhere_to_go_greyed_out(self, setup):
        manager, blocks, _ = setup
        zoom = _zoom(manager)
        _pick(manager, blocks[0], blocks[2])
        zoom.zoom_slider._set_by_viewer(200)
        _pick(manager, blocks[0], blocks[2])
        blocks[2].view.set_scale(1.0, True)
        manager._refresh()
        zoom.each.buttons["x"].click()

        panel = zoom.each.panels["x"]
        assert panel.sliders[blocks[0].video_id].isEnabled()
        assert not panel.sliders[blocks[2].video_id].isEnabled()
        assert not panel.boxes[blocks[2].video_id].isEnabled()

    def test_greyed_out_its_panel_closes(self, setup):
        manager, blocks, _ = setup
        zoom = _zoom(manager)
        _pick(manager, blocks[0], blocks[2])
        zoom.zoom_slider._set_by_viewer(200)
        zoom.each.buttons["x"].click()
        assert zoom.each.panels["x"].isVisibleTo(zoom)

        zoom.zoom_slider._set_by_viewer(100)

        assert not zoom.each.buttons["x"].isEnabled()
        assert not zoom.each.buttons["x"].isChecked()
        assert not zoom.each.panels["x"].isVisibleTo(zoom)

    def test_one_open_in_the_whole_window(self, setup):
        manager, blocks, _ = setup
        zoom = _zoom(manager)
        window = manager._window
        _pick(manager, blocks[0], blocks[1])
        window.each.buttons["brightness"].click()

        zoom.each.buttons["zoom"].click()

        assert zoom.each is window.each
        assert zoom.each.panels["zoom"].isVisibleTo(window)
        assert not window.each.panels["brightness"].isVisibleTo(window)

    def test_each_offset_held_to_its_own_range(self, setup):
        manager, blocks, _ = setup
        zoom = _zoom(manager)
        _pick(manager, blocks[0], blocks[2])
        for block in (blocks[0], blocks[2]):
            block.manual_view("view.set_scale", 2.0, True)
        manager._refresh()

        zoom.each.buttons["x"].click()
        panel = zoom.each.panels["x"]
        ranges = [(s._minimum, s._maximum) for s in panel.sliders.values()]
        expected = [
            (low.X, high.X)
            for low, high in (
                blocks[0].video_driver.shift_range(),
                blocks[2].video_driver.shift_range(),
            )
        ]

        assert ranges == expected
        assert ranges[0] != ranges[1]


class TestDeinterlace:
    def _picture(self, manager):
        manager._window.show_card("picture")
        return manager._window

    def test_as_it_is(self, setup):
        manager, _, _ = setup
        window = self._picture(manager)

        assert window.deinterlace_choice.currentText() == "Automatic"
        assert window.deinterlace_mode_box.currentText() == "Auto"
        assert window.deinterlace_mode_box.isEnabled()

    def test_set_for_the_videos_picked(self, setup):
        manager, blocks, _ = setup
        window = self._picture(manager)
        _pick(manager, blocks[0], blocks[1])

        window.deinterlace_choice.chosen.emit(VideoDeinterlace.OFF)

        assert [b.video_params.deinterlace for b in blocks] == [
            VideoDeinterlace.OFF,
            VideoDeinterlace.OFF,
            VideoDeinterlace.AUTO,
        ]
        # no mode for none
        assert not window.deinterlace_mode_box.isEnabled()

    def test_a_mode(self, setup):
        manager, blocks, _ = setup
        window = self._picture(manager)

        window.deinterlace_mode_box.chosen.emit(VideoDeinterlaceMode.BOB)

        assert blocks[0].video_params.deinterlace_mode is VideoDeinterlaceMode.BOB

    def test_not_undone(self, setup):
        manager, _blocks, _ = setup
        window = self._picture(manager)

        window.deinterlace_choice.chosen.emit(VideoDeinterlace.ON)

        assert not window.undo_button.isEnabled()

    def test_a_mode_this_mpv_can_t_have_is_greyed_out(self, setup):
        manager, _, _ = setup
        window = self._picture(manager)

        window.show_picked(
            PickedState(
                deinterlace=[VideoDeinterlace.ON],
                deinterlace_mode=[VideoDeinterlaceMode.AUTO],
                unavailable_modes=frozenset({VideoDeinterlaceMode.BOB}),
            )
        )

        names = list(deinterlace_modes())
        model = window.deinterlace_mode_box.model()
        assert not model.item(names.index(VideoDeinterlaceMode.BOB)).isEnabled()
        assert model.item(names.index(VideoDeinterlaceMode.YADIF)).isEnabled()


class TestUndo:
    def test_a_slider_s_move_is_one_change(self, setup):
        manager, blocks, _ = setup
        slider = _zoom(manager).zoom_slider

        for zoom in (120, 140, 160):
            slider._set_by_viewer(zoom)
        manager.undo()

        assert blocks[0].video_params.scale == 1.0

    def test_undone_and_done_again(self, setup):
        manager, blocks, _ = setup
        _page(manager).crop_box.chosen.emit("4:3")
        _zoom(manager).anchor_buttons[VideoAnchor.TOP].click()

        manager.undo()
        assert blocks[0].video_params.anchor is VideoAnchor.CENTER
        assert blocks[0].video_params.crop_ratio == "4:3"

        manager.undo()
        assert blocks[0].video_params.crop_ratio == ""

        manager.redo()
        assert blocks[0].video_params.crop_ratio == "4:3"

    def test_a_fit_undone(self, setup):
        manager, blocks, _ = setup
        _page(manager).view_mode_choice.chosen.emit(VideoCellViewMode.STRETCH)

        manager.undo()

        assert blocks[0].video_params.cell_view_mode is VideoCellViewMode.FIT

    def test_all_pages_in_the_order_changed(self, setup):
        manager, blocks, _ = setup
        _zoom(manager).zoom_slider._set_by_viewer(200)
        manager._window.show_card("picture")
        manager._window.sliders["hue"]._set_by_viewer(20)

        manager.undo()
        assert blocks[0].video_params.picture.hue == 0
        assert blocks[0].video_params.scale == 2.0

        manager.undo()
        assert blocks[0].video_params.scale == 1.0

    def test_only_what_it_changed_put_back(self, setup):
        """Not what was changed since, from the menu with the window closed."""

        manager, blocks, _ = setup
        _zoom(manager).zoom_slider._set_by_viewer(200)
        manager._window.close()
        blocks[0].view.set_aspect_ratio("4:3", is_silent=True)
        manager.open_view_for_active()

        manager.undo()
        assert blocks[0].video_params.scale == 1.0
        assert blocks[0].video_params.aspect_ratio == "4:3"

        manager.redo()
        assert blocks[0].video_params.scale == 2.0
        assert blocks[0].video_params.aspect_ratio == "4:3"

    def test_only_the_picture_s_values_it_changed_put_back(self, setup):
        manager, blocks, _ = setup
        manager._window.show_card("picture")
        manager._window.sliders["hue"]._set_by_viewer(20)
        manager._window.close()
        blocks[0].set_picture(
            blocks[0].video_params.picture.model_copy(update={"contrast": 30})
        )
        manager.open_for_active()

        manager.undo()

        assert blocks[0].video_params.picture.hue == 0
        assert blocks[0].video_params.picture.contrast == 30

    def test_a_track_is_not_a_change_to_undo(self, setup):
        manager, _, _ = setup

        _page(manager).track_box.chosen.emit(NO_TRACK)

        assert not manager._window.undo_button.isEnabled()


class TestChangesOnTheCell:
    """Made with the window open: a change to undo in it."""

    def test_a_zoom_on_the_cell_undone(self, setup):
        manager, blocks, _ = setup

        blocks[1].view.set_scale(2.0)
        manager._refresh()
        manager.undo()

        assert blocks[1].video_params.scale == 1.0

    def test_a_drag_is_one_change(self, setup):
        manager, blocks, _ = setup
        blocks[0].view.set_scale(3.0)
        manager._refresh()

        for y in (10, 20, 30):
            blocks[0].view.set_shift(VideoShift(0, y))
            manager._refresh()
        manager.undo()

        assert blocks[0].video_params.shift == NO_SHIFT
        assert blocks[0].video_params.scale == 3.0

    def test_a_picture_changed_by_a_key(self, setup):
        manager, blocks, _ = setup

        blocks[2].set_picture(
            blocks[2].video_params.picture.model_copy(update={"hue": 9})
        )
        manager._refresh()
        manager.undo()

        assert blocks[2].video_params.picture.hue == 0

    def test_the_window_s_own_change_is_not_twice(self, setup):
        manager, blocks, _ = setup

        _zoom(manager).zoom_slider._set_by_viewer(200)
        manager._refresh()
        manager.undo()

        assert blocks[0].video_params.scale == 1.0
        assert not manager._window.undo_button.isEnabled()

    def test_a_view_followed_late_is_not_one(self, setup):
        """As a stream's frame size comes, synced: the app's doing."""

        manager, blocks, _ = setup
        _zoom(manager).zoom_slider._set_by_viewer(200)
        manager.undo()

        blocks[1].view.take_followed(
            ViewParams(scale=3.0, anchor=VideoAnchor.TOP, shift=VideoShift(0, 9))
        )
        manager._refresh()

        assert manager._window.redo_button.isEnabled()
        assert not manager._window.undo_button.isEnabled()

    def test_not_while_it_is_closed(self, setup):
        manager, blocks, _ = setup
        manager._window.close()

        blocks[1].view.set_scale(2.0)
        manager.open_for_active()

        assert not manager._window.undo_button.isEnabled()


class TestCopyApplyReset:
    def _shaped(self, manager):
        page = _page(manager)
        page.flip_buttons[FLIP_ACROSS].click()
        page.view_mode_choice.chosen.emit(VideoCellViewMode.FILL)

    def _zoomed_and_moved(self, manager):
        page = _zoom(manager)
        page.zoom_slider._set_by_viewer(200)
        page.shift_boxes["x"].setValue(-300)
        page.shift_boxes["y"].setValue(50)

    def _apply(self, manager, groups):
        manager._window.apply_to_all_asked.emit(frozenset(groups))

    def test_the_zoom_to_all_the_same_size_to_the_pixel(self, setup):
        manager, blocks, _ = setup
        blocks[1].video_driver.resize(900, 900)
        self._zoomed_and_moved(manager)

        manager._window.apply_card.give()

        params = blocks[1].video_params
        assert params.scale == 2.0
        assert params.shift == VideoShift(-300, 50)

    def test_the_zoom_to_all_another_size_the_same_share(self, setup):
        manager, blocks, _ = setup
        self._zoomed_and_moved(manager)

        manager._window.apply_card.give()

        params = blocks[2].video_params
        assert params.scale == 2.0
        # half the frame, half the pixels
        assert params.shift == VideoShift(-150, 25)

    def test_the_zoom_and_shift_where_the_frame_was_not_known(self, setup):
        """Copied from a video whose part of the picture shown wasn't known:
        its numbers as they are."""

        manager, blocks, _ = setup
        page = _zoom(manager)
        page.anchor_buttons[VideoAnchor.LEFT].click()
        page.zoom_slider._set_by_viewer(200)
        page.shift_boxes["y"].setValue(40)
        shift = blocks[0].video_params.shift
        blocks[0].view.synced = lambda: None

        self._apply(manager, {ZOOM})

        params = blocks[1].video_params
        assert params.anchor is VideoAnchor.LEFT
        assert params.scale == 2.0
        assert params.shift == shift != NO_SHIFT

    def test_the_groups_ticked_alone(self, setup):
        manager, blocks, _ = setup
        self._shaped(manager)
        self._zoomed_and_moved(manager)

        self._apply(manager, {ZOOM})

        assert blocks[1].video_params.transform is VideoTransform.NONE
        assert blocks[1].video_params.cell_view_mode is VideoCellViewMode.FIT
        assert blocks[1].video_params.scale == 2.0

    def test_the_turn_without_the_crop(self, setup):
        manager, blocks, _ = setup
        self._shaped(manager)
        _page(manager).crop_box.chosen.emit("4:3")

        self._apply(manager, {TURN, VIEW_MODE})

        params = blocks[1].video_params
        assert params.transform is VideoTransform.HFLIP
        assert params.cell_view_mode is VideoCellViewMode.FILL
        assert params.crop_ratio == ""
        assert params.scale == 1.0

    def test_the_aspect_ratio_without_the_turn(self, setup):
        manager, blocks, _ = setup
        self._shaped(manager)
        _page(manager).aspect_box.chosen.emit("1:1")

        self._apply(manager, {ASPECT})

        params = blocks[1].video_params
        assert params.aspect_ratio == "1:1"
        assert params.transform is VideoTransform.NONE

    def test_the_picture_and_the_view_one_change(self, setup):
        manager, blocks, _ = setup
        self._shaped(manager)
        manager._window.show_card("picture")
        manager._window.sliders["hue"]._set_by_viewer(20)

        self._apply(manager, {ADJUST, TURN})
        assert blocks[1].video_params.picture.hue == 20
        manager.undo()

        assert blocks[1].video_params.picture.hue == 0
        assert blocks[1].video_params.transform is VideoTransform.NONE

    def test_deinterlacing_where_ticked(self, setup):
        manager, blocks, _ = setup
        blocks[0].set_deinterlace(VideoDeinterlace.ON)

        self._apply(manager, {ADJUST})
        assert blocks[1].video_params.deinterlace is VideoDeinterlace.AUTO

        self._apply(manager, {DEINTERLACE})
        assert blocks[1].video_params.deinterlace is VideoDeinterlace.ON

    def test_the_crop_s_margins_held_to_a_smaller_frame(self, setup):
        manager, blocks, _ = setup
        _page(manager).crop_box.chosen.emit(CUSTOM_CHOICE)
        _page(manager).margin_boxes["left"].setValue(1500)

        self._apply(manager, {CROP})

        assert blocks[2].video_params.crop == VideoCrop(960, 0, 0, 0)

    def test_copied_and_pasted(self, setup):
        manager, blocks, _ = setup
        _page(manager).aspect_box.chosen.emit("1:1")
        manager._window.copy_button.click()

        _pick(manager, blocks[1], blocks[2])
        manager._window.paste_card.give()

        assert [b.video_params.aspect_ratio for b in blocks] == ["1:1"] * 3

    def test_copied_on_one_page_pasted_on_another(self, setup):
        manager, blocks, _ = setup
        self._zoomed_and_moved(manager)
        manager._window.copy_button.click()

        _pick(manager, blocks[1])
        manager._window.show_card("picture")

        assert manager._window.paste_button.isEnabled()
        manager._window.paste_card.give()
        assert blocks[1].video_params.scale == 2.0

    def test_one_showing_no_picture_gives_its_picture_alone(self, setup):
        manager, blocks, _ = setup
        blocks[0].set_picture(VideoPicture(hue=30))
        blocks[0].view.set_scale(2.0)
        blocks[0].is_video_initialized = False

        self._apply(manager, {ADJUST, ZOOM})

        assert blocks[1].video_params.picture.hue == 30
        assert blocks[1].video_params.scale == 1.0

    def test_reset_the_shape_as_new_videos_are(self, setup):
        manager, blocks, _ = setup
        PlaylistSettings().set("video_defaults/transform", VideoTransform.VFLIP)
        self._zoomed_and_moved(manager)
        self._shaped(manager)
        _page(manager).crop_box.chosen.emit("4:3")

        assert manager._window.card_resets["view"].isEnabled()
        manager._window.card_resets["view"].click()

        assert blocks[0].view.state() == ViewState(
            aspect_ratio="",
            crop_ratio="",
            crop=NO_CROP,
            transform=VideoTransform.VFLIP,
            # each card its own
            cell_view_mode=VideoCellViewMode.FILL,
            scale=2.0,
            anchor=VideoAnchor.CENTER,
            shift=VideoShift(-300, 50),
            is_shift_past_edges=False,
            is_zoom_to_cursor=False,
        )

    def test_reset_the_view_mode_with_the_shape(self, setup):
        manager, blocks, _ = setup
        self._shaped(manager)
        _page(manager).view_mode_choice.chosen.emit(VideoCellViewMode.STRETCH)

        manager._window.card_resets["view"].click()

        # the New Videos default
        assert blocks[0].video_params.cell_view_mode is VideoCellViewMode.FILL
        assert blocks[0].video_params.transform is not VideoTransform.HFLIP

    def test_reset_the_zoom_and_position(self, setup):
        manager, blocks, _ = setup
        self._zoomed_and_moved(manager)
        _zoom(manager).anchor_buttons[VideoAnchor.TOP].click()
        _zoom(manager).past_edges.click()

        manager._window.card_resets["zoom"].click()

        state = blocks[0].view.state()
        assert (state.scale, state.anchor, state.shift, state.is_shift_past_edges) == (
            1.0,
            VideoAnchor.CENTER,
            NO_SHIFT,
            False,
        )

    @pytest.mark.parametrize("is_focused", [False, True])
    def test_the_wheel_over_a_list_scrolls_the_page(self, setup, is_focused):
        """Even once picked from, when it keeps the focus."""

        manager, _, _ = setup
        window = manager._window
        window.resize(window.width(), 560)
        QApplication.processEvents()
        box = _page(manager).aspect_box
        box.hasFocus = lambda: is_focused

        wheel_over(box, -120)

        assert box.currentIndex() == 0
        assert window.video_scroll.verticalScrollBar().value() > 0

    def test_nothing_to_reset_greyed_out(self, setup):
        manager, _, _ = setup
        _page(manager)
        resets = manager._window.card_resets
        # their view mode not a new video's, as the shape is
        resets["view"].click()

        assert not resets["view"].isEnabled()
        assert not resets["zoom"].isEnabled()

    def test_one_not_showing_a_picture_is_left_alone(self, setup):
        manager, blocks, _ = setup
        blocks[1].is_video_initialized = False
        _zoom(manager).zoom_slider._set_by_viewer(200)

        manager._window.apply_card.give()

        assert blocks[1].video_params.scale == 1.0
        assert blocks[2].video_params.scale == 2.0


def _crop_block(size=(640, 360), transform=VideoTransform.NONE, **track):
    track = SimpleNamespace(
        video_dimensions=size,
        is_turned=track.get("is_turned", False),
        pixel_aspect=track.get("pixel_aspect", 1),
    )
    block = SimpleNamespace(
        video_tracks={1: track},
        video_params=SimpleNamespace(video_track_id=1, transform=transform),
        shown_aspect_ratio="",
    )
    return ViewControl(block)


def _crop_frame(view, crop=NO_CROP):
    size, shape = view.crop_frame()
    return CropFrame(size, shape, crop)


class TestTheCropsFrame:
    def test_unknown_is_none(self):
        view = _crop_block((0, 0))

        assert view.crop_frame()[0] == (0, 0)

    def test_a_rotated_frame_is_cut_along_the_picture_on_screen(self):
        """VLC keeps a rotated frame at its unrotated size, the turned
        picture squeezed into it, and crops it after turning: Left takes
        from the frame's 640 across, which span the picture's 360."""

        view = _crop_block(transform=VideoTransform.ROTATE_90)

        frame = _crop_frame(view, VideoCrop(160, 0, 0, 0))

        assert frame.size == (640, 360)
        assert crop_sizes(frame) == ((360, 640), (270, 640))

    def test_a_turned_file_is_cut_as_it_is_shown(self):
        view = _crop_block(is_turned=True)

        frame = _crop_frame(view)

        assert frame.size == (360, 640)
        assert crop_sizes(frame) == ((360, 640), (360, 640))

    def test_a_video_of_wide_pixels_is_sized_as_it_is_shown(self):
        """320x360 of pixels twice as wide as tall is a 640x360 picture: the
        margins are in the video's own pixels, 40 of them 80 on screen."""

        view = _crop_block((320, 360), pixel_aspect=2)

        frame = _crop_frame(view, VideoCrop(40, 0, 0, 0))

        assert crop_sizes(frame) == ((640, 360), (560, 360))


def _drag(widget, start: QPointF, end: QPointF, steps: int = 4):
    """Pressed at start, moved there in steps, let go."""

    left = Qt.MouseButton.LeftButton
    QTest.mousePress(widget, left, Qt.KeyboardModifier.NoModifier, start.toPoint())
    for step in range(1, steps + 1):
        at = start + (end - start) * (step / steps)
        QTest.mouseMove(widget, at.toPoint())
    QTest.mouseRelease(widget, left, Qt.KeyboardModifier.NoModifier, end.toPoint())


def _position_preview(manager):
    page = _zoom(manager)
    page.position_preview_button.click()
    QApplication.processEvents()
    return page.position_preview


def _held_on_preview(preview):
    """What a preview's drag takes hold of, where it is on it."""

    return preview._held_rect(preview._mapping())


def _on_preview(preview, rect):
    shown = _on_canvas(rect, preview._mapping())
    return tuple(
        round(n, 1) for n in (shown.x(), shown.y(), shown.width(), shown.height())
    )


class TestThePositionPreviewDragged:
    """The cell's box the handle, over the picture, as the crop's."""

    def test_unzoomed_the_box_moves_the_picture_in_its_bars(self, setup):
        manager, blocks, _ = setup
        preview = _position_preview(manager)
        was = preview.picture.y()
        box = _held_on_preview(preview)

        _drag(preview, box.center(), box.center() + QPointF(0, 8))

        # the picture the other way in the cell
        assert preview.picture.y() < was
        assert blocks[0].video_params.shift.Y != 0

    def test_zoomed_in_the_cell_s_box_moves_over_the_picture(self, setup):
        manager, blocks, _ = setup
        _zoom(manager).zoom_box.setValue(200)
        preview = _position_preview(manager)
        was = preview.picture.x()
        box = _held_on_preview(preview)

        _drag(preview, box.center(), box.center() + QPointF(8, 0))

        # the picture the other way in the cell
        assert preview.picture.x() < was
        assert blocks[0].video_params.shift.Y == 0

    def test_what_stays_stays_through_the_drag(self, setup):
        manager, _, _ = setup
        _zoom(manager).zoom_box.setValue(200)
        preview = _position_preview(manager)
        picture = _on_preview(preview, preview.picture)
        box = _held_on_preview(preview)
        left, plain = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier

        QTest.mousePress(preview, left, plain, box.center().toPoint())
        QTest.mouseMove(preview, (box.center() + QPointF(8, 4)).toPoint())

        assert _on_preview(preview, preview.picture) == picture
        assert _held_on_preview(preview).center().x() > box.center().x()

        QTest.mouseRelease(
            preview, left, plain, (box.center() + QPointF(8, 4)).toPoint()
        )

        assert _on_preview(preview, preview.picture) == picture
        assert _held_on_preview(preview).center().x() > box.center().x()

    def test_all_picked_given_the_same(self, setup):
        manager, blocks, _ = setup
        _pick(manager, blocks[0], blocks[1])
        _zoom(manager).zoom_box.setValue(200)
        preview = _position_preview(manager)
        box = _held_on_preview(preview)

        _drag(preview, box.center(), box.center() + QPointF(8, 0))

        assert blocks[0].video_params.shift.X != 0
        assert blocks[1].video_params.shift == blocks[0].video_params.shift

    def test_a_drag_is_one_change_to_undo(self, setup):
        manager, blocks, _ = setup
        _zoom(manager).zoom_box.setValue(200)
        preview = _position_preview(manager)
        box = _held_on_preview(preview)

        _drag(preview, box.center(), box.center() + QPointF(8, 4), steps=6)
        manager.undo()

        assert blocks[0].video_params.shift == VideoShift(0, 0)
        assert blocks[0].video_params.scale == 2

    def test_unzoomed_the_box_made_smaller_zooms_in(self, setup):
        manager, blocks, _ = setup
        preview = _position_preview(manager)
        box = _held_on_preview(preview)

        _drag(preview, box.bottomRight(), box.bottomRight() - QPointF(20, 20))

        assert blocks[0].video_params.scale > 1
        assert _zoom(manager).zoom_box.value() > 100

    def test_the_box_made_smaller_zooms_in(self, setup):
        manager, blocks, _ = setup
        _zoom(manager).zoom_box.setValue(200)
        preview = _position_preview(manager)
        box = _held_on_preview(preview)
        side = QPointF(box.right(), box.center().y())

        _drag(preview, side, side - QPointF(box.width() / 3, 0))

        assert blocks[0].video_params.scale > 2

    def test_the_box_made_bigger_zooms_out(self, setup):
        manager, blocks, _ = setup
        _zoom(manager).zoom_box.setValue(300)
        preview = _position_preview(manager)
        box = _held_on_preview(preview)

        _drag(preview, box.topLeft(), box.topLeft() - QPointF(box.width() / 3, 0))

        assert 1 < blocks[0].video_params.scale < 3

    def test_the_pointer_shows_what_it_would_take(self, setup):
        manager, _, _ = setup
        preview = _position_preview(manager)
        box = _held_on_preview(preview)

        for at, cursor in (
            (box.center(), Qt.CursorShape.OpenHandCursor),
            (box.bottomRight(), Qt.CursorShape.SizeFDiagCursor),
            (QPointF(box.right(), box.center().y()), Qt.CursorShape.SizeHorCursor),
            # beside the cell's box
            (QPointF(box.left() - 10, box.center().y()), Qt.CursorShape.ArrowCursor),
        ):
            QTest.mouseMove(preview, at.toPoint())
            assert preview.cursor().shape() == cursor

    def test_the_wheel_beside_the_cell_left_to_the_page(self, setup):
        """Not taken: Qt gives it to the page then (a wheel the system sent;
        one sent as here goes no further)."""

        manager, blocks, _ = setup
        preview = _position_preview(manager)
        preview.setFocus(Qt.FocusReason.MouseFocusReason)
        box = _held_on_preview(preview)

        for at, is_taken in (
            (QPointF(box.left() - 10, box.center().y()), False),
            (box.center(), True),
        ):
            wheel = wheel_over(preview, 120, at)

            assert wheel.isAccepted() is is_taken
            assert (blocks[0].video_params.scale > 1) is is_taken

    def test_the_wheel_zooms_once_it_is_clicked(self, setup):
        manager, blocks, _ = setup
        preview = _position_preview(manager)

        wheel_over(preview, 120)
        assert blocks[0].video_params.scale == 1

        preview.setFocus(Qt.FocusReason.MouseFocusReason)
        wheel_over(preview, 120)
        assert blocks[0].video_params.scale > 1

    def test_a_touchpad_s_small_turns_add_up_to_a_notch(self, setup):
        manager, blocks, _ = setup
        preview = _position_preview(manager)
        preview.setFocus(Qt.FocusReason.MouseFocusReason)

        for _ in range(3):
            wheel_over(preview, 30)
        assert blocks[0].video_params.scale == 1

        wheel_over(preview, 30)
        assert blocks[0].video_params.scale > 1

    def test_the_wheel_after_a_drag_is_a_change_of_its_own(self, setup):
        manager, blocks, _ = setup
        preview = _position_preview(manager)
        box = _held_on_preview(preview)
        _drag(preview, box.bottomRight(), box.bottomRight() - QPointF(20, 20))
        dragged = blocks[0].video_params.scale

        preview.setFocus(Qt.FocusReason.MouseFocusReason)
        wheel_over(preview, 120)
        assert blocks[0].video_params.scale > dragged

        manager.undo()
        assert blocks[0].video_params.scale == dragged

    def test_a_drag_held_still_is_still_one_change(self, setup, monkeypatch):
        manager, blocks, _ = setup
        now = [100.0]
        monkeypatch.setattr(
            "gridplayer.player.managers.video_parameters.time.monotonic",
            lambda: now[0],
        )
        _zoom(manager).zoom_box.setValue(200)
        preview = _position_preview(manager)
        box = _held_on_preview(preview)
        left, plain = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
        now[0] += 5

        QTest.mousePress(preview, left, plain, box.center().toPoint())
        QTest.mouseMove(preview, (box.center() + QPointF(4, 0)).toPoint())
        now[0] += 5
        QTest.mouseMove(preview, (box.center() + QPointF(8, 0)).toPoint())
        QTest.mouseRelease(
            preview, left, plain, (box.center() + QPointF(8, 0)).toPoint()
        )
        manager.undo()

        assert blocks[0].video_params.shift == VideoShift(0, 0)
        assert blocks[0].video_params.scale == 2

    @pytest.mark.parametrize("is_hidden", [False, True])
    def test_a_drag_let_go_unseen_ends(self, setup, is_hidden):
        manager, blocks, _ = setup
        _zoom(manager).zoom_box.setValue(200)
        preview = _position_preview(manager)
        box = _held_on_preview(preview)
        QTest.mousePress(
            preview,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            box.center().toPoint(),
        )

        if is_hidden:
            preview.hide()
            preview.show()
        at = box.center() + QPointF(8, 0)
        QApplication.sendEvent(
            preview,
            QMouseEvent(
                QEvent.Type.MouseMove,
                at,
                QPointF(preview.mapToGlobal(at)),
                Qt.MouseButton.NoButton,
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier,
            ),
        )

        assert blocks[0].video_params.shift == VideoShift(0, 0)

    def test_each_picked_zoomed_about_the_same_point_of_its_cell(self, setup):
        """The second's cell is half the size: its offset about half the
        first's, within what it can take."""

        manager, blocks, _ = setup
        _pick(manager, blocks[0], blocks[2])
        preview = _position_preview(manager)
        box = _held_on_preview(preview)

        _drag(preview, box.topLeft(), box.topLeft() + QPointF(20, 20))

        first, second = blocks[0].video_params, blocks[2].video_params
        assert first.scale == second.scale > 1
        assert first.shift != VideoShift(0, 0)
        assert second.shift.X == pytest.approx(first.shift.X / 2, abs=8)
        lowest, highest = blocks[2].video_driver.shift_range()
        assert lowest.X <= second.shift.X <= highest.X


def _crop_preview(manager, crop=NO_CROP):
    page = _page(manager)
    page.crop_box.chosen.emit(CUSTOM_CHOICE)
    if crop != NO_CROP:
        for name, value in zip(("left", "top", "right", "bottom"), crop):
            if value:
                page.margin_boxes[name].setValue(value)
    page.crop_preview_button.click()
    QApplication.processEvents()
    return page.crop_preview


class TestTheCropPreviewDragged:
    def test_a_side_cuts(self, setup):
        manager, blocks, _ = setup
        preview = _crop_preview(manager)
        kept = _held_on_preview(preview)
        side = QPointF(kept.left() + 1, kept.center().y())

        _drag(preview, side, side + QPointF(20, 0))

        crop = blocks[0].video_params.crop
        assert crop.Left > 0
        assert (crop.Top, crop.Right, crop.Bottom) == (0, 0, 0)
        assert _page(manager).margin_boxes["left"].value() == crop.Left

    def test_a_corner_cuts_both_ways_as_one_change(self, setup):
        manager, blocks, _ = setup
        preview = _crop_preview(manager)
        kept = _held_on_preview(preview)

        _drag(preview, kept.bottomRight(), kept.bottomRight() - QPointF(20, 10))

        crop = blocks[0].video_params.crop
        assert crop.Right > 0
        assert crop.Bottom > 0
        assert (crop.Left, crop.Top) == (0, 0)

        manager.undo()
        assert blocks[0].video_params.crop == VideoCrop(0, 0, 0, 0)

    def test_linked_both_sides(self, setup):
        manager, blocks, _ = setup
        preview = _crop_preview(manager)
        _page(manager).link_buttons["across"].click()
        kept = _held_on_preview(preview)
        side = QPointF(kept.left() + 1, kept.center().y())

        _drag(preview, side, side + QPointF(20, 0))

        crop = blocks[0].video_params.crop
        assert crop.Left > 0
        assert crop.Right == crop.Left

    def test_what_is_kept_moved_keeps_its_size(self, setup):
        manager, blocks, _ = setup
        preview = _crop_preview(manager, VideoCrop(400, 200, 400, 200))
        kept = _held_on_preview(preview)

        _drag(preview, kept.center(), kept.center() + QPointF(-10, 5))

        crop = blocks[0].video_params.crop
        assert crop.Left < 400
        assert crop.Top > 200
        assert crop.Left + crop.Right == 800
        assert crop.Top + crop.Bottom == 400

    def test_held_to_keep_some_of_it(self, setup):
        manager, blocks, _ = setup
        preview = _crop_preview(manager)
        kept = _held_on_preview(preview)
        side = QPointF(kept.left() + 1, kept.center().y())

        _drag(preview, side, side + QPointF(kept.width() * 2, 0))

        assert blocks[0].video_params.crop.Left == 1920 - 96

    def test_a_smaller_video_keeps_some_of_its_frame(self, setup):
        manager, blocks, _ = setup
        _pick(manager, blocks[0], blocks[2])
        preview = _crop_preview(manager, VideoCrop(0, 0, 400, 0))
        kept = _held_on_preview(preview)
        side = QPointF(kept.left() + 1, kept.center().y())

        _drag(preview, side, side + QPointF(kept.width() * 2, 0))

        # 1920 wide, the other 960
        assert blocks[0].video_params.crop.Left == 1920 - 400 - 96
        crop = blocks[2].video_params.crop
        assert crop.Right == 400
        assert crop.Left + crop.Right == 960 - 1

    @pytest.mark.parametrize(
        ("low", "high", "moved", "grip", "is_linked", "cut"),
        [
            # 2 of 100 kept, less than the 5 a drag keeps: as it is
            (10, 88, 1, -1, False, (10, 88)),
            (10, 88, -1, -1, False, (9, 88)),
            (88, 10, -1, 1, False, (88, 10)),
            (49, 49, 1, -1, True, (49, 49)),
            (49, 49, -1, -1, True, (48, 48)),
        ],
    )
    def test_a_margin_past_the_most_stays(self, low, high, moved, grip, is_linked, cut):
        assert _cut(low, high, 100, moved, grip, is_linked) == cut
