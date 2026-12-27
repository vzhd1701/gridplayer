import sys

import pytest

from gridplayer.utils.ytdlp import ytdlp_runtime, ytdlp_update
from gridplayer.utils.ytdlp.ytdlp_update import State
from gridplayer.version import __version__


@pytest.fixture
def fresh(monkeypatch):
    """A session that hasn't imported yt-dlp yet, and has decided nothing."""

    ytdlp_runtime._reset_for_tests()

    for name in [m for m in sys.modules if m == "yt_dlp" or m.startswith("yt_dlp.")]:
        monkeypatch.delitem(sys.modules, name)

    monkeypatch.setattr(ytdlp_update, "bundled_version", lambda: "2026.11.23")

    yield

    ytdlp_runtime._reset_for_tests()


@pytest.fixture
def downloaded(tmp_path, monkeypatch):
    root = tmp_path / "yt-dlp"
    folder = root / "2026.12.6"
    (folder / "yt_dlp").mkdir(parents=True)
    (folder / "yt_dlp" / "__init__.py").touch()

    state = State(in_use="2026.12.6")
    state.versions["2026.12.6"] = {
        "gridplayer": __version__,
        "python": ytdlp_update.python_tag(),
    }
    state.save(root)

    monkeypatch.setattr(ytdlp_update, "root_dir", lambda: root)
    monkeypatch.setenv(ytdlp_update.ENV_UPDATE, "1")
    monkeypatch.delenv(ytdlp_update.ENV_BUNDLED, raising=False)

    return folder


def test_the_downloaded_one_goes_first(fresh, downloaded):
    assert ytdlp_runtime.choose() == downloaded

    assert sys.path[0] == str(downloaded)
    assert ytdlp_runtime.imported_from() == downloaded


def test_marks_the_folder_in_use(fresh, downloaded):
    """For another GridPlayer updating, which leaves it be."""

    ytdlp_runtime.choose()

    assert ytdlp_update.is_in_use(downloaded)

    ytdlp_runtime._reset_for_tests()

    assert not ytdlp_update.is_in_use(downloaded)


def test_decided_once(fresh, downloaded):
    ytdlp_runtime.choose()
    ytdlp_runtime.choose()

    assert sys.path.count(str(downloaded)) == 1


def test_not_where_turned_off(fresh, downloaded, monkeypatch):
    monkeypatch.setenv(ytdlp_update.ENV_UPDATE, "0")

    assert ytdlp_runtime.choose() is None
    assert str(downloaded) not in sys.path


def test_bundled_when_asked(fresh, downloaded, monkeypatch):
    monkeypatch.setenv(ytdlp_update.ENV_BUNDLED, "1")

    assert ytdlp_runtime.choose() is None


def test_bundled_when_as_new(fresh, downloaded, monkeypatch):
    monkeypatch.setattr(ytdlp_update, "bundled_version", lambda: "2026.12.6")

    assert ytdlp_runtime.choose() is None


def test_not_once_imported(fresh, downloaded, monkeypatch):
    monkeypatch.setitem(sys.modules, "yt_dlp", type(sys)("yt_dlp"))

    assert ytdlp_runtime.choose() is None


def test_decided_by_the_first_import(fresh, downloaded):
    finder = ytdlp_runtime._FirstImport()

    assert finder.find_spec("json") is None
    assert ytdlp_runtime.imported_from() is None

    # steps aside, for the import to go on and find it on sys.path
    assert finder.find_spec("yt_dlp") is None
    assert ytdlp_runtime.imported_from() == downloaded


def test_hook_installed_once(monkeypatch):
    monkeypatch.setattr(sys, "meta_path", list(sys.meta_path))

    ytdlp_runtime.install_hook()
    ytdlp_runtime.install_hook()

    hooks = [f for f in sys.meta_path if isinstance(f, ytdlp_runtime._FirstImport)]

    assert len(hooks) == 1
    assert sys.meta_path[0] is hooks[0]


def test_a_failure_leaves_the_bundled_one(fresh, downloaded, monkeypatch):
    def broken():
        raise RuntimeError("no")

    monkeypatch.setattr(ytdlp_update, "root_dir", broken)

    assert ytdlp_runtime.choose() is None


def test_loaded_version_bundled():
    import yt_dlp  # noqa: F401

    assert ytdlp_runtime.loaded_version() == ytdlp_update.bundled_version()
    assert not ytdlp_runtime.is_from_download()


def test_loaded_version_downloaded_as_pypi_names_it(monkeypatch, tmp_path):
    """A nightly: yt-dlp names it by its numbers, PyPI and its folder with
    ".dev0"."""

    folder = tmp_path / "2026.12.10.232943.dev0"
    monkeypatch.setattr(ytdlp_runtime, "_inserted", folder)
    monkeypatch.setattr(ytdlp_runtime, "is_from_download", lambda: True)

    assert ytdlp_runtime.loaded_version() == "2026.12.10.232943.dev0"
