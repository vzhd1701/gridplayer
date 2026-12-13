"""The parts a cell's overlay shows over a video, as the playlist picks
them, and Previous and Next."""

from unittest.mock import Mock

import pytest
from PyQt6.QtWidgets import QApplication

from gridplayer.models.overlay_rules import OverlayRules
from gridplayer.models.video import Video
from gridplayer.params.static import OverlayPart
from gridplayer.widgets.video_block_navigation import NavigationControl
from gridplayer.widgets.video_overlay import OverlayBlock, OverlayMode


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def overlay():
    overlay = OverlayBlock()
    overlay.resize(640, 360)
    overlay.show()
    overlay.set_label("a video.mp4")
    overlay.set_position(1000, 100_000)
    overlay.set_list_place("3/12")
    overlay.set_can_step(True)
    yield overlay
    overlay.close()


NAMES = (
    "label_text",
    "list_place_button",
    "parameters_button",
    "exit_button",
    "play_pause_button",
    "previous_file_button",
    "next_file_button",
    "label_progress",
    "progress_bar",
    "volume_button",
    "play_button",
)


def _shown(overlay) -> set[str]:
    if overlay.control_widget.isHidden():
        return set()
    return {name for name in NAMES if not getattr(overlay, name).isHidden()}


def _with_parts(overlay, *parts):
    overlay.apply_rules(OverlayRules(parts=frozenset(parts)))


class TestParts:
    def test_all_by_default(self, overlay):
        assert {
            "label_text",
            "list_place_button",
            "exit_button",
            "play_pause_button",
            "previous_file_button",
            "label_progress",
            "progress_bar",
            "volume_button",
        } <= _shown(overlay)

    def test_those_picked_alone(self, overlay):
        _with_parts(overlay, OverlayPart.PLAY_PAUSE, OverlayPart.SEEK_BAR)

        assert _shown(overlay) == {"play_pause_button", "progress_bar"}

    @pytest.mark.parametrize(
        ("part", "names"),
        [
            (OverlayPart.TITLE, {"label_text"}),
            (OverlayPart.LIST_PLACE, {"list_place_button"}),
            (OverlayPart.PARAMETERS, {"parameters_button"}),
            (OverlayPart.CLOSE, {"exit_button"}),
            (OverlayPart.PLAY_PAUSE, {"play_pause_button"}),
            (OverlayPart.PREVIOUS_NEXT, {"previous_file_button", "next_file_button"}),
            (OverlayPart.TIME, {"label_progress"}),
            (OverlayPart.SEEK_BAR, {"progress_bar"}),
            (OverlayPart.VOLUME, {"volume_button"}),
        ],
    )
    def test_one_left_out(self, overlay, part, names):
        _with_parts(overlay, *(p for p in OverlayPart if p is not part))

        assert names <= set(NAMES) - _shown(overlay)
        assert _shown(overlay)

    def test_the_size_buttons(self, overlay):
        overlay.set_cell_size_controls(True, True)
        buttons = overlay._cell_size_buttons()[:3]
        assert not any(button.isHidden() for button in buttons)

        _with_parts(overlay, *(p for p in OverlayPart if p is not OverlayPart.SIZE))

        assert all(button.isHidden() for button in buttons)

    def test_the_time_in_the_bars_place(self, overlay):
        overlay.resize(240, 200)
        assert overlay.label_progress.isHidden()

        _with_parts(overlay, OverlayPart.PLAY_PAUSE, OverlayPart.TIME)

        assert not overlay.label_progress.isHidden()

    def test_the_volume_bar_with_its_box(self, overlay):
        overlay.set_volume_position(0.5, 1.0)
        overlay.volume_button.is_off = False
        overlay._sync_volume_chrome()
        assert not overlay.volume_bar.isHidden()

        _with_parts(overlay, *(p for p in OverlayPart if p is not OverlayPart.VOLUME))

        assert overlay.volume_bar.isHidden()

    def test_a_stopped_cell_offers_what_it_has(self, overlay):
        _with_parts(overlay)
        overlay.set_mode(OverlayMode.STOPPED)

        assert {"play_button", "label_text", "exit_button"} <= _shown(overlay)

    def test_all_back(self, overlay):
        everything = _shown(overlay)

        _with_parts(overlay, OverlayPart.SEEK_BAR)
        _with_parts(overlay, *OverlayPart)

        assert _shown(overlay) == everything


class TestPreviousAndNext:
    def test_after_play_pause(self, overlay):
        row = overlay.bottom_bar
        play = row.indexOf(overlay.play_pause_button)

        assert {"previous_file_button", "next_file_button"} <= _shown(overlay)
        assert row.indexOf(overlay.previous_file_button) == play + 1
        assert row.indexOf(overlay.next_file_button) == play + 2

    def test_none_with_nothing_to_go_to(self, overlay):
        overlay.set_can_step(False)

        assert not {"previous_file_button", "next_file_button"} & _shown(overlay)

    def test_none_over_a_failed_cell(self, overlay):
        overlay.set_mode(OverlayMode.ERROR)

        assert not {"previous_file_button", "next_file_button"} & _shown(overlay)

    def test_clicked_said(self, overlay):
        said = []
        overlay.previous_file_clicked.connect(lambda: said.append("previous"))
        overlay.next_file_clicked.connect(lambda: said.append("next"))

        overlay.previous_file_button.clicked.emit()
        overlay.next_file_button.clicked.emit()

        assert said == ["previous", "next"]


def _navigation(**block):
    return NavigationControl(Mock(**block))


class TestAnythingToGoTo:
    def test_a_file_has_its_folder(self):
        navigation = _navigation(
            video_params=Video(uri="C:/a.mp4"), media_list=None, is_local_file=True
        )

        assert navigation.has_others

    @pytest.mark.parametrize("can_skip", [False, True])
    def test_a_list_needs_another_item(self, can_skip):
        navigation = _navigation(video_params=Video(uri="C:/a.mp4"))
        navigation._block.recovery.can_skip = can_skip

        assert navigation.has_others is can_skip

    def test_nothing_with_no_video(self):
        assert not _navigation(video_params=None).has_others
