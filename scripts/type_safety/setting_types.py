"""Writes gridplayer/setting_types.py, the type of each setting by its name:
`just typing-settings`, after adding, removing or renaming one, or changing its
default to another type."""

import sys
from collections import defaultdict
from pathlib import Path
from types import ModuleType

SETTING_TYPES = Path(__file__).resolve().parents[2] / "gridplayer" / "setting_types.py"

HEAD = '''\
"""The type of each setting by its name, for the type checker.

Made from the defaults of settings.py by `just typing-settings`: not to be edited
by hand. A plugin's settings aren't here, and are Any.
"""

from typing import Any, Literal, overload

'''

READER = '''


class SettingReader:
    """What gives settings by their names."""

'''

OVERLOAD = """\
    @overload
    def get(self, setting: {setting}) -> {type}: ...
"""

REST = """\
    @overload
    def get(self, setting: str) -> Any: ...
    def get(self, setting: str) -> Any:
        return self._value(setting)

    def _value(self, setting: str) -> Any:
        raise NotImplementedError
"""


def main() -> None:
    # settings.py takes this from the file there is, which can't be imported once
    # a type it names is gone
    stand_in = ModuleType("gridplayer.setting_types")
    vars(stand_in)["SettingReader"] = object
    sys.modules[stand_in.__name__] = stand_in

    from gridplayer.settings import _default_settings

    SETTING_TYPES.write_bytes(render(_default_settings).encode("utf-8"))


def render(defaults: dict[str, object]) -> str:
    names: dict[type, list[str]] = defaultdict(list)
    for name, default in defaults.items():
        names[type(default)].append(name)

    types = sorted(names, key=lambda one: one.__name__)

    return "".join(
        (
            HEAD,
            _imports(types),
            *(_alias(one, sorted(names[one])) for one in types),
            READER,
            *(OVERLOAD.format(setting=_alias_of(o), type=o.__name__) for o in types),
            REST,
        )
    )


def _imports(types: list[type]) -> str:
    modules = defaultdict(list)
    for one in types:
        if one.__module__ != "builtins":
            modules[one.__module__].append(one.__name__)

    return "".join(
        f"from {module} import {names[0]}\n"
        if len(names) == 1
        else f"from {module} import (\n{_lines(sorted(names))})\n"
        for module, names in sorted(modules.items())
    )


def _alias_of(one: type) -> str:
    return f"_{one.__name__[0].upper()}{one.__name__[1:]}"


def _alias(one: type, names: list[str]) -> str:
    quoted = [f'"{name}"' for name in names]
    if len(quoted) == 1:
        return f"\n{_alias_of(one)} = Literal[{quoted[0]}]"
    return f"\n{_alias_of(one)} = Literal[\n{_lines(quoted)}]"


def _lines(items: list[str]) -> str:
    return "".join(f"    {item},\n" for item in items)


if __name__ == "__main__":
    main()
