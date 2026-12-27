import logging
from abc import ABC, abstractmethod
from collections.abc import Callable

from streamlink import PluginError

from gridplayer.models.chapter import Chapter
from gridplayer.models.media_list import ItemDetails
from gridplayer.models.site_subtitle import SiteSubtitle
from gridplayer.models.stream import (
    HashableDict,
    Stream,
    Streams,
    StreamSessionOpts,
)
from gridplayer.utils.net.http_in_playlists import allow_http_in_playlists
from gridplayer.utils.net.network import needs_relay
from gridplayer.utils.url_resolve.static import BadURLException, ResolvedVideo
from gridplayer.utils.url_resolve.stream_detect import is_http_live_stream

# every resolver is a subclass of this, so no playlist is read before it
allow_http_in_playlists()

# every URL relayed this way shares one session: they carry no headers of
# their own, so there is nothing to tell them apart by
DIRECT_SERVICE = "direct"


class ResolverBase(ABC):
    def __init__(
        self,
        url: str,
        headers: dict[str, str] | None = None,
        progress: Callable[..., None] | None = None,
    ) -> None:
        self._log = logging.getLogger(self.__class__.__name__)

        self.url = url

        # what the link is to be fetched with on top of the settings: the
        # user agent and referrer a channel list gives for it
        self.headers = HashableDict(headers or {})

        # told how many videos are read so far of a list the link turns out
        # to be, where the resolver can tell: ("items", count)
        self.progress = progress

    @property
    @abstractmethod
    def title(self) -> str: ...

    @property
    @abstractmethod
    def is_live(self) -> bool: ...

    @property
    @abstractmethod
    def streams(self) -> Streams: ...

    @property
    def chapters(self) -> tuple[Chapter, ...]:
        """The chapters the site lists, where the resolver can tell."""

        return ()

    @property
    def duration_ms(self) -> int:
        """How long the site says the video is, 0 where it does not say."""

        return 0

    @property
    def youtube_id(self) -> str | None:
        """The ID of a YouTube video that is not live, where the resolver can tell."""

        return None

    @property
    def details(self) -> ItemDetails | None:
        """What the site says of the video: its channel, views, when it was
        put up and its picture, where the resolver can tell."""

        return None

    @property
    def subtitles(self) -> tuple[SiteSubtitle, ...]:
        """The subtitles the site has for the video, where the resolver can tell."""

        return ()

    @staticmethod
    @abstractmethod
    def is_able_to_handle(url: str) -> bool: ...

    @staticmethod
    def is_only_one_for(url: str) -> bool:
        """Whether the link is this one's alone: no other is tried for it,
        whatever the settings put first."""

        return False

    def resolve(self) -> ResolvedVideo:
        return ResolvedVideo(
            title=self.title,
            streams=self.streams,
            is_live=self.is_live,
            chapters=self.chapters,
            duration_ms=self.duration_ms,
            youtube_id=self.youtube_id,
            details=self.details,
            subtitles=self.subtitles,
        )


class DirectResolver(ResolverBase):
    @property
    def title(self) -> str:
        return self.url

    @property
    def is_live(self) -> bool:
        try:
            return is_http_live_stream(self.url, session_headers=self.headers)
        except PluginError:
            raise BadURLException(f"Cannot open URL {self.url}")

    @property
    def streams(self) -> Streams:
        """The URL as it stands, unless fetching it takes more than VLC has.

        libVLC's http access offers a referrer and a user agent and
        nothing else: no cookie, no proxy it honours everywhere, no
        address family. A URL that needs any of those is fetched by the
        proxy and relayed instead of being handed over. The relay is not
        free, so it is only put in the way where something would
        otherwise be quietly dropped.
        """

        if not needs_relay(self.url):
            return Streams({"generic": Stream(url=self.url, protocol="direct")})

        self._log.debug("URL needs more than VLC has, relaying it through the proxy")

        return Streams(
            {
                "generic": Stream(
                    url=self.url,
                    protocol="http",
                    session=StreamSessionOpts(
                        service=DIRECT_SERVICE,
                        session_headers=self.headers,
                    ),
                )
            }
        )

    @staticmethod
    def is_able_to_handle(url: str) -> bool:
        return True
