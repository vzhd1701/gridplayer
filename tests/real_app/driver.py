"""The real player, driven the way a viewer drives it: through its menus.

A scenario is a function that takes a Driver; tests/real_app/run.py starts
the app in a process of its own and hands it one. Everything here runs in
that process. See .claude/skills/real-app/SKILL.md.
"""

import json
import logging
import os
import re
import shutil
import sys
import threading
import time
import traceback
from collections.abc import Callable
from datetime import UTC, datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

from gridplayer.utils.net.local_server import LocalHTTPServer
from tests.real_app.media import Media

_log = logging.getLogger("real_app")

# The app's own defaults that a driven run cannot live with
DEFAULT_SETTINGS = {
    # nobody is there to answer "save the playlist?"
    "playlist/unsaved_changes": "discard",
    # Hardware video draws into an X11 window, which offscreen has none of
    "player/video_driver": "vlc_sw_sp",
    "player/one_instance": False,
    # scenarios find menu items by their English names, whatever the system's language
    "player/language": "en_US",
    # what mpv says went wrong, in app.log: off, a failure on MPV leaves nothing
    # to tell its cause by
    "logging/log_level_mpv": logging.WARNING,
}

# A question of the app's that nobody answers in this long is closed: it holds the
# scenario up, and past the time a run is given nothing of it would be told
UNANSWERED_SEC = 10


