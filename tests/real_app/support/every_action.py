"""Every action there is, and every question asked of a cell, tried on a cell in
each state it can be in: none raises, whatever it does. An action chosen where
its menu greys it out is left alone, as its key is.

What each does is for the scenarios of its own."""

import socket
import sys
import time

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QApplication, QComboBox, QDialog, QLineEdit, QSpinBox

from gridplayer.widgets.cell_phase import CellPhase
from tests.real_app.driver import RangesHandler

# these end the run, open a window of the system's, or act on files or on other
# programs
NOT_TRIED = {
    "program.quit",
    "program.minimize",
    "program.fullscreen",
    "program.about",
    "program.settings",
    "playlist.close",
    "playlist.open",
    "playlist.save",
    "playlist.save_as",
    "playlist.settings",
    "playlist.add.files",
    "playlist.add.folder",
    "playlist.add.clipboard",
    "lists.in_playlist",
    "bookmarks.in_playlist",
    "video.screenshot",
    "video.screenshot.all",
    "video.show_in_folder",
    "video.open_in_browser",
    "video.delete_file",
}

# in the cell's own menus: its tracks, sizes, files
OWN_MENUS = {"Audio", "Subtitles", "Video", "Playback", "File"}
NOT_TRIED_IN_MENUS = ("Delete File", "Screenshot", "Open in", "Show in Folder")

# windows opened by one action, one from another, before the rest are cancelled
MOST_WINDOWS = 6


class _Refusing(RangesHandler):
    """A server that is up and has nothing: its links are tried again."""

    def do_GET(self):
        self.send_error(503)

    do_HEAD = do_GET


class Answers:
    """Every window opened is answered: something typed in it, and OK. `meanwhile`
    is done first, once, as the first one is open."""

    def __init__(self, meanwhile=None, is_ok=True):
        self.seen = []
        self._meanwhile = meanwhile
        self._is_ok = is_ok
        self._last = None
        self._timer = QTimer()
        self._timer.timeout.connect(self._look)

    def __enter__(self):
        self._timer.start(15)
        return self

    def __exit__(self, *_exception):
        self._timer.stop()

    def _look(self):
        popup = QApplication.activePopupWidget()
        if popup is not None:
            popup.close()
            return

        window = QApplication.activeModalWidget()
        if window is None:
            self._last = None
            return

        if window is not self._last:
            self._last = window
            self.seen.append(type(window).__name__)
            if self._meanwhile is not None:
                meanwhile, self._meanwhile = self._meanwhile, None
                meanwhile()
                return

        is_ok = self._is_ok and len(self.seen) <= MOST_WINDOWS
        if is_ok:
            _fill_in(window)
        close = window.close
        if isinstance(window, QDialog):
            close = window.accept if is_ok else window.reject
        # not from in here: one that opens another would hold this timer up
        QTimer.singleShot(0, close)


def _fill_in(window) -> None:
    for edit in window.findChildren(QLineEdit):
        if not isinstance(edit.parent(), QSpinBox) and not edit.isReadOnly():
            edit.setText("fr")
    for spin in window.findChildren(QSpinBox):
        spin.setValue(spin.value() + 7)
    for combo in window.findChildren(QComboBox):
        combo.setCurrentIndex(min(3, combo.count() - 1))


