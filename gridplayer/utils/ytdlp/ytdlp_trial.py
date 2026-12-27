"""A downloaded yt-dlp tried before it is taken (utils/ytdlp/ytdlp_update.py).

GridPlayer reaches into more of yt-dlp than its options: classes and
functions it imports by name, a few private ones it relies on or replaces.
A newer yt-dlp that renamed one of them would break GridPlayer where it
uses it, long after the update. So before a yt-dlp is taken, GridPlayer
runs itself again (`--try-yt-dlp`, hidden) with only that yt-dlp first on
sys.path, and that run imports everything listed here, as the app would
with the packages it ships.

A run of its own rather than an import here: what this session imported
stays, and one that fails to import leaves half a package behind.

What this can't catch is the same names doing something else; Settings,
Reset to Bundled, is the way back from that.
"""

import json
import os
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path
from types import ModuleType
from typing import Any

from gridplayer.params import env
from gridplayer.utils.ytdlp.ytdlp_update import TrialResult

# the option of GridPlayer's own command line the trial is run with
TRIAL_OPTION = "--try-yt-dlp"

# Python's own modules that only some systems have: one of another system's
# missing here is no news (yt-dlp imports them where they are)
UNIX_ONLY = frozenset(
    {
        "_curses",
        "_curses_panel",
        "_dbm",
        "_gdbm",
        "_posixshmem",
        "_posixsubprocess",
        "curses",
        "fcntl",
        "grp",
        "posix",
        "pty",
        "pwd",
        "readline",
        "resource",
        "syslog",
        "termios",
        "tty",
    }
)
WINDOWS_ONLY = frozenset(
    {"_overlapped", "_winapi", "_wmi", "msvcrt", "nt", "winreg", "winsound"}
)
MACOS_ONLY = frozenset({"_scproxy"})

# importing, compiled, takes under a second; a first run on macOS has the
# system look the app over first
TRIAL_TIMEOUT_S = 120

# What of yt-dlp GridPlayer uses by name: (module, attribute), an attribute
# path with dots for one inside another, None for the module alone. The
# imports of yt_dlp anywhere in gridplayer/ are checked to be here
# (tests/test_ytdlp_trial.py); what is used through them, by hand.
YT_DLP_USED: tuple[tuple[str, str | None], ...] = (
    ("yt_dlp", "YoutubeDL"),
    ("yt_dlp", "DownloadError"),
    ("yt_dlp.version", "__version__"),
    ("yt_dlp.utils", "UnsupportedError"),
    ("yt_dlp.utils", "DownloadError"),
    ("yt_dlp.utils", "float_or_none"),
    ("yt_dlp.utils", "PagedList"),
    # utils/system/host_env.py wraps it
    ("yt_dlp.utils", "Popen"),
    ("yt_dlp.utils", "Popen._fix_pyinstaller_issues"),
    ("yt_dlp.globals", "supported_js_runtimes"),
    ("yt_dlp.extractor", "gen_extractor_classes"),
    ("yt_dlp.extractor", "youtube"),
    ("yt_dlp.extractor.youtube", "YoutubeIE"),
    ("yt_dlp.extractor.youtube", "YoutubeYtBeIE"),
    ("yt_dlp.extractor.youtube", "YoutubeLivestreamEmbedIE"),
    ("yt_dlp.extractor.youtube", "YoutubeClipIE"),
    ("yt_dlp.extractor.youtube", "YoutubeTabIE"),
    ("yt_dlp.extractor.youtube", "YoutubePlaylistIE"),
    ("yt_dlp.extractor.youtube.jsc._director", "initialize_jsc_director"),
    ("yt_dlp.postprocessor.sponsorblock", "SponsorBlockPP"),
    ("yt_dlp.cookies", None),
    ("yt_dlp.cookies", "extract_cookies_from_browser"),
    # utils/net/browser_cookies.py puts its own in their place
    ("yt_dlp.cookies", "_get_gnome_keyring_password"),
    ("yt_dlp.cookies", "_get_mac_keyring_password"),
)