class Driver:
    def __init__(
        self, app, player, media: Media, out: Path, may_plugins_fail: bool = False
    ):
        self.may_plugins_fail = may_plugins_fail
        self.app = app
        self.player = player
        self.ctx = player._context
        # the managers, as they call each other
        self.managers = player.app
        self.media = media
        self.out = out
        self.steps: list[dict] = []
        self.failures: list[str] = []
        self.errors: list[str] = []
        self.not_checked: list[str] = []
        # called as each step is told: the run isn't stuck
        self.on_step: Callable[[], object] | None = None
        # the part of a long scenario being run, see `part`
        self._part: str | None = None
        # whether something in it wasn't done, and the parts of which that is so,
        # or that weren't run for one of those
        self._is_part_undone = False
        self._parts_undone: set[Callable] = set()
        self._servers: list[LocalHTTPServer] = []

    # -- time

    def pump(self, seconds: float = 0.05) -> None:
        """Let the app run for a while: its timers, VLC's callbacks, paints."""

        from PyQt6.QtCore import QEventLoop

        deadline = time.monotonic() + seconds
        while True:
            self.app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)
            left = deadline - time.monotonic()
            if left <= 0:
                return
            time.sleep(min(left, 0.01))

    wait = pump

    def wait_until(self, predicate, what: str, timeout: float = 20) -> bool:
        """Run the app until predicate() is true; a failure if it never is.

        An exception from the predicate counts as not yet: the cell it asks
        about may not be there, or not have loaded. The last one is told if it
        never is.
        """

        waited, raised = self._until(predicate, timeout)
        if waited is None:
            self._is_part_undone = True
            self.fail(f"gave up after {timeout}s waiting until {what}{raised}")
            return False

        self._step(f"waited {waited:.1f}s: {what}")
        return True

    def _until(self, question, timeout: float) -> tuple[float | None, str]:
        """The seconds until it was so, None if it never was, and what it raised
        as it was last asked: once more when the time is up, as the app may have
        stood still for all of it."""

        started = time.monotonic()

        while True:
            is_so, raised = _asked(question)
            waited = time.monotonic() - started
            if is_so:
                return waited, ""
            if waited >= timeout:
                return None, raised
            self.pump(0.05)

    # -- cells

    def open(self, *uris) -> None:
        """Open each as a cell of its own, as from the command line."""

        self._step(f"open {', '.join(map(str, uris))}")
        self.player.process_arguments([str(uri) for uri in uris])

    @property
    def cells(self) -> list:
        return list(self.ctx.video_blocks)

    def cell(self, name: str):
        """The first cell playing something with this in its link or path,
        or reading a list with it in its path."""

        for block in self.cells:
            if name in str(block.video_params.uri) or name in str(block.media_list):
                return block

        raise LookupError(f"no cell has {name!r}")

    def wait_for_cell(self, name: str, timeout: float = 30):
        """The cell once it is playing."""

        self.wait_until(lambda: self.cell(name).is_playable, f"{name} plays", timeout)
        return self.cell(name)

    # -- doing things

    def make_active(self, block) -> None:
        """The cell the menu and the keys act on, as with the pointer on it,
        but not marked so; None for none."""

        self.managers.active_block._block = block

    def act(self, block, action: str) -> None:
        """Choose a menu item or press its key: an action of params/actions/,
        by its id, for this cell."""

        self.make_active(block)
        item = self.managers.actions.by_id[action]
        self._step(f"action {action!r}", enabled=item.is_enabled)
        item.trigger()
        self.pump()

    def run(self, block, *command):
        """Run a command as the menus name it: ("active_block.do", "loop.reset")."""

        self.make_active(block)
        self._step(f"command {command!r}")
        result = self.ctx.commands.resolve(command)()
        self.pump()
        return result

    def ask(self, command: str, *args):
        """What a command answers, as the menus ask it for a tick:
        ask("grid.is_mode", GridMode.FREE). The active cell stays."""

        return self.ctx.commands.resolve((command, *args))()

    def menu(self, block, generator: str) -> list[str]:
        """The titles of a menu made as it is opened, as the viewer sees it:
        "active_block.audio_track_menu" and the like (see a manager's `menus`)."""

        titles = [title for title, _ in self._menu(block, generator)]
        self._step(f"menu {generator}", items=titles)
        return titles

    def choose(self, block, generator: str, title: str, timeout: float = 10) -> bool:
        """Click the item of such a menu with this title, or else the first
        with it in its title.

        Waits for it to be there: tracks, sizes and languages are listed
        only once the video has loaded, and a choice of some of them
        reloads it.
        """

        deadline = time.monotonic() + timeout

        while True:
            entries = [(t, item) for t, item in self._menu(block, generator) if item]
            chosen = next((item for t, item in entries if t == title), None) or next(
                (item for t, item in entries if title in t), None
            )
            if chosen is not None or time.monotonic() > deadline:
                break
            self.pump(0.1)

        if chosen is None:
            self.fail(f"no {title!r} in {generator}: {[t for t, _ in entries]}")
            return False

        self.make_active(block)
        self._step(f"choose {title!r} in {generator}")
        self.ctx.commands.resolve(chosen["func"])()
        self.pump()
        return True

    def _menu(self, block, generator):
        self.make_active(block)

        for template in self.ctx.commands.resolve(generator)():
            if not isinstance(template, dict):
                yield str(template), None
                continue
            title = template.get("title")
            if isinstance(title, tuple):
                title = title[0]
            yield str(title), template if template.get("func") else None

    def windows(self) -> list:
        """The windows open besides the player."""

        from PyQt6.QtWidgets import QApplication

        return [
            w
            for w in QApplication.topLevelWidgets()
            if w.isVisible() and w is not self.player and w.isWindow()
        ]

    def through_modal(self, open_it, name: str, inspect=None, timeout=10) -> None:
        """Open a window that holds everything until it is closed, such as an
        error's Details: look at it (a screenshot, then inspect(window)) and
        close it from inside, since open_it only returns once it is. One
        that comes after a while, work done first, is waited for so long."""

        from PyQt6.QtCore import QTimer

        seen = []
        # those open already, as one opened from another is: the new one is
        # not always last, the order Qt keeps them in being its own
        before = set(self.windows())

        def look():
            windows = [w for w in self.windows() if w not in before]
            if not windows:
                QTimer.singleShot(100, look)
                return
            window = windows[-1]
            seen.append(type(window).__name__)
            self.shot(name, window)
            if inspect is not None:
                try:
                    inspect(window)
                except Exception:
                    self._is_part_undone = True
                    self.error(*sys.exc_info())
            window.close()

        QTimer.singleShot(500, look)
        open_it()
        # one that does not hold everything has returned already
        self.wait_until(lambda: seen, f"{name} is open", timeout=timeout)
        self._step(f"window {name}", windows=seen)

    def close_unanswered(self) -> None:
        """From now on, have a question nobody answers fail the run and be closed.
        One a scenario means to have asked is answered in `through_modal`."""

        from PyQt6.QtCore import QTimer
        from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox

        from gridplayer.widgets.messagebox import QCustomMessageBox

        asked, since = None, 0.0

        def look():
            nonlocal asked, since

            window = QApplication.activeModalWidget()
            if not isinstance(window, (QCustomMessageBox, QMessageBox)):
                asked = None
            elif window is not asked:
                asked, since = window, time.monotonic()
            elif time.monotonic() - since >= UNANSWERED_SEC:
                asked = None
                self.fail(f"nobody answered {window.windowTitle()!r}: {window.text()}")
                # one with no Cancel refuses reject()
                window.done(QDialog.DialogCode.Rejected.value)

        self._unanswered_timer = QTimer()
        self._unanswered_timer.timeout.connect(look)
        self._unanswered_timer.start(200)

    # -- looking

    def state(self, block) -> dict:
        """What a viewer could tell of a cell, and a little more."""

        return {key: _read(block, read) for key, read in STATE.items()}

    def note(self, label: str, block=None) -> dict:
        """Write down a cell's state, or every cell's, as a step."""

        if block is not None:
            state = self.state(block)
            self._step(label, state=state)
            return state

        cells = [self.state(b) for b in self.cells]
        self._step(label, cells=cells)
        return cells

    def shot(self, name: str, widget=None) -> Path:
        from gridplayer.widgets.video_surface_gl import GLVideoSurface
        from tests.real_app.composed import grab_composed, has_own_window_video

        path = self.out / f"{name}.png"
        widget = widget or self.player

        if has_own_window_video(widget):
            grab_composed(widget).save(str(path))
        else:
            # the pictures, not the window's holes for them
            with GLVideoSurface.grabbing():
                widget.grab().save(str(path))
        self._step(f"screenshot {path.name}")
        return path

    def change_setting(self, key: str, value) -> None:
        """A setting changed as the Settings dialog changes it."""

        from gridplayer.settings import Settings

        store = Settings()
        previous = store.get_all()
        store.set(key, value)
        self.managers.settings._apply_settings(previous)

    # -- judging

    def part(self, run: Callable, *args, needs: Callable | None = None) -> None:
        """Run a part of a long scenario, a function given this and `args`. What
        fails in it says so by its name: "[esc puts it back] ...".

        One that raises is an error, and those after it are run all the same, but
        those that need it: `needs` is the part that has to be done for this one to
        do anything, as to open the window it is in. It wasn't done if it raised, in
        a window it opened too, or gave up waiting; a check that failed is no
        reason to leave the others out. Where it only goes by what one
        before it left, that is written in its docstring: it may fail for that one,
        and the first to fail is the one to look at."""

        name = _name_of_part(run)

        if needs in self._parts_undone:
            self._parts_undone.add(run)
            self.left_out(f"[{name}], which needs [{_name_of_part(needs)}]")
            return

        self._part = name
        self._is_part_undone = False
        self._step(f"PART {name}")
        try:
            run(self, *args)
        except Exception as e:
            self._is_part_undone = True
            self.error(*sys.exc_info())
            # among the failures as well, which are in the order they came
            self.fail(f"not done to its end: {type(e).__name__}: {e}")
        finally:
            self._part = None
            if self._is_part_undone:
                self._parts_undone.add(run)

    def _in_part(self, message: str) -> str:
        return message if self._part is None else f"[{self._part}] {message}"

    def check(self, what: str, ok, detail=None) -> bool:
        """A soft assert: the run goes on, and fails at the end."""

        self._step(f"check {what}", ok=bool(ok), detail=detail)
        if not ok:
            self.fail(f"{what}" + (f": {detail}" if detail is not None else ""))
        return bool(ok)

    def check_soon(
        self, what: str, question: Callable, detail=None, timeout: float = 5
    ) -> bool:
        """A check of what was just done and takes a moment to show: passes once
        question() is true, asked for so long. `detail` a function too, for what
        there is by the end.

        Not for what was so before it was done, which passes at once: see
        `stays`.
        """

        waited, raised = self._until(question, timeout)

        if waited is None:
            said = _said(detail)
            return self.check(what, False, f"{said}{raised}" if raised else said)

        self._step(f"check {what}", ok=True, waited=round(waited, 2))
        return True

    def stays(self, what: str, question: Callable, seconds: float, detail=None) -> bool:
        """A check that nothing comes to change it: question() is true all along,
        for so long. `detail` a function too, for what it was once it wasn't."""

        deadline = time.monotonic() + seconds

        while True:
            is_so, raised = _asked(question)
            if not is_so:
                said = _said(detail)
                return self.check(what, False, f"{said}{raised}" if raised else said)
            if time.monotonic() >= deadline:
                self._step(f"check {what}", ok=True, stayed=seconds)
                return True
            self.pump(0.05)

    def left_out(self, what: str) -> None:
        """Say what this run can't check, and why: a pass with something left
        out is told as a warning."""

        self.not_checked.append(what)
        self._step(f"LEFT OUT {what}")

    def fail(self, message: str) -> None:
        message = self._in_part(message)
        self.failures.append(message)
        self._step(f"FAILED {message}")

    def error(self, kind, value, tb) -> None:
        from gridplayer.utils import plugin_guard

        # as the app does (dialogs/excepthook.py); it's an error still, see report
        if plugin_guard.blame(value, tb):
            return

        text = "".join(traceback.format_exception(kind, value, tb))
        self.errors.append(self._in_part(text))
        self._step(self._in_part(f"ERROR {kind.__name__}: {value}"))

    def wrong_step(self, block, before, phase) -> None:
        """A cell gone where it can't from where it was, which the app only logs
        (see VideoBlock.enter)."""

        text = f"cell {block.id} went from {before.name} to {phase.name}"
        self.errors.append(self._in_part(text))
        self._step(self._in_part(f"ERROR {text}"))

    def crashed(self, traceback_txt: str) -> None:
        """In place of the window the app says a player's crash in."""

        self.errors.append(self._in_part(traceback_txt))
        self._step(self._in_part(f"ERROR a player crashed: {traceback_txt}"))

    # -- what a run needs from outside

    def serve(self, directory: Path, handler=None) -> str:
        """Serve a folder over HTTP on a port of its own; the base URL. `handler` a
        QuietHandler of the scenario's own."""

        handler = handler or QuietHandler

        return self._start_server(partial(handler, directory=str(directory)))

    def serve_with_ranges(self, directory: Path, handler=None) -> str:
        """The same, a byte range at a time, as a player needs of an mp4; `handler`
        a RangesHandler of the scenario's own."""

        handler = handler or RangesHandler

        return self._start_server(partial(handler, directory=str(directory)))

    def serve_live(self, directory: Path) -> "LiveStream":
        """Serve a folder's HLS segments as a live stream, on a port of its own,
        going round them for as long as it runs."""

        live = LiveStream(directory)
        base = self._start_server(
            partial(_LiveHandler, live=live, directory=str(directory))
        )
        live.url = f"{base}/live.m3u8"

        return live

    def serve_live_dash(self, directory: Path) -> "LiveDash":
        """Serve a folder of DASH segments as a live stream that started a little
        while ago, on a port of its own: each segment refused until it's out."""

        live = LiveDash(directory)
        base = self._start_server(
            partial(_LiveDashHandler, live=live, directory=str(directory))
        )
        live.url = f"{base}/live.mpd"
        # out from now, however long the server took to start
        live.start()

        return live

    def _start_server(self, handler) -> str:
        server = LocalHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self._servers.append(server)

        return f"http://127.0.0.1:{server.server_address[1]}"

    def fake_sponsorblock(self, block, segments, video_id="aaaaaaaaaaa") -> None:
        """Have SponsorBlock answer for this cell, with these segments.

        Asking it takes a YouTube video and the internet; this makes the
        cell's video one, with a made-up id, and answers the lookup here.
        """

        from gridplayer.plugins.sponsorblock import lookup as sponsorblock

        sponsorblock.fetch_segments = lambda _id, _length: tuple(segments)

        block.load.youtube_id = video_id
        block.load.site_length_ms = block.video_driver.length
        self._step(f"fake SponsorBlock: {len(segments)} segment(s)")
        block.sponsorblock.look_up()
        self.pump()

    # -- the record

    def _step(self, label: str, **details) -> None:
        entry = {"t": round(time.monotonic() - _STARTED, 2), "step": label, **details}
        self.steps.append(entry)
        print(json.dumps(entry, default=str), flush=True)
        if self.on_step is not None:
            self.on_step()

    def report(self) -> dict:
        from gridplayer.utils import plugin_guard

        errors = list(self.errors)
        if not self.may_plugins_fail:
            errors += [guard.error for guard in plugin_guard.failed()]

        return {
            "ok": not self.failures and not errors,
            "failures": self.failures,
            "errors": errors,
            "left_out": self.not_checked,
            "steps": self.steps,
        }

    def close(self) -> None:
        # the run ends its process without the player's own close
        self.managers.screensaver.stop()

        for server in self._servers:
            server.shutdown()


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def handle_one_request(self):
        # a player that has read as much as it wanted hangs up
        try:
            super().handle_one_request()
        except ConnectionError:
            self.close_connection = True


