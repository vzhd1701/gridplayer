"""The mpv driver with python-mpv standing in, and no libmpv."""

from types import SimpleNamespace
from unittest.mock import MagicMock

from gridplayer.models.media import (
    Media,
    MediaInput,
    VideoTrack,
)
from gridplayer.models.video import Video
from gridplayer.mpv_player.player import (
    MpvPlayer,
)
from gridplayer.params.static import (
    MpvPictureQuality,
    VideoDeinterlace,
    VideoDeinterlaceMode,
)
from gridplayer.widgets.video_frame_mpv import (
    VideoDriverMpv,
)

# what mpv 0.41 says its defaults are, of the options picture quality sets
MPV_DEFAULTS = {
    "scale": "lanczos",
    "dscale": "hermite",
    "dither": "fruit",
    "correct-downscaling": True,
    "linear-downscaling": True,
    "sigmoid-upscaling": True,
    "hdr-compute-peak": "auto",
    "allow-delayed-peak-detect": False,
}


class FakeMpv:
    chapter_list = None
    mpv_version = "mpv v0.37.0"

    def __init__(self, **options):
        self.options = options
        self.commands = []
        self.callbacks = {}
        self.frame_says = "no"
        self.frames_read = 0
        self.time_says = "1.5"
        self.times_read = 0
        self.track_list = []
        self.audio_device_list = []
        self.is_terminated = False
        self.duration = 20.0
        self.event_callback = None
        self.observers = {}
        self._event_handle = "event handle"

    def register_event_callback(self, callback):
        self.event_callback = callback

    def observe_property(self, name, handler):
        self.observers[name] = handler

    def unobserve_property(self, name, handler):
        assert self.observers.pop(name) == handler

    def option_info(self, name):
        if name == "deinterlace":
            return {"type": "Choice", "choices": ["no", "yes", "auto"]}

        if name in MPV_DEFAULTS:
            return {"type": "Flag", "default-value": MPV_DEFAULTS[name]}

        return {"type": "Float"}

    def command(self, *args):
        self.commands.append(args)

    def command_async(self, *args, callback=None, **_kwargs):
        if args[:2] == ("expand-text", "${=time-pos:}"):
            self.times_read += 1
            callback(None, self.time_says)
            return

        if args[0] == "expand-text":
            self.frames_read += 1
            callback(None, self.frame_says)
            return

        self.commands.append(args)
        self.callbacks[args] = callback

    def terminate(self):
        self.is_terminated = True


def mpv_module():
    return SimpleNamespace(
        MPV=lambda log_handler=None, loglevel=None, **options: FakeMpv(**options),
        MpvEventID=SimpleNamespace(
            FILE_LOADED=8, PLAYBACK_RESTART=21, END_FILE=7, HOOK=25
        ),
        MpvEventEndFile=SimpleNamespace(ERROR=4),
        ShutdownError=RuntimeError,
        backend=MagicMock(),
    )


def make_player(
    skip_frames=False,
    direct_rendering=True,
    is_software=False,
    is_live=False,
    is_audio_only=False,
    hwdec="auto",
    uri="file.mp4",
    media=None,
    cpu_when_low=False,
    wid=None,
    picture_quality=MpvPictureQuality.FAST,
    conf=None,
    **video,
):
    """`media`: more of the MediaInput."""

    media_input = MediaInput(
        uri=uri,
        is_live=is_live,
        is_audio_only=is_audio_only,
        size=(100, 100),
        video=Video(uri=uri, **video),
        **(media or {}),
    )
    return MpvPlayer(
        mpv_module(),
        media_input,
        hwdec=hwdec,
        wake_renderer=MagicMock(),
        skip_frames=skip_frames,
        direct_rendering=direct_rendering,
        is_software=is_software,
        cpu_when_low=cpu_when_low,
        wid=wid,
        picture_quality=picture_quality,
        conf=conf,
    )


