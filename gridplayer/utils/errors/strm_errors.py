"""What is wrong with a .strm file (utils/media_lists/strm.py)."""


class StrmError(Exception):
    """A .strm file read, with nothing in it to play."""


class NoLinkError(StrmError):
    """Nothing but blank lines and comments in it."""


class UnplayableLinkError(StrmError):
    """A link to a list, a folder or another .strm file, which Kodi doesn't
    play either, or of a kind no player takes, as Kodi's plugin:// is."""