class RangesHandler(QuietHandler):
    """Enough of byte ranges for a player to go anywhere in a file."""

    protocol_version = "HTTP/1.1"

    def do_GET(self):
        file = Path(self.directory) / self.path.partition("?")[0].lstrip("/")
        size = file.stat().st_size
        asked = self.headers.get("Range")
        start, end = 0, size - 1

        if asked:
            first, _, last = asked.removeprefix("bytes=").partition("-")

            # the last so many bytes, where an mp4 can keep its index
            if not first:
                start = max(size - int(last), 0)
            else:
                start = int(first)
                end = min(int(last), end) if last else end

            if start >= size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return

        self.send_response(206 if asked else 200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))

        if asked:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")

        self.end_headers()

        with file.open("rb") as read:
            read.seek(start)
            self.wfile.write(read.read(end - start + 1))


class LiveStream:
    """What a live stream's server says: the last few segments, moving on with the
    clock, each the length the folder's own playlist says."""

    SHOWN_SEGMENTS = 5

    def __init__(self, directory: Path):
        lines = (directory / "index.m3u8").read_text().splitlines()

        self._segments = [line for line in lines if line.endswith(".ts")]
        self._segment_s = float(
            next(line for line in lines if line.startswith("#EXTINF:"))
            .removeprefix("#EXTINF:")
            .rstrip(",")
        )
        self._started_at = time.monotonic()

        self.url = ""
        # says it's over: a playlist with an end
        self.has_ended = False
        # no longer there at all
        self.is_gone = False
        # how many times the playlist has been asked for
        self.asked = 0

    def playlist(self) -> str:
        self.asked += 1

        passed = int((time.monotonic() - self._started_at) / self._segment_s)
        first = passed + len(self._segments)

        lines = [
            "#EXTM3U",
            "#EXT-X-VERSION:3",
            f"#EXT-X-TARGETDURATION:{round(self._segment_s)}",
            f"#EXT-X-MEDIA-SEQUENCE:{first}",
        ]

        for number in range(first, first + self.SHOWN_SEGMENTS):
            index = number % len(self._segments)

            if index == 0:
                lines.append("#EXT-X-DISCONTINUITY")

            lines += [f"#EXTINF:{self._segment_s:f},", self._segments[index]]

        if self.has_ended:
            lines.append("#EXT-X-ENDLIST")

        return "\n".join(lines) + "\n"


