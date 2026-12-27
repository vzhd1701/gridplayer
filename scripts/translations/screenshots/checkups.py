"""The network and yt-dlp checkups run to their end, for the screenshots:
each step the app's own, run on made-up answers in place of the network,
the machine's proxies, its JavaScript engines and yt-dlp, so that what a
step can find, and what it says to do about it, shows. And a run stopped
part way.

Called by scenario.py with its window(name, open_it).
"""

import contextlib
import socket
from datetime import UTC, datetime
from pathlib import PureWindowsPath
from types import SimpleNamespace
from typing import Any

from scripts.translations.screenshots.prompts import _set

# addresses for documentation (RFC 5737, 3849), a host made up
ADDRESSES_V4 = ("203.0.113.10", "203.0.113.11")
ADDRESS_V6 = "2001:db8::10"
PROXY_HOST = "proxy.example.com"
MACHINE_PROXIES = ("http via http://proxy.example.com:3128",)
# the checkup window's height, every step of a long run in sight
CHECKUP_HEIGHT = 900
# what a step takes, as each time is shown
STEP_S = 0.12
# a page fetched: its status and size
FETCHED = (200, 8 * 1024)
# yt-dlp's version, and the day the checkup is taken to run on: fresh, and
# long out of date
YTDLP_VERSION = "2026.11.02"
YTDLP_TODAY = datetime(2026, 11, 30, tzinfo=UTC)
YTDLP_LATER = datetime(2027, 6, 1, tzinfo=UTC)
# a folder set on the page that holds no engine
EMPTY_RUNTIME_DIR = r"C:\Tools\js"
# the test video's formats, as yt-dlp gives them
FORMATS = (
    {"format_id": "18", "url": "https://example.com/18", "protocol": "https", "tbr": 1},
    {"format_id": "22", "url": "https://example.com/22", "protocol": "https", "tbr": 2},
)
VIDEO_TITLE = "Big Buck Bunny 60fps 4K"
YTDLP_WARNING = "[youtube] aqz-KE-bpKQ: Some formats may be missing"
# what yt-dlp says as it fails, past the sentence that matters
YTDLP_BOT = (
    "ERROR: [youtube] aqz-KE-bpKQ: Sign in to confirm you're not a bot."
    " Use --cookies-from-browser or --cookies for the authentication."
)
YTDLP_UNAVAILABLE = "ERROR: [youtube] aqz-KE-bpKQ: Video unavailable"


def checkup_results(d, window):
    from gridplayer.dialogs import checkup as checkup_dialog

    # each run to its end at once, as the dialog is made
    with _set(checkup_dialog.CheckRunner, "start", lambda self: self._run()):
        _network(d, window)
        _ytdlp(d, window)
    _stopped(d, window)


def _shown(d, window, name, make_checkup, stand_ins):
    """The checkup made and run with stand_ins (each (obj, name, value))
    in place, then shown."""
    from gridplayer.dialogs.checkup import CheckupDialog

    def open_it():
        with contextlib.ExitStack() as stack:
            for obj, attr, value in stand_ins:
                stack.enter_context(_set(obj, attr, value))
            dialog = CheckupDialog(d.player, make_checkup())
        # every step in sight, none scrolled away
        dialog.resize(dialog.width(), CHECKUP_HEIGHT)
        dialog.exec()
        dialog.deleteLater()

    window(name, open_it)


class _Clock:
    """Time going by a step at a time, as each step is timed."""

    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        self.now += STEP_S
        return self.now


def _lookup(*addresses):
    def getaddrinfo(_host, port, *_args):
        return [
            (
                socket.AF_INET6 if ":" in address else socket.AF_INET,
                socket.SOCK_STREAM,
                socket.IPPROTO_TCP,
                "",
                (address, port),
            )
            for address in addresses
        ]

    return getaddrinfo


def _lookup_failing(_host, *_args):
    raise socket.gaierror(11001, "getaddrinfo failed")


