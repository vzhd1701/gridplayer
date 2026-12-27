"""Whether a newer GridPlayer is out, asked of the project's GitHub releases.

Only ever asked for: the check is off until the user turns it on, and then
runs at most once a day, week or month, as they chose. A package that
updates itself (Flathub, the Snap Store, Scoop) is no special case: whoever
has one simply leaves the check off.

A release is a tag "vX.Y.Z". A development build is the one pre-release
tagged "continuous", moved to each new build, and named after the version
it reports (.github/workflows/prerelease_github.yml): "X.Y.Z.dev.<short
sha>", built after X.Y.Z's release, so before the next one. Where that
can't tell two apart (a development build of the version that runs), GitHub
is asked how their commits stand: one built from the release's own commit
is no newer than the release.

What goes out is the request, with the network settings everything else here
uses: nothing about the user or their videos.
"""

import json
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http import HTTPStatus

from gridplayer.params.static import UpdateInterval
from gridplayer.version import __app_url__, __version__

REPO_API_URL = __app_url__.replace(
    "https://github.com/", "https://api.github.com/repos/"
)
LATEST_RELEASE_URL = f"{REPO_API_URL}/releases/latest"
DEV_BUILD_URL = f"{REPO_API_URL}/releases/tags/continuous"
# how one commit stands to another, base...head
COMPARE_URL = REPO_API_URL + "/compare/{BASE}...{HEAD}?per_page=1"

API_HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}

# a release's description is a changelog: a few kilobytes, and nothing here
# needs more than its first fields
MAX_ANSWER_BYTES = 1024 * 1024

# What a comparison says of the head, against the base. Read out of the
# text rather than parsed: the answer lists every file changed, which may be
# more than is read of it, and the status comes before them. The files'
# own statuses are other words.
COMPARE_STATUS_PATTERN = re.compile(
    r'"status"\s*:\s*"(ahead|behind|identical|diverged)"'
)

INTERVALS = {
    UpdateInterval.DAILY: timedelta(days=1),
    UpdateInterval.WEEKLY: timedelta(days=7),
    UpdateInterval.MONTHLY: timedelta(days=30),
}

VERSION_PATTERN = re.compile(r"(\d+)\.(\d+)\.(\d+)(?:\.dev\.([0-9a-f]+))?")


@dataclass(frozen=True)
class Version:
    numbers: tuple[int, int, int]
    # the short commit of a development build, empty for a release
    commit: str = ""

    @property
    def is_dev(self) -> bool:
        return bool(self.commit)

    @property
    def order(self) -> tuple:
        """A development build of X.Y.Z comes after X.Y.Z, before the next."""

        return (*self.numbers, self.is_dev)

    @property
    def git_ref(self) -> str:
        """What git knows it by: its commit, or the release's tag."""

        return self.commit or f"v{self}"

    def __str__(self) -> str:
        numbers = ".".join(str(n) for n in self.numbers)

        return f"{numbers}.dev.{self.commit}" if self.is_dev else numbers


@dataclass(frozen=True)
class Release:
    version: Version
    # its page, where the files are
    url: str


def parse_version(text: str) -> Version | None:
    m = VERSION_PATTERN.search(text or "")
    if m is None:
        return None

    return Version(
        numbers=(int(m.group(1)), int(m.group(2)), int(m.group(3))),
        commit=m.group(4) or "",
    )


def is_due(last_check: float, interval: UpdateInterval, now: datetime) -> bool:
    """Whether the time chosen has passed since the last answer. A clock
    set back since then counts as time passed, not as time to wait, and a
    time that makes no sense as none."""

    if not last_check:
        return True

    try:
        last = datetime.fromtimestamp(last_check, UTC)
    except (OverflowError, OSError, ValueError):
        return True

    return now < last or now - last >= INTERVALS[interval]


def is_newer(
    release: Release,
    current: str = __version__,
    compare: Callable[[str, str], str | None] | None = None,
) -> bool:
    """Whether a release is one to tell the user about, against what runs.

    A development build of the version that runs is newer if its commit
    comes after this one's, as compare(base, head) says: "ahead",
    "behind", "identical" or "diverged".
    """

    theirs = release.version
    ours = parse_version(current)

    if ours is None:
        return False

    if theirs.numbers != ours.numbers or not theirs.is_dev:
        return theirs.order > ours.order

    if theirs.commit == ours.commit:
        return False

    compare = compare or compare_on_github

    return compare(ours.git_ref, theirs.git_ref) == "ahead"


def newest(releases: Iterable[Release | None]) -> Release | None:
    """The newest of the releases, by their versions."""

    known = [r for r in releases if r is not None]

    if not known:
        return None

    return max(known, key=lambda r: r.version.order)


def parse_release(answer: dict, is_dev: bool) -> Release | None:
    """A release as GitHub describes it, or None where it's not one to offer."""

    if answer.get("draft"):
        return None

    # a development build's tag stays put, its name says which build it is
    version = parse_version(answer.get("name" if is_dev else "tag_name") or "")

    if version is None or version.is_dev != is_dev:
        return None

    return Release(version=version, url=answer.get("html_url") or "")


def newer_release(include_dev: bool) -> Release | None:
    """The newest release out, a development build too if asked for, if
    it's newer than what runs.

    Raises what went wrong on the way. GitHub having no development build
    out isn't that: there is just none to offer.
    """

    releases = [_fetch_release(LATEST_RELEASE_URL, is_dev=False)]

    if include_dev:
        releases.append(_fetch_release(DEV_BUILD_URL, is_dev=True))

    release = newest(releases)

    return release if release is not None and is_newer(release) else None


def compare_on_github(base: str, head: str) -> str | None:
    """How one commit stands to another, or None where GitHub doesn't know
    one of them, as a build from a commit never pushed."""

    status, data = _fetch(COMPARE_URL.format(BASE=base, HEAD=head))

    if status == HTTPStatus.NOT_FOUND:
        return None

    m = COMPARE_STATUS_PATTERN.search(data.decode("utf-8", errors="replace"))

    return m.group(1) if m else None


def _fetch_release(url: str, is_dev: bool) -> Release | None:
    status, data = _fetch(url)

    if status == HTTPStatus.NOT_FOUND:
        return None

    answer = json.loads(data)
    if not isinstance(answer, dict):
        raise TypeError("Not a release")

    return parse_release(answer, is_dev)


def _fetch(url: str) -> tuple[int, bytes]:
    """GitHub's answer, a missing one too; any other refusal raises."""

    # not at the top: pulling in any part of streamlink imports all of it
    from gridplayer.utils.net.network import (
        HTTPStatusError,
        fetch_capped,
        thread_session,
    )

    status, data = fetch_capped(
        thread_session(), url, MAX_ANSWER_BYTES, headers=API_HEADERS
    )

    if status not in {HTTPStatus.OK, HTTPStatus.NOT_FOUND}:
        raise HTTPStatusError(status)

    return status, data
