import logging
import re
from collections.abc import Iterator
from enum import auto
from fnmatch import fnmatchcase
from urllib.parse import urlparse

from pydantic import BaseModel, RootModel

from gridplayer.params.static import AutoName

logger = logging.getLogger(__name__)

# inline flags, as (?i) or (?i)(?s), which Python takes only at the start
# of a regex
_GLOBAL_FLAGS = re.compile(r"^(?:\(\?[aiLmsux]+\))+")

# the broken regexes already told of in the log
_warned: set[str] = set()


class ResolverPatternType(AutoName):
    WILDCARD_HOST = auto()
    WILDCARD_URL = auto()
    REGEX = auto()
    DISABLED = auto()


# what compiling a regex raises besides re.error: a repeat too big to count
# ("a{4294967296}"), groups nested too deep
_REGEX_ERRORS = (re.error, OverflowError, RecursionError)


def regex_error(pattern: str) -> str | None:
    """Why a URL Regex pattern can't be used, or None if it can."""

    try:
        re.compile(pattern)
    except _REGEX_ERRORS as e:
        return str(e) or type(e).__name__

    return None


def anchored_regex(pattern: str) -> str:
    """A regex that matches anywhere in a link made to match only from its
    start, as one saved when regexes were matched that way.

    A pattern without | that starts with ^ is that already. Otherwise ^
    goes in front, after any flags, and around the whole of it where a |
    would leave the alternatives after it free. In a verbose one, (?x), the
    group's ) goes on a line of its own, past a # comment the pattern may
    end with. One the ^ would still break is kept as it was.
    """

    if not pattern.strip():
        return pattern

    flags_match = _GLOBAL_FLAGS.match(pattern)
    flags = flags_match.group() if flags_match else ""
    body = pattern[len(flags) :]

    if "|" not in body:
        if body.startswith("^"):
            return pattern
        anchored = f"{flags}^{body}"
    else:
        end = "\n)" if "x" in flags else ")"
        anchored = f"{flags}^(?:{body}{end}"

    if regex_error(anchored) is not None and regex_error(pattern) is None:
        return pattern

    return anchored


class ResolverPattern(BaseModel):
    """A link this resolver is tried first for.

    A wildcard covers the whole link and doesn't mind case: fnmatch ignored
    it on Windows only, so the same pattern matched one link there and
    missed it elsewhere. A regex may match anywhere in the link (^ and $
    tie it to an end) and minds case unless it starts with (?i).
    """

    pattern: str
    pattern_type: ResolverPatternType
    # a resolver's id, as utils/url_resolve/resolvers.py has them
    resolver: str

    def is_match(self, url: str) -> bool:
        if self.pattern.strip() == "":
            return False

        if self.pattern_type == ResolverPatternType.WILDCARD_HOST:
            return self._match_wildcard_host(url)
        elif self.pattern_type == ResolverPatternType.WILDCARD_URL:
            return self._match_wildcard_url(url)
        elif self.pattern_type == ResolverPatternType.REGEX:
            return self._match_regex(url)

        return False

    @property
    def error(self) -> str | None:
        """Why this pattern can't be used, or None if it can."""

        if self.pattern_type == ResolverPatternType.REGEX:
            return regex_error(self.pattern)

        return None

    def _match_wildcard_host(self, url: str) -> bool:
        # lower case already; None for a link with no host, as a magnet,
        # and ValueError for a broken one, as http://[foo/
        try:
            hostname = urlparse(url).hostname
        except ValueError:
            return False

        if not hostname:
            return False

        pattern = self.pattern.lower()

        if pattern.startswith("*."):
            return fnmatchcase(hostname, pattern) or fnmatchcase(hostname, pattern[2:])

        if pattern.startswith("**."):
            return fnmatchcase(hostname, pattern[1:])

        return fnmatchcase(hostname, pattern)

    def _match_wildcard_url(self, url: str) -> bool:
        return fnmatchcase(url.lower(), self.pattern.lower())

    def _match_regex(self, url: str) -> bool:
        try:
            return re.search(self.pattern, url) is not None
        except _REGEX_ERRORS as e:
            if self.pattern not in _warned:
                _warned.add(self.pattern)
                logger.warning("Resolver pattern %r skipped: %s", self.pattern, e)
            return False


class ResolverPatterns(RootModel):
    root: list[ResolverPattern]

    # a setting's own way through its items, not a model's through its fields
    def __iter__(self) -> Iterator[ResolverPattern]:  # ty: ignore[incompatible-method-override]
        return iter(self.root)

    def __getitem__(self, item: int) -> ResolverPattern:
        return self.root[item]

    def get_resolver(self, url: str) -> str | None:
        for pattern in self.root:
            if pattern.is_match(url):
                return pattern.resolver

        return None

    def anchored(self) -> "ResolverPatterns":
        """These, their regexes matching only from the start of a link."""

        return ResolverPatterns(
            [
                pattern.model_copy(update={"pattern": anchored_regex(pattern.pattern)})
                if pattern.pattern_type == ResolverPatternType.REGEX
                else pattern
                for pattern in self.root
            ]
        )
