"""The Video Parameters window's Subtitles tab, with cells whose subtitles
part is real over a fake player: what it shows of the videos picked, and
what its controls do to them."""

import logging
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QObject, QPoint, QSettings, Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QWidget

from gridplayer.dialogs import video_parameters_subtitles as subtitles_page_module
from gridplayer.dialogs.block_dialogs import BlockDialogs
from gridplayer.dialogs.site_translation import PickTranslationDialog
from gridplayer.dialogs.video_parameters_controls import MIXED_TEXT
from gridplayer.dialogs.video_parameters_copy import (
    DEFAULT_COPY_GROUPS,
    SUBTITLE_DELAY,
    SUBTITLE_EFFECTS,
    SUBTITLE_LOOK,
)
from gridplayer.models.media import DISABLED_TRACK, SubtitleTrack
from gridplayer.models.site_subtitle import SiteSubtitle, SiteSubtitleKind
from gridplayer.models.subtitle_selection import (
    SubtitleDefault,
    SubtitleDisabled,
    SubtitlePreferred,
    SubtitleSite,
)
from gridplayer.models.subtitle_style import SubtitleStyle, style_of
from gridplayer.models.video import Video
from gridplayer.params.static import SubtitleOutline
from gridplayer.player.managers.video_parameters import VideoParametersManager
from gridplayer.player.managers.video_parameters_subtitles import (
    DEFAULT_TRACK,
    OFF_TRACK,
    PREFERRED_TRACK,
)
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.utils.players.media_libs import MediaLib
from gridplayer.widgets import video_block_subtitles as subtitles_module
from gridplayer.widgets.combo_box import MAX_VISIBLE_COMBO_ITEMS
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_subtitles import SubtitleControl
from gridplayer.widgets.video_frame_base import VideoFrameBase
from tests.conftest import StandInCell, app_of, nothing_synced
from tests.fake_playback import add_playback, grid_of

PAGE = "https://www.youtube.com/watch?v=1"
OWN = SiteSubtitleKind.OWN
AUTO = SiteSubtitleKind.AUTO
TRANSLATED = SiteSubtitleKind.TRANSLATED


def _offer(language, kind=OWN):
    return SiteSubtitle(language, kind, f"https://site/{language}-{kind}.srt", "srt")


def _track(language) -> SubtitleTrack:
    return SubtitleTrack(
        codec="Text subtitles", bitrate=0, language=language, description=None
    )


class _Fetcher(QObject):
    """Fetches nothing: what was asked is noted."""

    fetched = pyqtSignal(str, object)

    def __init__(self):
        super().__init__()
        self.asked = []

    def path_of(self, _request):
        return None

    def fetch(self, request):
        self.asked.append(request.subtitle)


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    settings = Settings()
    real_settings = settings.settings
    settings.settings = QSettings(
        str(tmp_path / "test.ini"), QSettings.Format.IniFormat
    )

    yield

    settings.settings = real_settings


@pytest.fixture(autouse=True)
def fetcher(monkeypatch):
    fetcher = _Fetcher()
    monkeypatch.setattr(subtitles_module, "site_subtitle_fetcher", lambda: fetcher)
    return fetcher


class _Driver:
    """The player, as the subtitles part asks of it."""

    media_lib = MediaLib.VLC

    def __init__(self, tracks: dict, default=None):
        self.subtitle_tracks = tracks
        self.cur_subtitle_track_id = next(iter(tracks), DISABLED_TRACK)
        self.default_subtitle_track_id = default
        self.external_subtitle_ids = ()
        self.slaves = []
        self.delays = []
        self.styles = []
        self.length = 60_000

    @property
    def has_subtitles(self):
        return bool(self.subtitle_tracks)

    def set_subtitle_track(self, track_id):
        self.cur_subtitle_track_id = track_id

    def set_subtitle_delay(self, delay_ms):
        self.delays.append(delay_ms)

    def set_subtitle_style(self, style):
        self.styles.append(style)

    def add_subtitle_slave(self, uri):
        self.slaves.append(uri)

    def set_time(self, *_args, **_kwargs):
        pass


class _Marks:
    is_picture_changed = False

    def set_window_marks(self, *_args):
        pass

    def clear_window_marks(self):
        pass


