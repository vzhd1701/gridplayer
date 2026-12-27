"""What a package on PyPI asks of the Python and the packages it runs with.

Enough of PEP 440 and PEP 508 to tell whether a yt-dlp found on PyPI can
run with the packages GridPlayer ships (utils/ytdlp/ytdlp_update.py). `packaging`
does all of it, but isn't among what GridPlayer ships, and what is asked
here is little: versions made of numbers, the usual comparisons, and the
markers PyPI's requirements are written with.

Where something here can't be read, the answer is the careful one: a
version or a specifier not understood doesn't fit, a marker not understood
applies.
"""

import os
import platform
import re
import sys
from dataclasses import dataclass

RELEASE_PATTERN = re.compile(r"^\s*v?(\d+(?:\.\d+)*)")

# a release's suffix that makes it come before the release itself
PRE_RELEASE_PATTERN = re.compile(r"(a|b|c|rc|alpha|beta|pre|preview|dev)\d*", re.I)

CLAUSE_PATTERN = re.compile(r"^\s*(~=|===|==|!=|<=|>=|<|>)\s*([^\s,]+)\s*$")

REQUIREMENT_PATTERN = re.compile(
    r"^\s*(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?"
    r"\s*\(?(?P<spec>[^;()]*)\)?\s*(?:;\s*(?P<marker>.*))?$"
)

MARKER_TOKEN_PATTERN = re.compile(
    r"""\s*(\(|\)|not\s+in\b|in\b|and\b|or\b|===|==|!=|<=|>=|~=|<|>"""
    r"""|"[^"]*"|'[^']*'|[A-Za-z_][A-Za-z0-9_.]*)"""
)

# marker variables compared as versions, not as text
VERSION_MARKERS = frozenset(
    {"python_version", "python_full_version", "implementation_version"}
)

COMPARISONS = ("===", "==", "!=", "<=", ">=", "~=", "<", ">")


class MarkerError(ValueError):
    pass


@dataclass(frozen=True)
class Requirement:
    name: str
    specifier: str
    marker: str | None


def normalized_name(name: str) -> str:
    """As PyPI compares names (PEP 503): yt_dlp, yt-dlp and YT.DLP are one."""

    return re.sub(r"[-_.]+", "-", name).lower()


def release(version: str) -> tuple[int, ...] | None:
    """The numbers a version starts with: 2026.12.06 is (2026, 12, 6), and so
    is 2026.12.6. None where it starts with none."""

    m = RELEASE_PATTERN.match(version or "")
    if m is None:
        return None

    return tuple(int(n) for n in m.group(1).split("."))


def is_pre_release(version: str) -> bool:
    """A development, alpha, beta or candidate build: yt-dlp's nightlies are
    "2026.12.10.232943.dev0"."""

    m = RELEASE_PATTERN.match(version or "")
    rest = version[m.end() :] if m else version

    return bool(PRE_RELEASE_PATTERN.search(rest or ""))


def version_key(version: str) -> tuple | None:
    """What versions are sorted by: their numbers, padded so that 1.0 is 1,
    and a pre-release before the release of the same numbers."""

    numbers = release(version)
    if numbers is None:
        return None

    return (*_padded(numbers, 8), 0 if is_pre_release(version) else 1)


def satisfies(version: str, specifier: str) -> bool:
    """Whether a version is one a specifier as ">=2.32.2,<3" takes. Empty
    takes any."""

    for clause in specifier.split(","):
        if not clause.strip():
            continue

        m = CLAUSE_PATTERN.match(clause)
        if m is None or not _clause_satisfied(version, m.group(1), m.group(2)):
            return False

    return True


def parse_requirement(text: str) -> Requirement | None:
    """A line of Requires-Dist, as "requests<3,>=2.32.2; extra == 'default'"."""

    m = REQUIREMENT_PATTERN.match(text or "")
    if m is None:
        return None

    return Requirement(
        name=normalized_name(m.group("name")),
        specifier=m.group("spec").strip(),
        marker=(m.group("marker") or "").strip() or None,
    )


def marker_environment(extra: str = "") -> dict[str, str]:
    """The values markers are judged by, for this Python, asked as if
    installing with an extra."""

    return {
        "python_version": "{}.{}".format(*sys.version_info[:2]),
        "python_full_version": platform.python_version(),
        "implementation_name": sys.implementation.name,
        "implementation_version": platform.python_version(),
        "platform_python_implementation": platform.python_implementation(),
        "os_name": os.name,
        "sys_platform": sys.platform,
        "platform_system": platform.system(),
        "platform_machine": platform.machine(),
        "platform_release": platform.release(),
        "extra": extra,
    }


