"""Files for a test to find."""

from pathlib import Path


def touch(root: Path, *names: str) -> list[Path]:
    """Empty files of these names, `sub/a.mp4` in a folder of its own."""

    files = []
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
        files.append(path)
    return files
