import hashlib
import io
import json
import os
import socket
import sys
import threading
import time
import zipfile
from http import HTTPStatus
from pathlib import Path
from types import SimpleNamespace

import pytest

from gridplayer.utils.held_file import HeldFile
from gridplayer.utils.net.network import HTTPStatusError
from gridplayer.utils.ytdlp import ytdlp_update as u
from gridplayer.utils.ytdlp.ytdlp_update import Outcome, State, TrialResult
from gridplayer.version import __version__

PYPI = "https://pypi.test/pypi"
FILES = "https://files.test"

BUNDLED = "2026.11.23"

DEFAULT_REQUIRES = (
    "requests<3,>=2.32.2; extra == 'default'",
    "certifi>=2020.1; extra == 'default'",
    "yt-dlp-ejs==0.9.0; extra == 'default'",
    "requests==1.0.0; extra == 'pin'",
    "brotlicffi; implementation_name != 'cpython' and extra == 'default'",
)


def make_wheel(files: dict[str, str]) -> bytes:
    buffer = io.BytesIO()

    with zipfile.ZipFile(buffer, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)

    return buffer.getvalue()


def ytdlp_wheel(version: str) -> bytes:
    return make_wheel(
        {
            "yt_dlp/__init__.py": "",
            "yt_dlp/version.py": f"__version__ = {version!r}\n",
            f"yt_dlp-{version}.dist-info/METADATA": f"Name: yt-dlp\nVersion: {version}\n",
        }
    )


def ejs_wheel(version: str) -> bytes:
    return make_wheel({"yt_dlp_ejs/__init__.py": f"version = {version!r}\n"})


class FakePyPI:
    def __init__(self):
        self.answers: dict[str, tuple[int, bytes]] = {}
        self.asked: list[str] = []
        self.stable: str | None = None
        self.releases: dict[str, list] = {}
        self.details: dict[str, dict] = {}

    def fetch(self, url, limit):
        self.asked.append(url)

        if url == f"{PYPI}/yt-dlp/json":
            # as PyPI's: about the newest stable release, every one listed
            stable = self.details.get(self.stable) or {}
            project = {
                "info": {"version": self.stable, **(stable.get("info") or {})},
                "urls": stable.get("urls") or [],
                "releases": self.releases,
            }
            return json.dumps(project).encode()

        status, data = self.answers.get(url, (HTTPStatus.NOT_FOUND, b""))

        if status != HTTPStatus.OK:
            raise HTTPStatusError(status)

        return data

    def publish(
        self,
        project,
        version,
        wheel: bytes,
        requires_dist=(),
        requires_python=">=3.11",
        sha256=None,
        is_stable=True,
    ):
        wheel_url = f"{FILES}/{project}-{version}.whl"
        file = {
            "packagetype": "bdist_wheel",
            "url": wheel_url,
            "digests": {"sha256": sha256 or hashlib.sha256(wheel).hexdigest()},
            "size": len(wheel),
            "yanked": False,
        }

        details = {
            "info": {
                "requires_python": requires_python,
                "requires_dist": list(requires_dist),
            },
            "urls": [file],
        }

        self.answers[f"{PYPI}/{project}/{version}/json"] = (
            HTTPStatus.OK,
            json.dumps(details).encode(),
        )
        self.answers[wheel_url] = (HTTPStatus.OK, wheel)

        if project == "yt-dlp":
            self.releases[version] = [file]
            self.details[version] = details

            if is_stable:
                self.stable = version

    def publish_ytdlp(self, version, requires_dist=DEFAULT_REQUIRES, **kwargs):
        self.publish("yt-dlp", version, ytdlp_wheel(version), requires_dist, **kwargs)


class Trials:
    def __init__(self, ok=True, details=""):
        self.ok = ok
        self.details = details
        self.folders = []

    def __call__(self, folder):
        self.folders.append(folder)
        assert (folder / "yt_dlp" / "__init__.py").is_file()

        return TrialResult(ok=self.ok, details=self.details)


# a Qt lock file (QLockFile) left by a run killed, named by the process id of
# the run going now, as in the Flatpak, where every run has the same
QT_LOCK_LEFT = f"{os.getpid()}\n{Path(sys.executable).resolve().name}\n{socket.gethostname()}\n\n\n"


@pytest.fixture
def pypi(monkeypatch):
    fake = FakePyPI()
    fake.publish("yt-dlp-ejs", "0.9.0", ejs_wheel("0.9.0"))

    monkeypatch.setenv(u.ENV_PYPI_URL, PYPI)
    monkeypatch.setattr(u, "_fetch", fake.fetch)
    monkeypatch.setattr(u, "bundled_version", lambda: BUNDLED)

    return fake


@pytest.fixture
def root(tmp_path):
    return tmp_path / "yt-dlp"


def _state(root):
    return State.load(root)