class _LiveHandler(QuietHandler):
    def __init__(self, *args, live: LiveStream, **kwargs):
        self._live = live

        super().__init__(*args, **kwargs)

    def do_GET(self):
        if self._live.is_gone:
            self.send_error(404)
            return

        if not self.path.startswith("/live.m3u8"):
            super().do_GET()
            return

        body = self._live.playlist().encode()

        self.send_response(200)
        self.send_header("Content-Type", "application/vnd.apple.mpegurl")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class LiveDash:
    """What a live DASH server says: the folder's manifest made dynamic, as of when
    this was made less HEAD_START_S, its segments out once their time has come."""

    HEAD_START_S = 10

    _SEGMENT_NUMBER = re.compile(r"-(\d+)\.m4s$")

    def __init__(self, directory: Path):
        self._manifest = (directory / "manifest.mpd").read_text(encoding="utf-8")

        template = re.search(r'timescale="(\d+)" duration="(\d+)"', self._manifest)
        self._segment_s = int(template[2]) / int(template[1])

        self.start()

        self.url = ""
        # asked for before they were out: what a player following it never does
        self.too_early: list[str] = []

    def start(self) -> None:
        self._started_at = time.time() - self.HEAD_START_S

    def manifest(self) -> str:
        started = datetime.fromtimestamp(self._started_at, UTC)
        now = datetime.now(UTC)

        root = (
            'type="dynamic"'
            f' availabilityStartTime="{started.isoformat(timespec="milliseconds")}"'
            f' publishTime="{now.isoformat(timespec="milliseconds")}"'
            ' minimumUpdatePeriod="PT2S" timeShiftBufferDepth="PT20S"'
        )

        manifest = re.sub(r'\s*mediaPresentationDuration="[^"]*"', "", self._manifest)

        return manifest.replace('type="static"', root.replace("+00:00", "Z"))

    def is_out(self, path: str) -> bool:
        number = self._SEGMENT_NUMBER.search(path)

        if number is None:
            return True

        ends_at = self._started_at + int(number[1]) * self._segment_s

        return ends_at <= time.time()