class _Block(StandInCell):
    """A cell playing a video with two subtitle tracks, or with none; a
    file beside it, or a site's video."""

    # as the block's, by its is_live and is_still
    is_seekable = VideoBlock.is_seekable

    driver_class = VideoFrameBase

    def __init__(
        self,
        parent: QWidget,
        rect,
        uri=PAGE,
        has_subtitles: bool = True,
        is_local: bool = False,
    ):
        self.video_params = Video(uri=uri, subtitle_languages="en")
        self.video_id = str(self.video_params.id)
        self._parent = parent
        self._rect = rect
        self.log = logging.getLogger("test-block")
        self.ctx = SimpleNamespace(dialogs=BlockDialogs())
        self.item_headers = {}

        self.marks = _Marks()
        self.picture = SimpleNamespace(unavailable=frozenset)
        self.title = None
        self.is_video_initialized = True
        self.is_local_file = is_local
        self.is_live = False
        # no picture: the View and Zoom pages are in
        # test_video_parameters_view.py
        self.video_tracks = {}
        self.view = SimpleNamespace(state=lambda: None, late_follows=0)
        # no sound: the Audio tab is in test_video_parameters_audio.py
        self.audio = SimpleNamespace(
            tracks={}, attached_file=None, external_track_ids=(), devices=()
        )
        self.info_change = Mock()
        # loaded again, as a new encoding has it
        self.loaded_with = []

        tracks = {1: _track("eng"), 2: _track("spa")} if has_subtitles else {}
        self.video_driver = _Driver(tracks, default=2 if has_subtitles else None)
        self.subtitles = SubtitleControl(self)
        add_playback(self)

    def set_video(self, video):
        self.loaded_with.append(video)
        self.video_params = video

    def reload(self):
        self.loaded_with.append(self.video_params)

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


def _manager(blocks: list) -> VideoParametersManager:
    player = blocks[0]._parent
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
    manager.open_for_active("subtitle_track")
    return manager


@pytest.fixture
def setup(tmp_path):
    """A file with a subtitle file beside it, a site's video, and a file
    with no subtitles of its own."""

    video = tmp_path / "film.mkv"
    video.write_bytes(b"")
    (tmp_path / "bare.mp4").write_bytes(b"")
    (tmp_path / "film.en.srt").write_text("1\n", encoding="utf-8")

    player = QWidget()
    player.resize(1000, 400)
    blocks = _Blocks(
        [
            _Block(player, (0, 0, 500, 400), uri=video, is_local=True),
            _Block(player, (500, 0, 500, 200)),
            _Block(
                player,
                (500, 200, 500, 200),
                uri=tmp_path / "bare.mp4",
                has_subtitles=False,
                is_local=True,
            ),
        ]
    )
    blocks[0].video_params.is_external_subtitle_autodiscover = True
    blocks[1].subtitles.set_site_offers(
        (
            _offer("en"),
            _offer("en", AUTO),
            _offer("de", TRANSLATED),
            _offer("ja", TRANSLATED),
        )
    )

    manager = _manager(blocks)

    yield manager, blocks

    manager._window.close()
    player.deleteLater()


def _pick(manager, *blocks):
    manager._picked = [block.video_id for block in blocks]
    manager._refresh()


def _page(manager):
    return manager._window.subtitles_page


def _texts(box) -> list[str]:
    return [box.itemText(n) for n in range(box.count())]


def _choose(box, key):
    box.activated.emit(box._keys.index(key))


def _delays(blocks) -> list[int]:
    return [block.video_params.subtitle_delay_ms for block in blocks]


def _styles(blocks) -> list[SubtitleStyle]:
    return [style_of(block.video_params) for block in blocks]


PLAIN = SubtitleStyle()


