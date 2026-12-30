"""What AGENTS.md and the skills send to is there: a file moved or a recipe
renamed leaves them wrong without a word."""

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
AGENTS = ROOT / "AGENTS.md"
SKILLS = sorted((ROOT / ".claude" / "skills").glob("*/SKILL.md"))
GUIDES = pytest.mark.parametrize(
    "guide", [AGENTS, *SKILLS], ids=lambda path: path.relative_to(ROOT).as_posix()
)

_PATH = re.compile(r"[\w./-]+(?:/|\.(?:py|pyi|md|toml|sh))")
# made on each machine, or an example
NOT_IN_GIT = {"build/", "typings/", "path/", "some/"}


@pytest.fixture(scope="module")
def tracked():
    """The files of the repository, those not committed yet as well."""

    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if listed.returncode:
        pytest.skip("not a checkout")

    return listed.stdout.splitlines()


def _quoted(text: str) -> list[str]:
    prose = re.sub(r"^```.*?^```", "", text, flags=re.DOTALL | re.MULTILINE)

    return [" ".join(found.split()) for found in re.findall(r"`([^`]+)`", prose)]


def _is_there(path: str, files: list[str]) -> bool:
    """A folder, or a file by its whole path or by its name alone."""

    if path.endswith("/"):
        return any(file.startswith(path) for file in files)
    if "/" in path:
        return path in files
    return any(file.rsplit("/", 1)[-1] == path for file in files)


@GUIDES
def test_the_files_named_are_there(guide, tracked):
    named = {
        quoted
        for quoted in _quoted(guide.read_text("utf-8"))
        if _PATH.fullmatch(quoted) and not quoted.startswith(tuple(NOT_IN_GIT))
    }

    assert {path for path in named if not _is_there(path, tracked)} == set()


@GUIDES
def test_the_recipes_named_are_there(guide):
    recipes = re.findall(r"^([\w-]+)[^\n:=]*:", (ROOT / "justfile").read_text(), re.M)
    named = re.findall(r"\bjust ([a-z]+(?:-[a-z]+)+-?)", guide.read_text("utf-8"))

    assert {
        name
        for name in named
        # `just translations-*`: all that start so
        if not any(
            r == name or (name[-1] == "-" and r.startswith(name)) for r in recipes
        )
    } == set()


def test_agents_md_lists_every_skill():
    listed = re.findall(r"^\* `([\w-]+)`: ", AGENTS.read_text("utf-8"), re.M)

    assert sorted(listed) == [path.parent.name for path in SKILLS]


@pytest.mark.parametrize("skill", SKILLS, ids=lambda path: path.parent.name)
def test_a_skill_says_its_name_and_when_it_is_for(skill):
    lines = skill.read_text("utf-8").splitlines()

    assert lines[:2] == ["---", f"name: {skill.parent.name}"]
    assert re.match(r"description: .*\bUse (before|when)\b", lines[2])
    assert lines[3] == "---"
