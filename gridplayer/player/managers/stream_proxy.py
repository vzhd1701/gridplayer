from collections.abc import Callable, Mapping
from threading import Lock
from typing import TYPE_CHECKING, Any

from gridplayer.models.stream import Stream
from gridplayer.player.managers.base import ManagerBase

if TYPE_CHECKING:
    from gridplayer.utils.stream_proxy.server import ProxyFailure
    from gridplayer.utils.stream_proxy.stream_proxy import StreamProxy


class StreamProxyManager(ManagerBase):
    name = "stream_proxy"

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._stream_proxy_lock = Lock()
        self._stream_proxy: StreamProxy | None = None

    @property
    def stream_proxy(self) -> "StreamProxy":
        with self._stream_proxy_lock:
            if self._stream_proxy is None:
                # the proxy is built on streamlink, which is slow to import,
                # and most sessions never play a stream through it
                from gridplayer.utils.stream_proxy.stream_proxy import StreamProxy

                self._stream_proxy = StreamProxy(parent=self)
                self._stream_proxy.start()

        return self._stream_proxy

    @property
    def commands(self) -> Mapping[str, Callable[..., object]]:
        return {
            "add_stream": self.cmd_add_stream,
            "stream_failure": self.cmd_stream_failure,
        }

    def cmd_add_stream(self, stream: Stream) -> str:
        return self.stream_proxy.add_stream(stream)

    def cmd_stream_failure(self, url: str) -> "ProxyFailure | None":
        """What the stream behind a URL of the proxy's last could not be
        fetched for, None for nothing; never starting the proxy to say."""

        with self._stream_proxy_lock:
            proxy = self._stream_proxy

        if proxy is None:
            return None

        return proxy.server.failure_of(url)

    def cleanup(self) -> None:
        if self._stream_proxy is not None:
            self._stream_proxy.cleanup()
            self._stream_proxy = None