class TestTheTab:
    def test_a_card_of_it_opens_its_tab(self, setup):
        manager, _ = setup
        window = manager._window

        assert window.tabs.current_index() == 3
        assert window.subtitles_scroll.isVisible()
        assert not window.audio_scroll.isVisible()
        assert [pill.text() for pill in window.subtitles_pages.links] == [
            "Track",
            "Delay",
            "Look",
            "Effects",
        ]

    def test_a_video_without_subtitles_keeps_its_track_card(self, setup):
        manager, blocks = setup
        page = _page(manager)

        _pick(manager, blocks[2])

        assert page.track_card.isEnabled()
        assert page.add_file_button.isEnabled()
        assert not page.delay_card.body.isEnabled()
        assert page.no_subtitles_note.isVisible()
        assert page.no_subtitles_note.text() == "This video has no subtitles."

    def test_a_video_not_loaded_greys_it_out(self, setup):
        manager, blocks = setup
        page = _page(manager)
        blocks[0].is_video_initialized = False

        _pick(manager, blocks[0])

        assert not page.track_card.isEnabled()
        assert not page.delay_card.body.isEnabled()
        # the window says so
        assert not page.no_subtitles_note.isVisible()


class TestTrack:
    def test_one_video_s_list_as_the_menu_s(self, setup, tmp_path):
        manager, blocks = setup
        box = _page(manager).track_box

        _pick(manager, blocks[0])

        assert _texts(box) == [
            "Off",
            "Default",
            "Preferred (English)",
            "English",
            "Spanish",
            # the file beside it, by its language, as the menu has it
            "English",
        ]
        assert box._keys[-1] == ("file", str(tmp_path / "film.en.srt"))
        # as a new video's
        assert box.currentText() == "Off"

    def test_a_track_picked(self, setup):
        manager, blocks = setup
        box = _page(manager).track_box
        _pick(manager, blocks[0])

        _choose(box, ("track", 2))

        assert blocks[0].video_driver.cur_subtitle_track_id == 2
        assert box.currentText() == "Spanish"

    def test_a_file_beside_it_shown(self, setup, tmp_path):
        manager, blocks = setup
        box = _page(manager).track_box
        _pick(manager, blocks[0])

        _choose(box, ("file", str(tmp_path / "film.en.srt")))

        assert blocks[0].video_driver.slaves == [(tmp_path / "film.en.srt").as_uri()]

    def test_several_picked_share_off_default_and_preferred(self, setup):
        manager, blocks = setup
        box = _page(manager).track_box
        _pick(manager, blocks[0], blocks[1])

        assert box._keys == [OFF_TRACK, DEFAULT_TRACK, PREFERRED_TRACK]
        assert box.currentText() == "Off"

        _choose(box, PREFERRED_TRACK)

        assert [b.video_params.subtitle_selection for b in blocks[:2]] == [
            SubtitlePreferred(),
            SubtitlePreferred(),
        ]
        assert box.currentText() == "Preferred"

    def test_several_on_different_ones_blank(self, setup):
        manager, blocks = setup
        box = _page(manager).track_box
        blocks[0].subtitles.set_track(2)

        _pick(manager, blocks[0], blocks[1])

        assert box.currentIndex() == -1
        assert blocks[1].video_params.subtitle_selection == SubtitleDisabled()

    def test_the_encodings_short_with_a_scroll_bar(self, setup):
        manager, _ = setup
        page = _page(manager)

        assert page.encoding_box.maxVisibleItems() == MAX_VISIBLE_COMBO_ITEMS

    def test_the_sites_listed_for_its_video(self, setup):
        manager, blocks = setup
        page = _page(manager)

        _pick(manager, blocks[1])

        assert _texts(page.track_box)[-2:] == ["English", "English (auto-generated)"]
        assert page.translation_button.isVisibleTo(page)
        # none picked: what it does
        assert page.translation_button.text() == "Choose..."

    def test_a_translation_picked_in_the_menu_s_dialog(
        self, setup, fetcher, monkeypatch
    ):
        manager, blocks = setup
        page = _page(manager)
        _pick(manager, blocks[1])
        asked = []

        def get_language(languages, current=None, parent=None):
            asked.append((languages, current, parent))
            return "ja"

        monkeypatch.setattr(PickTranslationDialog, "get_language", get_language)

        page.translation_button.click()

        assert asked == [
            ([("de", "German"), ("ja", "Japanese")], None, manager._window)
        ]
        assert blocks[1].video_params.subtitle_selection == SubtitleSite(
            language="ja", source=TRANSLATED
        )
        assert fetcher.asked[-1] == _offer("ja", TRANSLATED)
        assert page.translation_button.text() == "Japanese"
        assert page.track_box.currentText() == "Japanese (auto-translated)"

    def test_the_dialog_dismissed(self, setup, monkeypatch):
        manager, blocks = setup
        _pick(manager, blocks[1])
        monkeypatch.setattr(
            PickTranslationDialog, "get_language", lambda *_a, **_k: None
        )

        _page(manager).translation_button.click()

        assert blocks[1].video_params.subtitle_selection == SubtitleDisabled()

    def test_no_translations_for_a_file(self, setup):
        manager, blocks = setup
        page = _page(manager)

        _pick(manager, blocks[0])

        assert not page.translation_button.isVisibleTo(page)

    def test_languages_for_all_picked(self, setup):
        manager, blocks = setup
        box = _page(manager).languages_box
        _pick(manager, blocks[0], blocks[1])

        box.setText("ja, en")
        box.setModified(True)
        box.editingFinished.emit()

        assert [b.video_params.subtitle_languages for b in blocks] == [
            "ja, en",
            "ja, en",
            "en",
        ]

    def test_detect_for_files_on_this_computer(self, setup):
        manager, blocks = setup
        page = _page(manager)
        _pick(manager, *blocks)

        page.detect_check.click()

        assert [b.video_params.is_external_subtitle_autodiscover for b in blocks] == [
            True,
            False,
            True,
        ]

    def test_add_file_for_one_on_this_computer(self, setup):
        manager, blocks = setup
        page = _page(manager)

        _pick(manager, blocks[1])
        assert not page.add_file_button.isEnabled()
        assert page.add_file_button.toolTip() == "Only for a file on this computer"

        _pick(manager, blocks[0], blocks[2])
        assert not page.add_file_button.isEnabled()

        _pick(manager, blocks[0])
        assert page.add_file_button.isEnabled()

    def test_remove_files_where_some_were_added(self, setup, tmp_path):
        manager, blocks = setup
        page = _page(manager)
        _pick(manager, blocks[0])
        assert not page.remove_files_button.isVisibleTo(page)

        blocks[0].video_params.external_subtitles = [tmp_path / "film.en.srt"]
        manager._refresh()
        assert page.remove_files_button.isVisibleTo(page)

        page.remove_files_button.click()

        assert blocks[0].video_params.external_subtitles == []
        assert blocks[0].loaded_with

    def test_the_encoding_loads_them_again(self, setup):
        manager, blocks = setup
        box = _page(manager).encoding_box
        _pick(manager, blocks[0], blocks[2])

        _choose(box, "Windows-1251")

        # not the one with no subtitles: nothing to read, as the menu
        assert [b.video_params.subtitle_encoding for b in blocks] == [
            "Windows-1251",
            "",
            "",
        ]
        assert blocks[0].loaded_with
        assert not blocks[2].loaded_with

    def test_no_encoding_for_one_with_no_subtitles(self, setup):
        manager, blocks = setup
        page = _page(manager)

        _pick(manager, blocks[2])

        assert not page.encoding_box.isVisibleTo(page)

    def test_no_encoding_for_a_site_s_alone(self, setup):
        manager, blocks = setup
        page = _page(manager)
        blocks[1].video_driver.subtitle_tracks = {}

        _pick(manager, blocks[1])
        assert not page.encoding_box.isVisibleTo(page)

        _pick(manager, blocks[0])
        assert page.encoding_box.isVisibleTo(page)

    def test_not_a_change_to_undo(self, setup):
        manager, blocks = setup
        _pick(manager, blocks[0])

        _choose(_page(manager).track_box, OFF_TRACK)

        assert not manager._window.undo_button.isEnabled()