class TestUpdate:
    @pytest.fixture
    def newest_taken(self, pypi, root):
        """The newest stable one taken: the trials made of it, and the result."""

        pypi.publish_ytdlp("2026.12.6")
        trials = Trials()

        return trials, u.update(include_nightly=False, trial=trials, root=root)

    def test_takes_the_newest_stable(self, newest_taken):
        _trials, result = newest_taken

        assert result.outcome is Outcome.UPDATED
        assert result.version == "2026.12.6"

    def test_its_folder_has_what_it_needs_compiled(self, newest_taken, root):
        folder = root / "2026.12.6"

        assert (folder / "yt_dlp" / "version.py").is_file()
        assert (folder / "yt_dlp_ejs" / "__init__.py").is_file()
        # compiled once, as a frozen app never writes what it compiles
        assert list((folder / "yt_dlp").glob("__pycache__/*.pyc"))

    def test_the_one_taken_is_noted_as_in_use_and_tried_here(self, newest_taken, root):
        state = _state(root)

        assert state.in_use == "2026.12.6"
        assert state.versions["2026.12.6"]["gridplayer"] == __version__
        assert u.is_tried_here(state, "2026.12.6")

    def test_it_is_tried_before_it_is_taken_in_a_folder_of_its_own(self, newest_taken):
        trials, _result = newest_taken

        assert len(trials.folders) == 1
        assert u.PART_SUFFIX in trials.folders[0].name
        assert not trials.folders[0].exists()

    def test_up_to_date(self, pypi, root):
        pypi.publish_ytdlp(BUNDLED)

        result = u.update(include_nightly=False, trial=Trials(), root=root)

        assert result.outcome is Outcome.UP_TO_DATE
        assert result.version == BUNDLED
        assert not any(url.startswith(FILES) for url in pypi.asked)

    def test_with_the_newest_downloaded_it_is_up_to_date(self, pypi, root):
        pypi.publish_ytdlp("2026.12.6")
        u.update(include_nightly=False, trial=Trials(), root=root)

        result = u.update(include_nightly=False, trial=Trials(), root=root)

        assert result.outcome is Outcome.UP_TO_DATE
        assert result.version == "2026.12.6"

    def test_nightly_only_when_asked_for(self, pypi, root):
        pypi.publish_ytdlp("2026.12.6")
        pypi.publish_ytdlp("2026.12.10.232943.dev0", is_stable=False)

        assert (
            u.update(include_nightly=False, trial=Trials(), root=root).version
            == "2026.12.6"
        )
        assert (
            u.update(include_nightly=True, trial=Trials(), root=root).version
            == "2026.12.10.232943.dev0"
        )

        state = _state(root)
        assert state.in_use == "2026.12.10.232943.dev0"
        assert state.previous == "2026.12.6"

    def test_a_newer_package_than_shipped(self, pypi, root):
        pypi.publish_ytdlp("2026.12.6", ("requests>=99; extra == 'default'",))

        result = u.update(include_nightly=False, trial=Trials(), root=root)

        assert result.outcome is Outcome.NEEDS_GRIDPLAYER
        assert "requests" in result.details
        assert not root.exists() or not _state(root).in_use

    def test_a_package_not_shipped(self, pypi, root):
        pypi.publish_ytdlp("2026.12.6", ("newthing>=1; extra == 'default'",))

        result = u.update(include_nightly=False, trial=Trials(), root=root)

        assert result.outcome is Outcome.NEEDS_GRIDPLAYER

    def test_a_package_of_an_extra_not_installed_is_no_matter(self, pypi, root):
        pypi.publish_ytdlp(
            "2026.12.6",
            ("newthing>=1; extra == 'secretstorage'", "requests==0.1; extra == 'pin'"),
        )

        result = u.update(include_nightly=False, trial=Trials(), root=root)

        assert result.outcome is Outcome.UPDATED
        # it names no yt-dlp-ejs: none is fetched, the bundled one stays
        assert not (root / "2026.12.6" / "yt_dlp_ejs").exists()

    def test_a_newer_python(self, pypi, root):
        pypi.publish_ytdlp("2026.12.6", requires_python=">=3.99")

        result = u.update(include_nightly=False, trial=Trials(), root=root)

        assert result.outcome is Outcome.NEEDS_GRIDPLAYER

    def test_a_download_not_as_pypi_says(self, pypi, root):
        pypi.publish_ytdlp("2026.12.6", sha256="0" * 64)

        with pytest.raises(u.IntegrityError):
            u.update(include_nightly=False, trial=Trials(), root=root)

        assert [p.name for p in root.iterdir()] == []

    def test_failing_its_trial(self, pypi, root):
        pypi.publish_ytdlp("2026.12.6")

        result = u.update(
            include_nightly=False, trial=Trials(ok=False, details="No"), root=root
        )

        assert result.outcome is Outcome.FAILED_TRIAL
        assert result.details == "No"
        assert _state(root).in_use is None
        assert list(_state(root).broken) == ["2026.12.6"]
        assert not (root / "2026.12.6").exists()

        # never tried again
        trials = Trials()
        again = u.update(include_nightly=False, trial=trials, root=root)

        assert again.outcome is Outcome.FAILED_TRIAL
        assert trials.folders == []

    def test_failed_tried_again_under_another_gridplayer(self, pypi, root, monkeypatch):
        pypi.publish_ytdlp("2026.12.6")
        u.update(include_nightly=False, trial=Trials(ok=False), root=root)

        monkeypatch.setattr(u, "__version__", "99.0.0")
        result = u.update(include_nightly=False, trial=Trials(), root=root)

        assert result.outcome is Outcome.UPDATED
        assert _state(root).in_use == "2026.12.6"
        assert _state(root).broken == {}

    def test_failed_as_kept_before_tried_again(self, pypi, root):
        """A list of versions, what was kept before what they failed under."""

        (root / "state.json").parent.mkdir(parents=True, exist_ok=True)
        (root / "state.json").write_text('{"broken": ["2026.12.6"]}')
        pypi.publish_ytdlp("2026.12.6")

        result = u.update(include_nightly=False, trial=Trials(), root=root)

        assert result.outcome is Outcome.UPDATED

    @pytest.mark.parametrize("error", [TimeoutError("slow"), OSError("not started")])
    def test_a_trial_that_could_not_run_is_no_failure(self, pypi, root, error):
        pypi.publish_ytdlp("2026.12.6")

        def trial(folder):
            raise error

        with pytest.raises(type(error)):
            u.update(include_nightly=False, trial=trial, root=root)

        assert _state(root).broken == {}
        assert [p.name for p in root.iterdir() if p.is_dir()] == []

        result = u.update(include_nightly=False, trial=Trials(), root=root)

        assert result.outcome is Outcome.UPDATED

    def test_not_taken_once_reset_meanwhile(self, pypi, root):
        """Reset to Bundled pressed while an update on its own fetches and
        tries one: what it fetched goes."""

        pypi.publish_ytdlp("2026.12.6")

        def trial(folder):
            u.reset_to_bundled(root)
            return u.TrialResult(ok=True)

        result = u.update(include_nightly=False, trial=trial, root=root)

        assert result.outcome is Outcome.UP_TO_DATE
        assert _state(root).in_use is None
        assert [p.name for p in root.iterdir() if p.is_dir()] == []

        # and by hand afterwards, taken
        again = u.update(include_nightly=False, trial=Trials(), root=root)

        assert again.outcome is Outcome.UPDATED

    def test_a_newer_certifi_asked_for_is_no_matter(self, pypi, root):
        """yt-dlp asks for certifi as new as itself; GridPlayer's is as new as
        its own release."""

        pypi.publish_ytdlp(
            "2026.12.6",
            requires_dist=[*DEFAULT_REQUIRES, "certifi>=2099.1.1; extra == 'default'"],
        )

        result = u.update(include_nightly=False, trial=Trials(), root=root)

        assert result.outcome is Outcome.UPDATED

    def test_certificates_checked_whatever_the_settings(self, monkeypatch):
        from gridplayer.utils.net import network

        asked = []

        def fetch(session, url, limit, **kwargs):
            asked.append(kwargs)
            return HTTPStatus.OK, b"{}"

        monkeypatch.setattr(network, "fetch_capped", fetch)
        monkeypatch.setattr(network, "thread_session", lambda: None)

        u._fetch_json("https://pypi.example/yt-dlp/json")

        assert asked == [{"verify": True}]

    def test_network_failure_raises(self, pypi, root, monkeypatch):
        def offline(url, limit):
            raise ConnectionError("offline")

        monkeypatch.setattr(u, "_fetch", offline)

        with pytest.raises(ConnectionError):
            u.update(include_nightly=False, trial=Trials(), root=root)

    def test_a_wheel_reaching_out_of_its_folder(self, pypi, root):
        bad = make_wheel({"yt_dlp/__init__.py": "", "../outside.py": ""})
        pypi.publish("yt-dlp", "2026.12.6", bad, DEFAULT_REQUIRES)

        with pytest.raises(u.IntegrityError):
            u.update(include_nightly=False, trial=Trials(), root=root)

        assert not (root.parent / "outside.py").exists()