class _LiveDashHandler(QuietHandler):
    def __init__(self, *args, live: LiveDash, **kwargs):
        self._live = live

        super().__init__(*args, **kwargs)

    def do_GET(self):
        path = self.path.partition("?")[0]

        if path == "/live.mpd":
            body = self._live.manifest().encode()

            self.send_response(200)
            self.send_header("Content-Type", "application/dash+xml")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if not self._live.is_out(path):
            self._live.too_early.append(path)
            self.send_error(404)
            return

        super().do_GET()


def _name_of_part(run: Callable) -> str:
    return run.__name__.strip("_").replace("_", " ")


def _asked(question) -> tuple[bool, str]:
    """Whether it is so, and what asking raised, which counts as not."""

    try:
        return bool(question()), ""
    except Exception as e:
        return False, f" (asking raised {type(e).__name__}: {e})"


def _said(detail):
    """A check's detail, asked for now where it is a function."""

    if not callable(detail):
        return detail

    try:
        return detail()
    except Exception as e:
        return f"<{type(e).__name__}: {e}>"


def _read(block, read):
    try:
        value = read(block)
    except Exception as e:
        return f"<{type(e).__name__}: {e}>"

    if isinstance(value, (bool, int, float, str, type(None))):
        return value
    if isinstance(value, Path):
        return value.name
    if isinstance(value, (list, tuple)) and all(isinstance(v, Path) for v in value):
        return [v.name for v in value]
    return str(value)


