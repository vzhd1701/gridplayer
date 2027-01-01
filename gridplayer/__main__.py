import warnings

warnings.filterwarnings("ignore", category=DeprecationWarning)

import sys
from multiprocessing import freeze_support

from gridplayer.dialogs.excepthook import excepthook
from gridplayer.main.init_app_env import init_app_env, pick_qt_platform
from gridplayer.main.init_cli import init_cli_args
from gridplayer.main.init_log import init_log
from gridplayer.main.run import run_app
from gridplayer.params import env
from gridplayer.settings import Settings
from gridplayer.utils.log import log_environment
from gridplayer.utils.system.glibc_malloc import limit_malloc_arenas
from gridplayer.utils.system.single_instance import is_delegated_to_primary
from gridplayer.utils.ytdlp.ytdlp_runtime import install_hook as install_ytdlp_hook


def main() -> None:
    # before any thread
    if env.IS_LINUX:
        limit_malloc_arenas()

    freeze_support()

    args = init_cli_args()

    # before anything else: it only imports, and its result is a file
    if args.try_yt_dlp:
        from gridplayer.utils.ytdlp.ytdlp_trial import run_trial_here

        sys.exit(run_trial_here(*args.try_yt_dlp))

    init_app_env()

    init_log()

    # which yt-dlp, the one downloaded or the one bundled, is decided as it
    # is first imported
    install_ytdlp_hook()

    # its files are only to play, not to hand to a GridPlayer already running
    if args.self_check:
        from gridplayer.main.self_check import run_self_check

        sys.exit(run_self_check(sys.argv[1:]))

    sys.excepthook = excepthook

    # MacOS has OpenFile events
    if not env.IS_MACOS:
        exit_if_delegated()

    # once it's this one that runs, for the log to say which
    pick_qt_platform()

    log_environment()

    ret = run_app(is_with_plugins=not args.no_plugins)

    sys.exit(ret)


def exit_if_delegated() -> None:
    if env.IS_NEW_INSTANCE:
        return

    if Settings().get("player/one_instance") and is_delegated_to_primary(sys.argv):
        sys.exit(0)


if __name__ == "__main__":
    main()
