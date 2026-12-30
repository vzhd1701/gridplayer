"""importlinter.toml, as far as import-linter itself doesn't look: a module it
doesn't know is let off without a word."""

import tomllib
from pathlib import Path

import gridplayer

PACKAGE = Path(gridplayer.__file__).parent
CONFIG = tomllib.loads((PACKAGE.parent / "importlinter.toml").read_text("utf-8"))[
    "tool"
]["importlinter"]


def _listed() -> set[str]:
    (layers,) = (one for one in CONFIG["contracts"] if one["id"] == "layers")

    return {
        module.strip()
        for layer in layers["layers"]
        for module in layer.replace("|", ":").split(":")
    }


def _modules_in(package: Path) -> set[str]:
    """Those right in a package, by their full names."""

    name = ".".join(package.relative_to(PACKAGE.parent).parts)

    return {
        f"{name}.{path.stem}"
        for path in package.iterdir()
        if (path.suffix == ".py" and path.name != "__init__.py")
        or (path / "__init__.py").exists()
    }


def test_every_module_has_a_layer():
    """`params` has its own in several layers, so they are listed one by one."""

    modules = _modules_in(PACKAGE) | _modules_in(PACKAGE / "params")

    assert modules - _listed() - {"gridplayer.params"} == set(), (
        "put it in a layer of importlinter.toml"
    )


def test_no_import_is_let_off():
    """The code is moved instead."""

    assert [one["id"] for one in CONFIG["contracts"] if "ignore_imports" in one] == []
