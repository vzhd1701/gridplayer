"""A newer yt-dlp than the one GridPlayer came with, from PyPI (#155).

YouTube changes what it serves every few weeks and yt-dlp follows within
days, while GridPlayer is released far less often. So a newer yt-dlp is
fetched into the data folder and put first on sys.path, ahead of the one
bundled (utils/ytdlp/ytdlp_runtime.py): in every package, and from source too,
where "bundled" is the one installed in the environment. Only once the
viewer turns it on; a distribution's package can turn it off for good
(UPDATES_ALLOWED).

What is fetched: yt-dlp's wheel and the yt-dlp-ejs it names (the scripts
that solve YouTube's challenges; yt-dlp takes only the version it names,
and solves nothing without it). Both are pure Python. Everything else
yt-dlp asks for is checked against what is installed, never fetched: a
yt-dlp asking for more is one for a newer GridPlayer (or, from source, for
newer packages).

Each is checked against the SHA-256 PyPI gives, over HTTPS whose
certificates are always checked (the setting that turns that off is for the
sites played, not for code to run), as yt-dlp's own updater checks its
downloads; unpacked into <data>/yt-dlp/<version>; and
compiled there once, as a frozen app never writes compiled files and would
compile again every session. Before it is taken it is tried, in a run of
its own (utils/ytdlp/ytdlp_trial.py): what GridPlayer reaches into has to be
there. One that fails is not tried again under the same GridPlayer and
Python; a trial that couldn't be run (too slow, not started) is no
failure.

state.json beside the versions says which one is in use, the one before it
(kept: a session started with it imports from it as it goes), the ones that
failed and what under, and for each what it was tried under. A GridPlayer
bringing a yt-dlp as new deletes them all; another GridPlayer or Python
tries one again. Whatever changes it, or the folders, holds a lock file
there: two GridPlayers, or an update by hand and one on its own, take turns.
"""

import compileall
import dataclasses
import hashlib
import json
import logging
import os
import platform
import shutil
import sys
import time
import uuid
import zipfile
from collections.abc import Callable, Generator
from contextlib import contextmanager
from enum import Enum
from functools import cache
from http import HTTPStatus
from importlib import metadata
from pathlib import Path

from gridplayer.params import env
from gridplayer.utils.held_file import HeldFile, is_held_elsewhere
from gridplayer.utils.ytdlp.package_requirements import (
    applies,
    is_pre_release,
    normalized_name,
    parse_requirement,
    satisfies,
    version_key,
)
from gridplayer.version import __version__

PYPI_URL = "https://pypi.org/pypi"

# A distribution's package that leaves yt-dlp to the distribution sets this
# to False: the settings are greyed out, and nothing is ever downloaded
UPDATES_ALLOWED = True

# how long a folder just made is waited for, while something has a file of
# it open (Windows)
RENAME_TRIES = 40
RENAME_WAIT_S = 0.25

# for tests: another index, as a local server, in place of PyPI
ENV_PYPI_URL = "GP_YTDLP_PYPI_URL"

# 0 turns it off (a packager's build of their own), 1 on where a package
# turned it off (for tests)
ENV_UPDATE = "GP_YTDLP_UPDATE"

# 1 leaves out what was downloaded for one run, for a bug report
ENV_BUNDLED = "GP_YTDLP_BUNDLED"

PROJECT = "yt-dlp"
EJS_PROJECT = "yt-dlp-ejs"

# the extras GridPlayer installs yt-dlp with (pyproject.toml)
EXTRAS = ("default", "curl-cffi")

ROOT_DIR_NAME = "yt-dlp"
STATE_FILE = "state.json"
LOCK_FILE = "lock"
# in a version's folder, held by each GridPlayer importing from it: another
# one, updating, leaves the folder be
IN_USE_LOCK = "in_use.{id}.lock"
IN_USE_LOCKS = "in_use.*.lock"
# how long to wait for a marker of ours that another is looking at
MARKER_WAIT_S = 0.5
# how long a change waits for another GridPlayer's: theirs take a moment
LOCK_WAIT_S = 30

