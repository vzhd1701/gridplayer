import sys

from PyQt6.QtCore import QTimer

from gridplayer.main.init_app import init_app
from gridplayer.main.init_icons import init_icon
from gridplayer.params import env
from gridplayer.settings import Settings
from gridplayer.utils.qt import translate
from gridplayer.video_libs.loading import prepare_video_libs
from gridplayer.widgets.messagebox import QCustomMessageBox
from gridplayer.widgets.tooltip import install_tooltips

# how long after start a check for updates waits, if it is due
UPDATE_CHECK_DELAY_MS = 5000


def run_app(is_with_plugins: bool = True) -> int:
    app = init_app()

    if not prepare_video_libs(Settings().get("player/video_driver")):
        QCustomMessageBox.critical(
            None,
            "GridPlayer",
            translate("Error", "VLC or MPV is needed"),
            info=translate(
                "Error",
                'GridPlayer plays videos with <a href="https://www.videolan.org/vlc/">'
                'VLC</a> or <a href="https://mpv.io/installation/">MPV</a>. '
                "Install one and start it again.",
            ),
        )
        return 1

    from gridplayer.main.init_plugins import init_plugins
    from gridplayer.player import Player
    from gridplayer.utils.net.browser_cookies import read_again_on_start

    # before the first video is opened, which waits for them a moment
    read_again_on_start()

    init_plugins(is_with_plugins)

    player = Player()
    app.installEventFilter(player)

    # after the player's, so it sees the clicks and keys the player takes
    install_tooltips(app)

    if sys.argv[1:]:
        player.process_arguments(sys.argv[1:])

    if env.MPV_GL_OUTPUT:
        # Drawn with GL from the start. A window shown without, Qt makes anew
        # as GL comes with its first video's frame: off the screen a moment.
        from gridplayer.widgets.video_surface_gl import GLGridSurface

        GLGridSurface.of(player)

    if Settings().get("player/start_fullscreen"):
        player.showFullScreen()
    elif Settings().get("player/start_maximized"):
        player.showMaximized()
    else:
        player.show()

    # force load main app icon for Windows 11, sometimes it doesn't load if called before show
    if env.IS_WINDOWS:
        init_icon(app)

    # once the loop runs, and not over a file opened by then, such as one
    # macOS sends as an event rather than an argument; a window of its own,
    # from New Window, starts empty
    if not sys.argv[1:] and not env.IS_NEW_INSTANCE:
        QTimer.singleShot(0, player.restore_last_playlist)

    # once the window and the last playlist are up; no background checks in
    # a window of its own, still less tray icon or media keys (the managers)
    if not env.IS_NEW_INSTANCE:
        QTimer.singleShot(UPDATE_CHECK_DELAY_MS, player.check_for_updates)

    return app.exec()
