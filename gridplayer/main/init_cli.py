import argparse
import os
import sys

from gridplayer.params import env
from gridplayer.params.app_dir import ENV_USER_DATA_DIR
from gridplayer.version import __app_name__, __version__

QT_PLATFORMS = ("auto", "xcb", "wayland")


def init_cli_args(argv: list[str] | None = None) -> argparse.Namespace:
    if argv is None:
        argv = sys.argv[1:]

    parser = argparse.ArgumentParser(
        prog=__app_name__,
        description="Play videos side-by-side",
        epilog="FILE and URL arguments open media files, folders, .gpls"
        " playlists, media lists (.m3u, .m3u8, .pls, .xspf), or streaming URLs"
        " on startup. A folder or a media list plays in one cell, one file"
        " after another.",
    )
    parser.add_argument(
        "files",
        nargs="*",
        metavar="FILE|URL",
        help="media files, folders, .gpls playlists, media lists, or streaming"
        " URLs to open on startup",
    )
    parser.add_argument(
        "--user-data-dir",
        metavar="PATH",
        default="",
        help="store settings and log files in PATH instead of the default"
        f" location (also settable via {ENV_USER_DATA_DIR} environment variable)",
    )
    if env.IS_LINUX:
        parser.add_argument(
            "--platform",
            choices=QT_PLATFORMS,
            default="auto",
            help="display server to run on, in place of the Window system setting:"
            " xcb (X11 or Xwayland) or wayland; VLC hardware video needs xcb",
        )
    parser.add_argument(
        "--self-check",
        action="store_true",
        help="check that GridPlayer can play FILEs with VLC and MPV, showing and"
        " sounding nothing, print what was found and exit",
    )
    parser.add_argument(
        "--no-plugins",
        action="store_true",
        help="start without any plugins",
    )
    # GridPlayer trying a yt-dlp it downloaded, in a run of its own
    # (utils/ytdlp/ytdlp_trial.py): not for people
    parser.add_argument(
        "--try-yt-dlp",
        nargs=2,
        metavar=("FOLDER", "RESULT"),
        default=None,
        help=argparse.SUPPRESS,
    )
    # New Window starting a player of its own (utils/system/launch.py): not
    # for people, and not handed to an instance already running
    parser.add_argument(
        "--new-instance",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--on-display",
        default=None,
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"{__app_name__} {__version__}",
    )

    # Everything after -- is a file however it looks. Split off here
    # because parse_intermixed_args before Python 3.12 rejects -- with
    # nothing but dash prefixed names after it and no file before it
    if "--" in argv:
        dashdash_at = argv.index("--")
        argv, files_after_dashdash = argv[:dashdash_at], argv[dashdash_at + 1 :]
    else:
        files_after_dashdash = []

    args = parser.parse_intermixed_args(argv)

    sys.argv[:] = [sys.argv[0], *args.files, *files_after_dashdash]

    if args.user_data_dir.strip():
        os.environ[ENV_USER_DATA_DIR] = args.user_data_dir.strip()

    if getattr(args, "platform", "auto") != "auto":
        env.QT_PLATFORM = args.platform

    env.IS_NEW_INSTANCE = bool(args.new_instance)
    env.ON_DISPLAY = args.on_display or None

    return args
