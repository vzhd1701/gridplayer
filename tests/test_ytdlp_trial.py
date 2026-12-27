import ast
import importlib
import shutil
import sys
from pathlib import Path

import pytest

from gridplayer.utils.ytdlp import ytdlp_trial
from gridplayer.utils.ytdlp.ytdlp_trial import YT_DLP_USED, own_command, run_trial

PACKAGE_DIR = Path(__file__).parent.parent / "gridplayer"

# itself: it imports what it tries
LEFT_OUT = {"ytdlp_trial.py"}


def _imports_of_yt_dlp():
    """(module, name) for every `from yt_dlp... import name`, and (module,
    None) for every `import yt_dlp...`, in the package."""

    found = set()

    for path in PACKAGE_DIR.rglob("*.py"):
        if path.name in LEFT_OUT or "resources" in path.parts:
            continue

        tree = ast.parse(path.read_text(encoding="utf-8"))

        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith(
                "yt_dlp"
            ):
                for alias in node.names:
                    found.add((node.module, alias.name, path.name))

            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("yt_dlp"):
                        found.add((alias.name, None, path.name))

    return found


def test_every_import_of_yt_dlp_is_tried():
    used = set(YT_DLP_USED)

    missing = sorted(
        f"{file}: {module} {name or ''}".strip()
        for module, name, file in _imports_of_yt_dlp()
        if (module, name) not in used
    )

    assert not missing, "Add these to YT_DLP_USED in utils/ytdlp/ytdlp_trial.py"


def test_found_in_the_bundled_yt_dlp():
    for module_name, attribute in YT_DLP_USED:
        module = importlib.import_module(module_name)

        if attribute is not None:
            ytdlp_trial._attribute(module, attribute)


def test_own_command_from_source(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)

    assert own_command() == [sys.executable, "-m", "gridplayer"]


def test_own_command_frozen(monkeypatch):
    from gridplayer.params import env

    monkeypatch.setattr(env, "IS_PYINSTALLER", True)

    assert own_command() == [sys.executable]


def _copy_of_installed(folder: Path) -> Path:
    import yt_dlp
    import yt_dlp_ejs

    for module in (yt_dlp, yt_dlp_ejs):
        source = Path(module.__file__).parent
        shutil.copytree(
            source,
            folder / source.name,
            ignore=shutil.ignore_patterns("__pycache__"),
        )

    return folder


def test_a_trial_run_of_a_working_one(tmp_path):
    folder = _copy_of_installed(tmp_path / "2026.12.6")

    result = run_trial(folder)

    assert result.ok, result.details


def test_a_trial_run_of_one_missing_what_gridplayer_uses(tmp_path):
    folder = _copy_of_installed(tmp_path / "2026.12.6")

    sponsorblock = folder / "yt_dlp" / "postprocessor" / "sponsorblock.py"
    text = sponsorblock.read_text(encoding="utf-8")
    sponsorblock.write_text(
        text.replace("class SponsorBlockPP", "class RenamedPP"), encoding="utf-8"
    )

    result = run_trial(folder)

    assert not result.ok
    assert "SponsorBlockPP" in result.details


def test_a_trial_run_of_one_that_doesnt_import(tmp_path):
    folder = tmp_path / "2026.12.6"
    (folder / "yt_dlp").mkdir(parents=True)
    (folder / "yt_dlp" / "__init__.py").write_text(
        "raise RuntimeError('broken')\n", encoding="utf-8"
    )

    result = run_trial(folder)

    assert not result.ok
    assert "broken" in result.details


def test_the_solver_must_be_the_one_yt_dlp_takes(tmp_path, monkeypatch):
    folder = tmp_path / "v"
    (folder / "yt_dlp_ejs").mkdir(parents=True)

    fake_ejs = type(sys)("yt_dlp_ejs")
    fake_ejs.__file__ = str(folder / "yt_dlp_ejs" / "__init__.py")
    fake_ejs.version = "0.1.0"
    monkeypatch.setitem(sys.modules, "yt_dlp_ejs", fake_ejs)

    with pytest.raises(ImportError, match="takes"):
        ytdlp_trial._check_solver(folder)


def test_a_trial_run_too_slow_raises(tmp_path, monkeypatch):
    """A scanner looking over every file of it on a first run: nothing said
    of the yt-dlp, which is tried again."""

    import subprocess

    from gridplayer.utils.ytdlp import ytdlp_trial

    def slow(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], ytdlp_trial.TRIAL_TIMEOUT_S)

    monkeypatch.setattr(ytdlp_trial.subprocess, "run", slow)

    with pytest.raises(TimeoutError):
        run_trial(tmp_path)


def test_python_modules_a_frozen_gridplayer_lacks(tmp_path, monkeypatch):
    """Imported inside a function, which importing yt-dlp doesn't run."""

    import importlib.util

    from gridplayer.params import env
    from gridplayer.utils.ytdlp import ytdlp_trial

    package = tmp_path / "yt_dlp"
    package.mkdir()
    (package / "__init__.py").write_text(
        "def later():\n"
        "    import zoneinfo\n"
        "    import fcntl\n"
        "    from email.policy import default\n"
        "    from . import sibling\n"
        "    import requests\n",
        encoding="utf-8",
    )

    # frozen without zoneinfo, on Windows, where fcntl is never
    not_here = {"zoneinfo", "fcntl"}
    find_spec = importlib.util.find_spec
    monkeypatch.setattr(
        importlib.util,
        "find_spec",
        lambda name, *a: None if name in not_here else find_spec(name, *a),
    )
    monkeypatch.setattr(env, "IS_WINDOWS", True)
    monkeypatch.setattr(env, "IS_MACOS", False)

    assert ytdlp_trial.missing_standard_modules(tmp_path) == ["zoneinfo"]


def test_python_modules_all_here_for_the_installed_one():
    import yt_dlp

    from gridplayer.utils.ytdlp import ytdlp_trial

    folder = Path(yt_dlp.__file__).parent.parent

    assert ytdlp_trial.missing_standard_modules(folder) == []