def _title_of(error):
    return None if error is None else error.title


STATE = {
    "uri": lambda b: str(b.video_params.uri),
    "title": lambda b: b.title,
    "playable": lambda b: b.is_playable,
    "paused": lambda b: b.video_params.is_paused,
    "time": lambda b: b.time,
    "length": lambda b: b.video_driver.length,
    "error": lambda b: b.is_error,
    "last_error": lambda b: _title_of(b.status.last_error),
    "stage": lambda b: b.status.load_stage,
    "retries": lambda b: b.recovery.retries,
    "loop": lambda b: (b.loop.start, b.loop.end),
    "list_place": lambda b: b.navigation.list_place_txt,
    "muted": lambda b: b.video_params.is_muted,
    "volume": lambda b: b.video_params.volume,
    "scale": lambda b: b.video_params.scale,
    "chapter": lambda b: b.chapters.playing,
    "audio_playing": lambda b: b.audio.track_playing,
    "audio_delay_ms": lambda b: b.video_params.audio_delay_ms,
    "external_audio": lambda b: list(b.video_params.external_audio),
    "subtitle_showing": lambda b: b.subtitles.track_showing,
    "subtitle_delay_ms": lambda b: b.video_params.subtitle_delay_ms,
    "streams": lambda b: len(b.streams),
    "quality": lambda b: b.stream.quality_playing,
    "languages": lambda b: b.stream.audio_language_options,
    "language": lambda b: b.stream.audio_language_playing,
}