class TestInstalledFolder:
    def _installed(self, pypi, root, version="2026.12.6"):
        pypi.publish_ytdlp(version)
        u.update(include_nightly=False, trial=Trials(), root=root)

        return root / version

    def test_used_when_newer_and_tried_here(self, pypi, root):
        folder = self._installed(pypi, root)

        assert u.installed_folder(root, _state(root), BUNDLED) == folder

    def test_not_when_the_bundled_one_is_as_new(self, pypi, root):
        self._installed(pypi, root)

        assert u.installed_folder(root, _state(root), "2026.12.6") is None
        assert u.installed_folder(root, _state(root), "2026.12.20") is None

    def test_not_when_tried_under_another_gridplayer(self, pypi, root):
        self._installed(pypi, root)

        state = _state(root)
        state.versions["2026.12.6"]["gridplayer"] = "0.0.1"

        assert u.installed_folder(root, state, BUNDLED) is None

    def test_not_once_put_aside(self, pypi, root):
        self._installed(pypi, root)
        u.reset_to_bundled(root)

        assert u.installed_folder(root, _state(root), BUNDLED) is None
        assert _state(root).set_aside == ["2026.12.6"]
        assert _state(root).broken == {}

    def test_put_aside_not_taken_again_by_itself(self, pypi, root):
        self._installed(pypi, root)
        u.reset_to_bundled(root)

        result = u.update(include_nightly=False, trial=Trials(), root=root)

        assert result.outcome is Outcome.UP_TO_DATE
        assert _state(root).in_use is None

    def test_put_aside_while_running_it(self, pypi, root, monkeypatch):
        """This session still imports the nightly put aside, which yt-dlp
        names without PyPI's .dev0: Update Now takes it again all the same."""

        nightly = "2026.12.10.232943.dev0"
        pypi.publish_ytdlp(nightly, is_stable=False)
        u.update(include_nightly=True, trial=Trials(), root=root)
        u.reset_to_bundled(root)

        running = type(sys)("yt_dlp.version")
        running.__version__ = "2026.12.10.232943"
        monkeypatch.setitem(sys.modules, "yt_dlp.version", running)

        result = u.update(include_nightly=True, trial=Trials(), root=root, by_hand=True)

        assert result.outcome is Outcome.UPDATED
        assert _state(root).in_use == nightly

    def test_put_aside_taken_again_by_hand(self, pypi, root):
        self._installed(pypi, root)
        u.reset_to_bundled(root)

        result = u.update(
            include_nightly=False, trial=Trials(), root=root, by_hand=True
        )

        assert result.outcome is Outcome.UPDATED
        assert _state(root).in_use == "2026.12.6"
        assert _state(root).set_aside == []

    def test_nothing_downloaded(self, root):
        assert u.installed_folder(root, State(), BUNDLED) is None


