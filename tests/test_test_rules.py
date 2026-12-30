"""Rules of the tests themselves, and of the real app's scenarios."""

import ast
from pathlib import Path

import pytest

TESTS = Path(__file__).parent
SCENARIOS = TESTS / "real_app" / "scenarios"

# the one signal a scenario may emit: a player's own, saying it crashed
EMITTED_BY_HAND = {"crash"}


def _imported(source: str) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names |= {node.module, *(f"{node.module}.{a.name}" for a in node.names)}
    return names


def _tests_in(names: set[str]) -> set[str]:
    return {
        name
        for name in names
        if name.startswith("tests.")
        and (
            name.startswith("tests.real_app.scenarios.")
            or any(part.startswith("test_") for part in name.split("."))
        )
    }


def _signals_emitted(source: str) -> set[str]:
    return {
        ast.unparse(node.func.value)
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "emit"
        and getattr(node.func.value, "attr", None) not in EMITTED_BY_HAND
    }


def test_no_test_or_scenario_imports_from_another():
    """What two of them need goes in tests/support or tests/real_app/support."""

    assert {
        path.relative_to(TESTS).as_posix(): found
        for path in TESTS.rglob("*.py")
        if (found := _tests_in(_imported(path.read_text("utf-8"))))
    } == {}


def test_scenarios_click_and_choose_as_the_viewer_does():
    """No signal of a button or a list emitted: `click`, `choose`, `type_in` of
    tests/real_app/support fail on one greyed out, hidden or covered."""

    folders = (SCENARIOS, TESTS / "real_app" / "support")

    assert {
        path.relative_to(TESTS).as_posix(): found
        for folder in folders
        for path in folder.rglob("*.py")
        if (found := _signals_emitted(path.read_text("utf-8")))
    } == {}


@pytest.mark.parametrize(
    "code",
    [
        "from tests.test_sync import cells",
        "from tests import test_sync",
        "from tests.real_app.scenarios.sync import cells",
    ],
)
def test_an_import_from_a_test_is_seen(code):
    assert _tests_in(_imported(code))


def test_a_signal_emitted_is_seen():
    assert _signals_emitted("dialog.ok_button.clicked.emit()")