class TestDelay:
    def test_it_goes_to_those_picked_with_subtitles(self, setup):
        manager, blocks = setup
        page = _page(manager)
        _pick(manager, *blocks)

        page.delay_box.setValue(1500)

        assert _delays(blocks) == [1500, 1500, 0]
        assert blocks[0].video_driver.delays == [1500]
        assert blocks[2].video_driver.delays == []

    def test_a_slider_s_moves_are_one_change_to_undo(self, setup):
        manager, blocks = setup
        window = manager._window
        page = _page(manager)
        _pick(manager, blocks[0])

        for delay in (100, 200, 300):
            page.delay_slider._set_by_viewer(delay)
        assert _delays(blocks)[0] == 300

        window.undo_button.click()

        assert _delays(blocks)[0] == 0
        assert not window.undo_button.isEnabled()

    @pytest.mark.parametrize(
        ("delay", "reach", "end"),
        [
            (1500, 2000, "+2 s"),
            (5000, 10000, "+10 s"),
            (-30000, 60000, "+60 s"),
            (120000, 300000, "+300 s"),
        ],
    )
    def test_the_slider_widens_for_a_delay_past_its_ends(
        self, setup, delay, reach, end
    ):
        manager, blocks = setup
        page = _page(manager)
        _pick(manager, blocks[0])

        page.delay_box.setValue(delay)

        assert (page.delay_slider._minimum, page.delay_slider._maximum) == (
            -reach,
            reach,
        )
        assert page.delay_scale._ends[2].text() == end

    def test_no_reset_in_its_heading(self, setup):
        manager, _ = setup

        assert "subtitle_delay" not in manager._window.card_resets

    def test_its_row_s_reset(self, setup):
        manager, blocks = setup
        reset = _page(manager).delay_reset
        _pick(manager, blocks[0], blocks[1])
        assert not reset.isEnabled()

        _page(manager).delay_box.setValue(-400)
        assert reset.isEnabled()

        reset.click()

        assert _delays(blocks) == [0, 0, 0]
        assert not reset.isEnabled()

    def test_each_video_its_own(self, setup):
        manager, blocks = setup
        _pick(manager, blocks[0], blocks[1])

        manager._window.each_set.emit(
            "subtitle_delay_ms", {blocks[0].video_id: 700, blocks[1].video_id: -300}
        )

        assert _delays(blocks)[:2] == [700, -300]

        manager._window.undo_button.click()

        assert _delays(blocks)[:2] == [0, 0]

    def test_one_set_on_the_cell_can_be_undone(self, setup):
        manager, blocks = setup
        window = manager._window
        _pick(manager, blocks[0])

        blocks[0].subtitles.delay_increase()
        manager._refresh()
        assert window.undo_button.isEnabled()

        window.undo_button.click()

        assert _delays(blocks)[0] == 0