def evaluate_marker(marker: str, environment: dict[str, str]) -> bool:
    """Whether a marker holds here. Raises MarkerError where it can't be
    read."""

    tokens = _marker_tokens(marker)
    value, at = _or_expression(tokens, 0, environment)

    if at != len(tokens):
        raise MarkerError(f"Unexpected {tokens[at]!r} in {marker!r}")

    return value


def applies(requirement: Requirement, extras: tuple[str, ...]) -> bool:
    """Whether a requirement is one installing with these extras would
    bring. One whose marker can't be read is taken as applying."""

    if requirement.marker is None:
        return True

    try:
        return any(
            evaluate_marker(requirement.marker, marker_environment(extra))
            for extra in ("", *extras)
        )
    except MarkerError:
        return True


def _padded(numbers: tuple[int, ...], length: int) -> tuple[int, ...]:
    return numbers + (0,) * (length - len(numbers))


def _clause_satisfied(version: str, op: str, wanted: str) -> bool:
    if op == "===":
        return version.strip() == wanted

    if wanted.endswith(".*"):
        if op not in {"==", "!="}:
            return False

        prefix = release(wanted[:-2])
        numbers = release(version)

        if prefix is None or numbers is None:
            return False

        is_match = _padded(numbers, len(prefix))[: len(prefix)] == prefix

        return is_match if op == "==" else not is_match

    ours, theirs = version_key(version), version_key(wanted)

    if ours is None or theirs is None:
        return False

    if op == "~=":
        prefix = (release(wanted) or ())[:-1]

        if not prefix:
            return False

        numbers = release(version) or ()

        return ours >= theirs and numbers[: len(prefix)] == prefix

    return {
        "==": ours == theirs,
        "!=": ours != theirs,
        "<=": ours <= theirs,
        ">=": ours >= theirs,
        "<": ours < theirs,
        ">": ours > theirs,
    }[op]


def _marker_tokens(marker: str) -> list[str]:
    tokens = []
    at = 0

    while at < len(marker):
        if marker[at:].strip() == "":
            break

        m = MARKER_TOKEN_PATTERN.match(marker, at)
        if m is None:
            raise MarkerError(f"Can't read {marker!r}")

        tokens.append(re.sub(r"\s+", " ", m.group(1)))
        at = m.end()

    return tokens


def _or_expression(
    tokens: list[str], at: int, environment: dict[str, str]
) -> tuple[bool, int]:
    value, at = _and_expression(tokens, at, environment)

    while at < len(tokens) and tokens[at] == "or":
        right, at = _and_expression(tokens, at + 1, environment)
        value = value or right

    return value, at


def _and_expression(
    tokens: list[str], at: int, environment: dict[str, str]
) -> tuple[bool, int]:
    value, at = _atom(tokens, at, environment)

    while at < len(tokens) and tokens[at] == "and":
        right, at = _atom(tokens, at + 1, environment)
        value = value and right

    return value, at


def _atom(tokens: list[str], at: int, environment: dict[str, str]) -> tuple[bool, int]:
    if at >= len(tokens):
        raise MarkerError("Marker ends too soon")

    if tokens[at] == "(":
        value, at = _or_expression(tokens, at + 1, environment)

        if at >= len(tokens) or tokens[at] != ")":
            raise MarkerError("Unclosed parenthesis")

        return value, at + 1

    if at + 2 >= len(tokens):
        raise MarkerError("Comparison cut short")

    left, op, right = tokens[at], tokens[at + 1], tokens[at + 2]

    if op not in {*COMPARISONS, "in", "not in"}:
        raise MarkerError(f"Not a comparison: {op!r}")

    return _compare(left, op, right, environment), at + 3


def _compare(left: str, op: str, right: str, environment: dict[str, str]) -> bool:
    is_version = left in VERSION_MARKERS or right in VERSION_MARKERS

    left_value = _marker_value(left, environment)
    right_value = _marker_value(right, environment)

    if op == "in":
        return left_value in right_value

    if op == "not in":
        return left_value not in right_value

    if "extra" in {left, right}:
        left_value = normalized_name(left_value)
        right_value = normalized_name(right_value)

    if is_version and op != "===":
        return _clause_satisfied(left_value, op, right_value)

    if op in {"==", "==="}:
        return left_value == right_value

    if op == "!=":
        return left_value != right_value

    raise MarkerError(f"{op} needs versions, not {left} and {right}")


def _marker_value(token: str, environment: dict[str, str]) -> str:
    if token[:1] in {'"', "'"}:
        return token[1:-1]

    if token not in environment:
        raise MarkerError(f"Unknown marker variable {token!r}")

    return environment[token]
