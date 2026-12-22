"""A setting changed, whichever way, reaches what goes by it: from the
Settings window, unless the playlist has a value of its own, from the Playlist
window, and as a playlist opens and closes. The overlays' and the colour
behind the videos."""

from gridplayer.models.playlist import Playlist
from gridplayer.params.static import Background, OverlayShow, UnsavedChangesMode
from gridplayer.playlist_settings import PlaylistSettings

SETTINGS = {"playlist/unsaved_changes": UnsavedChangesMode.DISCARD}

OWN, DEFAULT = "#1e3a5f", "#5f1e3a"


def _timeout_in(d, block, action: str, seconds: int) -> None:
    """A settings window opened, its timeout changed, and closed with OK."""

    def answer(dialog):
        dialog.widget("playlist/overlay_timeout").setValue(seconds)
        dialog.accept()

    d.through_modal(lambda: d.act(block, action), action, answer)


def scenario(d):
    d.open(d.media.feature)
    block = d.wait_for_cell("feature.mkv")

    def overlay():
        return d.player._context.overlay

    def color():
        return d.player.palette().window().color().name()

    _timeout_in(d, block, "program.settings", 9)
    d.check("the Settings window's timeout", overlay().timeout_s == 9)

    d.change_setting("playlist/background_color", DEFAULT)
    d.change_setting("playlist/background", Background.CUSTOM)
    d.check("the Settings window's colour", color() == DEFAULT)

    d.managers.video_blocks.choose_overlay_show(OverlayShow.NEVER)
    d.check("the menu's choice", overlay().show is OverlayShow.NEVER)

    d.change_setting("playlist/overlay_show", OverlayShow.ALWAYS)
    d.check(
        "a default changed leaves the playlist's own value",
        overlay().show is OverlayShow.NEVER,
    )

    _timeout_in(d, block, "playlist.settings", 4)
    d.check("the Playlist window's timeout", overlay().timeout_s == 4)
    d.check("and the rest left be", overlay().show is OverlayShow.NEVER)

    d.managers.playlist.load_playlist(
        Playlist(background_color=OWN, overlay_timeout=12)
    )
    d.check("a playlist's own timeout, opened", overlay().timeout_s == 12)
    d.check("a playlist's own colour", color() == OWN)
    d.check("not the one's before", overlay().show is OverlayShow.ALWAYS)

    d.managers.playlist.cmd_force_close_playlist()
    d.check("the default again, closed", overlay().timeout_s == 9)
    d.check("and its colour", color() == DEFAULT)
    d.check("with nothing its own", PlaylistSettings().as_dict() == {})
