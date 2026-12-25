from collections.abc import Iterator

from pydantic import RootModel, field_serializer

from gridplayer.params.static import OverlayPart


class OverlayParts(RootModel):
    """Which parts a cell's overlay shows over a video, the rest left out
    (see OverlayPart)."""

    root: frozenset[OverlayPart] = frozenset(OverlayPart)

    def __contains__(self, part: OverlayPart) -> bool:
        return part in self.root

    # a setting's own way through its items, not a model's through its fields
    def __iter__(self) -> Iterator[OverlayPart]:  # ty: ignore[incompatible-method-override]
        # those on, as a settings form takes them (see FlagsField)
        return iter(self.root)

    @field_serializer("root")
    def _in_order(self, root: frozenset[OverlayPart]) -> list[OverlayPart]:
        # saved in the order they are listed, the same every time
        return [part for part in OverlayPart if part in root]
