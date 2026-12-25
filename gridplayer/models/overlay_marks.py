from collections.abc import Iterator

from pydantic import RootModel, field_serializer

from gridplayer.params.static import OverlayMark


class OverlayMarks(RootModel):
    """Which marks a cell shows with its controls hidden, the rest left out
    (see OverlayMark)."""

    root: frozenset[OverlayMark] = frozenset()

    def __contains__(self, mark: OverlayMark) -> bool:
        return mark in self.root

    # a setting's own way through its items, not a model's through its fields
    def __iter__(self) -> Iterator[OverlayMark]:  # ty: ignore[incompatible-method-override]
        # those on, as a settings form takes them (see FlagsField)
        return iter(self.root)

    @field_serializer("root")
    def _in_order(self, root: frozenset[OverlayMark]) -> list[OverlayMark]:
        # saved in the order they are shown, the same every time
        return [mark for mark in OverlayMark if mark in root]