class TestHousekeeping:
    def _installed(self, pypi, root, version="2026.12.6"):
        pypi.publish_ytdlp(version)
        u.update(include_nightly=False, trial=Trials(), root=root)

    def test_a_gridplayer_bringing_one_as_new(self, pypi, root, monkeypatch):
        self._installed(pypi, root)
        monkeypatch.setattr(u, "bundled_version", lambda: "2026.12.6")

        assert u.housekeeping(trial=Trials(), root=root) is None

        assert _state(root).in_use is None
        assert not (root / "2026.12.6").exists()

    def test_another_gridplayer_tries_it_again(self, pypi, root):
        self._installed(pypi, root)

        state = _state(root)
        state.versions["2026.12.6"]["gridplayer"] = "0.0.1"
        state.save(root)

        trials = Trials()

        assert u.housekeeping(trial=trials, root=root) == "2026.12.6"
        assert trials.folders == [root / "2026.12.6"]
        assert u.is_tried_here(_state(root), "2026.12.6")

    def test_another_gridplayer_it_fails_with(self, pypi, root):
        self._installed(pypi, root)

        state = _state(root)
        state.versions["2026.12.6"]["python"] = "3.0"
        state.save(root)

        assert u.housekeeping(trial=Trials(ok=False), root=root) is None

        assert _state(root).in_use is None
        assert "2026.12.6" in _state(root).broken
        assert not (root / "2026.12.6").exists()

    def test_another_gridplayer_shipping_too_old_a_package(self, pypi, root):
        self._installed(pypi, root)

        state = _state(root)
        state.versions["2026.12.6"]["gridplayer"] = "0.0.1"
        state.versions["2026.12.6"]["requires_dist"] = [
            "requests>=99; extra == 'default'"
        ]
        state.save(root)

        trials = Trials()

        assert u.housekeeping(trial=trials, root=root) is None
        assert trials.folders == []
        assert _state(root).in_use is None
        # not broken: fine with a GridPlayer shipping a newer one
        assert _state(root).broken == {}

    def test_a_trial_that_could_not_run_left_to_the_next_start(self, pypi, root):
        self._installed(pypi, root)

        state = _state(root)
        state.versions["2026.12.6"]["gridplayer"] = "0.0.1"
        state.save(root)

        def trial(folder):
            raise TimeoutError("slow")

        assert u.housekeeping(trial=trial, root=root) is None

        assert _state(root).in_use == "2026.12.6"
        assert _state(root).broken == {}
        assert (root / "2026.12.6").is_dir()
        assert u.installed_folder(root, _state(root), BUNDLED) is None

        assert u.housekeeping(trial=Trials(), root=root) == "2026.12.6"

    def test_an_update_while_trying_it_again(self, pypi, root):
        """Update Now pressed while a start tries the one in use again: the
        one it took is kept."""

        self._installed(pypi, root)

        state = _state(root)
        state.versions["2026.12.6"]["gridplayer"] = "0.0.1"
        state.save(root)

        pypi.publish_ytdlp("2026.12.8")

        def trial(folder):
            u.update(include_nightly=False, trial=Trials(), root=root)
            return u.TrialResult(ok=True)

        assert u.housekeeping(trial=trial, root=root) is None

        assert _state(root).in_use == "2026.12.8"
        assert (root / "2026.12.8" / "yt_dlp" / "__init__.py").is_file()
        assert u.installed_folder(root, _state(root), BUNDLED) == root / "2026.12.8"

    def test_nothing_downloaded(self, root):
        assert u.housekeeping(trial=Trials(), root=root) is None


