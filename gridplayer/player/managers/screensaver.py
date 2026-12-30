from typing import Any

from gridplayer.player.managers.base import ManagerBase
from gridplayer.settings import Settings
from gridplayer.utils.system.keepawake import KeepAwake, KeepAwakeMode


class ScreensaverManager(ManagerBase):
    """The screen kept on while videos play, and the system awake.

    With the window minimized or in the tray there is nothing to watch, only
    to hear: the screen may go off then, the system is still kept awake.
    """

    name = "screensaver"

    connections = (("video_blocks.playings_videos_count_changed", "screensaver_check"),)

    on_settings = (("player/inhibit_screensaver", "refresh"),)

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.keepawake = KeepAwake()

        self._playing_count = 0
        self._is_away = False

    def stop(self) -> None:
        """Windows' screen saver is off for all, and stays so with the process
        gone."""

        self.keepawake.set_mode(KeepAwakeMode.NONE)

    def screensaver_check(self, playing_videos_count: int) -> None:
        self._playing_count = playing_videos_count

        self.refresh()

    def set_away(self, is_away: bool) -> None:
        self._is_away = is_away

        self.refresh()

    def refresh(self) -> None:
        self.keepawake.set_mode(self._mode())

    def _mode(self) -> KeepAwakeMode:
        if not Settings().get("player/inhibit_screensaver"):
            return KeepAwakeMode.NONE

        if self._playing_count <= 0:
            return KeepAwakeMode.NONE

        if self._is_away:
            return KeepAwakeMode.SLEEP

        return KeepAwakeMode.SCREEN