@pytest.fixture
def fonts(monkeypatch):
    """The fonts listed: none offscreen."""

    monkeypatch.setattr(
        subtitles_page_module,
        "font_families",
        lambda: {"": "Default", "Serif One": "Serif One"},
    )


class TestLook:
    def test_shown_as_the_video_has_it(self, setup):
        manager, blocks = setup
        page = _page(manager)
        style = SubtitleStyle(size=120, margin=30, color="#ffff00")
        blocks[0].subtitles.set_style(style)

        _pick(manager, blocks[0])

        assert page.size_box.value() == 120
        assert page.size_slider.value == 120
        assert page.margin_box.value() == 30
        assert page.color_picker.color.name() == "#ffff00"
        assert page.size_reset.isEnabled()

    def test_no_reset_where_it_is_as_new_videos_have_it(self, setup):
        manager, blocks = setup
        page = _page(manager)
        _pick(manager, blocks[0])

        assert not page.size_reset.isEnabled()
        assert not page.color_reset.isEnabled()
        assert not page.bold_reset.isEnabled()
        assert not manager._window.card_resets["subtitle_look"].isEnabled()

    def test_new_videos_changed_later_leaves_it(self, setup):
        manager, blocks = setup
        page = _page(manager)
        Settings().set("video_defaults/subtitle_size", 150)

        _pick(manager, blocks[0])

        assert page.size_box.value() == 100
        assert page.size_reset.isEnabled()

        page.size_reset.click()

        assert _styles(blocks)[0].size == 150

    def test_a_reset_goes_to_the_playlist_s_new_videos(self, setup):
        manager, blocks = setup
        page = _page(manager)
        Settings().set("video_defaults/subtitle_size", 120)
        PlaylistSettings().set("video_defaults/subtitle_size", 140)
        try:
            _pick(manager, blocks[0])

            page.size_reset.click()

            assert _styles(blocks)[0].size == 140
        finally:
            PlaylistSettings().clear()

    def test_it_goes_to_those_picked_with_subtitles(self, setup):
        manager, blocks = setup
        page = _page(manager)
        _pick(manager, *blocks)

        page.size_box.setValue(150)
        page.margin_box.setValue(40)

        changed = SubtitleStyle(size=150, margin=40)
        assert _styles(blocks) == [changed, changed, PLAIN]
        assert blocks[0].video_driver.styles[-1] == changed
        assert blocks[2].video_driver.styles == []
        assert page.size_reset.isEnabled()
        assert manager._window.card_resets["subtitle_look"].isEnabled()

    def test_a_slider_s_moves_are_one_change_to_undo(self, setup):
        manager, blocks = setup
        window = manager._window
        page = _page(manager)
        _pick(manager, blocks[0])

        for size in (110, 120, 130):
            page.size_slider._set_by_viewer(size)
        assert _styles(blocks)[0].size == 130

        window.undo_button.click()

        assert _styles(blocks)[0] == PLAIN
        assert not window.undo_button.isEnabled()

    def test_a_double_click_past_the_slider_is_new_videos(self, setup):
        manager, blocks = setup
        Settings().set("video_defaults/subtitle_size", 400)
        page = _page(manager)
        _pick(manager, blocks[0])
        page.size_box.setValue(150)

        page.size_slider.mouseDoubleClickEvent(None)

        assert _styles(blocks)[0].size == 400

    def test_one_edited_by_hand_past_it_shown_within_it(self, setup):
        manager, blocks = setup
        blocks[0].video_params.subtitle_size = 900
        blocks[0].video_params.subtitle_color = "red"
        page = _page(manager)

        _pick(manager, blocks[0])

        assert page.size_box.value() == 500
        assert page.color_picker.color.name() == "#ffffff"

    def test_the_colour_picked(self, setup):
        manager, blocks = setup
        page = _page(manager)
        _pick(manager, blocks[0], blocks[1])

        page.color_picker._take(QColor("#ff8800"))

        colors = [style.color for style in _styles(blocks)]
        assert colors == ["#ff8800", "#ff8800", "#ffffff"]
        assert page.color_reset.isEnabled()

        page.color_reset.click()

        assert _styles(blocks)[:2] == [PLAIN, PLAIN]

    def test_different_colours_shown_mixed(self, setup):
        manager, blocks = setup
        page = _page(manager)
        blocks[0].subtitles.set_style(SubtitleStyle(color="#ff0000"))

        _pick(manager, blocks[0], blocks[1])

        assert page.color_picker._text_instead == MIXED_TEXT

        _pick(manager, blocks[0])

        assert page.color_picker._text_instead is None
        assert page.color_picker.color.name() == "#ff0000"

    def test_the_mixed_colour_shown_taken_by_all(self, setup):
        manager, blocks = setup
        page = _page(manager)
        blocks[0].subtitles.set_style(SubtitleStyle(color="#ff0000"))
        _pick(manager, blocks[0], blocks[1])

        page.color_picker._take(QColor("#ff0000"))

        assert [style.color for style in _styles(blocks)[:2]] == ["#ff0000"] * 2

    def test_bold(self, setup):
        manager, blocks = setup
        page = _page(manager)
        _pick(manager, blocks[0])

        page.bold_check.click()

        assert _styles(blocks)[0] == SubtitleStyle(bold=True)
        assert page.bold_reset.isEnabled()

        page.bold_reset.click()

        assert _styles(blocks)[0] == PLAIN

    def test_bold_for_some_half_ticked_and_then_for_all(self, setup):
        manager, blocks = setup
        page = _page(manager)
        blocks[0].subtitles.set_style(SubtitleStyle(bold=True))
        _pick(manager, blocks[0], blocks[1])

        assert page.bold_check.checkState() == Qt.CheckState.PartiallyChecked

        page.bold_check.click()

        assert [style.bold for style in _styles(blocks)[:2]] == [True, True]

    def test_the_card_s_reset_back_to_new_videos(self, setup):
        manager, blocks = setup
        window = manager._window
        _pick(manager, blocks[0], blocks[1])
        style = SubtitleStyle(
            size=200, margin=10, color="#00ff00", bold=True, shadow=False
        )
        for block in blocks[:2]:
            block.subtitles.set_style(style)
            block.subtitles.set_delay(500)
        manager._refresh()

        window.card_resets["subtitle_look"].click()

        # the effects are the other card's
        assert _styles(blocks) == [SubtitleStyle(shadow=False)] * 2 + [PLAIN]
        assert _delays(blocks) == [500, 500, 0]

        window.undo_button.click()

        assert _styles(blocks)[:2] == [style, style]

    def test_a_font_of_its_own(self, fonts, setup):
        manager, blocks = setup
        page = _page(manager)
        family = "Serif One"
        _pick(manager, blocks[0])

        _choose(page.font_box, family)

        assert _styles(blocks)[0] == SubtitleStyle(font=family)
        assert blocks[0].video_driver.styles[-1] == SubtitleStyle(font=family)
        assert page.font_reset.isEnabled()

        page.font_reset.click()

        assert _styles(blocks)[0] == PLAIN

    def test_a_font_this_machine_hasn_t_got_shown_as_itself(self, fonts, setup):
        manager, blocks = setup
        page = _page(manager)
        blocks[0].subtitles.set_style(SubtitleStyle(font="Elsewhere Sans"))

        _pick(manager, blocks[0])

        assert page.font_box.currentText() == "Elsewhere Sans"

    def test_different_fonts_shown_as_mixed(self, fonts, setup):
        manager, blocks = setup
        page = _page(manager)
        blocks[0].subtitles.set_style(SubtitleStyle(font="Serif One"))
        _pick(manager, blocks[0], blocks[1])

        assert page.font_box.currentIndex() == -1

        _pick(manager, blocks[0])

        assert page.font_box.currentText() == "Serif One"

    def test_each_video_its_own_size(self, setup):
        manager, blocks = setup
        _pick(manager, blocks[0], blocks[1])

        manager._window.each_set.emit(
            "subtitle_size", {blocks[0].video_id: 80, blocks[1].video_id: 180}
        )

        assert [style.size for style in _styles(blocks)[:2]] == [80, 180]

    def test_greyed_out_with_no_subtitles(self, setup):
        manager, blocks = setup
        page = _page(manager)

        _pick(manager, blocks[2])

        assert not page.look_card.body.isEnabled()
        assert not page.effects_card.body.isEnabled()

        _pick(manager, blocks[0])

        assert page.look_card.body.isEnabled()
        assert page.effects_card.body.isEnabled()

    def test_one_loading_keeps_it_for_its_load(self, setup):
        manager, blocks = setup
        _pick(manager, blocks[0])
        _page(manager).size_box.setValue(150)
        manager._copy()
        blocks[1].is_video_initialized = False

        _pick(manager, blocks[1])
        manager._paste(frozenset({SUBTITLE_LOOK}))

        assert _styles(blocks)[1] == SubtitleStyle(size=150)
        assert blocks[1].video_driver.styles == []


