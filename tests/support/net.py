"""What the network tests go by: a login, and a Streamlink session."""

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
