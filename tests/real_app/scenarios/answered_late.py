"""What is picked or typed too late: the video it was for has ended, closed or gone
on to the next by then. A video asked about waits at its start instead. The menu's
Delete File asks before it takes another one's file. The List window goes with its
cell, a question over it. Edit Grid is left for Single Mode with empty cells in the
grid. And the loop's keys, with no video up to set one on or at its very start."""

import shutil

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QContextMenuEvent, QCursor
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLineEdit

from gridplayer.params.static import GridMode, ListEndAction, VideoEndAction
from gridplayer.settings import Settings
from tests.real_app.support.cells import open_videos

NEAR_END_MS = 700


def _afresh(d):
    d.managers.video_blocks.close_all()
    d.pump(0.2)


def _answer_once(open_it, is_time, answer, before=lambda _window: None):
    """`open_it` run, which holds until the window it opens is answered: `before`
    done as it opens, `answer` once `is_time`. Gives whether it was answered."""

    state = {"window": None, "is_answered": False}

    def look():
        window = QApplication.activeModalWidget() or QApplication.activePopupWidget()
        if window is None:
            return
        if state["window"] is None:
            state["window"] = window
            before(window)
        elif is_time():
            timer.stop()
            state["is_answered"] = True
            answer(window)

    timer = QTimer()
    timer.timeout.connect(look)
    timer.start(50)
    # not held for good by one whose time never comes
    limit = QTimer()
    limit.setSingleShot(True)
    limit.timeout.connect(lambda: (timer.stop(), state["window"].close()))
    limit.start(20_000)
    open_it()
    timer.stop()
    limit.stop()

    return state["is_answered"]


def _to_its_end(cell):
    cell.seek.to(cell.video_driver.length - NEAR_END_MS)


def _named_as_its_list_goes_on(d):
    _afresh(d)
    names = ["one.mp4", "two.mp4"]
    for name in names:
        shutil.copy(d.media.clips[0], d.out / name)
    a_list = d.out / "films.m3u"
    a_list.write_text("#EXTM3U\n" + "\n".join(names), encoding="utf-8")
    d.open(a_list)
    cell = d.wait_for_cell("one.mp4")
    said = []
    cell.info_change.connect(said.append)

    def name_it(window):
        window.findChildren(QLineEdit)[0].setText("My film")
        window.accept()

    is_answered = _answer_once(
        lambda: d.act(cell, "video.rename"),
        is_time=lambda: bool(said) and cell.is_paused,
        answer=name_it,
        before=lambda _window: _to_its_end(cell),
    )

    d.check("held at its end while it is named", is_answered and said, said)
    d.check(
        "the one asked about has the name",
        [item.title for item in cell.media_list.items] == ["My film", None],
        [item.title for item in cell.media_list.items],
    )
    d.check_soon("and is still in its cell", lambda: cell.title == "My film")


def _picture_named_as_its_time_runs_out(d):
    _afresh(d)
    (cell,) = open_videos(d, d.media.pictures / "2 still.jpg", size=(700, 400))
    cell.still.set_time(1)
    cell.set_pause(False)

    def name_it(window):
        window.findChildren(QLineEdit)[0].setText("My picture")
        window.accept()

    is_answered = _answer_once(
        lambda: d.act(cell, "video.rename"),
        is_time=lambda: cell.is_paused,
        answer=name_it,
    )

    d.check("a picture is held as well", is_answered)
    d.check("the one asked about has the name", cell.title == "My picture", cell.title)
    cell.set_pause(False)
    d.check_soon(
        "played again, it goes on to the next",
        lambda: cell.video_params.uri.name != "2 still.jpg",
    )


def _deleted_from_the_menu_of_one_gone_on(d):
    _afresh(d)
    Settings().set("player/ask_before_delete", False)
    folder = d.out / "clips"
    folder.mkdir()
    for name in ("first.mp4", "second.mp4"):
        shutil.copy(d.media.clips[0], folder / name)
    (cell,) = open_videos(d, folder / "first.mp4", size=(700, 400))
    cell.ending.set_action(VideoEndAction.NEXT_FILE)
    at = cell.mapToGlobal(cell.rect().center())
    QCursor.setPos(at)
    d.make_active(cell)
    asked = []

    def pick(menu):
        QTimer.singleShot(300, say_no)
        d.managers.actions.by_id["video.delete_file"].trigger()
        menu.close()

    def say_no():
        window = QApplication.activeModalWidget()
        if window is not None:
            asked.append(window.text())
            window.reject()

    event = QContextMenuEvent(
        QContextMenuEvent.Reason.Mouse, cell.mapFromGlobal(at), at
    )
    is_picked = _answer_once(
        lambda: d.managers.menu.contextMenuEvent(event),
        is_time=lambda: cell.video_params.uri.name == "second.mp4" and cell.is_playable,
        answer=pick,
        before=lambda _menu: _to_its_end(cell),
    )

    d.check("the next one played with the menu open", is_picked)
    d.check("asked, by its name", asked and "second.mp4" in asked[0], asked)
    d.check(
        "both files are there",
        sorted(path.name for path in folder.iterdir()) == ["first.mp4", "second.mp4"],
    )


