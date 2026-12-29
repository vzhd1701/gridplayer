"""Reloading the videos after a GPU's driver resets: only while asked for, only
with Direct or VLC Hardware, and once more if they failed to come back."""

import sys
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import Qt

from gridplayer.params.static import MpvOutput, VideoDriver
from gridplayer.player.managers import gpu_reset
from tests.support.managers import app_of
from tests.support.qt import wait_until


class _Watch:
    made = []
    # how many tries to come fail, as with the driver not back yet
    failing = 0
    # and the GPUs each try finds, the last for all after it
    gpus_found = (["Test GPU"],)
    tries = 0

    def __init__(self, on_reset):
        if _Watch.failing:
            _Watch.failing -= 1
            raise OSError("no GPU to watch")

        self.on_reset = on_reset
        self.gpus = _Watch.gpus_found[min(_Watch.tries, len(_Watch.gpus_found) - 1)]
        _Watch.tries += 1
        self.is_closed = False
        _Watch.made.append(self)

    def close(self):
        self.is_closed = True


@pytest.fixture
def settings(settings, monkeypatch):
    settings.set("player/reload_after_gpu_reset", True)
    settings.set("player/video_driver", VideoDriver.MPV_HW)
    settings.set("player/mpv_output", MpvOutput.WINDOW)
    monkeypatch.setattr(gpu_reset.env, "IS_WINDOWS", True)
    # the driver picked is the one that plays, unless a test says otherwise
    monkeypatch.setattr(gpu_reset, "session_video_driver", lambda driver: driver)

    _Watch.made = []
    _Watch.failing = 0
    _Watch.gpus_found = (["Test GPU"],)
    _Watch.tries = 0
    module = SimpleNamespace(GpuResetWatch=_Watch)
    monkeypatch.setitem(sys.modules, "gridplayer.utils.system.win32_gpu_reset", module)

    return settings


def _cell(*, native=True, error=False):
    return SimpleNamespace(has_native_surface=lambda: native, is_error=error)


@pytest.fixture
def ctx():
    return SimpleNamespace(video_blocks=[_cell()], is_drag_ui=False)


@pytest.fixture
def list_window():
    return SimpleNamespace(is_edited=False)


def _manager(ctx, list_window=None):
    def is_edited():
        return list_window is not None and list_window.is_edited

    app = app_of(lists={"is_list_window_edited": is_edited})
    return gpu_reset.GpuResetManager(context=ctx, app=app)


@pytest.fixture
def manager(settings, ctx, list_window):
    manager = _manager(ctx, list_window)
    manager.reloads = []
    manager.reload_needed.connect(lambda: manager.reloads.append(1))
    # at once, rather than seconds later
    manager._reload_timer.setInterval(0)
    manager._check_timer.setInterval(0)
    manager._retry_timer.setInterval(0)
    yield manager
    manager.stop()


def _reset():
    _Watch.made[-1].on_reset("Test GPU")


def _reset_and_reloaded(manager):
    _reset()
    wait_until(lambda: manager.reloads == [1])


@pytest.fixture
def qapp_wait():
    """For seeing that nothing happens."""

    from PyQt6.QtCore import QCoreApplication, QEventLoop, QTimer

    def wait(ms=50):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()
        QCoreApplication.processEvents()

    return wait


@pytest.mark.parametrize(
    ("driver", "output", "is_watched"),
    [
        (VideoDriver.MPV_HW, MpvOutput.WINDOW, True),
        (VideoDriver.MPV_HW, MpvOutput.READBACK, False),
        (VideoDriver.MPV_HW, MpvOutput.GL, False),
        (VideoDriver.MPV_SW, MpvOutput.WINDOW, False),
        (VideoDriver.VLC_HW, MpvOutput.READBACK, True),
        (VideoDriver.VLC_HW_SP, MpvOutput.READBACK, True),
        (VideoDriver.VLC_SW, MpvOutput.WINDOW, False),
    ],
)
def test_watched_only_with_direct_or_vlc_hardware(
    settings, ctx, driver, output, is_watched
):
    settings.set("player/video_driver", driver)
    settings.set("player/mpv_output", output)
    # none open yet
    ctx.video_blocks[:] = []

    manager = _manager(ctx)

    assert bool(_Watch.made) == is_watched
    manager.stop()


def test_watched_with_vlc_hardware_standing_in(settings, ctx, monkeypatch):
    settings.set("player/mpv_output", MpvOutput.GL)
    ctx.video_blocks[:] = []
    # MPV picked, but libmpv won't load
    monkeypatch.setattr(
        gpu_reset, "session_video_driver", lambda driver: VideoDriver.VLC_HW
    )

    _manager(ctx).stop()

    assert _Watch.made