def _network(d, window):
    import requests

    from gridplayer.params.static import ProxyMode
    from gridplayer.utils.net import network_checkup
    from gridplayer.utils.net.network import NetworkOpts
    from gridplayer.utils.net.network_checkup import NetworkCheckup

    def opts(mode=ProxyMode.NONE, proxy="", **changed):
        fields: dict[str, Any] = {
            "proxy_mode": mode,
            "proxy": proxy,
            "user_agent": "",
            "force_ipv4": False,
            "timeout": 0,
            "verify_tls": True,
            **changed,
        }
        return NetworkOpts(**fields)

    def connects(_self, _family, _address):
        return None

    def refused(_self, _family, _address):
        return ConnectionRefusedError(10061, "Connection refused")

    def fetched(*answer):
        return lambda _self: answer

    def raising(error):
        def fetch(_self):
            raise error

        return fetch

    def run(name, net_opts, lookup=None, connect=connects, fetch=None, machine=()):
        stand_ins = [
            (network_checkup, "time", _Clock()),
            (network_checkup, "_machine_proxies", lambda: list(machine)),
            (
                network_checkup,
                "socket",
                SimpleNamespace(
                    getaddrinfo=lookup or _lookup(*ADDRESSES_V4, ADDRESS_V6),
                    AF_INET=socket.AF_INET,
                    AF_UNSPEC=socket.AF_UNSPEC,
                    SOCK_STREAM=socket.SOCK_STREAM,
                ),
            ),
            (NetworkCheckup, "_try_address", connect),
            (NetworkCheckup, "_fetch", fetch or fetched(*FETCHED)),
        ]
        _shown(
            d,
            window,
            f"checkup-network-{name}",
            lambda: NetworkCheckup(net_opts),
            stand_ins,
        )

    run("good", opts())
    run(
        "system-proxies",
        opts(ProxyMode.SYSTEM, force_ipv4=True, timeout=10),
        lookup=_lookup_failing,
        machine=MACHINE_PROXIES,
    )
    run("system-none", opts(ProxyMode.SYSTEM), lookup=_lookup_failing)
    run("custom-empty", opts(ProxyMode.CUSTOM), connect=refused)
    run("proxy-unknown", opts(ProxyMode.CUSTOM, f"ftp://{PROXY_HOST}"))
    run("proxy-no-kind", opts(ProxyMode.CUSTOM, "192.0.2.1:1080"))
    run("proxy-no-host", opts(ProxyMode.CUSTOM, "socks5://"))
    run(
        "proxy-refusing",
        opts(ProxyMode.CUSTOM, f"socks5://user:secret@{PROXY_HOST}"),
        lookup=_lookup(ADDRESSES_V4[0]),
        fetch=raising(requests.exceptions.ProxyError("407 Proxy Authentication")),
    )
    run(
        "proxy-down",
        opts(ProxyMode.CUSTOM, f"http://{PROXY_HOST}:3128"),
        lookup=_lookup(ADDRESSES_V4[0]),
        connect=refused,
    )
    run("ipv4-refused", opts(force_ipv4=True), connect=refused)
    run(
        "certificate",
        opts(),
        fetch=raising(requests.exceptions.SSLError("certificate verify failed")),
    )
    run(
        "tls",
        opts(verify_tls=False),
        fetch=raising(requests.exceptions.SSLError("wrong version number")),
    )
    run("turned-down", opts(), fetch=fetched(403, 1024))
    run("empty", opts(), fetch=fetched(200, 0))


