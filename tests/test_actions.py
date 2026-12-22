from collections import Counter

from gridplayer.params.actions import DOMAINS


def test_no_two_domains_have_an_action_of_one_name():
    """Joined, the later would take the other's place without a word."""

    names = Counter(name for domain in DOMAINS for name in domain)

    assert [name for name, times in names.items() if times > 1] == []