class TestEffects:
    def test_the_outline(self, setup):
        manager, blocks = setup
        page = _page(manager)
        _pick(manager, blocks[0])

        page.outline_choices.chosen.emit(SubtitleOutline.THICK)

        assert _styles(blocks)[0] == SubtitleStyle(outline=SubtitleOutline.THICK)
        assert page.outline_reset.isEnabled()
        assert not page.outline_color_reset.isEnabled()

    def test_no_outline_greys_its_colour_out(self, setup):
        manager, blocks = setup
        page = _page(manager)
        _pick(manager, blocks[0])

        assert page.outline_color_picker.isEnabled()

        page.outline_choices.chosen.emit(SubtitleOutline.NONE)
        manager._refresh()

        assert not page.outline_color_picker.isEnabled()

    def test_the_shadow_and_its_colour_reset_together(self, setup):
        manager, blocks = setup
        page = _page(manager)
        _pick(manager, blocks[0])

        page.shadow_check.click()
        page.shadow_color_picker._take(QColor("#ff0000"))
        manager._refresh()

        assert _styles(blocks)[0] == SubtitleStyle(shadow=False, shadow_color="#ff0000")
        assert not page.shadow_color_picker.isEnabled()

        page.shadow_reset.click()

        assert _styles(blocks)[0] == PLAIN

        # one change: one undo brings both back
        manager._window.undo_button.click()

        assert _styles(blocks)[0] == SubtitleStyle(shadow=False, shadow_color="#ff0000")

    def test_the_box(self, setup):
        manager, blocks = setup
        page = _page(manager)
        _pick(manager, blocks[0])

        assert not page.background_color_picker.isEnabled()

        page.background_check.click()
        page.background_color_picker._take(QColor("#202020"))
        manager._refresh()

        assert _styles(blocks)[0] == SubtitleStyle(
            background=True, background_color="#202020"
        )
        assert page.background_color_picker.isEnabled()
        assert blocks[0].video_driver.styles[-1] == _styles(blocks)[0]

    def test_the_card_s_reset_back_to_new_videos(self, setup):
        manager, blocks = setup
        window = manager._window
        _pick(manager, blocks[0])
        style = SubtitleStyle(size=150, outline=SubtitleOutline.THIN, background=True)
        blocks[0].subtitles.set_style(style)
        manager._refresh()

        assert window.card_resets["subtitle_effects"].isEnabled()

        window.card_resets["subtitle_effects"].click()

        assert _styles(blocks)[0] == SubtitleStyle(size=150)
        assert not window.card_resets["subtitle_effects"].isEnabled()


