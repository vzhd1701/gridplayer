"""Whether MPV's Direct output can be: mpv drawing into the cell's own window."""

from gridplayer.mpv_player import abilities
from gridplayer.params import env
from gridplayer.params.static import MpvOutput
from gridplayer.utils.players import video_driver
from gridplayer.utils.system.compositor_linux import is_compositor_running


def is_mpv_window_output(output: MpvOutput) -> bool:
    """Whether Hardware MPV draws into a native window a cell itself: on Windows,
    and on Linux with an X11 window to give mpv. On Wayland a surface is only its
    own client's to draw into, and offscreen there are no windows: Copy there
    instead. Nor where libmpv was built without what it draws into windows
    with (see abilities.draws_into_windows), once it's been asked. Nor on X11
    with no compositor: the controls' window over mpv's would hide it."""

    if output != MpvOutput.WINDOW:
        return False

    known = abilities.known()

    if known is not None and not known.draws_into_windows():
        return False

    if env.IS_WINDOWS:
        return video_driver.qt_platform_name() == "windows"

    return (
        env.IS_LINUX
        and video_driver.qt_platform_name() == "xcb"
        and is_compositor_running()
    )
