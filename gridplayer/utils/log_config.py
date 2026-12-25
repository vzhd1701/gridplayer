import logging
import sys
from logging.config import dictConfig
from logging.handlers import QueueHandler, QueueListener
from pathlib import Path
from typing import TYPE_CHECKING, Any

from PyQt6 import QtCore

from gridplayer.utils.qt import is_qt_log_ignored

if TYPE_CHECKING:
    from multiprocessing.queues import Queue


class QueueListenerRoot(QueueListener):
    def __init__(self, queue: "Queue[Any]") -> None:
        super().__init__(queue, *logging.root.handlers, respect_handler_level=True)

    def handle(self, record: logging.LogRecord) -> None:
        if record.levelno < logging.root.level:
            return

        super().handle(record)


class StreamToLogger:
    """
    Fake file-like stream object that redirects writes to a logger instance.
    """

    def __init__(self, logger: logging.Logger, log_level: int = logging.INFO) -> None:
        self.logger = logger
        self.log_level = log_level
        self.linebuf = ""

    def write(self, buf: str) -> None:
        for line in buf.rstrip().splitlines():
            self.logger.log(self.log_level, line.rstrip())

    def flush(self) -> None:
        """Not used"""

    def isatty(self) -> bool:
        return False


class QtLogHandler:
    log_level_map = {
        QtCore.QtMsgType.QtDebugMsg: logging.DEBUG,
        QtCore.QtMsgType.QtInfoMsg: logging.INFO,
        QtCore.QtMsgType.QtWarningMsg: logging.WARNING,
        QtCore.QtMsgType.QtCriticalMsg: logging.ERROR,
        QtCore.QtMsgType.QtFatalMsg: logging.CRITICAL,
    }

    def __init__(self) -> None:
        self._log = logging.getLogger("QT")

    def handle(
        self,
        mode: QtCore.QtMsgType,
        context: QtCore.QMessageLogContext,
        message: str | None,
    ) -> None:
        if is_qt_log_ignored(message):
            return

        log_level = self.log_level_map[mode]

        if context.file is not None:
            log_msg_head = (
                f"qt_message_handler: line: {context.line},"
                f" func: {context.function},"
                f" file: {context.file}"
            )

            self._log.log(log_level, log_msg_head)

        self._log.log(log_level, message.strip())


def config_log(
    log_path: Path,
    log_level: int,
    max_log_size: int | None = None,
    max_log_backups: int | None = None,
) -> None:
    config: dict[str, Any] = {
        "version": 1,
        # a module's logger made as it was imported, before this, logs too
        "disable_existing_loggers": False,
        "formatters": {
            # Modify log message format here or replace with your custom formatter class
            "my_formatter": {
                "format": "%(asctime)s (%(process)d) | %(name)s |"
                " %(levelname)s | %(message)s"
            }
        },
        "handlers": {
            "console_stderr": {
                # Sends log messages to stderr
                "class": "logging.StreamHandler",
                "level": "DEBUG",
                "formatter": "my_formatter",
                "stream": sys.__stderr__,
            },
            "file": {
                # Sends all log messages to a file
                "class": "logging.FileHandler",
                "level": "DEBUG",
                "formatter": "my_formatter",
                "filename": str(log_path),
                "encoding": "utf8",
            },
        },
        "root": {
            # In general, this should be kept at 'NOTSET'.
            # Otherwise it would interfere with the log levels set for each handler.
            "level": log_level,
            "handlers": ["console_stderr", "file"],
        },
    }

    if max_log_size is not None and max_log_backups is not None:
        config["handlers"]["file"]["class"] = "logging.handlers.RotatingFileHandler"
        config["handlers"]["file"]["maxBytes"] = max_log_size
        config["handlers"]["file"]["backupCount"] = max_log_backups

    dictConfig(config)


def set_root_level(log_level: int) -> None:
    logging.root.setLevel(log_level)


def child_process_config(queue: "Queue[Any]", log_level: int) -> None:
    h = QueueHandler(queue)

    root = logging.getLogger()
    root.addHandler(h)
    root.setLevel(log_level)
