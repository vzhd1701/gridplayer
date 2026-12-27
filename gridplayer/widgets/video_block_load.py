"""What belongs to one load of a video block's video, and to no other: what
was found out about it, and what its player was opened with.

Made anew as a load starts, and as another video is put in the cell, so that
nothing of the one before is left to be cleared. One stopped or failed keeps
its load until then: its error's Details tell of it.
"""

from dataclasses import dataclass, field
from pathlib import Path

from gridplayer.models.chapter import Chapter
from gridplayer.models.site_subtitle import SiteSubtitle
from gridplayer.models.stream import Streams
from gridplayer.models.subtitle_selection import SubtitleSite
from gridplayer.models.video_picture import VideoPicture
from gridplayer.params.static import VideoTransform


@dataclass(frozen=True)
class OpenedStream:
    """The one of a link's streams the player was opened with, as opposed to
    what was asked for: another for every change of quality or of dub."""

    quality: str | None = None
    audio_language: str | None = None

    # the proxy's URLs of it, for what it was told fetching them, and from
    # when (time.monotonic); the sound's, where the driver opens it apart
    proxied_urls: tuple[str, ...] = ()
    sound_url: str | None = None
    opened_at: float = 0.0

    # opened by VLC's adaptive demuxer, the one that turns seeks down; see
    # SEEK_RETRIES in video_block_seek
    is_adaptive: bool = False


@dataclass
class VideoLoad:
    # what is played: the link in a .strm file the cell is on, read each time
    # it loads. None for the file or link itself, and until it is read
    played_uri: Path | str | None = None

    # what its site says of a link, kept through a change of quality or of
    # dub: how long it is, to know its chapters and SponsorBlock's segments
    # by, and the ID SponsorBlock knows a YouTube video by
    streams: Streams = field(default_factory=Streams)
    site_length_ms: int = 0
    youtube_id: str | None = None
    site_chapters: tuple[Chapter, ...] = ()
    site_subtitles: tuple[SiteSubtitle, ...] = ()

    # the site's word, then the player's; until then, as it was when the same
    # video is played again
    is_live: bool = False

    stream: OpenedStream = field(default_factory=OpenedStream)

    # the audio file it was opened with, which libVLC holds on to until the
    # next load whatever track is picked meanwhile
    audio_file: Path | None = None

    # the subtitle files the player has been handed so far, in the order it
    # was handed them, which is the order their tracks come back in. More
    # than one is allowed here: each arrives as a track of its own wearing
    # the name of the file it came from. And those of them that are the
    # site's, and which each is
    subtitle_files: list[Path] = field(default_factory=list)
    site_subtitle_files: dict[Path, SubtitleSite] = field(default_factory=dict)

    # the site's subtitle handed over as the video started, put on screen
    # without a seek once its track is in; see SubtitleControl.loaded
    is_subtitle_shown_quietly: bool = False

    # the picture and transform it was opened with: one changed while it
    # loads is sent once it's up
    picture: VideoPicture | None = None
    transform: VideoTransform | None = None