def test_watched_while_videos_stay_direct_until_a_restart(manager, settings, ctx):
    # Shared picked, and the reload of the open videos put off until a restart
    settings.set("player/mpv_output", MpvOutput.GL)
    manager.apply_settings()

    assert not _Watch.made[0].is_closed

    # once none are open, nothing is left to watch for
    ctx.video_blocks[:] = [_cell(native=False)]
    manager.apply_settings()

    assert _Watch.made[0].is_closed


def test_nothing_runs_when_off(settings, ctx):
    settings.set("player/reload_after_gpu_reset", False)

    _manager(ctx).stop()

    assert not _Watch.made


def test_nothing_runs_off_windows(settings, ctx, monkeypatch):
    monkeypatch.setattr(gpu_reset.env, "IS_WINDOWS", False)

    _manager(ctx).stop()

    assert not _Watch.made


def test_turned_off_stops_the_watch(manager, settings):
    settings.set("player/reload_after_gpu_reset", False)
    manager.apply_settings()

    assert _Watch.made[0].is_closed


def test_turned_off_while_a_reload_waits_reloads_nothing(manager, settings, qapp_wait):
    manager._reload_timer.setInterval(100)
    _Watch.made[-1].on_reset("Test GPU")

    settings.set("player/reload_after_gpu_reset", False)
    manager.apply_settings()
    qapp_wait(250)

    assert manager.reloads == []


@pytest.mark.parametrize("stop", ["turned_off", "closed"])
def test_a_reset_arriving_once_stopped_reloads_nothing(
    manager, settings, qapp_wait, stop
):
    # seen on the watch's thread, then the watch stopped before the reset
    # reaches the manager on its own
    if stop == "turned_off":
        settings.set("player/reload_after_gpu_reset", False)
        manager.apply_settings()
    else:
        manager.stop()

    manager._on_reset("Test GPU")
    qapp_wait(100)

    assert manager.reloads == []
    assert not manager._reload_timer.isActive()


def test_turned_off_before_the_check_reloads_no_more(manager, settings, ctx, qapp_wait):
    manager._check_timer.setInterval(100)
    _reset_and_reloaded(manager)
    ctx.video_blocks[:] = [_cell(error=True)]

    settings.set("player/reload_after_gpu_reset", False)
    manager.apply_settings()
    qapp_wait(250)

    assert manager.reloads == [1]


def test_a_reset_reloads_once_and_watches_again(manager, qapp_wait):
    _reset_and_reloaded(manager)
    qapp_wait()

    assert manager.reloads == [1]
    # the lost devices let go, new ones made
    assert _Watch.made[0].is_closed
    assert len(_Watch.made) == 2
    assert not _Watch.made[1].is_closed


def test_no_reload_without_such_cells(manager, ctx, qapp_wait):
    ctx.video_blocks[:] = [_cell(native=False)]

    _reset()
    qapp_wait()

    assert manager.reloads == []


def test_reloaded_once_more_when_cells_failed(manager, ctx):
    manager._check_timer.setInterval(10_000)
    _reset_and_reloaded(manager)

    ctx.video_blocks[:] = [_cell(error=True)]
    manager._check()
    manager._check()

    assert manager.reloads == [1, 1]


def test_cells_failing_before_are_not_reloaded_for(manager, ctx):
    ctx.video_blocks[:] = [_cell(error=True)]
    manager._check_timer.setInterval(10_000)
    _reset_and_reloaded(manager)

    manager._check()

    assert manager.reloads == [1]


def test_watched_again_once_the_driver_is_back(manager):
    _Watch.failing = 3

    _reset()
    wait_until(lambda: len(_Watch.made) == 2)

    assert manager.reloads == [1]
    assert len(_Watch.made) == 2
    assert not _Watch.made[1].is_closed


@pytest.mark.parametrize("is_turned_on_later", [False, True])
def test_watched_once_the_driver_is_back_with_no_reset_seen(
    settings, ctx, is_turned_on_later
):
    """The player started, or the setting turned on, before it was back."""

    if is_turned_on_later:
        settings.set("player/reload_after_gpu_reset", False)
        manager = _manager(ctx)
        settings.set("player/reload_after_gpu_reset", True)
        _Watch.failing = 2
        manager.apply_settings()
    else:
        _Watch.failing = 2
        manager = _manager(ctx)

    assert _Watch.made == []

    manager._retry_timer.setInterval(0)
    wait_until(lambda: _Watch.made)

    assert len(_Watch.made) == 1
    assert not manager._retry_timer.isActive()

    manager.stop()


def test_retries_give_up_in_the_end(manager):
    _Watch.failing = gpu_reset.RETRIES + 5

    _reset_and_reloaded(manager)
    wait_until(lambda: not manager._retry_timer.isActive())

    assert len(_Watch.made) == 1
    assert not manager._retry_timer.isActive()
    # the first try, then each retry
    assert _Watch.failing == 5 - 1


