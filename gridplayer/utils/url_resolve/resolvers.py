"""The URL resolvers, by id: what a link is tried with, in turn.

The id is what the settings store, "streaming/resolver_priority" and each of
"streaming/resolver_patterns"; the title is what they show. A resolver's
class is loaded only once a link needs it: Streamlink and yt-dlp take a good
third of a second to import, so they are left until a URL needs resolving,
on the worker thread, instead of holding up every startup.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from gridplayer.params.static import URLResolver
from gridplayer.utils.qt import translate

if TYPE_CHECKING:
    from gridplayer.utils.url_resolve.resolver_base import ResolverBase


@dataclass(frozen=True)
class Resolver:
    id: str
    load: Callable[[], type["ResolverBase"]]
    # the order they are tried in, after the one the settings put first
    order: int
    # translated as it is shown, not as it is registered
    title: Callable[[], str]
    # said while it is tried: a link played as it is says nothing
    is_named: bool


_registry: dict[str, Resolver] = {}


def register(
    resolver_id: str,
    load: Callable[[], type["ResolverBase"]],
    *,
    order: int,
    title: Callable[[], str],
    is_named: bool = True,
) -> None:
    if resolver_id in _registry:
        raise ValueError(f"A resolver {resolver_id!r} is registered already")

    _registry[resolver_id] = Resolver(resolver_id, load, order, title, is_named)


def registered() -> list[Resolver]:
    return sorted(_registry.values(), key=lambda resolver: resolver.order)


def get(resolver_id: str | None) -> Resolver | None:
    if resolver_id is None:
        return None

    return _registry.get(resolver_id)


def titles() -> dict[str, str]:
    return {resolver.id: resolver.title() for resolver in registered()}


def _streamlink() -> type["ResolverBase"]:
    from gridplayer.utils.url_resolve.resolver_streamlink import StreamlinkResolver

    return StreamlinkResolver


def _yt_dlp() -> type["ResolverBase"]:
    from gridplayer.utils.url_resolve.resolver_yt_dlp import YoutubeDLResolver

    return YoutubeDLResolver


def _direct() -> type["ResolverBase"]:
    from gridplayer.utils.url_resolve.resolver_base import DirectResolver

    return DirectResolver


register(URLResolver.STREAMLINK, _streamlink, order=10, title=lambda: "Streamlink")
register(URLResolver.YT_DLP, _yt_dlp, order=20, title=lambda: "yt-dlp")
register(
    URLResolver.DIRECT,
    _direct,
    order=90,
    title=lambda: translate("SettingsDialog", "Direct"),
    is_named=False,
)