class TestCleanUp:
    def test_keeps_the_one_in_use_and_the_one_before(self, root):
        for name in ("2026.11.1", "2026.12.1", "2026.12.6"):
            (root / name / "yt_dlp").mkdir(parents=True)

        state = State(in_use="2026.12.6", previous="2026.12.1")
        state.versions = {v: {} for v in ("2026.11.1", "2026.12.1", "2026.12.6")}

        u.clean_up(root, state)

        assert sorted(p.name for p in root.iterdir() if p.is_dir()) == [
            "2026.12.1",
            "2026.12.6",
        ]
        assert set(_state(root).versions) == {"2026.12.1", "2026.12.6"}

    def test_half_made_ones_once_nobody_makes_them(self, root):
        stale = root / f"2026.12.6{u.PART_SUFFIX}aaaa"
        fresh = root / f"2026.12.6{u.PART_SUFFIX}bbbb"
        stale.mkdir(parents=True)
        fresh.mkdir()

        old = time.time() - u.STALE_PART_SECONDS - 60
        os.utime(stale, (old, old))

        u.clean_up(root, State())

        assert not stale.exists()
        assert fresh.exists()

    def test_never_the_one_this_session_imports_from(self, root, monkeypatch):
        folder = root / "2026.12.1"
        (folder / "yt_dlp").mkdir(parents=True)

        from gridplayer.utils.ytdlp import ytdlp_runtime

        monkeypatch.setattr(ytdlp_runtime, "_inserted", folder)

        u.clean_up(root, State(in_use="2026.12.6"))

        assert folder.exists()


class TestInUseElsewhere:
    """Another GridPlayer imports from a version's folder."""

    def _held(self, folder):
        folder.mkdir(parents=True, exist_ok=True)
        marker = HeldFile(folder / "in_use.1.lock")
        assert marker.try_hold()

        return marker

    def test_one_in_use_is_not_cleaned_up_until_let_go(self, root):
        lock = self._held(root / "2026.12.1")

        u.clean_up(root, State(in_use="2026.12.6"))

        assert (root / "2026.12.1").is_dir()

        lock.let_go()
        u.clean_up(root, State(in_use="2026.12.6"))

        assert not (root / "2026.12.1").exists()

    def test_one_in_use_is_not_replaced(self, tmp_path):
        final = tmp_path / "2026.12.6"
        lock = self._held(final)
        (final / "running").touch()

        ours = tmp_path / "2026.12.6.part-1"
        (ours / "yt_dlp").mkdir(parents=True)

        try:
            u._take(ours, final)
        finally:
            lock.let_go()

        assert (final / "running").exists()
        assert not ours.exists()

    def test_a_marker_of_one_ended_is_no_matter(self, root):
        """Left by a GridPlayer that ended without letting go."""

        import subprocess

        folder = root / "2026.12.1"
        folder.mkdir(parents=True)
        code = (
            "import os, sys, pathlib;"
            "from gridplayer.utils.ytdlp.ytdlp_update import hold_in_use;"
            "held = hold_in_use(pathlib.Path(sys.argv[1]));"
            "os._exit(0)"
        )
        subprocess.run([sys.executable, "-c", code, str(folder)], check=True)

        assert list(folder.glob(u.IN_USE_LOCKS))
        assert not u.is_in_use(folder)
        assert not list(folder.glob(u.IN_USE_LOCKS))

    def test_one_named_by_a_process_running_is_no_matter(self, root):
        """In the Flatpak every run has the same process id: one killed left
        the marker of the run going now, as a Qt lock file named it."""

        folder = root / "2026.12.1"
        folder.mkdir(parents=True)
        (folder / f"in_use.{os.getpid()}.lock").write_text(
            QT_LOCK_LEFT, encoding="utf-8"
        )

        assert not u.is_in_use(folder)

        u.clean_up(root, State(in_use="2026.12.6"))

        assert not folder.exists()

    def test_ones_of_ended_gridplayers_cleared_by_the_next(self, root):
        """The folder in use is never cleaned up: the next start clears what
        ended ones left, keeping its own and the running ones'."""

        import subprocess

        folder = root / "2026.12.6"
        folder.mkdir(parents=True)
        code = (
            "import os, sys, pathlib;"
            "from gridplayer.utils.ytdlp.ytdlp_update import hold_in_use;"
            "held = hold_in_use(pathlib.Path(sys.argv[1]));"
            "os._exit(0)"
        )
        for _ in range(2):
            subprocess.run([sys.executable, "-c", code, str(folder)], check=True)
        running = self._held(folder)

        ours = u.hold_in_use(folder)

        try:
            names = sorted(p.name for p in folder.glob(u.IN_USE_LOCKS))
            assert names == sorted(["in_use.1.lock", ours.path.name])
        finally:
            ours.let_go()
            running.let_go()

    def test_marked_though_another_looks_as_it_is_made(self, root, monkeypatch):
        """Held by the other for that moment, and then taken away."""

        folder = root / "2026.12.6"
        folder.mkdir(parents=True)
        monkeypatch.setattr(u, "is_in_use", lambda _folder: False)
        monkeypatch.setattr(u.uuid, "uuid4", lambda: SimpleNamespace(hex="ours"))
        looking = HeldFile(folder / u.IN_USE_LOCK.format(id="ours"))
        assert looking.try_hold()
        look_away = threading.Timer(0.05, looking.let_go, kwargs={"remove": True})
        look_away.start()

        ours = u.hold_in_use(folder)
        look_away.join()

        assert ours.is_held
        assert ours.path.exists()
        ours.let_go()