# what yt-dlp asks for at least, but runs without: certifi's floor is the
# day of yt-dlp's release, only its certificates, and GridPlayer's are as
# new as its own release
FLOOR_NOT_NEEDED = frozenset({"certifi"})

# a project's whole answer, every release of it listed: yt-dlp's is about
# a megabyte and a quarter
MAX_ANSWER_BYTES = 16 * 1024 * 1024
MAX_WHEEL_BYTES = 64 * 1024 * 1024

# a half-made folder this old is no other GridPlayer's work in progress
STALE_PART_SECONDS = 60 * 60

PART_SUFFIX = ".part-"

_log = logging.getLogger(__name__)


class Outcome(Enum):
    UP_TO_DATE = "up_to_date"
    UPDATED = "updated"
    NEEDS_GRIDPLAYER = "needs_gridplayer"
    FAILED_TRIAL = "failed_trial"


@dataclasses.dataclass(frozen=True)
class Result:
    outcome: Outcome
    # the version found, or in use when up to date
    version: str = ""
    # what failed, for the log and the details
    details: str = ""


@dataclasses.dataclass(frozen=True)
class Wheel:
    url: str
    sha256: str
    size: int


@dataclasses.dataclass(frozen=True)
class Offer:
    """A yt-dlp on PyPI that runs with what GridPlayer ships."""

    version: str
    wheel: Wheel
    ejs: Wheel | None
    requires_python: str
    requires_dist: tuple[str, ...]


@dataclasses.dataclass(frozen=True)
class TrialResult:
    """How a yt-dlp's trial run went (utils/ytdlp/ytdlp_trial.py)."""

    ok: bool
    details: str = ""


class NeedsGridPlayer(Exception):
    """The newest yt-dlp asks for more than this GridPlayer ships."""


class IntegrityError(OSError):
    """A download whose hash or size isn't the one PyPI gives."""


class Busy(RuntimeError):
    """Another GridPlayer kept changing what was downloaded too long."""


