from gridplayer.player.managers.base import ManagerBase
from gridplayer.settings import Settings
from gridplayer.utils import log_config


class LogManager(ManagerBase):
    name = "log"

    on_settings = (("logging/log_level", "apply_log_level"),)

    def apply_log_level(self) -> None:
        log_config.set_root_level(Settings().get("logging/log_level"))
