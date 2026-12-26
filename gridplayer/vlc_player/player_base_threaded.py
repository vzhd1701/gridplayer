from typing import Any

from gridplayer.models.chapter import Chapter
from gridplayer.models.media import Media
from gridplayer.multiprocess.command_loop import CommandLoopThreaded
from gridplayer.vlc_player.player_base import VlcPlayerBase


class VlcPlayerThreaded(CommandLoopThreaded, VlcPlayerBase):
    def start(self) -> None:
        self.cmd_loop_start_thread(self.init_player)

    def cmd_process_command(
        self, command_args: tuple[Any, ...], command_name: str
    ) -> None:
        # Commands go on arriving until the loop stops: the steps of a load,
        # the re-applies VLC's events ask for. Behind the release they would
        # all act on players libVLC has freed.
        if self._is_released:
            return

        super().cmd_process_command(command_args, command_name)

    def notify_update_status(self, status: str, percent: int = 0) -> None:
        self.cmd_send("update_status_emit", status, percent)

    def notify_error(self, error: str, vlc_lines: tuple[str, ...] = ()) -> None:
        self.cmd_send("error_state", error, vlc_lines)

    def notify_time_changed(self, new_time: int) -> None:
        self.cmd_send("time_changed_emit", new_time)

    def notify_playback_status_changed(self, is_paused: bool) -> None:
        self.cmd_send("playback_status_changed_emit", is_paused)

    def notify_load_video_done(self, media_track: Media) -> None:
        self.cmd_send("load_video_done", media_track)

    def notify_snapshot_taken(self, snapshot_path: str) -> None:
        self.cmd_send("snapshot_taken_emit", snapshot_path)

    def notify_screenshot_taken(self, frame_path: str) -> None:
        self.cmd_send("screenshot_taken_emit", frame_path)

    def notify_tracks_changed(self, media_track: Media) -> None:
        self.cmd_send("tracks_changed_emit", media_track)

    def notify_chapters_changed(self, chapters: tuple[Chapter, ...]) -> None:
        self.cmd_send("chapters_changed_emit", chapters)

    def notify_video_dimensions(
        self, width: int, height: int, sar: tuple[int, int] | None
    ) -> None:
        self.cmd_send("set_video_dimensions", width, height, sar)

    def notify_playback_started(self) -> None:
        self.cmd_send("playback_started_emit")

    def _schedule_view_reapply(self) -> None:
        self.cmd_send_self("_reapply_to_output")

    def _schedule_tracks_reapply(self) -> None:
        self.cmd_send_self("_reapply_tracks")

    def _schedule_chapters_refresh(self) -> None:
        self.cmd_send_self("_refresh_chapters")

    def _schedule_time_checks(self) -> None:
        self.cmd_send_self("_run_time_checks")

    def loopback_load_video_st2_set_media(self) -> None:
        self.cmd_send_self("load_video_st2_set_media")

    def loopback_load_video_st3_extract_media_track(self) -> None:
        self.cmd_send_self("load_video_st3_extract_media_track")

    def loopback_load_video_st4_loaded(self) -> None:
        self.cmd_send_self("load_video_st4_loaded")