_STARTED = time.monotonic()


def _offscreen_with_screen(home: Path, screen: tuple[int, int]) -> str:
    """The offscreen platform with a screen of this size, by a config file
    of Qt's. Its path goes after a colon, which also parts Qt's options: a
    path with none of its own, relative or from the drive's root."""

    width, height = screen
    config = home / "offscreen.json"
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(
        json.dumps(
            {
                "screens": [
                    {
                        "name": "screen",
                        "x": 0,
                        "y": 0,
                        "width": width,
                        "height": height,
                        "logicalDpi": 96,
                        "logicalBaseDpi": 96,
                        "dpr": 1,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    try:
        path = os.path.relpath(config)
    except ValueError:  # another drive
        path = str(config.resolve())
    if ":" in path:
        path = path.split(":", 1)[1]
    return f"offscreen:configfile={Path(path).as_posix()}"


def start(
    media: Media,
    out: Path,
    settings: dict,
    screen: tuple[int, int] | None = None,
    plugins: Callable[[], tuple] | None = None,
    may_plugins_fail: bool = False,
) -> Driver:
    """The app, as run.py starts it: offscreen, with settings and data of its
    own under out, and these settings over the defaults above; on a screen
    of this width and height, else Qt's own (800 by 800)."""

    from gridplayer.utils.system.glibc_malloc import limit_malloc_arenas

    # as __main__ does, before any thread
    if sys.platform.startswith("linux"):
        limit_malloc_arenas()

    home = out / "home"
    # a folder used before: none of that run's settings, recent files or
    # caches, and no runtime folder in the way
    shutil.rmtree(home, ignore_errors=True)
    os.environ["GP_USER_DATA_DIR"] = str(home / "data")
    os.environ["XDG_DATA_HOME"] = str(home / "data")
    os.environ["XDG_CONFIG_HOME"] = str(home / "config")
    os.environ["XDG_CACHE_HOME"] = str(home / "cache")
    qt_platform = os.environ.get("REAL_APP_QT_PLATFORM", "offscreen")
    # on a display of its own, this is where it is
    if qt_platform == "offscreen":
        os.environ["XDG_RUNTIME_DIR"] = str(home / "runtime")
        Path(os.environ["XDG_RUNTIME_DIR"]).mkdir(parents=True, mode=0o700)
    # no desktop to talk to: no media keys, no dark mode portal waits
    os.environ["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=/nonexistent/gridplayer-run"

    logging.basicConfig(
        filename=out / "app.log",
        level=logging.DEBUG,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    from gridplayer.main.init_app import init_app
    from gridplayer.main.init_app_env import init_app_env
    from gridplayer.params import env
    from gridplayer.settings import Settings, has_default
    from gridplayer.utils.system.app_id import init_app_env_id
    from gridplayer.video_libs.loading import prepare_video_libs

    # The app picks X11 or Wayland itself, whatever QT_QPA_PLATFORM says:
    # "auto" leaves it to do so, by the Display setting and the decoder
    if qt_platform == "offscreen" and screen is not None:
        qt_platform = _offscreen_with_screen(home, screen)
    if qt_platform != "auto":
        env.QT_PLATFORM = qt_platform

    # before the app starts, which reads some of them: see init_app_env
    init_app_env_id()
    store = Settings()
    settings = {
        **DEFAULT_SETTINGS,
        "screenshots/dir": str(out / "screenshots"),
        **settings,
        **_driver_override(),
    }
    # a plugin's are there once it's loaded
    plugins_settings = {k: v for k, v in settings.items() if not has_default(k)}
    for key, value in settings.items():
        if key not in plugins_settings:
            store.set(key, _setting_value(key, value))

    init_app_env()
    app = init_app()

    if qt_platform == "cocoa":
        _move_pointer_quietly()

    if not prepare_video_libs(store.get("player/video_driver")):
        raise RuntimeError("No video library to play with")

    _need_libmpv_if_asked(store.get("player/video_driver"))

    from gridplayer.main.init_plugins import init_plugins
    from gridplayer.player import Player
    from gridplayer.plugins import BUNDLED
    from gridplayer.utils import plugin_guard
    from gridplayer.widgets.video_block import VideoBlock

    if not may_plugins_fail:
        # an error in the report, not a box holding the run up
        plugin_guard.failures.take = list

    # what switches one on is read as it's loaded, before anything can set it
    for key in [k for k in plugins_settings if k.startswith("plugins/")]:
        store.settings.setValue(key, plugins_settings.pop(key))
    init_plugins(plugins=(*BUNDLED, *(plugins() if plugins else ())))
    for key, value in plugins_settings.items():
        store.set(key, _setting_value(key, value))

    player = Player()
    app.installEventFilter(player)
    player.resize(1280, 720)
    player.show()

    driver = Driver(app, player, media, out, may_plugins_fail)
    VideoBlock._tell_wrong_step = lambda block, *step: driver.wrong_step(block, *step)
    driver.close_unanswered()
    return driver


def _need_libmpv_if_asked(driver) -> None:
    """A run asked to play with MPV stops here if there's no libmpv. The app
    would play with VLC instead and say so in a box nobody answers, which
    holds the run until the hang watchdog ends it."""

    from gridplayer.utils.players.media_libs import MediaLib, lib_of_driver, lib_problem

    if lib_of_driver(driver) != MediaLib.MPV:
        return

    problem = lib_problem(MediaLib.MPV)
    if problem is not None:
        raise RuntimeError(
            f"{driver.value} needs libmpv ({problem.name}): set GP_LIBMPV_PATH"
            " to libmpv-2.dll (build/libmpv-win64 in a checkout on Windows)"
        )


def _move_pointer_quietly() -> None:
    """macOS: Qt's QCursor.setPos posts a mouse move of its own, with no
    button held, which ends a drag a scenario is making as one let go of
    elsewhere. The pointer is put there with no event instead."""

    import ctypes
    import ctypes.util

    from PyQt6.QtCore import QPoint
    from PyQt6.QtGui import QCursor, QScreen

    class CGPoint(ctypes.Structure):
        _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]

    graphics = ctypes.CDLL(ctypes.util.find_library("CoreGraphics"))
    graphics.CGWarpMouseCursorPosition.argtypes = [CGPoint]
    graphics.CGWarpMouseCursorPosition.restype = ctypes.c_int32

    # Qt's points are the system's, but for a scale of Qt's own
    scale = float(os.environ.get("QT_SCALE_FACTOR") or 1)

    def set_pos(*args):
        if isinstance(args[0], QScreen):
            args = args[1:]
        point = args[0] if isinstance(args[0], QPoint) else QPoint(*args)
        graphics.CGWarpMouseCursorPosition(
            CGPoint(point.x() * scale, point.y() * scale)
        )

    QCursor.setPos = staticmethod(set_pos)


def _driver_override() -> dict:
    """REAL_APP_VIDEO_DRIVER runs a scenario on another driver than it says,
    REAL_APP_MPV_OUTPUT with MPV's frames reaching the window another way,
    REAL_APP_DISPLAY_SERVER on X11 or Wayland (with REAL_APP_QT_PLATFORM=auto)."""

    override = {}

    driver = os.environ.get("REAL_APP_VIDEO_DRIVER")
    if driver:
        override["player/video_driver"] = driver

    output = os.environ.get("REAL_APP_MPV_OUTPUT")
    if output:
        override["player/mpv_output"] = output

    display_server = os.environ.get("REAL_APP_DISPLAY_SERVER")
    if display_server:
        override["player/display_server"] = display_server

    return override


def _setting_value(key, value):
    """A setting as the app keeps it: an enum's member from its value, so a
    scenario can say "discard" rather than import UnsavedChangesMode."""

    from enum import Enum

    from gridplayer.settings import _default_settings

    default = _default_settings.get(key)

    if isinstance(default, Enum) and not isinstance(value, Enum):
        return type(default)(value)

    return value
