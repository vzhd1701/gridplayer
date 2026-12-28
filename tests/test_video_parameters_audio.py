"""The Video Parameters window's Audio tab, with cells whose audio part is
real over a mock player: what it shows of the videos picked, and what its
controls do to them."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QPoint
from PyQt6.QtGui import QValidator
from PyQt6.QtWidgets import QWidget

from gridplayer.dialogs.video_parameters_copy import (
    AUDIO_EFFECTS,
    DEFAULT_COPY_GROUPS,
    DELAY,
    DEVICE,
    MODE,
    VOLUME,
)
from gridplayer.models.audio_device import AudioDevice
from gridplayer.models.audio_effects import EQ_CUSTOM, AudioEffects, Levelling
from gridplayer.models.audio_selection import AudioDefault, AudioPreferred
from gridplayer.models.media import DISABLED_TRACK, AudioTrack
from gridplayer.models.video import Video
from gridplayer.models.video_picture import VideoPicture
from gridplayer.params.static import AudioChannelMode
from gridplayer.player.managers.video_parameters import VideoParametersManager
from gridplayer.player.managers.video_parameters_audio import (
    DEFAULT_TRACK,
    OFF_TRACK,
    PREFERRED_TRACK,
    SYSTEM_DEVICE,
    AudioFiles,
    SoundState,
)
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.widgets.combo_box import MAX_VISIBLE_COMBO_ITEMS
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_audio import AudioControl
from tests.support.blocks import StandInCell
from tests.support.fake_playback import add_playback, grid_of, no_subtitles
from tests.support.managers import app_of, nothing_synced

URI = "http://example.com/a.mp4"

SPEAKERS = AudioDevice(id="speakers", name="Speakers")
HEADPHONES = AudioDevice(id="headphones", name="Headphones")


def _track(language: str) -> AudioTrack:
    return AudioTrack(
        codec="AAC", bitrate=0, language=language, description=None, channels=2, rate=0
    )


class _Marks:
    is_picture_changed = False

    def set_window_marks(self, *_args):
        pass

    def clear_window_marks(self):
        pass


class _Block(StandInCell):
    """A cell playing a video with two audio tracks, or with none."""

    # as the block's, by its is_live and is_still
    is_seekable = VideoBlock.is_seekable

    def __init__(self, parent: QWidget, rect, has_sound: bool = True):
        self.video_params = Video(uri=URI, is_muted=False)
        self.video_id = str(self.video_params.id)
        self._parent = parent
        self._rect = rect
        self.log = Mock()
        self.ctx = SimpleNamespace(commands=Mock())

        self.marks = _Marks()
        self.overlay_control = Mock()
        self.picture = SimpleNamespace(unavailable=frozenset)
        self.title = None
        self.is_video_initialized = True
        self.is_local_file = False
        # no picture: the View and Zoom pages are in
        # test_video_parameters_view.py
        self.video_tracks = {}
        self.view = SimpleNamespace(state=lambda: None, late_follows=0)
        self.stream = SimpleNamespace(
            audio_language_options=(), follow_audio_language=Mock()
        )

        for signal in (
            "is_muted_change",
            "volume_change",
            "info_change",
            "is_audio_present_change",
        ):
            setattr(self, signal, Mock())

        tracks = {1: _track("eng"), 2: _track("spa")} if has_sound else {}
        self.video_driver = Mock(
            audio_tracks=tracks,
            cur_audio_track_id=1 if has_sound else None,
            cur_video_track_id=0,
            external_audio_ids=(),
            default_audio_track_id=1 if has_sound else None,
            audio_devices=(SPEAKERS, HEADPHONES),
        )
        self.audio = AudioControl(self)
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
def setup():
    player = QWidget()
    player.resize(1000, 400)
    blocks = _Blocks(
        [
            _Block(player, (0, 0, 500, 400)),
            _Block(player, (500, 0, 500, 200)),
            _Block(player, (500, 200, 500, 200), has_sound=False),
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
    manager.open_for_active("sound")

    yield manager, blocks

    manager._window.close()
    player.deleteLater()


def _pick(manager, *blocks):
    manager._picked = [block.video_id for block in blocks]
    manager._refresh()


def _volumes(blocks) -> list:
    return [block.video_params.volume for block in blocks]


class TestTheTab:
    def test_a_card_of_it_opens_its_tab(self, setup):
        manager, _ = setup
        window = manager._window

        assert window.tabs.current_index() == 2
        assert window.audio_scroll.isVisible()
        assert not window.video_scroll.isVisible()
        assert [pill.text() for pill in window.audio_pages.links] == [
            "Track",
            "Sound",
            "Effects",
        ]

        window.show_card("picture")

        assert window.tabs.current_index() == 1
        assert window.video_scroll.isVisible()
        assert not window.audio_scroll.isVisible()

    def test_a_video_without_sound_keeps_its_track_card(self, setup):
        manager, blocks = setup
        page = manager._window.audio_page

        _pick(manager, blocks[2])

        assert page.track_card.isEnabled()
        assert not page.sound_card.body.isEnabled()
        assert page.no_sound_note.isVisible()
        assert page.no_sound_note.text() == "This video has no sound."


class TestSound:
    def test_the_volume_goes_to_the_videos_picked(self, setup):
        manager, blocks = setup
        page = manager._window.audio_page
        _pick(manager, blocks[0], blocks[1])

        page.volume_box.setValue(40)

        assert _volumes(blocks) == [0.4, 0.4, 1.0]
        blocks[0].video_driver.audio_set_volume.assert_called_with(0.4)

    def test_a_slider_s_moves_are_one_change_to_undo(self, setup):
        manager, blocks = setup
        window = manager._window
        page = window.audio_page

        for volume in (90, 80, 70):
            page.volume_slider._set_by_viewer(volume)
        assert _volumes(blocks)[0] == 0.7

        window.undo_button.click()

        assert _volumes(blocks)[0] == 1.0
        assert not window.undo_button.isEnabled()

    def test_any_delay_can_be_typed_past_the_slider_s_ends(self, setup):
        manager, blocks = setup
        page = manager._window.audio_page

        page.delay_box.setValue(5000)

        assert blocks[0].video_params.audio_delay_ms == 5000
        blocks[0].video_driver.set_audio_delay.assert_called_with(5000)
        assert page.delay_slider.value == 5000

    @pytest.mark.parametrize(
        ("delay", "reach", "end"),
        [(1500, 2000, "+2 s"), (5000, 10000, "+10 s"), (-30000, 60000, "+60 s")],
    )
    def test_the_slider_widens_for_a_delay_past_its_ends(
        self, setup, delay, reach, end
    ):
        manager, blocks = setup
        window = manager._window
        page = window.audio_page
        _pick(manager, blocks[0], blocks[1])
        window.each.buttons["audio_delay_ms"].click()

        page.delay_box.setValue(delay)
        manager._refresh()

        panel = window.each.panels["audio_delay_ms"]
        sliders = [page.delay_slider, *panel.sliders.values()]
        assert {(s._minimum, s._maximum) for s in sliders} == {(-reach, reach)}
        assert page.delay_scale._ends[2].text() == end

        page.delay_box.setValue(0)
        manager._refresh()

        assert (page.delay_slider._minimum, page.delay_slider._maximum) == (
            -2000,
            2000,
        )

    def test_not_while_it_is_held(self, setup):
        manager, _ = setup
        page = manager._window.audio_page
        slider = page.delay_slider

        slider._is_pressed = True
        page.delay_box.setValue(5000)
        manager._refresh()

        assert slider._maximum == 2000

    def test_a_double_click_puts_a_new_video_s_volume_back(self, setup, monkeypatch):
        monkeypatch.setattr(
            "gridplayer.player.managers.video_parameters_audio.new_video_sound",
            lambda: SoundState(0.8, 100, 0, AudioChannelMode.UNSET),
        )
        manager, blocks = setup
        page = manager._window.audio_page
        _pick(manager, blocks[0])
        page.volume_box.setValue(50)

        page.volume_slider.mouseDoubleClickEvent(None)

        assert blocks[0].video_params.volume == 0.8

    @pytest.mark.parametrize("typed", ["500 ms", "500ms", "500 m", "500"])
    def test_the_delay_typed_with_its_unit_or_without(self, setup, typed):
        manager, _ = setup
        box = manager._window.audio_page.delay_box

        state, _text, _pos = box.validate(typed, len(typed))

        assert state != QValidator.State.Invalid
        assert box.valueFromText(typed) == 500

    def test_the_mode(self, setup):
        manager, blocks = setup
        box = manager._window.audio_page.mode_box

        box.activated.emit(box._keys.index(AudioChannelMode.MONO))

        assert blocks[0].video_params.audio_channel_mode == AudioChannelMode.MONO

    def test_the_card_s_reset_puts_a_new_video_s_sound_back(self, setup):
        manager, blocks = setup
        window = manager._window
        page = window.audio_page
        reset = window.card_resets["sound"]

        assert not reset.isEnabled()

        page.volume_box.setValue(30)
        page.delay_box.setValue(-200)
        assert reset.isEnabled()

        reset.click()

        params = blocks[0].video_params
        assert (params.volume, params.audio_delay_ms) == (1.0, 0)
        assert not reset.isEnabled()

    def test_a_change_on_the_cell_can_be_undone(self, setup):
        manager, blocks = setup
        window = manager._window

        blocks[0].audio.set_volume(0.5)
        manager._refresh()
        assert window.undo_button.isEnabled()

        window.undo_button.click()

        assert _volumes(blocks)[0] == 1.0

    def test_not_a_change_tried_in_a_dialog_and_taken_back(self, setup, monkeypatch):
        manager, blocks = setup
        dialog = QWidget()
        monkeypatch.setattr(
            "gridplayer.player.managers.video_parameters.QApplication.activeModalWidget",
            lambda: dialog,
        )

        # Audio Delay's, tried and cancelled
        blocks[0].audio.set_delay(500, is_silent=True)
        manager._refresh()
        blocks[0].audio.set_delay(0, is_silent=True)
        manager._refresh()

        monkeypatch.setattr(
            "gridplayer.player.managers.video_parameters.QApplication.activeModalWidget",
            lambda: None,
        )
        manager._refresh()

        assert not manager._window.undo_button.isEnabled()

    def test_an_undo_reaches_a_video_loading_again(self, setup):
        manager, blocks = setup
        window = manager._window
        page = window.audio_page
        page.device_box.activated.emit(page.device_box._keys.index("headphones"))
        page.volume_box.setValue(50)

        # as System Default reloads it on VLC
        blocks[0].is_video_initialized = False
        window.undo_button.click()
        window.undo_button.click()

        params = blocks[0].video_params
        assert (params.volume, params.audio_device) == (1.0, None)
        assert not window.undo_button.isEnabled()


class TestFilesBeside:
    def _block(self, files):
        return SimpleNamespace(
            video_id="1",
            is_local_file=True,
            video_params=SimpleNamespace(
                uri="a.mp4", is_external_audio_autodiscover=True, external_audio=[]
            ),
            audio=SimpleNamespace(attached_file=None, offered_files=files),
        )

    def test_not_looked_for_while_the_tab_is_hidden(self):
        files = AudioFiles()
        block = self._block([Path("a.en.m4a")])

        assert files.offered(block, is_looking=False) == []
        assert files.offered(block) == [Path("a.en.m4a")]

        block.audio.offered_files = []
        assert files.offered(block, is_looking=False) == [Path("a.en.m4a")]


class TestMute:
    def test_some_muted_a_click_mutes_them_all(self, setup):
        manager, blocks = setup
        button = manager._window.audio_page.mute_button
        blocks[1].audio.set_muted(True)
        _pick(manager, blocks[0], blocks[1])

        assert button.toolTip() == "Some are muted. Click to mute all."

        button.click()

        assert [b.video_params.is_muted for b in blocks[:2]] == [True, True]
        assert button.isChecked()

    def test_it_is_not_a_change_to_undo(self, setup):
        manager, blocks = setup
        window = manager._window

        window.audio_page.mute_button.click()

        assert blocks[0].video_params.is_muted
        assert not window.undo_button.isEnabled()

    def test_each_video_s_mute_in_its_row(self, setup):
        manager, blocks = setup
        window = manager._window
        _pick(manager, blocks[0], blocks[1])

        window.each.buttons["volume"].click()
        panel = window.each.panels["volume"]
        panel.toggles[blocks[1].video_id].click()

        assert [b.video_params.is_muted for b in blocks[:2]] == [False, True]
        assert panel.toggles[blocks[1].video_id].isChecked()

    def test_the_panel_has_only_the_videos_with_sound(self, setup):
        manager, blocks = setup
        window = manager._window
        manager._pick_all()

        window.each.buttons["volume"].click()
        panel = window.each.panels["volume"]
        panel.boxes[blocks[1].video_id].setValue(25)

        assert list(panel.sliders) == [blocks[0].video_id, blocks[1].video_id]
        assert _volumes(blocks) == [1.0, 0.25, 1.0]


class TestTrack:
    def test_as_the_menu_lists_them(self, setup):
        manager, _ = setup
        box = manager._window.audio_page.track_box

        assert box._keys == [
            DEFAULT_TRACK,
            PREFERRED_TRACK,
            OFF_TRACK,
            ("track", 1),
            ("track", 2),
        ]
        assert box.itemText(3) == "English, AAC, 2 ch"

    def test_the_one_heard_shown_where_one_was_picked(self, setup):
        manager, blocks = setup
        box = manager._window.audio_page.track_box

        box.activated.emit(box._keys.index(("track", 2)))
        blocks[0].video_driver.cur_audio_track_id = 2
        manager._refresh()

        blocks[0].video_driver.set_audio_track.assert_called_with(2)
        assert box.currentIndex() == box._keys.index(("track", 2))

    @pytest.mark.parametrize(
        ("key", "selection"),
        [(DEFAULT_TRACK, AudioDefault), (PREFERRED_TRACK, AudioPreferred)],
    )
    def test_the_video_s_own_or_the_preference(self, setup, key, selection):
        manager, blocks = setup
        box = manager._window.audio_page.track_box

        box.activated.emit(box._keys.index(key))

        assert isinstance(blocks[0].video_params.audio_selection, selection)
        assert box.currentIndex() == box._keys.index(key)

    def test_off(self, setup):
        manager, blocks = setup
        box = manager._window.audio_page.track_box

        box.activated.emit(box._keys.index(OFF_TRACK))

        blocks[0].video_driver.set_audio_track.assert_called_with(DISABLED_TRACK)

    def test_with_several_picked_none_to_choose(self, setup):
        manager, blocks = setup
        page = manager._window.audio_page
        _pick(manager, blocks[0], blocks[1])

        assert not page.track_box.isEnabled()
        assert page.track_note.isVisible()

    def test_languages_for_all_picked(self, setup):
        manager, blocks = setup
        box = manager._window.audio_page.languages_box
        _pick(manager, blocks[0], blocks[1])

        box.setText("ja, en")
        box.setModified(True)
        box.editingFinished.emit()

        assert [b.video_params.audio_languages for b in blocks] == [
            "ja, en",
            "ja, en",
            "",
        ]

    def test_languages_typed_go_to_the_videos_typed_for(self, setup):
        manager, blocks = setup
        box = manager._window.audio_page.languages_box
        _pick(manager, blocks[0])
        box.setFocus()
        box.setText("ja")
        box.setModified(True)

        # the map takes no focus: the box isn't left
        _pick(manager, blocks[1])
        box.editingFinished.emit()

        assert [b.video_params.audio_languages for b in blocks[:2]] == ["ja", ""]
        assert box.text() == ""

    def test_languages_typed_kept_as_one_picked_loads(self, setup, monkeypatch):
        manager, blocks = setup
        box = manager._window.audio_page.languages_box
        blocks[1].is_video_initialized = False
        _pick(manager, blocks[0], blocks[1])
        # being typed in
        monkeypatch.setattr(box, "hasFocus", lambda: True)
        box.setText("en, j")
        box.setModified(True)

        blocks[1].is_video_initialized = True
        manager._refresh()

        assert box.text() == "en, j"
        assert blocks[0].video_params.audio_languages == ""

    def test_blank_for_one_whose_track_is_not_listed(self, setup):
        manager, blocks = setup
        page = manager._window.audio_page
        blocks[0].is_video_initialized = False
        _pick(manager, blocks[0])

        assert page.track_box.currentIndex() == -1
        assert page.track_box.placeholderText() == ""

    def test_add_file_says_why_not_for_a_stream(self, setup):
        manager, blocks = setup
        button = manager._window.audio_page.add_file_button
        _pick(manager, blocks[0])

        assert not button.isEnabled()
        assert button.toolTip() == "Only for a file on this computer"

    def test_remove_files_where_some_were_added(self, setup, tmp_path):
        manager, blocks = setup
        button = manager._window.audio_page.remove_files_button
        _pick(manager, blocks[0], blocks[1])
        assert not button.isVisibleTo(manager._window)

        added = tmp_path / "a.en.m4a"
        added.touch()
        blocks[0].is_local_file = True
        blocks[0].video_params.external_audio = [added]
        blocks[0].reload = Mock()
        manager._refresh()
        assert button.isVisibleTo(manager._window)

        button.click()

        assert blocks[0].video_params.external_audio == []
        blocks[0].reload.assert_called_once()


class TestDevice:
    def test_the_system_s_and_this_machine_s(self, setup):
        manager, blocks = setup
        box = manager._window.audio_page.device_box

        assert [box.itemText(i) for i in range(box.count())] == [
            "System Default",
            "Speakers",
            "Headphones",
        ]
        assert box.currentIndex() == box._keys.index(SYSTEM_DEVICE)

        box.activated.emit(box._keys.index("headphones"))

        assert blocks[0].video_params.audio_device == HEADPHONES
        blocks[0].video_driver.set_audio_device.assert_called_with(HEADPHONES)

    def test_only_those_every_video_picked_has(self, setup):
        manager, blocks = setup
        blocks[1].video_driver.audio_devices = (HEADPHONES,)
        blocks[1].audio = AudioControl(blocks[1])
        _pick(manager, blocks[0], blocks[1])
        box = manager._window.audio_page.device_box

        assert [box.itemText(i) for i in range(box.count())] == [
            "System Default",
            "Headphones",
        ]

    def test_a_change_to_undo_the_card_s_reset_keeps_it(self, setup):
        manager, blocks = setup
        window = manager._window
        page = window.audio_page
        page.device_box.activated.emit(page.device_box._keys.index("headphones"))
        page.volume_box.setValue(50)

        window.card_resets["sound"].click()

        params = blocks[0].video_params
        assert (params.volume, params.audio_device) == (1.0, HEADPHONES)

        # the reset, the volume, the device
        blocks[0].reload = Mock()
        for _ in range(3):
            window.undo_button.click()

        assert (params.volume, params.audio_device) == (1.0, None)
        blocks[0].video_driver.set_audio_device.assert_called_with(None)

    def test_one_not_plugged_in_named(self, setup):
        manager, blocks = setup
        blocks[0].video_params.audio_device = AudioDevice(id="usb", name="USB")
        manager._refresh()
        box = manager._window.audio_page.device_box

        assert box.currentText() == "USB (not connected)"


class TestCopy:
    def test_sound_given_only_where_ticked(self, setup):
        manager, blocks = setup
        window = manager._window
        page = window.audio_page

        assert VOLUME not in DEFAULT_COPY_GROUPS
        assert DELAY not in DEFAULT_COPY_GROUPS
        assert MODE in DEFAULT_COPY_GROUPS

        page.volume_box.setValue(50)
        page.delay_box.setValue(300)
        blocks[0].set_picture(VideoPicture(hue=10))
        window.copy_asked.emit()
        _pick(manager, blocks[1])

        window.paste_asked.emit(DEFAULT_COPY_GROUPS)
        assert blocks[1].video_params.volume == 1.0

        window.paste_asked.emit(frozenset({VOLUME, DELAY}))
        params = blocks[1].video_params
        assert (params.volume, params.audio_delay_ms) == (0.5, 300)

        window.undo_button.click()
        assert (params.volume, params.audio_delay_ms) == (1.0, 0)

    def test_the_device_where_their_list_has_it(self, setup):
        manager, blocks = setup
        window = manager._window
        box = window.audio_page.device_box
        box.activated.emit(box._keys.index("headphones"))
        blocks[1].video_driver.audio_devices = (SPEAKERS,)
        blocks[1].audio = AudioControl(blocks[1])
        assert DEVICE not in DEFAULT_COPY_GROUPS

        window.apply_to_all_asked.emit(frozenset({DEVICE}))

        # the second hasn't got it; the third has no sound
        assert [b.video_params.audio_device for b in blocks] == [
            HEADPHONES,
            None,
            None,
        ]

        blocks[1].video_driver.audio_devices = (SPEAKERS, HEADPHONES)
        blocks[1].audio = AudioControl(blocks[1])
        window.apply_to_all_asked.emit(frozenset({DEVICE}))

        assert blocks[1].video_params.audio_device == HEADPHONES

    def test_the_mode_alone(self, setup):
        manager, blocks = setup
        window = manager._window
        page = window.audio_page
        page.volume_box.setValue(50)
        page.mode_box.activated.emit(page.mode_box._keys.index(AudioChannelMode.MONO))
        window.copy_asked.emit()
        _pick(manager, blocks[1])

        window.paste_asked.emit(frozenset({MODE}))

        params = blocks[1].video_params
        assert (params.volume, params.audio_channel_mode) == (
            1.0,
            AudioChannelMode.MONO,
        )


class TestMaximumVolume:
    def test_a_higher_one_lets_it_go_past_100(self, setup):
        manager, blocks = setup
        page = manager._window.audio_page
        box = page.volume_max_box
        _pick(manager, blocks[0])

        box.setCurrentIndex(box._keys.index(200))
        page.volume_box.setValue(150)

        params = blocks[0].video_params
        assert (params.volume_max, params.volume) == (200, 1.5)
        assert page.volume_slider._maximum == 200
        blocks[0].video_driver.audio_set_volume.assert_called_with(1.5)

    def test_one_lowered_holds_it_there_and_keeps_its_own(self, setup):
        manager, blocks = setup
        page = manager._window.audio_page
        box = page.volume_max_box
        _pick(manager, blocks[0])
        box.setCurrentIndex(box._keys.index(200))
        page.volume_box.setValue(150)

        box.setCurrentIndex(box._keys.index(100))

        assert blocks[0].video_params.volume == 1.5
        blocks[0].video_driver.audio_set_volume.assert_called_with(1.0)
        # the bar shows it as it plays: at the top
        blocks[0].volume_change.emit.assert_called_with(1.0, 1.0)

        box.setCurrentIndex(box._keys.index(150))

        blocks[0].video_driver.audio_set_volume.assert_called_with(1.5)

    def test_the_keys_go_from_what_plays_up_to_it(self, setup):
        _manager, blocks = setup
        params = blocks[0].video_params
        params.volume, params.volume_max = 1.5, 100

        blocks[0].audio.volume_decrease()

        assert params.volume == 0.95

        params.volume_max = 150
        for _ in range(20):
            blocks[0].audio.volume_increase()

        assert params.volume == 1.5

    def test_up_at_its_maximum_keeps_one_held_there(self, setup):
        _manager, blocks = setup
        params = blocks[0].video_params
        params.volume, params.volume_max = 2.0, 100

        blocks[0].audio.volume_increase()

        assert params.volume == 2.0

    def test_one_held_shown_at_its_maximum(self, setup):
        manager, blocks = setup
        page = manager._window.audio_page
        params = blocks[0].video_params
        params.volume, params.volume_max = 1.5, 100
        _pick(manager, blocks[0])

        assert page._picked.volume == [100]

    def test_each_video_s_row_goes_as_far_as_its_own(self, setup):
        manager, blocks = setup
        page = manager._window.audio_page
        blocks[1].audio.set_volume_max(200)
        _pick(manager, blocks[0], blocks[1])

        page.each.buttons["volume"].click()

        sliders = page.each.panels["volume"].sliders
        assert [sliders[b.video_id]._maximum for b in blocks[:2]] == [100, 200]
        assert page.volume_slider._maximum == 200
        # mixed
        assert page.volume_max_box.currentIndex() == -1

    def test_copied_with_the_volume(self, setup):
        manager, blocks = setup
        window = manager._window
        box = window.audio_page.volume_max_box
        box.setCurrentIndex(box._keys.index(150))
        window.copy_asked.emit()
        _pick(manager, blocks[1])

        window.paste_asked.emit(frozenset({MODE}))
        assert blocks[1].video_params.volume_max == 100

        window.paste_asked.emit(frozenset({VOLUME}))
        assert blocks[1].video_params.volume_max == 150

    def test_its_row_s_reset_puts_new_videos_back(self, setup):
        manager, blocks = setup
        page = manager._window.audio_page
        box = page.volume_max_box
        _pick(manager, blocks[0])

        assert not page.volume_max_reset.isEnabled()

        box.setCurrentIndex(box._keys.index(150))
        page.volume_box.setValue(120)

        assert page.volume_max_reset.isEnabled()

        page.volume_max_reset.click()

        params = blocks[0].video_params
        assert (params.volume_max, params.volume) == (100, 1.2)
        assert not page.volume_max_reset.isEnabled()

    def test_the_card_s_reset_puts_new_videos_back(self, setup):
        manager, blocks = setup
        window = manager._window
        box = window.audio_page.volume_max_box
        _pick(manager, blocks[0])
        box.setCurrentIndex(box._keys.index(200))

        assert window.card_resets["sound"].isEnabled()

        window.card_resets["sound"].click()

        assert blocks[0].video_params.volume_max == 100


class TestNotLoaded:
    def test_its_track_greyed_out_and_no_word_of_sound(self, setup):
        manager, blocks = setup
        page = manager._window.audio_page
        blocks[0].is_video_initialized = False

        _pick(manager, blocks[0])

        assert not page.track_card.isEnabled()
        assert not page.sound_card.body.isEnabled()
        assert page.no_sound_note.isHidden()
        assert manager._window.state_line.text().startswith("Loading")

    def test_its_languages_left_as_they_are(self, setup):
        manager, blocks = setup
        blocks[1].is_video_initialized = False
        _pick(manager, blocks[0], blocks[1])

        manager._window.audio_set.emit(
            "languages", ([blocks[0].video_id, blocks[1].video_id], "fr")
        )

        assert [b.video_params.audio_languages for b in blocks[:2]] == ["fr", ""]


class TestEffects:
    def test_the_choices_go_to_the_video_and_its_player(self, setup):
        manager, blocks = setup
        page = manager._window.audio_page
        _pick(manager, blocks[0])

        page.levelling_box.setCurrentIndex(
            page.levelling_box._keys.index(Levelling.STRONG)
        )
        page.night_box.setCurrentIndex(page.night_box._keys.index(True))

        effects = blocks[0].video_params.audio_effects
        assert (effects.levelling, effects.is_night_mode) == (Levelling.STRONG, True)
        blocks[0].video_driver.set_audio_effects.assert_called_with(effects)
        assert blocks[1].video_params.audio_effects == AudioEffects()

    def test_a_preset_shown_on_the_sliders(self, setup):
        manager, blocks = setup
        page = manager._window.audio_page
        _pick(manager, blocks[0])

        page.eq_box.activated.emit(page.eq_box._keys.index("rock"))

        assert blocks[0].video_params.audio_effects.eq_preset == "rock"
        assert page.eq_bands._sliders["eq_band_0"].value() == 80
        assert page.eq_bands._values["eq_preamp"].text() == "-7"

    def test_a_band_moved_is_custom_and_one_change_as_it_moves(self, setup):
        manager, blocks = setup
        window = manager._window
        page = window.audio_page
        _pick(manager, blocks[0])
        page.eq_box.activated.emit(page.eq_box._keys.index("rock"))

        slider = page.eq_bands._sliders["eq_band_4"]
        for steps in (-40, -50, -60):
            slider.setValue(steps)

        effects = blocks[0].video_params.audio_effects
        assert (effects.eq_preset, effects.eq_bands[4]) == (EQ_CUSTOM, -6.0)
        assert page.eq_box.currentText() == "Custom"

        window.undo_button.click()

        assert blocks[0].video_params.audio_effects.eq_preset == "rock"

    def test_several_picked_each_keep_their_other_bands(self, setup):
        manager, blocks = setup
        page = manager._window.audio_page
        blocks[0].audio.set_effects(AudioEffects().with_preset("rock"))
        _pick(manager, blocks[0], blocks[1])

        assert page.eq_box.currentIndex() == -1
        assert page.eq_bands._values["eq_band_0"].text() == "—"

        page.eq_bands._sliders["eq_band_9"].setValue(30)

        first, second = (b.video_params.audio_effects for b in blocks[:2])
        assert (first.eq_bands[0], first.eq_bands[9]) == (8.0, 3.0)
        assert (second.eq_bands[0], second.eq_bands[9]) == (0.0, 3.0)

    def test_the_card_s_reset_the_effects_alone(self, setup):
        manager, blocks = setup
        window = manager._window
        page = window.audio_page
        _pick(manager, blocks[0])
        page.volume_box.setValue(50)
        page.night_box.setCurrentIndex(page.night_box._keys.index(True))

        window.card_resets["sound"].click()

        params = blocks[0].video_params
        assert params.volume == 1.0
        assert params.audio_effects.is_night_mode

        assert window.card_resets["audio_effects"].isEnabled()
        window.card_resets["audio_effects"].click()

        assert params.audio_effects == AudioEffects()
        assert not window.card_resets["audio_effects"].isEnabled()

    def test_the_equalizer_s_reset_flat_and_off(self, setup):
        manager, blocks = setup
        page = manager._window.audio_page
        _pick(manager, blocks[0])
        page.night_box.setCurrentIndex(page.night_box._keys.index(True))
        page.eq_box.activated.emit(page.eq_box._keys.index("rock"))
        assert page.eq_reset.isEnabled()

        page.eq_reset.click()

        effects = blocks[0].video_params.audio_effects
        assert effects == AudioEffects(is_night_mode=True)

    def test_copied_where_ticked_ticked_at_first(self, setup):
        manager, blocks = setup
        window = manager._window
        page = window.audio_page
        assert AUDIO_EFFECTS in DEFAULT_COPY_GROUPS
        page.eq_box.activated.emit(page.eq_box._keys.index("pop"))
        window.copy_asked.emit()
        _pick(manager, blocks[1])

        window.paste_asked.emit(DEFAULT_COPY_GROUPS)

        assert blocks[1].video_params.audio_effects.eq_preset == "pop"

    def test_greyed_out_for_a_video_without_sound(self, setup):
        manager, blocks = setup
        page = manager._window.audio_page

        _pick(manager, blocks[2])

        assert not page.effects_card.body.isEnabled()

    def test_what_its_player_can_t_do_greyed_out_with_a_line_why(
        self, setup, monkeypatch
    ):
        manager, blocks = setup
        page = manager._window.audio_page
        monkeypatch.setattr(
            "gridplayer.player.managers.video_parameters_audio._unavailable_effects",
            lambda _blocks: frozenset({"levelling", "is_night_mode"}),
        )

        _pick(manager, blocks[0])

        assert not page.levelling_box.isEnabled()
        assert not page.night_box.isEnabled()
        assert page.eq_box.isEnabled()
        assert not page.effects_note.isHidden()

    def test_kept_on_a_video_not_loaded_for_its_load(self, setup):
        _manager, blocks = setup
        block = blocks[0]
        block.is_video_initialized = False

        block.audio.set_effects(AudioEffects(is_night_mode=True))

        block.video_driver.set_audio_effects.assert_not_called()
        assert block.video_params.audio_effects.is_night_mode

        block.is_video_initialized = True
        block.audio.send_effects()

        block.video_driver.set_audio_effects.assert_called_once()

    def test_the_bands_shown_as_last_time_and_remembered(self, setup, monkeypatch):
        manager, _blocks = setup
        page = manager._window.audio_page
        told = {}
        monkeypatch.setattr(
            "gridplayer.dialogs.video_parameters_audio.Settings",
            lambda: SimpleNamespace(set=told.__setitem__),
        )
        # out of the box, hidden
        assert page.eq_bands.isHidden()

        page.eq_fold.click()

        assert not page.eq_bands.isHidden()
        assert told == {"player/equalizer_bands_shown": True}

    def test_resets_go_to_a_new_video_s(self, setup):
        manager, blocks = setup
        window = manager._window
        page = window.audio_page
        PlaylistSettings().set("video_defaults/equalizer", "pop")
        _pick(manager, blocks[0])
        page.eq_box.activated.emit(page.eq_box._keys.index("rock"))

        page.eq_reset.click()

        assert blocks[0].video_params.audio_effects.eq_preset == "pop"
        # a new video's: nothing to reset
        assert not window.card_resets["audio_effects"].isEnabled()

        page.night_box.setCurrentIndex(page.night_box._keys.index(True))
        window.card_resets["audio_effects"].click()

        assert blocks[0].video_params.audio_effects == AudioEffects().with_preset("pop")

    def test_the_presets_a_short_list_that_scrolls(self, setup):
        manager, _blocks = setup
        box = manager._window.audio_page.eq_box

        assert box.maxVisibleItems() == MAX_VISIBLE_COMBO_ITEMS < box.count()