def _list_window_gone_with_its_cell(d):
    _afresh(d)
    lists = []
    for name, clip in (("ends", 0), ("other", 1)):
        path = d.out / f"{name}.m3u"
        path.write_text(f"#EXTM3U\n{d.media.clips[clip]}\n", encoding="utf-8")
        lists.append(path)
    d.open(*lists)
    d.wait_until(
        lambda: len(d.cells) == 2 and all(c.is_playable for c in d.cells), "both up"
    )
    ends, other = d.cells
    ends.navigation.set_list_end_action(ListEndAction.CLOSE)
    d.run(ends, "lists.manage")
    d.managers.lists._window._rename_list("Another name")

    asked = []

    def ends_under(window):
        asked.append(window.text())
        _to_its_end(ends)

    # the question may go with the window it is about: nobody is left to answer
    _answer_once(
        lambda: d.run(other, "lists.manage"),
        is_time=lambda: ends not in d.cells,
        answer=lambda window: window.accept(),
        before=ends_under,
    )

    d.check("asked about its changes", asked and "Another name" in asked[0], asked)
    d.check("its cell closed meanwhile", ends not in d.cells)
    window = d.managers.lists._window
    d.check(
        "the other's list is open",
        window is not None and window.list_id == other.video_params.list_id,
    )
    if window is not None:
        window.close()


def _edit_grid_left_for_single_mode(d):
    _afresh(d)
    d.act(None, "grid.mode.rows_first")
    open_videos(d, *d.media.clips[:2], size=(700, 400))
    d.act(d.cells[0], "grid.edit")
    d.check("made bigger", d.managers.grid.fixed.resize(5, 5))
    d.pump(0.2)

    d.act(d.cells[0], "single_mode.toggle")

    d.check_soon("one video fills the window", lambda: d.managers.single_mode.is_on)
    d.player.resize(720, 420)
    d.pump(0.2)
    d.act(d.cells[0], "single_mode.toggle")
    d.check_soon("both are back", lambda: all(cell.isVisible() for cell in d.cells))
    d.act(None, "grid.mode.rows_first")
    d.check("in the grid", d.ask("grid.is_mode", GridMode.AUTO_ROWS))


def _press(d, key, modifiers=Qt.KeyboardModifier.NoModifier):
    d.player.activateWindow()
    d.player.setFocus()
    QTest.keyClick(d.player, key, modifiers)
    d.pump(0.1)


def _loop(cell):
    return cell.video_params.loop_start, cell.video_params.loop_end


def _loop_keys(d):
    _afresh(d)
    open_videos(d, *d.media.clips[:2], size=(700, 400))
    plays, stopped = d.cells
    stopped.stop_playback()
    d.wait_until(lambda: not stopped.has_driver, "stopped")

    d.make_active(stopped)
    _press(d, Qt.Key.Key_Comma)
    _press(d, Qt.Key.Key_Period)
    d.check("no loop on a stopped one", _loop(stopped) == (None, None))

    plays.set_pause(True)
    d.wait_until(lambda: plays.is_paused, "paused")
    plays.seek.to(1000)
    d.wait_until(lambda: plays.time >= 900, "at 1 s")
    d.make_active(plays)
    d.managers.actions.by_id["loop.set_end.all"].trigger()
    d.check("all of them: the one that is up", _loop(plays)[1], _loop(plays))
    d.check("not the stopped one", _loop(stopped) == (None, None))

    plays.loop.reset()
    plays.seek.to(0)
    d.wait_until(lambda: plays.time == 0, "at the start")
    d.make_active(plays)
    _press(d, Qt.Key.Key_Period)
    d.check("no loop that ends at the start", _loop(plays) == (None, None))
    _press(d, Qt.Key.Key_Right)
    d.check_soon("a seek goes on from there", lambda: plays.time > 0)


def scenario(d):
    d.part(_named_as_its_list_goes_on)
    d.part(_picture_named_as_its_time_runs_out)
    d.part(_deleted_from_the_menu_of_one_gone_on)
    d.part(_list_window_gone_with_its_cell)
    d.part(_edit_grid_left_for_single_mode)
    d.part(_loop_keys)
