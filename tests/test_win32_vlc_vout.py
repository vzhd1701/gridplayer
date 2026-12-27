from unittest.mock import MagicMock

import pytest
from PyQt6.QtCore import QRect
from PyQt6.QtWidgets import QApplication

import gridplayer.utils.system.win32_vlc_vout as vlc_vout
from gridplayer.params import env
from gridplayer.widgets.video_frame_vlc_hw import VideoFrameVLCHW
from gridplayer.widgets.video_frame_vlc_hw_sp import VideoFrameVLCHWSP

SURFACE = 1
MAIN = 2
PICTURE = 3


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    return QApplication.instance() or QApplication([])


class _Windows:
    """A window tree as VLC leaves it inside the surface, noting moves."""

    def __init__(self, monkeypatch, surface_size, main_size, picture_rect):
        self.client = {SURFACE: surface_size, MAIN: main_size}
        self.tree = {SURFACE: [MAIN], MAIN: [PICTURE], PICTURE: []}
        self.classes = {
            MAIN: "VLC video main 00000186B0EFC8B0",
            PICTURE: "VLC video output 00000186B0EFC8B0",
        }
        self.rects = {PICTURE: picture_rect}
        self.shown = set()
        self.moved = []

        monkeypatch.setattr(vlc_vout, "_client_size", self.client.__getitem__)
        monkeypatch.setattr(vlc_vout, "_children", self.tree.__getitem__)
        monkeypatch.setattr(vlc_vout, "_class_name", self.classes.__getitem__)
        monkeypatch.setattr(vlc_vout, "_rect_in", lambda hwnd, _: self.rects[hwnd])
        monkeypatch.setattr(vlc_vout, "_is_shown", self.shown.__contains__)
        monkeypatch.setattr(
            vlc_vout, "_set_rect", lambda hwnd, rect: self.moved.append((hwnd, rect))
        )


# a 3x3 cell of a 1200x700 window and the whole window, each with the 8px
# margin the surface is grown by on every side
CELL_SHOWN = (8, 8, 400, 234)
WINDOW_SHOWN = (8, 8, 1200, 700)


def _covers(rect, area):
    x, y, w, h = rect
    ax, ay, aw, ah = area
    return x <= ax and y <= ay and x + w >= ax + aw and y + h >= ay + ah


def test_vlc_windows_grow_with_the_surface(monkeypatch):
    """A cell going single: VLC's windows are still the size of the cell."""
    windows = _Windows(monkeypatch, (1216, 716), (416, 250), (0, 3, 416, 243))

    vlc_vout._fit_vlc_windows(SURFACE, CELL_SHOWN, WINDOW_SHOWN)

    assert windows.moved[0] == (MAIN, (0, 0, 1216, 716))
    picture, rect = windows.moved[1]
    assert picture == PICTURE
    assert _covers(rect, WINDOW_SHOWN)


def test_vlc_windows_shrink_with_the_surface(monkeypatch):
    windows = _Windows(monkeypatch, (416, 250), (1216, 716), (0, 3, 1216, 709))

    vlc_vout._fit_vlc_windows(SURFACE, WINDOW_SHOWN, CELL_SHOWN)

    assert windows.moved[0] == (MAIN, (0, 0, 416, 250))
    assert _covers(windows.moved[1][1], CELL_SHOWN)


def test_what_was_out_of_sight_stays_out_of_sight(monkeypatch):
    """The picture reaches 4 rows below what is on show of the cell, where
    NVIDIA can leave rows unpainted. Stretched ~3x for single mode they
    reached past the margin: a black line at the bottom for a moment."""
    windows = _Windows(monkeypatch, (1216, 716), (416, 250), (0, 3, 416, 243))

    vlc_vout._fit_vlc_windows(SURFACE, CELL_SHOWN, WINDOW_SHOWN)

    _, (_x, y, _w, h) = windows.moved[1]
    shown_bottom = WINDOW_SHOWN[1] + WINDOW_SHOWN[3]
    hidden_rows = (3 + 243) - (CELL_SHOWN[1] + CELL_SHOWN[3])
    assert (y + h) - shown_bottom >= 3 * hidden_rows
    assert WINDOW_SHOWN[1] - y >= 3 * (CELL_SHOWN[1] - 3)


def test_pillarboxed_picture_fills_what_is_on_show(monkeypatch):
    """With bars, the surface is over the picture only, and so is the
    part of it on show."""
    windows = _Windows(monkeypatch, (226, 716), (618, 250), (0, 0, 618, 250))

    vlc_vout._fit_vlc_windows(SURFACE, (8, 8, 602, 234), (8, 8, 210, 700))

    assert windows.moved[0] == (MAIN, (0, 0, 226, 716))
    assert _covers(windows.moved[1][1], (8, 8, 210, 700))