def _two_gpus(settings, ctx, *found_after):
    _Watch.gpus_found = (["AMD", "NVIDIA"], *found_after)
    manager = _manager(ctx)
    manager._reload_timer.setInterval(0)
    manager._retry_timer.setInterval(0)
    return manager


def _open_watches():
    return [watch.gpus for watch in _Watch.made if not watch.is_closed]


def test_a_gpu_late_to_come_back_is_watched_again(settings, ctx):
    manager = _two_gpus(settings, ctx, ["AMD"], ["AMD"], ["AMD", "NVIDIA"])

    _reset()

    wait_until(lambda: _open_watches() == [["AMD", "NVIDIA"]])
    assert not manager._retry_timer.isActive()
    manager.stop()


def test_the_other_gpu_stays_watched_meanwhile(settings, ctx):
    manager = _two_gpus(settings, ctx, ["AMD"])
    manager._retry_timer.setInterval(10_000)

    _reset()
    wait_until(lambda: _open_watches() == [["AMD"]])

    # tried again, and still not back: the same watch goes on
    kept = next(watch for watch in _Watch.made if not watch.is_closed)
    manager._retry()
    assert [watch for watch in _Watch.made if not watch.is_closed] == [kept]

    # and with a reset of its own, the one missing is still waited for
    kept.on_reset("AMD")
    wait_until(lambda: kept.is_closed and _open_watches())
    assert manager._missing_gpus() == {"NVIDIA": 1}
    assert manager._retry_timer.isActive()
    manager.stop()


def test_one_of_two_gpus_of_a_kind_is_missed(settings, ctx):
    _Watch.gpus_found = (["NVIDIA", "NVIDIA"], ["NVIDIA"], ["NVIDIA", "NVIDIA"])
    manager = _manager(ctx)
    manager._reload_timer.setInterval(0)
    manager._retry_timer.setInterval(0)

    _reset()
    wait_until(lambda: len(_Watch.made) == 3)

    assert _open_watches() == [["NVIDIA", "NVIDIA"]]
    manager.stop()


def test_a_gpu_gone_for_good_is_given_up(settings, ctx):
    manager = _two_gpus(settings, ctx, ["AMD"])

    _reset()
    # the first, the one after the reset, then one for each retry
    wait_until(lambda: len(_Watch.made) == 2 + gpu_reset.RETRIES)

    assert not manager._retry_timer.isActive()
    assert _open_watches() == [["AMD"]]

    # nor waited for after the next reset
    _Watch.made[[w.is_closed for w in _Watch.made].index(False)].on_reset("AMD")
    wait_until(lambda: len(_Watch.made) == 3 + gpu_reset.RETRIES)
    assert _open_watches() == [["AMD"]]
    assert not manager._retry_timer.isActive()
    manager.stop()


def test_a_reload_waits_for_a_dialog_to_close(manager, qapp_wait, monkeypatch):
    # its video closed under it, it would go on with one gone
    is_open = [True]
    monkeypatch.setattr(gpu_reset, "is_modal_open", lambda: is_open[0])

    _reset()
    qapp_wait()
    assert manager.reloads == []

    is_open[0] = False
    wait_until(lambda: manager.reloads == [1])


def test_the_second_reload_waits_for_a_dialog_too(manager, ctx, monkeypatch):
    manager._check_timer.setInterval(10_000)
    _reset_and_reloaded(manager)
    ctx.video_blocks[:] = [_cell(error=True)]
    manager._check_timer.stop()

    is_open = [True]
    monkeypatch.setattr(gpu_reset, "is_modal_open", lambda: is_open[0])
    manager._check()
    assert manager.reloads == [1]
    assert manager._check_timer.isActive()

    is_open[0] = False
    manager._check()
    assert manager.reloads == [1, 1]


def test_a_reload_waits_for_a_list_being_edited(manager, ctx, qapp_wait, list_window):
    # its window closes with the cell, the changes half made kept
    list_window.is_edited = True
    _reset()
    qapp_wait()
    assert manager.reloads == []

    list_window.is_edited = False
    wait_until(lambda: manager.reloads == [1])


def test_a_reload_waits_for_a_drag_to_end(manager, ctx, qapp_wait):
    # the cell dragged is let go of by its drag, which would find it gone
    ctx.is_drag_ui = True
    _reset()
    qapp_wait()
    assert manager.reloads == []

    ctx.is_drag_ui = False
    wait_until(lambda: manager.reloads == [1])


def test_a_reload_waits_for_a_button_held(manager, qapp_wait, monkeypatch):
    # a tile or a line dragged, or a picture
    held = [Qt.MouseButton.LeftButton]
    monkeypatch.setattr(gpu_reset.QApplication, "mouseButtons", lambda: held[0])
    _reset()
    qapp_wait()
    assert manager.reloads == []

    held[0] = Qt.MouseButton.NoButton
    wait_until(lambda: manager.reloads == [1])