def _ytdlp(d, window):
    from yt_dlp import DownloadError
    from yt_dlp.globals import supported_js_runtimes

    from gridplayer.utils.ytdlp import ytdlp_checkup, ytdlp_runtime, ytdlp_update
    from gridplayer.utils.ytdlp.ytdlp_checkup import YouTubeCheckup

    names = list(supported_js_runtimes.value)

    def engine(name, version, is_supported=True):
        return SimpleNamespace(
            name=name.capitalize(),
            version=version,
            path=f"/usr/bin/{name}",
            supported=is_supported,
        )

    deno, node = engine(names[0], "2.5.6"), engine(names[1], "22.11.0")
    too_old = engine(names[0], "1.40.0", is_supported=False)

    def page(marker):
        return lambda _self: f"<html>{marker}</html>"

    def failing(error):
        def fail(*_args):
            raise error

        return fail

    def info(formats=FORMATS, warnings=()):
        def extract(_self, logger):
            for warning in warnings:
                logger.warning(warning)
            return {"title": VIDEO_TITLE, "formats": list(formats)}

        return extract

    def run(
        name,
        today=YTDLP_TODAY,
        downloaded=False,
        updatable=True,
        runtimes=None,
        chosen=None,
        runtime_dir=None,
        cookies=12,
        cookies_on=True,
        cookies_good=True,
        home=page(ytdlp_checkup.LOGGED_IN_MARKER),
        extract=None,
        sample=lambda _self, _format: (206, 64 * 1024),
    ):
        runtimes = {names[0]: deno} if runtimes is None else runtimes
        if chosen is None and runtimes:
            key = next(iter(runtimes))
            chosen = (key, runtimes[key]) if runtimes[key].supported else None
        stand_ins = [
            (ytdlp_checkup, "YT_DLP_VERSION", YTDLP_VERSION),
            (ytdlp_checkup, "datetime", SimpleNamespace(now=lambda tz=None: today)),
            (ytdlp_runtime, "is_from_download", lambda: downloaded),
            (ytdlp_update, "is_update_possible", lambda: updatable),
            (ytdlp_checkup, "_installed_js_runtimes", lambda _path=None: runtimes),
            (YouTubeCheckup, "_chosen_js_runtime", lambda _self: chosen),
            (ytdlp_checkup, "_runtime_path", lambda found: found.path),
            (
                ytdlp_checkup,
                "configured_dir",
                lambda _path=None: (
                    None if runtime_dir is None else PureWindowsPath(runtime_dir)
                ),
            ),
            (ytdlp_checkup, "ytdl_js_runtimes", lambda _path=None: {}),
            (
                ytdlp_checkup,
                "_youtube_domains",
                lambda _jar: [(".youtube.com", cookies)] if cookies else [],
            ),
            (
                YouTubeCheckup,
                "_cookie_header",
                property(
                    lambda self: (
                        "SID=1"
                        if cookies and cookies_good and self._are_cookies_enabled
                        else None
                    )
                ),
            ),
            (YouTubeCheckup, "_fetch_home_page", home),
            (YouTubeCheckup, "_extract_info", extract or info()),
            (YouTubeCheckup, "_fetch_sample", sample),
        ]
        _shown(
            d,
            window,
            f"checkup-youtube-{name}",
            lambda: YouTubeCheckup(
                jar=None, are_cookies_enabled=cookies_on, js_runtime_path=runtime_dir
            ),
            stand_ins,
        )

    run(
        "good",
        runtimes={names[0]: deno, names[1]: node},
        extract=info(warnings=[YTDLP_WARNING]),
    )
    run(
        "trouble",
        today=YTDLP_LATER,
        downloaded=True,
        runtimes={},
        cookies_on=False,
        extract=failing(DownloadError(YTDLP_BOT)),
    )
    run(
        "old",
        today=YTDLP_LATER,
        updatable=False,
        runtimes={names[0]: too_old},
        runtime_dir=EMPTY_RUNTIME_DIR,
        cookies_good=False,
        extract=info(formats=[{"format_id": "hls", "protocol": "m3u8"}]),
    )
    run(
        "turned-away",
        cookies=0,
        extract=failing(DownloadError(YTDLP_UNAVAILABLE)),
    )
    run(
        "signed-out",
        home=page(ytdlp_checkup.LOGGED_OUT_MARKER),
        sample=lambda _self, _format: (403, 0),
    )
    run(
        "unknown-page",
        home=page(""),
        sample=lambda _self, _format: (200, 0),
    )
    run(
        "unreachable",
        home=failing(OSError("[Errno 101] Network is unreachable")),
        sample=failing(OSError("[Errno 101] Network is unreachable")),
    )
    run("other-status", sample=lambda _self, _format: (404, 0))


def _stopped(d, window):
    """A checkup under way, its third step running; then stopped there."""
    from gridplayer.dialogs import checkup as checkup_dialog
    from gridplayer.dialogs.checkup import CheckupDialog
    from gridplayer.utils.checkup import CheckResult, CheckStatus
    from gridplayer.utils.net.network_checkup import NetworkCheckup

    def under_way(dialog):
        # the time it has taken left at none, the same each run
        dialog._elapsed.stop()
        dialog.check_finished(0, CheckResult(CheckStatus.PASSED, ""))
        dialog.check_finished(1, CheckResult(CheckStatus.SKIPPED, ""))
        dialog.check_started(2)

    def open_it(then):
        def opened():
            with _set(checkup_dialog.CheckRunner, "start", lambda self: None):
                dialog = CheckupDialog(d.player, NetworkCheckup())
            then(dialog)
            dialog.exec()
            dialog.deleteLater()

        return opened

    window("checkup-under-way", open_it(under_way))

    def stopped(dialog):
        under_way(dialog)
        dialog.abort()

    window("checkup-stopped", open_it(stopped))