class TestPaste:
    def test_the_look_and_effects_given_unless_asked_not_to(self, setup):
        assert {SUBTITLE_LOOK, SUBTITLE_EFFECTS} <= DEFAULT_COPY_GROUPS

    def test_the_look_given(self, setup):
        manager, blocks = setup
        _pick(manager, blocks[0])
        _page(manager).margin_box.setValue(60)
        manager._copy()

        _pick(manager, blocks[1], blocks[2])
        manager._paste(DEFAULT_COPY_GROUPS)

        assert [style.margin for style in _styles(blocks)] == [60, 60, 0]

        manager._window.undo_button.click()

        assert [style.margin for style in _styles(blocks)] == [60, 0, 0]

    def test_the_effects_alone_given(self, setup):
        manager, blocks = setup
        blocks[0].subtitles.set_style(SubtitleStyle(size=150, background=True))
        _pick(manager, blocks[0])
        manager._copy()

        _pick(manager, blocks[1])
        manager._paste(frozenset({SUBTITLE_EFFECTS}))

        assert _styles(blocks)[1] == SubtitleStyle(background=True)

    def test_the_delay_not_given_unless_asked(self, setup):
        assert SUBTITLE_DELAY not in DEFAULT_COPY_GROUPS

    def test_the_delay_given_where_asked(self, setup):
        manager, blocks = setup
        _pick(manager, blocks[0])
        _page(manager).delay_box.setValue(800)
        manager._copy()

        _pick(manager, blocks[1], blocks[2])
        manager._paste(frozenset({SUBTITLE_DELAY}))

        assert _delays(blocks) == [800, 800, 0]

        manager._window.undo_button.click()

        assert _delays(blocks) == [800, 0, 0]


def test_a_file_it_cant_read_left_out(setup, tmp_path, monkeypatch):
    manager, blocks = setup
    beside = ("file", str(tmp_path / "film.en.srt"))
    # an MPV whose FFmpeg can't read it: the menu greys it out
    monkeypatch.setattr(SubtitleControl, "is_readable", lambda _self, _path: False)

    _pick(manager, blocks[0])

    assert beside not in _page(manager).track_box._keys


def test_the_file_s_own_where_it_marks_none_shown_as_off(setup):
    manager, blocks = setup
    blocks[0].video_driver.default_subtitle_track_id = None
    blocks[0].video_params.subtitle_selection = SubtitleDefault()

    _pick(manager, blocks[0])

    assert _page(manager).track_box.currentText() == "Off"


def test_its_files_looked_for_beside_it(setup, tmp_path):
    """Found again once a while, the tab shown."""

    manager, blocks = setup
    box = _page(manager).track_box
    _pick(manager, blocks[0])
    beside = ("file", str(tmp_path / "film.en.srt"))
    assert beside in box._keys

    Path(tmp_path / "film.en.srt").unlink()
    manager._refresh()

    # kept for a moment
    assert beside in box._keys
