import pytest
from PyQt6.QtCore import QRectF, QSize, Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QApplication, QDialog

from gridplayer.params.static import VideoCrop
from gridplayer.widgets.crop_picker import QCompactCropPicker, SetCropDialog
from gridplayer.widgets.video_frame_base import PauseSnapshot


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    return QApplication.instance() or QApplication([])


def test_get_crop_returns_value_on_accept(mocker):
    def fake_exec(self):
        self._spins["left"].setValue(7)
        self.accept()
        return self.result()

    mocker.patch.object(SetCropDialog, "exec", fake_exec)

    assert SetCropDialog.get_crop(VideoCrop(0, 0, 0, 0)) == VideoCrop(7, 0, 0, 0)


def test_get_crop_returns_none_on_reject(mocker):
    def fake_exec(self):
        self.reject()
        return self.result()

    mocker.patch.object(SetCropDialog, "exec", fake_exec)

    assert SetCropDialog.get_crop(VideoCrop(0, 0, 0, 0)) is None


def test_dialog_edits_a_value():
    dialog = SetCropDialog(VideoCrop(1, 2, 3, 4))

    assert dialog._spins["left"].value() == 1

    dialog.accept()

    assert dialog.result() == QDialog.DialogCode.Accepted
    assert dialog._spin_crop() == VideoCrop(1, 2, 3, 4)


def _snapshot(width, height):
    snapshot = PauseSnapshot()
    pixmap = QPixmap(width, height)
    pixmap.fill(Qt.GlobalColor.black)
    snapshot._snapshot_pixmap = pixmap
    return snapshot


def test_pause_snapshot_does_not_crop_displayed_frame():
    """VLC snapshots the already-cropped output; scaling must not crop again."""
    snapshot = _snapshot(640, 360)

    snapshot.adjust_view(QSize(640, 360), (0, 0, 640, 360))

    assert snapshot.picture_rect() == QRectF(0, 0, 640, 360)


def test_pause_snapshot_does_not_zoom_what_vlc_zoomed_already():
    """The zoom is in VLC's crop, so its snapshot is the zoomed part."""
    snapshot = _snapshot(320, 180)

    snapshot.adjust_view(QSize(640, 360), (0, 0, 640, 360))

    assert snapshot.picture_rect() == QRectF(0, 0, 640, 360)


def test_pause_snapshot_is_stretched_over_where_the_video_was():
    """A rotated video's snapshot comes squeezed into the unrotated size."""
    snapshot = _snapshot(640, 360)

    snapshot.adjust_view(QSize(640, 640), (140, 0, 360, 640))

    assert snapshot.picture_rect() == QRectF(140, 0, 360, 640)


def test_pause_snapshot_reaches_past_the_pane_where_the_video_did():
    """VLC scales its picture up into the hidden margin of a native surface."""
    snapshot = _snapshot(640, 360)

    snapshot.adjust_view(QSize(640, 360), (-8, -4.4, 656, 368.8))

    assert snapshot.picture_rect() == QRectF(-8, -4, 656, 368)


def test_pause_snapshot_without_a_placement_fits_the_pane():
    snapshot = _snapshot(640, 360)

    snapshot.adjust_view(QSize(320, 320), None)

    assert snapshot.picture_rect() == QRectF(0, 70, 320, 180)


def test_pause_snapshot_reset_takes_the_picture_down():
    snapshot = _snapshot(640, 360)
    snapshot.adjust_view(QSize(640, 360), (0, 0, 640, 360))

    snapshot.reset()

    assert snapshot.picture_rect() is None
    assert snapshot.frame_image() is None


def test_compact_picker_opens_value_mode_dialog(mocker):
    picker = QCompactCropPicker()
    captured = {}

    def fake_get_crop(crop, parent):
        captured["crop"] = crop
        return VideoCrop(9, 9, 9, 9)

    mocker.patch.object(SetCropDialog, "get_crop", fake_get_crop)

    picker._open_dialog()

    assert captured["crop"] == VideoCrop(0, 0, 0, 0)
    assert picker.value == VideoCrop(9, 9, 9, 9)
