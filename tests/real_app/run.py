"""Run a scenario against the real app.

    uv run python -m tests.real_app.run SCENARIO [--out DIR]

SCENARIO is one of tests/real_app/scenarios by name ("playback"), or the
path of a .py file anywhere, such as one written for a single debug run.
It defines

    SETTINGS = {"video_defaults/network_retry_times": 2}   (optional)
    SCREEN = (1920, 1600)    (optional: the offscreen screen's size)
    def plugins(): ...       (optional: gives plugins, modules, loaded beside
                              the app's own)
    MAY_PLUGINS_FAIL = True  (optional: one that fails doesn't fail the run)

    def scenario(d):    # d is a tests.real_app.driver.Driver
        d.open(d.media.feature)
        block = d.wait_for_cell("feature.mkv")
        d.act(block, "Next Chapter")
        d.wait_until(lambda: block.chapters.playing == 1, "in Part One")

and gets the app offscreen, with settings and data of its own, and the
media of tests/real_app/media.py made if they are not yet. Every step is
printed as a line of JSON as it happens.

What it leaves in DIR (a new temporary folder by default): report.json,
app.log, the screenshots the scenario took and, in screenshots/, those the
app saved. Exits 0 when every check passed and nothing raised, 1 when not,
2 when the run could not start.

With REAL_APP_HANG_S set, a run still going after that many seconds is taken
for hung: every thread's stack goes into hung.txt and the process ends. With
REAL_APP_STALL_S set, an app that stands still that long, nothing handled on
its GUI thread, says where every thread was in stalls.txt, each time and
again every so long while it stands still. That takes the hang watch's
timer: an app stuck for good keeps saying so there, and isn't ended.

What a run covers of the app, but for VLC's own processes:

    uv run coverage run -p --source=gridplayer -m tests.real_app.run SCENARIO
"""

import argparse
import ctypes
import faulthandler
import gc
import importlib
import importlib.util
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

from gridplayer.utils.misc import end_process
from tests.real_app import media

HANG_FILE = "hung.txt"
STALL_FILE = "stalls.txt"

# open for the run, for faulthandler to write to
_hang_file = None
_stall_file = None
# when the run is taken for hung, by time.monotonic(); the stall watch's
# seconds, and the GUI's timer that keeps putting its dump off
_hang_at: float | None = None
_stall_s: float | None = None
_stall_timer = None
# when the garbage collection going on was started, and how long one is worth a
# word in the stall file: nothing else of Python's runs meanwhile
_gc_since = 0.0
LONG_GC_S = 1


def _load(scenario: str):
    if scenario.endswith(".py"):
        spec = importlib.util.spec_from_file_location("scenario", scenario)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    return importlib.import_module(f"tests.real_app.scenarios.{scenario}")


def _watch_for_a_hang(out: Path) -> None:
    """Where every thread was, should the run not end in time: from a thread
    of faulthandler's own, which needs nothing of a Python thread stuck in
    VLC or mpv."""

    global _hang_file, _hang_at

    hang_s = os.environ.get("REAL_APP_HANG_S")

    if not hang_s:
        return

    _hang_file = (out / HANG_FILE).open("w", encoding="utf-8")
    _hang_at = time.monotonic() + float(hang_s)
    faulthandler.dump_traceback_later(float(hang_s), exit=True, file=_hang_file)


def _watch_for_stalls(out: Path) -> None:
    """Where every thread was, each time the GUI thread stood still for so
    long: a timer of it puts faulthandler's dump off every second, which only
    goes as nothing is handled there, the GIL held elsewhere say, and again
    every so long while that lasts. faulthandler has the one timer, which
    the hang watch gets back for the last stretch, should the GUI get there.

    So does each step of the scenario (`driver.on_step`): one that does thing
    after thing, waiting for none, never gets to the timer. A dump is only for an
    app that is stuck: it reads the stacks of threads as they run, and now and
    then crashes on one (Ubuntu 26.04 on CI, 2026-12-29)."""

    global _stall_file, _stall_s, _stall_timer

    stall_s = os.environ.get("REAL_APP_STALL_S")

    if not stall_s:
        return

    from PyQt6.QtCore import QTimer

    _stall_s = float(stall_s)
    _stall_file = (out / STALL_FILE).open("w", encoding="utf-8")
    _stall_timer = QTimer()
    _stall_timer.timeout.connect(_put_stall_dump_off)
    _stall_timer.start(1000)
    _put_stall_dump_off()
    gc.callbacks.append(_note_a_long_gc)


