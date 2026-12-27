"""Which of what is copied is a link to a video, told by its look alone."""

import re
from urllib.parse import urlsplit

from gridplayer.models.video_uri import URL_ALLOWED_SCHEMES, URL_MAX_LENGTH
from gridplayer.params.extensions import has_extension
from gridplayer.params.settings_fields.kinds import split_texts
from gridplayer.utils.net.cookies import is_of_site

# those a browser comes across. Not every kind the player opens: a link to
# main.ts or disc.iso is hardly ever to a video
VIDEO_EXT = frozenset(
    (
        "3gp",
        "avi",
        "f4v",
        "flv",
        "m2ts",
        "m4v",
        "mkv",
        "mov",
        "mp4",
        "mpeg",
        "mpg",
        "ogv",
        "webm",
        "wmv",
    )
)
FILE_EXT = VIDEO_EXT | {"m3u8", "mpd"}


def link_in(text: str) -> str | None:
    """The link copied, if a link is all that was."""

    text = text.strip()

    if len(text) > URL_MAX_LENGTH or re.search(r"\s", text):
        return None

    try:
        parts = urlsplit(text)
    except ValueError:
        return None

    return text if parts.scheme in URL_ALLOWED_SCHEMES and parts.hostname else None


def is_to_file(link: str) -> bool:
    """Whether it is to a video file or a stream."""

    parts = urlsplit(link)
    return parts.scheme not in {"http", "https"} or has_extension(parts.path, FILE_EXT)


def is_from_site(link: str, sites: str) -> bool:
    """Whether it is to something on one of these sites, not to its front
    page."""

    parts = urlsplit(link)
    if not parts.path.strip("/"):
        return False

    host = parts.hostname or ""
    path = _as_folder(parts.path)

    return any(
        is_of_site(host, site) and path.startswith(folder)
        for site, folder in _sites_in(sites)
    )


def clean_site(typed: str) -> str:
    """A site as the list has it: its host, and the folder on it if one was
    typed. Of a link pasted only the host, as it is to one video there."""

    address = re.split(r"[?#]", re.sub(r"^\w+://", "", typed.strip()))[0]
    host, _, path = address.partition("/")
    host = host.partition(":")[0].lower().removeprefix("www.").strip(".")
    folder = path.strip("/")

    return f"{host}/{folder}" if host and folder and "://" not in typed else host


def is_site(site: str) -> bool:
    return re.fullmatch(r"[\w-]+(\.[\w-]+)+(/.*)?", site) is not None


def _sites_in(sites: str) -> list[tuple[str, str]]:
    """Each host and the folder on it."""

    parts = [clean_site(site).partition("/") for site in split_texts(sites)]
    return [(host, _as_folder(folder)) for host, _, folder in parts if host]


def _as_folder(path: str) -> str:
    """For /video to be in /video, and /videos not."""

    path = path.strip("/")
    return f"/{path}/" if path else "/"