@dataclasses.dataclass
class State:
    in_use: str | None = None
    previous: str | None = None
    # the ones that failed their trial, and what under (_here)
    broken: dict[str, dict] = dataclasses.field(default_factory=dict)
    # put aside by the viewer (Reset to Bundled): not taken again by itself,
    # only by Update Now
    set_aside: list[str] = dataclasses.field(default_factory=list)
    # Reset to Bundled pressed so many times: an update under way since
    # before one drops what it fetched
    resets: int = 0
    # for each version kept: what it was tried under and what it asks for
    versions: dict[str, dict] = dataclasses.field(default_factory=dict)

    @classmethod
    def load(cls, root: Path) -> "State":
        try:
            data = json.loads((root / STATE_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()

        if not isinstance(data, dict):
            return cls()

        state = cls()
        state.in_use = _text_or_none(data.get("in_use"))
        state.previous = _text_or_none(data.get("previous"))
        state.broken = _records(data.get("broken"))
        state.set_aside = _texts(data.get("set_aside"))
        resets = data.get("resets")
        state.resets = resets if isinstance(resets, int) else 0
        state.versions = _records(data.get("versions"))

        return state

    def save(self, root: Path) -> None:
        from gridplayer.utils.cache import write_whole

        root.mkdir(parents=True, exist_ok=True)

        data = json.dumps(dataclasses.asdict(self), indent=1).encode("utf-8")
        write_whole(root / STATE_FILE, data)


def _texts(value: object) -> list[str]:
    if not isinstance(value, list):
        return []

    return [v for v in value if isinstance(v, str)]


def _records(value: object) -> dict[str, dict]:
    if not isinstance(value, dict):
        return {}

    return {
        k: v for k, v in value.items() if isinstance(k, str) and isinstance(v, dict)
    }


def is_update_possible() -> bool:
    """Whether GridPlayer may update yt-dlp itself here: everywhere, the
    setting being off until the viewer turns it on, unless the package
    turned it off (UPDATES_ALLOWED) or GP_YTDLP_UPDATE says otherwise."""

    forced = os.environ.get(ENV_UPDATE, "").strip()

    if forced in {"0", "1"}:
        return forced == "1"

    return UPDATES_ALLOWED


def is_own_package() -> bool:
    """One of GridPlayer's own packages, whose Python and packages are
    GridPlayer's; from source they are the environment's."""

    return env.IS_PYINSTALLER or env.IS_APPIMAGE or env.IS_FLATPAK or env.IS_SNAP


def is_bundled_forced() -> bool:
    return os.environ.get(ENV_BUNDLED, "").strip() == "1"


def root_dir() -> Path:
    from gridplayer.params.app_dir import get_app_data_dir

    return get_app_data_dir() / ROOT_DIR_NAME


def python_tag() -> str:
    return "{}.{}".format(*sys.version_info[:2])


def is_newer(version: str, than: str | None) -> bool:
    ours = version_key(version)

    if ours is None:
        return False

    if not than:
        return True

    theirs = version_key(than)

    return theirs is None or ours > theirs


@cache
def bundled_version() -> str | None:
    """The yt-dlp GridPlayer came with, read from its metadata rather than
    imported: what was downloaded has its own, ahead of it on sys.path."""

    return _installed_version(PROJECT)


def installed_folder(root: Path, state: State, bundled: str | None) -> Path | None:
    """The downloaded yt-dlp to use, if one is to be: newer than the bundled
    one, not found broken, and tried under this GridPlayer and Python."""

    version = state.in_use

    if not version or is_broken_here(state, version) or not is_newer(version, bundled):
        return None

    if not is_tried_here(state, version):
        return None

    folder = root / version

    return folder if (folder / "yt_dlp" / "__init__.py").is_file() else None


def folder_to_use(root: Path, state: State) -> Path | None:
    """The folder of the downloaded yt-dlp a session starting now would use,
    None for the bundled one."""

    if not is_update_possible() or is_bundled_forced():
        return None

    return installed_folder(root, state, bundled_version())


@dataclasses.dataclass(frozen=True)
class InUse:
    """Which yt-dlp is in use, to name to the viewer."""

    version: str
    is_downloaded: bool
    # the one installed with GridPlayer (from source, in its environment)
    bundled: str
    # the one the next start takes, when it is another
    after_restart: str | None = None
    # something downloaded is kept, to be reset: in use, or the one before
    has_downloads: bool = False


def which_in_use(root: Path | None = None) -> InUse:
    """The one this session imported, or else the one it would."""

    from gridplayer.utils.ytdlp.ytdlp_runtime import is_from_download, loaded_version

    root = root or root_dir()
    state = State.load(root)
    bundled = bundled_version() or ""
    folder = folder_to_use(root, state)
    # (its folder is named by its version)
    next_start = folder.name if folder is not None else bundled
    has_downloads = bool(state.in_use or state.previous)
    loaded = loaded_version()

    if loaded is None:
        return InUse(next_start, folder is not None, bundled, None, has_downloads)

    is_downloaded = is_from_download()
    is_another = is_downloaded != (folder is not None) or (
        version_key(loaded) != version_key(next_start)
    )

    return InUse(
        loaded,
        is_downloaded,
        bundled,
        next_start if is_another else None,
        has_downloads,
    )


def is_tried_here(state: State, version: str) -> bool:
    return _is_here(state.versions.get(version))


def is_broken_here(state: State, version: str) -> bool:
    """Failed its trial under this GridPlayer and Python."""

    return _is_here(state.broken.get(version))


def _here() -> dict:
    return {"gridplayer": __version__, "python": python_tag()}


def _is_here(record: dict | None) -> bool:
    return record is not None and all(
        record.get(key) == value for key, value in _here().items()
    )


def find_offer(current: str | None, include_nightly: bool) -> Offer | None:
    """The newest yt-dlp on PyPI, a nightly too if asked for, if it is newer
    than current and runs with what GridPlayer ships.

    Raises NeedsGridPlayer where it doesn't, and what went wrong on the way.
    """

    project = _fetch_json(f"{_pypi_url()}/{PROJECT}/json")

    newest = _newest_version(project, include_nightly)

    if newest is None or not is_newer(newest, current):
        return None

    # the project's answer is about its newest release; a nightly's is asked
    details = (
        _fetch_json(f"{_pypi_url()}/{PROJECT}/{newest}/json")
        if include_nightly
        else project
    )
    info = details.get("info") or {}

    requires_python = info.get("requires_python") or ""
    requires_dist = tuple(info.get("requires_dist") or ())

    ejs_version = check_requirements(requires_python, requires_dist)

    ejs = None
    if ejs_version is not None:
        ejs_details = _fetch_json(f"{_pypi_url()}/{EJS_PROJECT}/{ejs_version}/json")
        check_requirements(
            (ejs_details.get("info") or {}).get("requires_python") or "", ()
        )
        ejs = _wheel_of(ejs_details, EJS_PROJECT, ejs_version)

    return Offer(
        version=newest,
        wheel=_wheel_of(details, PROJECT, newest),
        ejs=ejs,
        requires_python=requires_python,
        requires_dist=requires_dist,
    )


def check_requirements(
    requires_python: str, requires_dist: tuple[str, ...]
) -> str | None:
    """Whether a yt-dlp asking for these runs here, raising NeedsGridPlayer
    where it doesn't. Returns the yt-dlp-ejs it names, which is fetched with
    it, or None where it names none.

    A package it asks for that isn't here stops it only if the bundled
    yt-dlp didn't ask for it too: one a package leaves out on purpose
    (the Flatpak has no brotlicffi) is no reason to stay behind.
    """

    if requires_python and not satisfies(platform.python_version(), requires_python):
        raise NeedsGridPlayer(f"Python {requires_python}")

    ejs_version = None
    path = _bundled_path()
    bundled_asks = _bundled_requirement_names(path)

    for line in requires_dist:
        requirement = parse_requirement(line)

        if requirement is None or not applies(requirement, EXTRAS):
            continue

        if requirement.name == normalized_name(PROJECT):
            continue

        if requirement.name == normalized_name(EJS_PROJECT):
            ejs_version = _pinned_version(requirement.specifier)
            continue

        installed = _installed_version(requirement.name, path)

        if installed is None:
            if requirement.name in bundled_asks:
                continue

            raise NeedsGridPlayer(line)

        if requirement.name in FLOOR_NOT_NEEDED:
            continue

        if not satisfies(installed, requirement.specifier):
            raise NeedsGridPlayer(f"{line} ({installed} here)")

    return ejs_version


def update(
    include_nightly: bool,
    trial: Callable[[Path], TrialResult] | None = None,
    root: Path | None = None,
    by_hand: bool = False,
) -> Result:
    """Look for a newer yt-dlp and take it if there is one that fits. One
    the viewer put aside is taken again only when asked for by hand.

    Stable builds asked for while a nightly one is in use: the newest stable
    one, even if older than that nightly, or the bundled one if none is
    newer than that.

    Raises what went wrong on the way (no network, PyPI's answer cut
    short, a download that isn't what PyPI said); not for a yt-dlp that
    doesn't fit or fails its trial: that is the Result.
    """

    root = root or root_dir()
    state = State.load(root)
    bundled = bundled_version()
    downloaded = (
        state.in_use if installed_folder(root, state, bundled) is not None else None
    )
    is_nightly_in_use = downloaded is not None and is_pre_release(downloaded)

    current = _current_version(state, bundled, downloaded, include_nightly)

    try:
        offer = find_offer(current, include_nightly)
    except NeedsGridPlayer as e:
        _log.info(f"The newest yt-dlp needs a newer GridPlayer: {e}")
        return Result(Outcome.NEEDS_GRIDPLAYER, details=str(e))

    if offer is None:
        if not include_nightly and is_nightly_in_use:
            return _back_to_stable(root, bundled)

        return Result(Outcome.UP_TO_DATE, current or "")

    if is_broken_here(state, offer.version):
        _log.info(f"yt-dlp {offer.version} failed before, not tried again")
        return Result(Outcome.FAILED_TRIAL, offer.version)

    if offer.version in state.set_aside:
        if not by_hand:
            return Result(Outcome.UP_TO_DATE, current or "")

        with _locked(root) as state:
            if offer.version in state.set_aside:
                state.set_aside.remove(offer.version)
                state.save(root)

    return install(offer, root, trial, resets=state.resets)


def install(
    offer: Offer,
    root: Path,
    trial: Callable[[Path], TrialResult] | None = None,
    resets: int | None = None,
) -> Result:
    """Fetch, check, unpack, compile and try a yt-dlp, and take it if it
    passes; unless Reset to Bundled was pressed meanwhile (resets: their
    count as it started)."""

    trial = trial or _run_trial

    root.mkdir(parents=True, exist_ok=True)

    part = root / f"{offer.version}{PART_SUFFIX}{uuid.uuid4().hex[:8]}"
    part.mkdir()

    try:
        for wheel in (offer.wheel, offer.ejs):
            if wheel is not None:
                _unpack(_download(wheel), part)

        compile_folder(part)

        tried = trial(part)

        if not tried.ok:
            shutil.rmtree(part, ignore_errors=True)

        with _locked(root) as state:
            if resets is not None and state.resets != resets:
                shutil.rmtree(part, ignore_errors=True)
                is_reset = True
            elif not tried.ok:
                is_reset = False
                state.broken[offer.version] = _here()
                state.save(root)
            else:
                is_reset = False
                _take(part, root / offer.version)

                if state.in_use != offer.version:
                    state.previous = state.in_use
                state.in_use = offer.version
                state.broken.pop(offer.version, None)
                state.versions[offer.version] = {
                    **_here(),
                    "requires_python": offer.requires_python,
                    "requires_dist": list(offer.requires_dist),
                }
                state.save(root)

                clean_up(root, state)
    except BaseException:
        shutil.rmtree(part, ignore_errors=True)
        raise

    if is_reset:
        _log.info(f"yt-dlp {offer.version} not taken: reset to the bundled one")
        return Result(Outcome.UP_TO_DATE, bundled_version() or "")

    if not tried.ok:
        _log.warning(f"yt-dlp {offer.version} failed its trial: {tried.details}")
        return Result(Outcome.FAILED_TRIAL, offer.version, tried.details)

    _log.info(f"yt-dlp {offer.version} downloaded and tried")

    return Result(Outcome.UPDATED, offer.version)


def housekeeping(
    trial: Callable[[Path], TrialResult] | None = None,
    root: Path | None = None,
) -> str | None:
    """What a start does with what was downloaded, before anything imports
    yt-dlp, off the interface thread. Returns the version made ready to use
    by trying it again, if one was.

    - the bundled yt-dlp as new or newer: what was downloaded goes;
    - tried under another GridPlayer or Python: checked against what this
      one ships and tried again; failing, it goes;
    - versions no longer kept, and half-made ones left behind, go.
    """

    root = root or root_dir()

    if not root.is_dir():
        return None

    bundled = bundled_version()

    with _locked(root) as state:
        if state.in_use and not is_newer(state.in_use, bundled):
            _log.info(
                f"The bundled yt-dlp {bundled} is as new as {state.in_use}:"
                " the downloaded ones go"
            )

            state = State(broken=state.broken, set_aside=state.set_aside)
            state.save(root)

        to_try = state.in_use if state.in_use else None

        if to_try is None or is_tried_here(state, to_try):
            clean_up(root, state)
            return None

    # (a while, as long as a trial run takes: not holding the lock)
    return _try_again(root, to_try, state.versions.get(to_try) or {}, trial)


def reset_to_bundled(root: Path | None = None) -> None:
    """Every yt-dlp downloaded goes, and the one installed with GridPlayer is
    used from the next start on: the way back from one that misbehaves. The
    one in use is not taken again unless asked for by hand.

    The one this session imports from stays until the next start, which
    deletes it.
    """

    root = root or root_dir()

    with _locked(root) as state:
        if state.in_use and state.in_use not in state.set_aside:
            state.set_aside.append(state.in_use)

        state.in_use = None
        state.previous = None
        state.resets += 1
        state.save(root)

        clean_up(root, state)


def clean_up(root: Path, state: State) -> None:
    """Every version but the one in use and the one before it goes, and
    half-made ones nobody is making any more. Never the one this session
    imports from. With the lock held (_locked), and the state read with
    it."""

    from gridplayer.utils.ytdlp.ytdlp_runtime import imported_from

    kept = {v for v in (state.in_use, state.previous) if v}
    in_this_session = imported_from()
    now = time.time()

    for entry in _entries(root):
        if not entry.is_dir():
            continue

        if in_this_session is not None and entry == in_this_session:
            continue

        if PART_SUFFIX in entry.name:
            if now - _modified(entry) > STALE_PART_SECONDS:
                shutil.rmtree(entry, ignore_errors=True)
            continue

        if entry.name not in kept and not is_in_use(entry):
            shutil.rmtree(entry, ignore_errors=True)

    if set(state.versions) - kept:
        state.versions = {k: v for k, v in state.versions.items() if k in kept}
        state.save(root)


def compile_folder(folder: Path) -> None:
    """Compiled once, as the Python running now would compile it on import:
    a frozen app never writes what it compiles, and would compile again
    every session.

    One worker only: a process pool in a frozen app starts the app itself
    for each worker.
    """

    compileall.compile_dir(str(folder), quiet=1, workers=1)


def _try_again(
    root: Path, version: str, record: dict, trial: Callable[[Path], TrialResult] | None
) -> str | None:
    """The one in use, tried under another GridPlayer or Python, tried
    under this one. One that can't be (asking for more than this one ships,
    or gone) is set aside, one failing its trial marked broken; one whose
    trial couldn't be run is left to the next start."""

    folder = root / version
    unusable = None
    failed = None

    try:
        check_requirements(
            record.get("requires_python") or "",
            tuple(record.get("requires_dist") or ()),
        )
    except NeedsGridPlayer as e:
        unusable = str(e)

    if unusable is None and not (folder / "yt_dlp" / "__init__.py").is_file():
        unusable = f"Not there: {folder}"

    try:
        if unusable is None:
            compile_folder(folder)
            tried = (trial or _run_trial)(folder)
            failed = None if tried.ok else tried.details
    except OSError as e:
        _log.warning(f"yt-dlp {version} couldn't be tried again: {e}")
        return None

    with _locked(root) as state:
        if state.in_use != version:
            # another GridPlayer, or an update, got there first
            clean_up(root, state)
            return None

        if unusable is not None or failed is not None:
            _log.info(
                f"yt-dlp {version} doesn't run with this GridPlayer:"
                f" {failed if unusable is None else unusable}"
            )

            if unusable is None:
                state.broken[version] = _here()
            state.in_use = None
        else:
            state.versions[version] = {**(state.versions.get(version) or {}), **_here()}

        state.save(root)
        clean_up(root, state)

    if state.in_use is None:
        return None

    _log.info(f"yt-dlp {version} tried again, runs with this GridPlayer")

    return version


def _run_trial(folder: Path) -> TrialResult:
    from gridplayer.utils.ytdlp.ytdlp_trial import run_trial

    return run_trial(folder)


def _current_version(
    state: State, bundled: str | None, downloaded: str | None, include_nightly: bool
) -> str | None:
    """The newest yt-dlp there is here: the one imported this session (not
    one put aside, which it may still run), the one downloaded, or the
    bundled one. Only stable ones, unless nightly ones are asked for."""

    from gridplayer.utils.ytdlp.ytdlp_runtime import loaded_version

    loaded = loaded_version()
    if loaded in state.set_aside:
        loaded = None

    known = [
        v
        for v in (bundled, loaded, downloaded)
        if v and (include_nightly or not is_pre_release(v))
    ]

    return _newest_of(known)


def _newest_of(versions: list[str]) -> str | None:
    """The newest of those that are versions at all."""

    keyed = [(key, v) for v in versions if (key := version_key(v)) is not None]

    return max(keyed, key=lambda pair: pair[0])[1] if keyed else None


def _back_to_stable(root: Path, bundled: str | None) -> Result:
    """Stable builds asked for while a nightly is in use, and none on PyPI
    newer than the stable one here: the stable one downloaded before the
    nightly, if it is still to be used, or else the bundled one, from the
    next start; the nightly kept as the one before."""

    stable = None

    with _locked(root) as state:
        if state.in_use and is_pre_release(state.in_use):
            stable = _stable_before(root, state, bundled)

            _log.info(
                f"Stable builds asked for: yt-dlp {stable or f'{bundled} (bundled)'}"
                f" after {state.in_use}"
            )

            state.previous, state.in_use = state.in_use, stable
            state.save(root)

    return Result(Outcome.UPDATED, stable or bundled or "")


def _stable_before(root: Path, state: State, bundled: str | None) -> str | None:
    """The one before, if a stable one there to be used: newer than the
    bundled one, tried here, not broken, whole."""

    before = state.previous

    if not before or is_pre_release(before):
        return None

    as_in_use = dataclasses.replace(state, in_use=before)

    return before if installed_folder(root, as_in_use, bundled) else None


def _newest_version(project: dict, include_nightly: bool) -> str | None:
    if not include_nightly:
        return (project.get("info") or {}).get("version") or None

    releases = project.get("releases") or {}

    return _newest_of([v for v, files in releases.items() if _has_wheel(files)])


def _has_wheel(files: list[dict] | None) -> bool:
    return any(
        f.get("packagetype") == "bdist_wheel" and not f.get("yanked")
        for f in files or ()
    )


def _wheel_of(details: dict, project: str, version: str) -> Wheel:
    for file in details.get("urls") or ():
        if file.get("packagetype") != "bdist_wheel" or file.get("yanked"):
            continue

        sha256 = (file.get("digests") or {}).get("sha256")
        url = file.get("url")

        if sha256 and url:
            return Wheel(url, sha256.lower(), int(file.get("size") or 0))

    raise LookupError(f"No wheel of {project} {version}")


def _pinned_version(specifier: str) -> str | None:
    clause = specifier.strip()

    if clause.startswith("==") and "," not in clause and "*" not in clause:
        return clause[2:].strip() or None

    return None


def _bundled_requirement_names(path: list[str]) -> set[str]:
    try:
        lines = _distribution(PROJECT, path).requires or []
    except (LookupError, AttributeError):
        return set()

    names = set()

    for line in lines:
        requirement = parse_requirement(line)

        if requirement is not None and applies(requirement, EXTRAS):
            names.add(requirement.name)

    return names


def _installed_version(project: str, path: list[str] | None = None) -> str | None:
    try:
        return _distribution(project, path or _bundled_path()).version
    except LookupError:
        return None


def _bundled_path() -> list[str]:
    """sys.path without the downloaded yt-dlp's folder: where the packages
    installed with GridPlayer are, whatever this session put first."""

    from gridplayer.utils.ytdlp.ytdlp_runtime import imported_from

    downloaded = imported_from()

    if downloaded is None:
        return list(sys.path)

    downloaded = downloaded.resolve()

    return [p for p in sys.path if Path(p or ".").resolve() != downloaded]


def _distribution(project: str, path: list[str]) -> metadata.Distribution:
    """A package found on path. Raises LookupError for one that isn't
    there."""

    for distribution in metadata.distributions(name=project, path=path):
        return distribution

    raise LookupError(project)


def _pypi_url() -> str:
    return (os.environ.get(ENV_PYPI_URL) or PYPI_URL).rstrip("/")


def _fetch_json(url: str) -> dict:
    answer = json.loads(_fetch(url, MAX_ANSWER_BYTES))

    if not isinstance(answer, dict):
        raise TypeError(f"Not a project: {url}")

    return answer


def _download(wheel: Wheel) -> bytes:
    data = _fetch(wheel.url, MAX_WHEEL_BYTES)

    if wheel.size and len(data) != wheel.size:
        raise IntegrityError(f"{wheel.url}: {len(data)} bytes, not {wheel.size}")

    if hashlib.sha256(data).hexdigest() != wheel.sha256:
        raise IntegrityError(f"{wheel.url}: not the SHA-256 PyPI gives")

    return data


def _fetch(url: str, limit: int) -> bytes:
    # not at the top: pulling in any part of streamlink imports all of it
    from gridplayer.utils.net.network import (
        HTTPStatusError,
        fetch_capped,
        thread_session,
    )

    # certificates checked whatever the network settings say: what comes
    # from here is code to run, and the SHA-256 it is checked against
    # comes the same way
    status, data = fetch_capped(thread_session(), url, limit, verify=True)

    if status != HTTPStatus.OK:
        raise HTTPStatusError(status)

    return data


def _unpack(data: bytes, folder: Path) -> None:
    import io

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for name in archive.namelist():
            target = (folder / name).resolve()

            if not target.is_relative_to(folder.resolve()):
                raise IntegrityError(f"A wheel's file outside it: {name}")

        archive.extractall(folder)


def _take(part: Path, final: Path) -> None:
    """The folder made and tried becomes the version's, with the lock held.
    One there already, left half deleted by a clean-up a scanner got in the
    way of, goes; unless this session imports from it: tried before, it is
    whole, and stays; as one another GridPlayer imports from."""

    from gridplayer.utils.ytdlp.ytdlp_runtime import imported_from

    if final.exists():
        if final == imported_from() or is_in_use(final):
            shutil.rmtree(part, ignore_errors=True)
            return

        # (named as a half-made one, for a clean-up to finish if this can't)
        old = final.with_name(f"{final.name}{PART_SUFFIX}{uuid.uuid4().hex[:8]}")
        _rename_when_let(final, old)
        shutil.rmtree(old, ignore_errors=True)

    _rename_when_let(part, final)


def hold_in_use(folder: Path) -> HeldFile:
    """Said of a version's folder for as long as this GridPlayer runs: it
    imports from it. The marker returned is to be kept; with the process
    ended, it no longer holds."""

    # (a GridPlayer ends without letting go: those of ended ones, cleared
    # here, as nothing else clears a folder in use)
    is_in_use(folder)

    # named by no process id: the Flatpak's sandbox gives every run the same
    marker = HeldFile(folder / IN_USE_LOCK.format(id=uuid.uuid4().hex))
    # another GridPlayer looks whether one is held by holding it for a moment, and
    # takes it away: ours can be caught before it is held
    marker.hold(MARKER_WAIT_S)

    return marker


def is_in_use(folder: Path) -> bool:
    """A GridPlayer running, this one or another, imports from it. Markers
    of ones that have ended go, every one."""

    # all of them looked at, not only up to the first one held
    held = [is_held_elsewhere(path) for path in folder.glob(IN_USE_LOCKS)]
    return any(held)


@contextmanager
def _locked(root: Path) -> Generator[State]:
    """The state as it is now, while nothing else changes it or the folders:
    another thread, or another GridPlayer. Raises Busy if another holds it
    too long."""

    root.mkdir(parents=True, exist_ok=True)

    # (held by one open file at a time: another thread's waits too)
    lock = HeldFile(root / LOCK_FILE)

    if not lock.hold(LOCK_WAIT_S):
        raise Busy("Another GridPlayer is changing the yt-dlp downloaded")

    try:
        yield State.load(root)
    finally:
        lock.let_go()


def _rename_when_let(source: Path, target: Path) -> None:
    """Windows refuses to rename a folder while anything in it is open, and
    a virus scanner or the indexer opens files just made: tried again for a
    few seconds."""

    for _ in range(RENAME_TRIES - 1):
        try:
            source.rename(target)
        except PermissionError:
            time.sleep(RENAME_WAIT_S)
        else:
            return

    source.rename(target)


def _entries(root: Path) -> list[Path]:
    try:
        return list(root.iterdir())
    except OSError:
        return []


def _modified(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def _text_or_none(value: object) -> str | None:
    return value if isinstance(value, str) and value else None