class TestTake:
    def test_the_one_tried_replaces_one_there(self, tmp_path):
        """As one a clean-up left half deleted."""

        final = tmp_path / "2026.12.6"
        (final / "yt_dlp").mkdir(parents=True)
        (final / "left").touch()

        ours = tmp_path / "2026.12.6.part-1"
        (ours / "yt_dlp").mkdir(parents=True)
        (ours / "tried").touch()

        u._take(ours, final)

        assert (final / "tried").exists()
        assert not (final / "left").exists()
        assert [p.name for p in tmp_path.iterdir()] == ["2026.12.6"]

    def test_the_one_this_session_imports_from_is_not_replaced(
        self, tmp_path, monkeypatch
    ):
        from gridplayer.utils.ytdlp import ytdlp_runtime

        final = tmp_path / "2026.12.6"
        (final / "yt_dlp").mkdir(parents=True)
        (final / "running").touch()
        monkeypatch.setattr(ytdlp_runtime, "_inserted", final)

        ours = tmp_path / "2026.12.6.part-1"
        (ours / "yt_dlp").mkdir(parents=True)

        u._take(ours, final)

        assert (final / "running").exists()
        assert not ours.exists()

    def test_waits_while_a_file_in_it_is_open(self, tmp_path, monkeypatch):
        """As Windows refuses while a scanner looks at what was just made."""

        ours = tmp_path / "2026.12.6.part-1"
        (ours / "yt_dlp").mkdir(parents=True)
        final = tmp_path / "2026.12.6"

        rename = Path.rename
        refusals = [PermissionError(13, "Access is denied")] * 3

        def held(self, target):
            if refusals:
                raise refusals.pop()
            return rename(self, target)

        monkeypatch.setattr(Path, "rename", held)
        monkeypatch.setattr(u, "RENAME_WAIT_S", 0)

        u._take(ours, final)

        assert (final / "yt_dlp").is_dir()
        assert not ours.exists()

    def test_gives_up_in_the_end(self, tmp_path, monkeypatch):
        ours = tmp_path / "2026.12.6.part-1"
        ours.mkdir()

        def held(self, target):
            raise PermissionError(13, "Access is denied")

        monkeypatch.setattr(Path, "rename", held)
        monkeypatch.setattr(u, "RENAME_WAIT_S", 0)

        with pytest.raises(PermissionError):
            u._take(ours, tmp_path / "2026.12.6")


class TestLock:
    def test_waits_for_another_gridplayer(self, pypi, root, monkeypatch):
        root.mkdir(parents=True, exist_ok=True)
        theirs = HeldFile(root / u.LOCK_FILE)
        assert theirs.try_hold()
        monkeypatch.setattr(u, "LOCK_WAIT_S", 0.05)

        try:
            with pytest.raises(u.Busy):
                u.reset_to_bundled(root)
        finally:
            theirs.let_go()

        u.reset_to_bundled(root)

    def test_one_left_by_a_run_killed_holds_nothing(self, pypi, root, monkeypatch):
        """Named by the process id of the run going now, as in the Flatpak,
        where every run has the same."""

        root.mkdir(parents=True, exist_ok=True)
        (root / u.LOCK_FILE).write_text(QT_LOCK_LEFT, encoding="utf-8")
        monkeypatch.setattr(u, "LOCK_WAIT_S", 0.05)

        u.reset_to_bundled(root)

        assert State.load(root).resets == 1


