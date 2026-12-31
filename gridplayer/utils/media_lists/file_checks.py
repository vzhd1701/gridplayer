"""Whether files are still there, asked off to the side: telling that can
take a while on a network drive that is gone, so it is asked a few at a
time, and each told as it is known."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal

from gridplayer.utils.off_thread import Teller

FILE_CHECKS_AT_ONCE = 4


class FileChecks(QObject):
    """What look makes of each file asked about, told by the key it was
    asked by."""

    checked = pyqtSignal(str, object)

    def __init__(
        self, look: Callable[[Path], object], parent: QObject | None = None
    ) -> None:
        super().__init__(parent)

        self._look = look
        self._pool = ThreadPoolExecutor(max_workers=FILE_CHECKS_AT_ONCE)
        self._is_stopped = False

        # (the dialog may be gone by the time a slow one is known)
        self._teller = Teller()
        self._teller.said.connect(self._on_said)

    def check(self, key: str, path: Path) -> None:
        # a window closed is there till it's deleted, and asks again as the
        # theme changes meanwhile
        if self._is_stopped:
            return

        # told from the pool's thread, so always on a later turn of the
        # receiver's: a future done already calls a callback given it at
        # once, in the middle of whoever asked
        self._pool.submit(self._check, key, path)

    def stop(self) -> None:
        self._is_stopped = True
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _check(self, key: str, path: Path) -> None:
        self._teller.say(key, self._look(path))

    def _on_said(self, answer: tuple[str, object]) -> None:
        self.checked.emit(*answer)
