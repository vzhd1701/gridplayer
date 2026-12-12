from abc import ABC

from gridplayer.widgets.video_frame_base import VideoFrameBase


class VideoFrameVLCProcess(VideoFrameBase, ABC):
    """A VLC frame whose player runs in a process of its own."""

    def __init__(self, process_manager, **kwargs):
        self.process_manager = process_manager

        super().__init__(**kwargs)
