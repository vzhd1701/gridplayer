"""gridplayer/resources is made from resources/ by `just generate-resources`."""

import csv
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
MADE = ROOT / "gridplayer" / "resources"


def _files(folder: Path) -> dict[str, bytes]:
    return {
        path.relative_to(folder).as_posix(): path.read_bytes().replace(b"\r\n", b"\n")
        for path in folder.rglob("*")
        if path.is_file() and "translations" not in path.relative_to(folder).parts
    }


@pytest.fixture(scope="module")
def anew(tmp_path_factory):
    """Made now, but for the translations: not every machine has lrelease."""

    folder = tmp_path_factory.mktemp("resources")
    subprocess.run(
        [
            sys.executable,
            ROOT / "scripts" / "qt_resources" / "build_resources.py",
            ROOT / "resources",
            folder,
            "--no-translations",
        ],
        check=True,
    )

    return _files(folder)


def test_the_resources_are_as_made_from_their_sources(anew):
    made = _files(MADE)

    assert {
        name for name in made.keys() | anew.keys() if made.get(name) != anew.get(name)
    } == set(), "changed by hand, or not made again: just generate-resources"


def test_every_translation_listed_is_compiled():
    with (ROOT / "resources" / "resources.csv").open(newline="") as listed:
        names = {
            Path(path).stem
            for kind, path, _name in csv.reader(listed)
            if kind == "translation"
        }

    assert {path.stem for path in (MADE / "translations").glob("*.qm")} == names
