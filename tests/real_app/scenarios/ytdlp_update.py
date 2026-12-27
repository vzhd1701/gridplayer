"""yt-dlp updated by the app: found on PyPI, downloaded, tried, and the
viewer told it's ready while the one loaded is in use; then taken by the
next start, and named as downloaded. Then a newer one still, which fails
its trial: refused, and the one that works kept.

PyPI is one of the run's own, offering the installed yt-dlp and its solver
again as a newer version. The trial is the real one: GridPlayer started
again with --try-yt-dlp. The next start is a process of its own on the
run's data folder.
"""

import hashlib
import importlib.metadata
import io
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

SETTINGS = {"streaming/ytdlp_update": True}

VERSION = "2099.01.01"
# one that renamed a class GridPlayer uses
BROKEN = "2099.02.01"

NEXT_START = """
import json, sys
from gridplayer.utils.ytdlp import ytdlp_runtime
ytdlp_runtime.install_hook()
import yt_dlp.version
from gridplayer.utils.ytdlp.ytdlp_checkup import YouTubeCheckup
print(json.dumps({
    "version": yt_dlp.version.__version__,
    "file": yt_dlp.__file__,
    "loaded": [ytdlp_runtime.loaded_version(), ytdlp_runtime.is_from_download()],
    "checkup": YouTubeCheckup().check_version().summary,
}))
"""


def _wheel(package: str, changed=None) -> bytes:
    module = __import__(package)
    source = Path(module.__file__).parent

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in source.rglob("*"):
            if "__pycache__" in path.parts or not path.is_file():
                continue

            name = f"{package}/{path.relative_to(source).as_posix()}"
            data = path.read_bytes()

            if changed is not None and name.endswith(".py"):
                data = changed(name, data.decode("utf-8")).encode("utf-8")

            archive.writestr(name, data)

    return buffer.getvalue()


def _publish(folder: Path, base: str, project: str, version: str, wheel: bytes):
    files = folder / "files"
    files.mkdir(parents=True, exist_ok=True)
    (files / f"{project}-{version}.whl").write_bytes(wheel)

    meta = importlib.metadata.metadata(project)
    entry = {
        "packagetype": "bdist_wheel",
        "url": f"{base}/files/{project}-{version}.whl",
        "digests": {"sha256": hashlib.sha256(wheel).hexdigest()},
        "size": len(wheel),
        "yanked": False,
    }
    details = {
        "info": {
            "version": version,
            "requires_python": meta.get("Requires-Python"),
            "requires_dist": importlib.metadata.requires(project) or [],
        },
        "urls": [entry],
    }

    (folder / "pypi" / project / version).mkdir(parents=True, exist_ok=True)
    (folder / "pypi" / project / version / "json").write_text(json.dumps(details))

    return details


def _fake_pypi(d, folder: Path) -> str:
    ejs_version = importlib.metadata.version("yt-dlp-ejs")

    base = d.serve(folder)

    _publish(folder, base, "yt-dlp-ejs", ejs_version, _wheel("yt_dlp_ejs"))
    _release(folder, base, VERSION)

    return f"{base}/pypi"


def _release(folder: Path, base: str, version: str, broken=False):
    """The installed yt-dlp out again as this version, the newest."""

    import yt_dlp.version

    bundled = yt_dlp.version.__version__

    def changed(name, text):
        if name.endswith("/version.py"):
            return text.replace(bundled, version)
        if broken and name.endswith("/postprocessor/sponsorblock.py"):
            return text.replace("class SponsorBlockPP", "class RenamedPP")
        return text

    ytdlp = _publish(folder, base, "yt-dlp", version, _wheel("yt_dlp", changed))

    # as PyPI's: about the newest release, every one listed
    project = {**ytdlp, "releases": {version: ytdlp["urls"]}}
    (folder / "pypi" / "yt-dlp" / "json").write_text(json.dumps(project))


def scenario(d):
    from gridplayer.settings import Settings
    from gridplayer.utils.ytdlp import ytdlp_update

    os.environ[ytdlp_update.ENV_UPDATE] = "1"
    site = d.out / "pypi-site"
    os.environ[ytdlp_update.ENV_PYPI_URL] = _fake_pypi(d, site)

    # the one GridPlayer came with, in use: the new one waits for a restart
    import yt_dlp  # noqa: F401

    root = ytdlp_update.root_dir()
    d.note(f"downloaded into {root}")

    told = []

    def inspect(window):
        told.append(window.text())
        d.check("says ready", VERSION in window.text(), window.text())

    # downloaded, unpacked and compiled first: well over 10 s on a slow
    # machine (CI's Intel Mac)
    d.through_modal(
        d.player.check_for_updates, "ytdlp-ready", inspect=inspect, timeout=60
    )

    d.check("told it's ready", told)
    d.check("unpacked", (root / VERSION / "yt_dlp" / "__init__.py").is_file())
    d.check("compiled", any((root / VERSION / "yt_dlp" / "__pycache__").glob("*.pyc")))

    state = json.loads((root / "state.json").read_text(encoding="utf-8"))
    d.note(f"state: {state}")
    d.check("in use from now on", state["in_use"] == VERSION)
    d.check("the look counted", Settings().get("streaming/ytdlp_update_last_check") > 0)

    # the next start: a process of its own on the same data folder
    answer = subprocess.run(
        [sys.executable, "-c", NEXT_START],
        capture_output=True,
        text=True,
        timeout=120,
        env={**os.environ, ytdlp_update.ENV_PYPI_URL: "http://127.0.0.1:9/none"},
        check=False,
    )
    d.note(f"next start: {answer.stdout.strip()} {answer.stderr.strip()[-500:]}")

    started = json.loads(answer.stdout.strip().splitlines()[-1])
    d.check("the next start takes it", started["version"] == VERSION)
    d.check(
        "from the downloaded folder",
        Path(started["file"]).resolve().is_relative_to(root.resolve()),
        started["file"],
    )
    d.check("named as downloaded", started["loaded"] == [VERSION, True])
    d.check(
        "the Checkup says so", "downloaded" in started["checkup"], started["checkup"]
    )

    # a newer one that fails its trial
    _release(
        site,
        os.environ[ytdlp_update.ENV_PYPI_URL].removesuffix("/pypi"),
        BROKEN,
        broken=True,
    )
    Settings().set("streaming/ytdlp_update_last_check", 0.0)
    d.player.check_for_updates()

    def state_now():
        return json.loads((root / "state.json").read_text(encoding="utf-8"))

    d.wait_until(
        lambda: BROKEN in state_now()["broken"], "the broken one refused", timeout=120
    )
    d.check("the one that works kept", state_now()["in_use"] == VERSION)
    d.check("nothing of the broken one left", not (root / BROKEN).exists())
    d.check("the look counted", Settings().get("streaming/ytdlp_update_last_check") > 0)
