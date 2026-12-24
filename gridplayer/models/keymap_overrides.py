from pydantic import RootModel


class KeymapOverrides(RootModel):
    """Sparse user overrides: action_id -> list of shortcut strings.

    Kept apart from params/keymap.py, which reads the settings: they import
    this.
    """

    root: dict[str, list[str]] = {}

    def __iter__(self):
        return iter(self.root)

    def __getitem__(self, item):
        return self.root[item]

    def get(self, key, default=None):
        return self.root.get(key, default)

    def items(self):
        return self.root.items()

    def __bool__(self):
        return bool(self.root)
