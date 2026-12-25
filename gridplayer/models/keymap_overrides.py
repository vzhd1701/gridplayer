from collections.abc import ItemsView, Iterator, Sequence
from typing import overload

from pydantic import RootModel


class KeymapOverrides(RootModel):
    """Sparse user overrides: action_id -> list of shortcut strings.

    Kept apart from params/keymap.py, which reads the settings: they import
    this.
    """

    root: dict[str, list[str]] = {}

    def __iter__(self) -> Iterator[str]:
        return iter(self.root)

    def __getitem__(self, item: str) -> list[str]:
        return self.root[item]

    @overload
    def get(self, key: str) -> list[str] | None: ...
    @overload
    def get(self, key: str, default: Sequence[str]) -> Sequence[str]: ...
    def get(
        self, key: str, default: Sequence[str] | None = None
    ) -> Sequence[str] | None:
        return self.root.get(key, default)

    def items(self) -> ItemsView[str, list[str]]:
        return self.root.items()

    def __bool__(self) -> bool:
        return bool(self.root)