class Sweep:
    """One cell kept in the state asked for, and what is tried on it."""

    def __init__(self, d, phase: CellPhase = CellPhase.READY):
        self._d = d
        self._phase = phase
        self._link = None

        # nothing is opened outside the app, and no window of the system's
        QDesktopServices.openUrl = staticmethod(lambda *_args: True)
        self._subtitles = d.out / "added.srt"
        self._subtitles.write_text(
            "1\n00:00:00,000 --> 00:00:09,000\nadded\n", encoding="utf-8"
        )
        d.ctx.dialogs.ask_files = lambda *_args: self.files_picked()
        self.while_picking_files = None

        if phase is CellPhase.FAILED:
            self._link = d.out / "broken.mp4"
            self._link.write_bytes(b"no video at all" * 500)
        elif phase is CellPhase.LOADING:
            # takes who calls, and never says a word
            self._silent = socket.create_server(("127.0.0.1", 0), backlog=500)
            self._link = f"http://127.0.0.1:{self._silent.getsockname()[1]}/a.mp4"
        elif phase is CellPhase.RECONNECTING:
            self._link = d.serve(d.out, _Refusing) + "/a.mp4"
        else:
            self._link = d.media.clips[0]

        self.cell = None

    def files_picked(self) -> list:
        if self.while_picking_files is not None:
            self.while_picking_files()
        return [self._subtitles]

    def renew(self) -> None:
        """A cell in the state, in place of all there are."""

        d = self._d
        d.managers.video_blocks.close_all()
        d.pump(0.05)
        d.open(self._link)

        is_stopped = self._phase is CellPhase.STOPPED
        comes_up = CellPhase.READY if is_stopped else self._phase
        d.wait_until(
            lambda: d.cells and d.cells[0].phase is comes_up, f"a cell {comes_up}", 20
        )
        self.cell = d.cells[0]
        if is_stopped:
            self.cell.stop_playback()
        d.make_active(self.cell)

    def choose(self, name: str, trigger, meanwhile=None, is_ok=True) -> list[str]:
        """The windows it opened, answered. What it raises says it was this."""

        d = self._d
        if d.cells != [self.cell] or self.cell.phase is not self._phase:
            self.renew()
        d.make_active(self.cell)

        before = len(d.errors)
        with Answers(meanwhile, is_ok) as answers:
            try:
                trigger()
                d.pump(0.01)
            except Exception:
                d.error(*sys.exc_info())
        d.errors[before:] = [f"{name}: {error}" for error in d.errors[before:]]

        return answers.seen

    def own_menu_items(self) -> dict:
        """What the menu has for the cell, by its path in it: found anew each
        time it is chosen, as the menu is made as it opens."""

        found = {}
        menu = self._d.managers.menu.make_menu()
        for path, _action in _leaves(menu):
            is_tried = not path[-1].startswith(NOT_TRIED_IN_MENUS)
            if path[0] in OWN_MENUS and is_tried:
                found[" > ".join(path)] = lambda path=path: self._choose_in_menu(path)
        return found

    def _choose_in_menu(self, path) -> None:
        for other, action in _leaves(self._d.managers.menu.make_menu()):
            if other == path:
                action.trigger()
                return


def _leaves(menu, path=()):
    for action in menu.actions():
        if action.isSeparator() or not action.isEnabled():
            continue
        here = (*path, action.text().replace("&", ""))
        if action.menu() is not None:
            yield from _leaves(action.menu(), here)
        else:
            yield here, action


def actions_tried(d) -> dict:
    """The actions with something to do, by id."""

    return {
        name: action
        for name, action in d.managers.actions.by_id.items()
        if name not in NOT_TRIED
        and not name.startswith("snapshots")
        and not action.menu_generator
    }


def try_every_action(d, phase: CellPhase) -> None:
    """Each action chosen for a cell in this state, and each item of its menus."""

    sweep = Sweep(d, phase)
    sweep.renew()
    began = time.monotonic()
    chosen = []

    for name, action in actions_tried(d).items():
        is_given = []

        def by_its_key(action=action, is_given=is_given):
            if action.is_enabled and not action.is_skipped:
                is_given.append(True)
                action.trigger()

        sweep.choose(name, by_its_key)
        if is_given:
            chosen.append(name)

    sweep.renew()
    items = sweep.own_menu_items()
    for name, trigger in items.items():
        sweep.choose(name, trigger)

    d.check(
        f"all tried on a cell {phase.name}",
        len(chosen) > 50 and items,
        f"{len(chosen)} actions, {len(items)} menu items,"
        f" {time.monotonic() - began:.0f} s",
    )
    d.managers.video_blocks.close_all()


def answer_every_question(d, meanwhile) -> None:
    """Each window that asks of a playing cell, `meanwhile(cell)` done to it by the
    time it is answered."""

    sweep = Sweep(d)
    sweep.renew()
    began = time.monotonic()
    picked = []
    sweep.while_picking_files = lambda: picked.append(True)

    asking = {}
    actions = {name: action.trigger for name, action in actions_tried(d).items()}
    for name, trigger in [*actions.items(), *sweep.own_menu_items().items()]:
        picked.clear()
        if sweep.choose(name, trigger, is_ok=False) or picked:
            asking[name] = trigger

    asked = 0
    for name, trigger in asking.items():
        sweep.renew()
        done = []

        def change(done=done):
            if not done:
                done.append(True)
                meanwhile(sweep.cell)

        sweep.while_picking_files = change
        sweep.choose(name, trigger, meanwhile=change)
        asked += bool(done)

    d.check(
        "every question asked with its cell changed",
        asked == len(asking) > 20,
        f"{asked} of {len(asking)}, {time.monotonic() - began:.0f} s",
    )
    d.managers.video_blocks.close_all()