def test_vlc_windows_left_alone_once_vlc_caught_up(monkeypatch):
    """VLC's own placement of the picture is never second-guessed."""
    windows = _Windows(monkeypatch, (416, 250), (416, 250), (0, 3, 416, 243))

    vlc_vout._fit_vlc_windows(SURFACE, CELL_SHOWN, CELL_SHOWN)

    assert windows.moved == []


def test_windows_that_are_not_vlc_left_alone(monkeypatch):
    windows = _Windows(monkeypatch, (1216, 716), (416, 250), (0, 3, 416, 243))
    windows.classes[MAIN] = "Qt5152QWindowIcon"

    vlc_vout._fit_vlc_windows(SURFACE, CELL_SHOWN, WINDOW_SHOWN)

    assert windows.moved == []


def test_vlc_windows_not_made_yet(monkeypatch):
    windows = _Windows(monkeypatch, (1216, 716), (0, 0), (0, 0, 0, 0))

    vlc_vout._fit_vlc_windows(SURFACE, CELL_SHOWN, WINDOW_SHOWN)

    assert windows.moved == []


def test_nothing_done_off_windows(monkeypatch):
    """Tests draw offscreen: there is no native window to look inside."""
    fit = MagicMock()
    monkeypatch.setattr(vlc_vout, "_fit_vlc_windows", fit)
    surface = MagicMock(isVisible=lambda: True)

    vlc_vout.fit_vlc_vout_windows(surface, QRect(0, 0, 9, 9), QRect(0, 0, 9, 9))

    fit.assert_not_called()


def _on_windows(monkeypatch):
    monkeypatch.setattr(vlc_vout.QGuiApplication, "platformName", lambda: "windows")
    return MagicMock(winId=lambda: SURFACE)


def test_vlc_picture_not_up_until_vlc_shows_it(monkeypatch):
    """VLC makes its picture window hidden and shows it once it has drawn
    into it: until then only its black main window is there."""
    windows = _Windows(monkeypatch, (416, 250), (416, 250), (0, 3, 416, 243))
    surface = _on_windows(monkeypatch)

    assert vlc_vout.vlc_picture(surface) == vlc_vout.VlcPicture(
        is_shown=False,
        rect=(0, 3, 416, 243),
        window_size=(416, 250),
        surface_size=(416, 250),
    )

    windows.shown.add(PICTURE)

    assert vlc_vout.vlc_picture(surface).is_shown


def test_vlc_picture_says_how_far_vlc_has_caught_up(monkeypatch):
    _Windows(monkeypatch, (1216, 716), (416, 250), (0, 3, 416, 243))
    surface = _on_windows(monkeypatch)

    picture = vlc_vout.vlc_picture(surface)

    assert picture.window_size == (416, 250)
    assert picture.surface_size == (1216, 716)


def test_no_vlc_picture_without_vlc_windows(monkeypatch):
    windows = _Windows(monkeypatch, (416, 250), (416, 250), (0, 3, 416, 243))
    windows.classes[MAIN] = "Qt5152QWindowIcon"
    surface = _on_windows(monkeypatch)

    assert vlc_vout.vlc_picture(surface) is None


def test_no_vlc_picture_off_windows():
    surface = MagicMock(winId=lambda: SURFACE)

    assert vlc_vout.vlc_picture(surface) is None


def _hw_frame(frame_cls):
    class _Stub(frame_cls):
        def driver_setup(self, vlc_options):
            return MagicMock()

    if frame_cls is VideoFrameVLCHW:
        return _Stub(vlc_options=[], process_manager=MagicMock())
    return _Stub(vlc_options=[])


@pytest.mark.parametrize("frame_cls", [VideoFrameVLCHW, VideoFrameVLCHWSP])
def test_vlc_told_about_the_view_after_its_windows_are_sized(frame_cls, monkeypatch):
    """Woken by the view while its windows are being sized, VLC could place
    its picture where they are about to be overruled (see
    fit_vlc_vout_windows)."""
    # macOS has no VLC Hardware in processes of its own
    monkeypatch.setattr(env, "IS_MACOS", False)
    frame = _hw_frame(frame_cls)
    frame.media = MagicMock(is_audio_only=False, cur_video_track=None)
    calls = MagicMock()
    frame._place_native_surface = calls.place
    frame.video_driver.adjust_view = calls.tell_vlc

    frame.adjust_view()

    assert [c[0] for c in calls.mock_calls] == ["place", "tell_vlc"]