class TestState:
    def test_a_broken_file_is_an_empty_state(self, root):
        root.mkdir()
        (root / u.STATE_FILE).write_text("{not json", encoding="utf-8")

        assert State.load(root) == State()

    def test_round_trip(self, root):
        state = State(
            in_use="2026.12.6",
            previous="2026.12.1",
            broken={"x": {"gridplayer": "1", "python": "3.13"}},
        )
        state.versions = {"2026.12.6": {"gridplayer": "1"}}
        state.save(root)

        assert State.load(root) == state


PACKAGES = ("IS_PYINSTALLER", "IS_APPIMAGE", "IS_FLATPAK", "IS_SNAP")


class TestWhereItUpdates:
    @pytest.mark.parametrize("package", [None, *PACKAGES])
    def test_everywhere(self, monkeypatch, package):
        """From source too: a pipx or uv tool install as much as a package."""

        monkeypatch.delenv(u.ENV_UPDATE, raising=False)

        for name in PACKAGES:
            monkeypatch.setattr(u.env, name, name == package)

        assert u.is_update_possible()
        assert u.is_own_package() is (package is not None)

    def test_not_where_a_distribution_turned_it_off(self, monkeypatch):
        monkeypatch.delenv(u.ENV_UPDATE, raising=False)
        monkeypatch.setattr(u, "UPDATES_ALLOWED", False)

        assert not u.is_update_possible()

    def test_turned_off_or_on(self, monkeypatch):
        monkeypatch.setenv(u.ENV_UPDATE, "0")

        assert not u.is_update_possible()

        monkeypatch.setattr(u, "UPDATES_ALLOWED", False)
        monkeypatch.setenv(u.ENV_UPDATE, "1")

        assert u.is_update_possible()


def test_bundled_version_is_the_installed_one():
    from yt_dlp.version import __version__ as installed

    assert u.version_key(u.bundled_version()) == u.version_key(installed)


class TestShown:
    @pytest.fixture(autouse=True)
    def _nothing_loaded(self, monkeypatch):
        from gridplayer.utils.ytdlp import ytdlp_runtime

        monkeypatch.setattr(ytdlp_runtime, "loaded_version", lambda: None)
        monkeypatch.setenv(u.ENV_UPDATE, "1")
        monkeypatch.delenv(u.ENV_BUNDLED, raising=False)

    def test_the_bundled_one(self, pypi, root):
        assert u.which_in_use() == u.InUse(BUNDLED, False, BUNDLED)

    def test_the_one_downloaded(self, pypi, root):
        pypi.publish_ytdlp("2026.12.6")
        u.update(include_nightly=False, trial=Trials(), root=root)

        in_use = u.which_in_use()

        assert (in_use.version, in_use.is_downloaded) == ("2026.12.6", True)
        assert in_use.bundled == BUNDLED
        assert in_use.after_restart is None
        assert in_use.has_downloads

    def test_the_bundled_one_once_reset(self, pypi, root):
        pypi.publish_ytdlp("2026.12.6")
        u.update(include_nightly=False, trial=Trials(), root=root)

        u.reset_to_bundled(root)

        in_use = u.which_in_use()

        assert not in_use.is_downloaded
        assert not in_use.has_downloads

    def test_the_one_loaded_first(self, monkeypatch):
        from gridplayer.utils.ytdlp import ytdlp_runtime

        monkeypatch.setattr(ytdlp_runtime, "loaded_version", lambda: "x")
        monkeypatch.setattr(ytdlp_runtime, "is_from_download", lambda: True)

        in_use = u.which_in_use()

        assert (in_use.version, in_use.is_downloaded) == ("x", True)

    def test_what_a_restart_takes_when_another(self, pypi, root, monkeypatch):
        """Updated while this session runs the bundled one."""

        from gridplayer.utils.ytdlp import ytdlp_runtime

        monkeypatch.setattr(ytdlp_runtime, "loaded_version", lambda: BUNDLED)
        monkeypatch.setattr(ytdlp_runtime, "is_from_download", lambda: False)
        pypi.publish_ytdlp("2026.12.6")
        u.update(include_nightly=False, trial=Trials(), root=root)

        in_use = u.which_in_use()

        assert (in_use.version, in_use.is_downloaded) == (BUNDLED, False)
        assert in_use.after_restart == "2026.12.6"

    def test_nothing_after_a_restart_when_the_same(self, pypi, root, monkeypatch):
        """This session runs the nightly downloaded."""

        from gridplayer.utils.ytdlp import ytdlp_runtime

        pypi.publish_ytdlp("2026.12.10.232943.dev0", is_stable=False)
        u.update(include_nightly=True, trial=Trials(), root=root)
        monkeypatch.setattr(
            ytdlp_runtime, "loaded_version", lambda: "2026.12.10.232943.dev0"
        )
        monkeypatch.setattr(ytdlp_runtime, "is_from_download", lambda: True)

        assert u.which_in_use().after_restart is None


