"""A subtitle the site offers for a video: a link to it, not yet fetched."""

from dataclasses import dataclass, field
from enum import StrEnum

from gridplayer.models.stream import HashableDict


class SiteSubtitleKind(StrEnum):
    # written by people, in whatever language they wrote them in
    OWN = "own"
    # the speech written out by the site, in the video's own language
    AUTO = "auto"
    # those, machine translated into another language
    TRANSLATED = "translated"


@dataclass(frozen=True)
class SiteSubtitle:
    # the language's tag, as the site gives it: "en", "pt-BR", "zh-Hans"
    language: str
    kind: SiteSubtitleKind
    # the one format of it to fetch, and what it is (srt, vtt...)
    url: str
    ext: str
    # what the site calls the language, where it says: "Portuguese (Brazil)"
    name: str | None = None
    # what the site wants it fetched with, as yt-dlp found
    headers: HashableDict = field(default_factory=HashableDict, compare=False)
