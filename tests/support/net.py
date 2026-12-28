"""What the network tests go by: a login, a host to ask, and a Streamlink
session."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

from requests.cookies import RequestsCookieJar

# what a real Streamlink session starts out with, where a test cares what
# a setting cleared again leaves behind
DEFAULT_TIMEOUT_SEC = 20.0


# what the test hosts check for before they serve anything
LOGIN_NAME = "SID"


LOGIN_VALUE = "abc"


LOGIN = f"{LOGIN_NAME}={LOGIN_VALUE}"


COOKIE_LIFETIME_SEC = 10000


class FakeStreamlinkSession:
    """Enough of a Streamlink session for the settings to land on.

    And for a stream to be built against, which asks it to vet the
    arguments the request will be made with. What it starts out holding
    is what a real one does, so a test can tell a setting being applied
    from a setting being cleared again.
    """

    def __init__(self, headers=None):
        # a urllib3 global on the real thing, so what it was last told is
        # kept here where a test can see it rather than being applied
        self.address_family = None

        self.http = SimpleNamespace(
            headers=dict(headers or {}),
            cookies=RequestsCookieJar(),
            proxies={},
            trust_env=True,
            verify=True,
            timeout=DEFAULT_TIMEOUT_SEC,
            valid_request_args=dict,
            set_address_family=self._set_address_family,
        )

        self.options = {}

    def set_option(self, key, value):
        self.options[key] = value

    def _set_address_family(self, family=None):
        self.address_family = family


def url_of(server, path=""):
    address, port = server.server_address[:2]

    return f"http://{address}:{port}{path}"


class QuietHandler(BaseHTTPRequestHandler):
    """A host's answers, with nothing printed of them."""

    protocol_version = "HTTP/1.1"

    def send(self, status, body=b"", **headers):
        """The whole answer; a header `Content_Range` is Content-Range."""

        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))

        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)

        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        """Quiet, the test is not interested"""


class _CdnHandler(QuietHandler):
    def do_GET(self):
        self.server.requested.append(self.path)

        status, body = self.server.replies.get(self.path, (404, b"missing"))
        self.send(status, body, Content_Type="video/mp4")


def cdn_server():
    """A CDN, which answers the URLs in its `replies`, `{path: (status, body)}`,
    and has what it was asked for in `requested`."""

    server = ThreadingHTTPServer(("127.0.0.1", 0), _CdnHandler)
    server.replies = {}
    server.requested = []

    return server


def wanted_range(header, size):
    """The first and the last byte a Range header asks for of this many, None
    where there is none."""

    if not header:
        return None

    start, _, end = header.removeprefix("bytes=").partition("-")

    return int(start), int(end) if end else size - 1
