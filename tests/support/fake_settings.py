"""The settings, given by a test."""

from types import MappingProxyType

from gridplayer.params.static import ProxyMode

# the network page asking for nothing, which is how it comes out of the box
DEFAULT_NETWORK_SETTINGS = MappingProxyType(
    {
        "network/proxy_mode": ProxyMode.SYSTEM,
        "network/proxy_url": "",
        "network/user_agent": "",
        "network/force_ipv4": False,
        "network/timeout": 0,
        "network/verify_tls": True,
    }
)


class FakeSettings:
    """A page of settings, answering for itself.

    Stands in for the app-wide singleton, which reads the ini the person
    running the tests actually has.
    """

    def __init__(self, values):
        self._values = values

    def get(self, key):
        return self._values[key]

    def sync_get(self, key):
        return self._values[key]