class TestReset:
    def _downloaded(self, pypi, root, *versions):
        for version in versions:
            pypi.publish_ytdlp(version)
            u.update(include_nightly=False, trial=Trials(), root=root)

    def test_deletes_what_was_downloaded(self, pypi, root):
        self._downloaded(pypi, root, "2026.12.6", "2026.12.8")

        assert (root / "2026.12.6").is_dir()
        assert (root / "2026.12.8").is_dir()

        u.reset_to_bundled(root)

        assert not (root / "2026.12.6").exists()
        assert not (root / "2026.12.8").exists()
        assert _state(root).in_use is None
        assert _state(root).previous is None
        assert _state(root).versions == {}

    def test_keeps_the_one_this_session_runs_until_the_next_start(
        self, pypi, root, monkeypatch
    ):
        from gridplayer.utils.ytdlp import ytdlp_runtime

        self._downloaded(pypi, root, "2026.12.6")
        monkeypatch.setattr(ytdlp_runtime, "_inserted", root / "2026.12.6")

        u.reset_to_bundled(root)

        assert (root / "2026.12.6").is_dir()
        assert u.installed_folder(root, _state(root), BUNDLED) is None

        monkeypatch.setattr(ytdlp_runtime, "_inserted", None)
        u.housekeeping(trial=Trials(), root=root)

        assert not (root / "2026.12.6").exists()

    def test_the_one_before_too(self, pypi, root):
        """As after going back to stable builds."""

        self._downloaded(pypi, root, "2026.12.6")
        state = _state(root)
        state.previous, state.in_use = state.in_use, None
        state.save(root)

        assert u.which_in_use(root).has_downloads

        u.reset_to_bundled(root)

        assert not (root / "2026.12.6").exists()
        assert not u.which_in_use(root).has_downloads


class TestBackToStable:
    NIGHTLY = "2026.12.10.232943.dev0"

    def _on_nightly(self, pypi, root):
        pypi.publish_ytdlp(self.NIGHTLY, is_stable=False)
        u.update(include_nightly=True, trial=Trials(), root=root)

        assert _state(root).in_use == self.NIGHTLY

    def test_to_a_stable_one_older_than_the_nightly(self, pypi, root):
        self._on_nightly(pypi, root)
        pypi.publish_ytdlp("2026.12.6")

        result = u.update(include_nightly=False, trial=Trials(), root=root)

        assert result.outcome is Outcome.UPDATED
        assert result.version == "2026.12.6"
        assert _state(root).in_use == "2026.12.6"
        assert _state(root).previous == self.NIGHTLY

    def test_to_the_stable_one_before_the_nightly(self, pypi, root, monkeypatch):
        """Stable downloaded, running; nightly taken; stable asked for again
        before a restart: the stable one is still the newest stable."""

        from gridplayer.utils.ytdlp import ytdlp_runtime

        pypi.publish_ytdlp("2026.12.6")
        u.update(include_nightly=False, trial=Trials(), root=root)
        monkeypatch.setattr(ytdlp_runtime, "loaded_version", lambda: "2026.12.6")
        self._on_nightly(pypi, root)

        result = u.update(include_nightly=False, trial=Trials(), root=root)

        assert result.outcome is Outcome.UPDATED
        assert result.version == "2026.12.6"
        assert _state(root).in_use == "2026.12.6"
        assert _state(root).previous == self.NIGHTLY
        assert (root / "2026.12.6" / "yt_dlp").is_dir()

    def test_to_the_bundled_one_with_no_newer_stable(self, pypi, root):
        self._on_nightly(pypi, root)

        result = u.update(include_nightly=False, trial=Trials(), root=root)

        assert result.outcome is Outcome.UPDATED
        assert result.version == BUNDLED
        assert _state(root).in_use is None
        assert _state(root).previous == self.NIGHTLY

    def test_a_nightly_running_this_session_is_not_counted(
        self, pypi, root, monkeypatch
    ):
        running = type(sys)("yt_dlp.version")
        running.__version__ = "2026.12.10.232943"
        running.CHANNEL = "nightly"
        monkeypatch.setitem(sys.modules, "yt_dlp.version", running)
        pypi.publish_ytdlp("2026.12.6")

        result = u.update(include_nightly=False, trial=Trials(), root=root)

        assert result.outcome is Outcome.UPDATED
        assert _state(root).in_use == "2026.12.6"

    def test_nightly_kept_while_nightly_is_asked_for(self, pypi, root):
        self._on_nightly(pypi, root)
        pypi.publish_ytdlp("2026.12.6")

        result = u.update(include_nightly=True, trial=Trials(), root=root)

        assert result.outcome is Outcome.UP_TO_DATE
        assert _state(root).in_use == self.NIGHTLY