def deinterlace_told(player):
    told = []

    for command in player.mpv.commands:
        if command[0] == "set" and command[1] in {"deinterlace", "hwdec"}:
            told.append(command[1:])
        elif command[:2] == ("vf", "set"):
            told.append(("vf", command[2]))

    return told


def tell_file_loaded(player):
    file_loaded = player._mpv_module.MpvEventID.FILE_LOADED

    player._on_event(SimpleNamespace(event_id=SimpleNamespace(value=file_loaded)))


def tell_restart(player):
    restart = player._mpv_module.MpvEventID.PLAYBACK_RESTART

    player._on_event(SimpleNamespace(event_id=SimpleNamespace(value=restart)))


BY_NAME = {
    "deinterlace": VideoDeinterlace.ON,
    "deinterlace_mode": VideoDeinterlaceMode.YADIF,
}


def playing_at(player, dims=(1920, 1080), shown=(1920, 1080)):
    """All of the picture on show."""

    player.start((100, 100))
    player._on_video_params("video-params", {"dw": dims[0], "dh": dims[1]})
    player.set_shown_size(shown, dims)


def preloaded(player):
    player._on_event(
        SimpleNamespace(event_id=SimpleNamespace(value=25), data=SimpleNamespace(id=7))
    )


def hook_answered(player):
    continued = player._mpv_module.backend.mpv_hook_continue

    continued.assert_called_once()

    return continued.call_args.args[1].value == 7


def video_tracks(player):
    player.mpv.track_list = [
        {"type": "video", "id": 1, "demux-w": 640, "demux-h": 360, "codec": "h264"}
    ]


def vid_told(player):
    return [command for command in player.mpv.commands if command[:2] == ("set", "vid")]


def make_driver(full_size=lambda: (0, 0), is_on_show=lambda: True):
    return VideoDriverMpv(
        render_service=MagicMock(),
        hwdec="auto",
        is_software=False,
        cpu_when_low=False,
        surface=MagicMock(),
        pane_box=lambda: (100, 100),
        full_size=full_size,
        is_on_show=is_on_show,
    )


def driver_playing(fps=None):
    driver = make_driver()
    driver._player = make_player()
    driver._media = Media(
        length=20_000,
        video_tracks={
            1: VideoTrack(
                video_dimensions=(640, 360),
                fps=fps,
                bitrate=0,
                language=None,
                description=None,
                codec="h264",
            )
        },
        audio_tracks={},
        cur_video_track_id=1,
    )

    return driver


def driver_for_screenshots(shown=(320, 180), full=(1920, 1080)):
    driver = make_driver(full_size=lambda: full)
    driver._player = make_player()
    driver._player.hold_render_size = MagicMock()
    driver._rendered = MagicMock()
    driver._surface.frame_size.return_value = shown

    driver.taken = []
    driver.screenshot_taken.connect(driver.taken.append)

    return driver


def audio_player(track_list=(), **video_fields):
    player = make_player(**video_fields)
    player.mpv.track_list = list(track_list)
    player.emitted = []
    player.tracks_changed.connect(player.emitted.append)

    return player


VIDEO_TRACK = {"type": "video", "id": 1, "selected": True}


def option_sets(player):
    return [command[1:] for command in player.mpv.commands if command[0] == "set"]


def filters_sent(player) -> list[str]:
    return [
        command[2] for command in player.mpv.commands if command[:2] == ("vf", "set")
    ]


def software_player(file_turn=0, **video):
    player = make_player(is_software=True, hwdec="no", **video)
    # as mpv lists it while it preloads: nothing selected yet
    player.mpv.track_list = [{"type": "video", "id": 1, "demux-rotation": file_turn}]

    return player


def stream_player(stream_audio=None, http_headers=None, is_live=False, **media):
    return make_player(
        is_live=is_live,
        uri="http://proxy/video",
        media={
            "stream_audio": stream_audio,
            "http_headers": http_headers or {},
            "is_proxied": True,
            **media,
        },
    )


def live_driver():
    driver = driver_playing()
    driver._player = stream_player(is_live=True)
    driver._is_load_reported = True

    return driver
