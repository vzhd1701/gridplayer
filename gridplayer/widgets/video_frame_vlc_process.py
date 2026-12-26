from abc import ABC
from typing import Any

from gridplayer.multiprocess.process_manager import ProcessManager
from gridplayer.widgets.video_frame_base import VideoFrameBase


class VideoFrameVLCProcess(VideoFrameBase, ABC):
    """A VLC frame whose player runs in a process of its own."""

    def __init__(self, process_manager: ProcessManager, **kwargs: Any) -> None:
        self.process_manager = process_manager

        super().__init__(**kwargs)
