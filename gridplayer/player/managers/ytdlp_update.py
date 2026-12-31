"""yt-dlp kept up to date by GridPlayer, a few seconds after it starts.

Two things, off the interface thread, in the packages where GridPlayer
updates yt-dlp itself (utils/ytdlp/ytdlp_update.py):

- always: what was downloaded is looked over (utils/ytdlp/ytdlp_update.housekeeping):
  gone once the bundled one is as new, tried again under a GridPlayer or a
  Python it wasn't tried under;
- if the viewer turned it on, and the time chosen has passed since the last
  look: PyPI is asked for a newer one, which is downloaded and tried.

A look counts once it has an answer: one that fails is made again on the
next start. A newer yt-dlp taken while the one loaded is in use waits for
the next start, and the viewer is told so, once no dialog is in the way.
"""

import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from gridplayer.dialogs.update_notice import show_ytdlp_ready
from gridplayer.params import env
from gridplayer.params.static import YtdlpChannel
from gridplayer.player.managers.base import ManagerBase
from gridplayer.settings import Settings
from gridplayer.utils.errors.network_errors import log_failure
from gridplayer.utils.net.update_check import is_due
from gridplayer.utils.off_thread import OffThread
from gridplayer.utils.qt import when_no_modal
from gridplayer.utils.there import there

if TYPE_CHECKING:
    from gridplayer.utils.ytdlp.ytdlp_update import Result


class YtdlpUpdateManager(ManagerBase):
    name = "ytdlp_update"

    connections = (("s.update_check_requested", "check_if_due"),)

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._off_thread = OffThread(self)
        self._off_thread.done.connect(self._done)

    def check_if_due(self) -> None:
        if env.IS_NEW_INSTANCE:
            return

        from gridplayer.utils.ytdlp.ytdlp_update import is_update_possible

        if not is_update_possible():
            return

        settings = Settings()

        is_look_due = settings.get("streaming/ytdlp_update") and is_due(
            settings.get("streaming/ytdlp_update_last_check"),
            settings.get("streaming/ytdlp_update_interval"),
            datetime.now(UTC),
        )

        self._off_thread.run(
            "ytdlp_update",
            _look_after,
            is_look_due,
            settings.get("streaming/ytdlp_channel") is YtdlpChannel.NIGHTLY,
        )

    def _done(
        self,
        _what: str,
        answer: "tuple[str | None, Result | None] | None",
        error: Exception | None,
    ) -> None:
        if error is not None:
            log_failure(self._log, "yt-dlp update failed", error)
            return

        from gridplayer.utils.ytdlp.ytdlp_update import Outcome

        made_ready, result = there(answer, "The yt-dlp update has no answer")
        ready = made_ready

        if result is not None:
            Settings().set(
                "streaming/ytdlp_update_last_check", datetime.now(UTC).timestamp()
            )

            if result.outcome is Outcome.UPDATED:
                ready = result.version
            else:
                self._log.debug(
                    f"yt-dlp update: {result.outcome.value} {result.version}"
                )

        from gridplayer.utils.ytdlp.ytdlp_runtime import is_loaded, loaded_version

        # (one tried again only now: a playlist opened at the start may have
        # loaded the bundled one already; and back to the stable one this
        # session runs, nothing to tell)
        if ready is not None and is_loaded() and loaded_version() != ready:
            when_no_modal(lambda: show_ytdlp_ready(self.parent(), ready))


def _look_after(
    is_look_due: bool, include_nightly: bool
) -> "tuple[str | None, Result | None]":
    """Off the interface thread: what was downloaded looked over, then PyPI
    asked if it's time. The version made ready by trying it again, if one
    was, and the result of the look, or None for none."""

    from gridplayer.utils.ytdlp import ytdlp_update

    made_ready = None

    try:
        made_ready = ytdlp_update.housekeeping()
    except Exception:
        logging.getLogger(__name__).exception("Looking over yt-dlp failed")

    if not is_look_due:
        return made_ready, None

    return made_ready, ytdlp_update.update(include_nightly)
