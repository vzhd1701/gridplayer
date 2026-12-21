"""Writes docs/WIRING.md, the map of what the managers connect and filter:
`just wiring`, after changing what one declares."""

from pathlib import Path

from gridplayer.player.player import declared
from gridplayer.player.wiring import build, render

MAP_FILE = Path(__file__).resolve().parent.parent / "docs" / "WIRING.md"


def main() -> None:
    MAP_FILE.write_bytes(render(build(declared)).encode("utf-8"))


if __name__ == "__main__":
    main()