def _note_a_long_gc(phase: str, _info) -> None:
    global _gc_since

    if phase == "start":
        _gc_since = time.monotonic()
        return

    took = time.monotonic() - _gc_since
    if took >= LONG_GC_S:
        name = threading.current_thread().name
        _stall_file.write(f"\ngarbage collection on {name} took {took:.1f} s\n")
        _stall_file.flush()


def _put_stall_dump_off() -> None:
    hang_left = None if _hang_at is None else _hang_at - time.monotonic()

    if hang_left is not None and hang_left <= _stall_s:
        faulthandler.dump_traceback_later(
            max(hang_left, 0.01), exit=True, file=_hang_file
        )
        _stall_timer.stop()
        return

    faulthandler.dump_traceback_later(_stall_s, repeat=True, file=_stall_file)


def _stop_watching(out: Path) -> None:
    """A run that ended leaves no hung.txt, nor stalls.txt if it had none."""

    faulthandler.cancel_dump_traceback_later()

    if _stall_timer is not None:
        _stall_timer.stop()

    for file, name in ((_hang_file, HANG_FILE), (_stall_file, STALL_FILE)):
        if file is None:
            continue

        # closed first: Windows deletes no open file
        file.close()

        if not (out / name).stat().st_size:
            (out / name).unlink()


def _have_crashes_reported() -> None:
    """CI's Windows keeps a dump of each crash (scripts/windows/ci_crash_dumps.sh),
    but of none in what Git Bash starts, which has their reporting off."""

    if sys.platform == "win32" and os.environ.get("CI"):
        no_crash_reports = 0x2  # SEM_NOGPFAULTERRORBOX
        kernel32 = ctypes.windll.kernel32
        kernel32.SetErrorMode(kernel32.GetErrorMode() & ~no_crash_reports)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("scenario")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    out = args.out or Path(tempfile.mkdtemp(prefix="gridplayer-run-"))
    out.mkdir(parents=True, exist_ok=True)

    _watch_for_a_hang(out)
    _have_crashes_reported()

    if not media.is_ffmpeg_installed():
        print("ffmpeg is needed to make the media", file=sys.stderr)
        return 2

    module = _load(args.scenario)

    from gridplayer.dialogs import excepthook
    from tests.real_app.driver import start

    driver = start(
        media.ensure(),
        out,
        getattr(module, "SETTINGS", {}),
        screen=getattr(module, "SCREEN", None),
        plugins=getattr(module, "plugins", None),
        may_plugins_fail=getattr(module, "MAY_PLUGINS_FAIL", False),
    )

    # An exception in a Qt slot goes here; with Python's own hook PyQt
    # aborts the process instead
    sys.excepthook = driver.error
    # a player's crash is told by a signal, in a window nobody would close
    excepthook.fatal = driver.crashed

    _watch_for_stalls(out)
    if _stall_timer is not None:
        driver.on_step = _put_stall_dump_off

    try:
        module.scenario(driver)
    except Exception:
        driver.error(*sys.exc_info())

    driver.on_step = None
    _stop_watching(out)

    report = driver.report()
    (out / "report.json").write_text(json.dumps(report, indent=1, default=str))

    print(f"\n{'PASSED' if report['ok'] else 'FAILED'}: {out}")
    for line in report["left_out"]:
        print(f"  left out: {line}")
    for line in report["failures"]:
        print(f"  failed: {line}")
    for text in report["errors"]:
        print(f"  error: {text}")

    # The hang watch is off from here: should the run hang, its last word
    # says where
    _say_where("closing")
    driver.close()

    return 0 if report["ok"] else 1


def _save_coverage() -> None:
    """What was run, under `coverage run`: it saves it as Python exits, which
    a run doesn't get to."""

    coverage = sys.modules.get("coverage")
    measuring = coverage and coverage.Coverage.current()

    if measuring:
        measuring.stop()
        measuring.save()


def _say_where(step: str) -> None:
    print(f"run: {step}", file=sys.stderr, flush=True)


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    _save_coverage()
    _say_where("exiting")
    # The player tears down VLC and its threads as it quits, which a run
    # has no use for and can hang on; it ends itself this way too
    end_process(code)