def run_trial(folder: Path) -> TrialResult:
    """Try the yt-dlp in a folder in a run of GridPlayer of its own.

    A run that couldn't be started, or took too long (a scanner looking
    over every file of it on a first run), raises: that says nothing of
    the yt-dlp, which is tried again."""

    with tempfile.TemporaryDirectory(prefix="gp-ytdlp-trial-") as temp:
        result_file = Path(temp) / "result.json"

        command = [*own_command(), TRIAL_OPTION, str(folder), str(result_file)]

        try:
            run = subprocess.run(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                timeout=TRIAL_TIMEOUT_S,
                env=_trial_env(),
                creationflags=_no_window(),
                check=False,
            )
        except subprocess.TimeoutExpired as e:
            raise TimeoutError(f"The trial run took over {TRIAL_TIMEOUT_S} s") from e

        try:
            answer = json.loads(result_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            stderr = run.stderr.decode("utf-8", errors="replace").strip()
            last = stderr.splitlines()[-1] if stderr else ""

            return TrialResult(
                ok=False, details=f"Exit code {run.returncode}. {last}".strip()
            )

    return TrialResult(
        ok=bool(answer.get("ok")) and run.returncode == 0,
        details=str(answer.get("details") or ""),
    )


def own_command() -> list[str]:
    """How GridPlayer is started again: the app itself when frozen, its
    Python with the package otherwise (the AppImage, the Flatpak, the snap,
    from source), with the environment it was started with."""

    if env.IS_PYINSTALLER:
        return [sys.executable]

    return [sys.executable, "-m", "gridplayer"]


def run_trial_here(folder: str, result_file: str) -> int:
    """The trial run's side, `--try-yt-dlp FOLDER RESULT`: import the yt-dlp
    in FOLDER and everything of it GridPlayer uses, and write how it went
    to RESULT as JSON."""

    try:
        try_folder(Path(folder))
        answer = {"ok": True}
    except BaseException as e:
        answer = {
            "ok": False,
            "details": f"{type(e).__name__}: {e}",
            "traceback": traceback.format_exc(limit=8),
        }

    Path(result_file).write_text(json.dumps(answer), encoding="utf-8")

    return 0 if answer["ok"] else 1


def try_folder(folder: Path) -> None:
    """Import the yt-dlp in folder, as the app would, and what of it the app
    uses. Raises what fails."""

    import importlib

    sys.path.insert(0, str(folder))

    # in the order that once broke requests (utils/net/percent_re.py): Streamlink
    # first, then yt-dlp wrapping what it wrapped
    import streamlink  # noqa: F401
    import yt_dlp

    from gridplayer.utils.net.percent_re import untangle_percent_re

    untangle_percent_re()

    _check_from(yt_dlp, folder)

    import urllib3.util.url

    # what urllib3 calls on every host name, through both wrappers
    urllib3.util.url._PERCENT_RE.sub("%2f", "a%2fb")

    for module_name, attribute in YT_DLP_USED:
        module = importlib.import_module(module_name)

        if attribute is not None:
            _attribute(module, attribute)

    _check_solver(folder)

    if env.IS_PYINSTALLER:
        missing = missing_standard_modules(folder)

        if missing:
            raise ImportError(f"Not in this GridPlayer: {', '.join(missing)}")

    # the core, made as the resolvers make it, with an extractor of its own
    with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True}) as ydl:
        ydl.get_info_extractor("Youtube")


def missing_standard_modules(folder: Path) -> list[str]:
    """Python's own modules the yt-dlp in folder imports anywhere, inside a
    function too, that aren't here.

    A frozen GridPlayer has only those of Python's modules PyInstaller saw
    imported by the code it was built with. Importing yt-dlp runs only its
    imports at the top of each module; one inside a function would fail
    only once a link reaches it, long after the trial.
    """

    import ast
    import importlib.util

    elsewhere = _other_systems_only()
    names = set()

    for package in ("yt_dlp", "yt_dlp_ejs"):
        for path in (folder / package).rglob("*.py"):
            try:
                tree = ast.parse(path.read_bytes(), str(path))
            except (OSError, SyntaxError, ValueError):
                continue

            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names.update(alias.name for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and not node.level:
                    names.add(node.module)

    missing = []

    for name in sorted(n for n in names if n):
        top = name.partition(".")[0]

        if top not in sys.stdlib_module_names or top in elsewhere:
            continue

        try:
            is_here = importlib.util.find_spec(name) is not None
        except (ImportError, ValueError):
            is_here = False

        if not is_here:
            missing.append(name)

    return missing


def _other_systems_only() -> frozenset[str]:
    if env.IS_WINDOWS:
        return UNIX_ONLY | MACOS_ONLY
    if env.IS_MACOS:
        return WINDOWS_ONLY
    return WINDOWS_ONLY | MACOS_ONLY


def _check_solver(folder: Path) -> None:
    """The scripts that solve YouTube's challenges are the version this
    yt-dlp takes, where it came with them."""

    if not (folder / "yt_dlp_ejs").is_dir():
        return

    import yt_dlp_ejs

    _check_from(yt_dlp_ejs, folder)

    try:
        from yt_dlp.extractor.youtube.jsc._builtin.ejs import EJSBaseJCP

        wanted = EJSBaseJCP._SCRIPT_VERSION
    except (ImportError, AttributeError):
        # where it says so is its own business; the version pinned is what
        # was downloaded
        return

    if wanted.split(".")[:2] != str(yt_dlp_ejs.version).split(".")[:2]:
        raise ImportError(f"yt-dlp-ejs {yt_dlp_ejs.version}, yt-dlp takes {wanted}")


def _check_from(module: ModuleType, folder: Path) -> None:
    if not Path(module.__file__ or "").resolve().is_relative_to(folder.resolve()):
        raise ImportError(f"{module.__name__} came from {module.__file__}")


def _attribute(module: ModuleType, path: str) -> Any:
    value = module

    for name in path.split("."):
        value = getattr(value, name)

    return value


def _trial_env() -> dict:
    from gridplayer.utils.ytdlp.ytdlp_update import ENV_BUNDLED

    trial_env = dict(os.environ)
    trial_env.pop(ENV_BUNDLED, None)

    return trial_env


def _no_window() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
