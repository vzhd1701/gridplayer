"""The player behind a cell, for its own word on what it was told. Only one in the
app's process can be asked: others give None."""

from gridplayer.settings import Settings
from tests.real_app.composed import has_direct_picture, is_direct


def is_mpv_driver() -> bool:
    driver = Settings().get("player/video_driver")
    return str(getattr(driver, "value", driver)).startswith("mpv")


def mpv_player(block):
    """The app's MpvPlayer; None on VLC, or while it has none."""

    if not type(block.video_driver).__name__.startswith("VideoFrameMpv"):
        return None

    return block.video_driver.video_driver._player


def mpv_of(block):
    """mpv itself."""

    return mpv_player(block).mpv


def vlc_player(block):
    """The app's VLC player; None on MPV, or in a process of its own."""

    if type(block.video_driver).__name__ not in (
        "VideoFrameVLCSWSP",
        "VideoFrameVLCHWSP",
    ):
        return None

    return block.video_driver.video_driver.player


def has_mpv_picture(block) -> bool:
    if is_direct(block):
        return has_direct_picture(block)

    return block.video_driver.video_surface.frame_size()[0] > 0
