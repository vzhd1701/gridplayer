import re
from collections import Counter

import pytest

from gridplayer.params.action_ids import OLD_ACTION_NAMES, action_id_of, old_name_of
from gridplayer.params.actions import ACTIONS, DOMAINS
from gridplayer.params.gestures import GESTURES
from gridplayer.params.menu import SECTIONS

# a part starts with a digit where it is a number or a ratio
_ID = re.compile(r"[a-z_]+(\.[a-z0-9]+(_[a-z0-9]+)*)+")


def test_no_two_domains_have_an_action_of_one_id():
    """Joined, the later would take the other's place without a word."""

    ids = Counter(action_id for domain in DOMAINS.values() for action_id in domain)

    assert [action_id for action_id, times in ids.items() if times > 1] == []


def test_an_id_is_its_domain_and_what_it_does():
    for name, domain in DOMAINS.items():
        for action_id in domain:
            assert _ID.fullmatch(action_id), action_id
            assert action_id.partition(".")[0] == name, action_id


def test_all_at_the_end_is_for_what_acts_on_every_video():
    """The active video's never ends in it, and what goes to all always does."""

    for action_id, action in ACTIONS.items():
        func = action.get("func")
        target = func[0] if isinstance(func, tuple) else None

        if action_id.endswith(".all"):
            assert target != "active_block.do", action_id
        else:
            assert target != "video_blocks.do", action_id


def test_the_all_menu_offers_only_all_actions():
    every = next(item for item in SECTIONS["video_all"] if item[0] == "[ALL]")

    def offered(menu):
        for item in menu[1:]:
            if isinstance(item, tuple):
                yield from offered(item)
            elif item != "---":
                yield item

    assert [name for name in offered(every) if not name.endswith(".all")] == []


class TestTheOldNames:
    def test_each_leads_to_an_action(self):
        gone = {n: i for n, i in OLD_ACTION_NAMES.items() if i not in ACTIONS}

        assert gone == {}

    @pytest.mark.parametrize(
        ("name", "action_id"),
        [
            ("Play / Pause", "playback.play_pause"),
            ("Play / Pause [ALL]", "playback.play_pause.all"),
            ("+5s [ALL]", "seek.forward.short.all"),
            ("Audio Delay: %v", "audio.delay.set"),
            ("Audio Delay Set [ALL]", "audio.delay.set.all"),
            ("Night Mode On [ALL]", "audio.night_mode.on.all"),
            ("Aspect Ratio 2.35:1 [ALL]", "view.aspect_ratio.2_35x1.all"),
            ("Aspect Fit [ALL]", "view.mode.fill.all"),
        ],
    )
    def test_one_is_known_for_a_video_and_for_all(self, name, action_id):
        assert action_id_of(name) == action_id
        assert action_id in ACTIONS

    def test_an_id_or_a_gesture_is_no_old_name(self):
        for name in (*ACTIONS, *GESTURES, "", "Nothing Known", "Nothing Known [ALL]"):
            assert action_id_of(name) is None, name

    def test_an_action_s_is_found_by_its_id(self):
        assert old_name_of("seek.forward.short.all") == "+5s [ALL]"
        assert old_name_of("audio.delay.set.all") == "Audio Delay Set [ALL]"
        assert old_name_of("view.mode.fill") == "View Mode Fill"
        assert old_name_of("view.made_since") is None
        assert old_name_of("view.made_since.all") is None
