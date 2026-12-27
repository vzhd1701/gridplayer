"""Where yt-dlp writes the file it tries a format out in (#347): the system's
temporary folder, not the working one, which on Windows is the install
folder when the app is started from its shortcut."""

import contextlib
import tempfile
from pathlib import Path

from yt_dlp import YoutubeDL

from gridplayer.utils.net.network import ytdl_temp_opts
from gridplayer.utils.url_resolve import resolver_yt_dlp
from gridplayer.utils.url_resolve.resolver_yt_dlp import YoutubeDLResolver


def test_yt_dlp_takes_the_temporary_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    with YoutubeDL({"quiet": True, **ytdl_temp_opts()}) as ydl:
        temp = ydl.get_output_path("temp")

    assert Path(temp) == Path(tempfile.gettempdir())


def test_the_resolver_gives_it(mocker):
    params = {}

    class _FakeYoutubeDL:
        def __init__(self, opts):
            params.update(opts)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=False, ie_key=None):
            return {"_type": "video", "id": "a", "formats": [{"url": "x"}]}

    mocker.patch.object(resolver_yt_dlp, "YoutubeDL", _FakeYoutubeDL)
    mocker.patch.object(resolver_yt_dlp, "ytdl_network_opts", return_value={})
    mocker.patch.object(resolver_yt_dlp, "ytdl_js_runtimes", return_value=None)
    mocker.patch.object(
        resolver_yt_dlp, "ytdl_cookies", return_value=contextlib.nullcontext({})
    )

    assert YoutubeDLResolver("https://www.youtube.com/watch?v=a")._video_info

    assert params["paths"] == ytdl_temp_opts()["paths"]
