"""Unit tests for gridplayer.utils.keymap."""

from __future__ import annotations

import pytest
from PyQt6.QtCore import QEvent, QKeyCombination, QPoint, QPointF, Qt
from PyQt6.QtGui import QKeyEvent, QKeySequence, QMouseEvent, QWheelEvent

from gridplayer.models.keymap_overrides import KeymapOverrides
from gridplayer.params.actions import ACTIONS, title_of
from gridplayer.params.keymap import (
    dedupe_keymap,
    default_keymap,
    default_shortcuts,
    find_duplicate_shortcuts,
    merge_keymap,
    shares_keys,
    sparse_overrides,
)
from gridplayer.utils.keymap import (
    MouseButtonSequence,
    WheelDirection,
    key_sequence_from_event,
    normalize_key_sequence,
    normalize_shortcut,
    normalize_shortcuts,
    qkeysequences_for_shortcut,
    split_shortcuts,
)

# QKeySequence / event helpers need a QApplication


# ---------------------------------------------------------------------------
# KeymapOverrides
# ---------------------------------------------------------------------------


def test_no_overrides_read_as_an_empty_mapping():
    empty = KeymapOverrides({})

    assert not empty
    assert list(empty) == []
    assert empty.get("missing") is None
    assert empty.get("missing", []) == []


def test_overrides_read_as_a_mapping():
    o = KeymapOverrides({"A": ["X"], "B": ["Y"]})

    assert bool(o)
    assert o["A"] == ["X"]
    assert o.get("B") == ["Y"]
    assert dict(o.items()) == {"A": ["X"], "B": ["Y"]}
    assert set(o) == {"A", "B"}


def test_keymap_overrides_json_roundtrip():
    original = KeymapOverrides({"playback.play_pause": ["Space", "Middle-Click"]})
    raw = original.model_dump_json()
    restored = KeymapOverrides.model_validate_json(raw)
    assert restored.root == original.root


# ---------------------------------------------------------------------------
# MouseButtonSequence
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "is_mouse"),
    [
        ("Click", True),
        ("Double Click", True),
        ("Shift+Wheel-Up", True),
        ("Ctrl+Alt+Middle-Click", True),
        ("Ctrl+Space", False),
        ("NotAKey", False),
        ("Ctrl+Foo", False),
    ],
)
def test_a_mouse_sequence_is_told_from_the_rest(text, is_mouse):
    assert MouseButtonSequence.is_mouse_sequence(text) is is_mouse


def test_a_wheel_turn_is_no_click():
    seq = MouseButtonSequence("Shift+Wheel-Down")

    assert str(seq) == "Shift+Wheel-Down"
    assert seq.is_wheel
    assert not seq.is_click


def test_a_double_click_is_a_click():
    seq = MouseButtonSequence("Double Click")

    assert seq.is_click
    assert not seq.is_wheel


def test_mouse_sequence_eq_hash():
    a = MouseButtonSequence("Click")
    b = MouseButtonSequence("Click")
    c = MouseButtonSequence("Right-Click")
    assert a == b
    assert a != c
    assert hash(a) == hash(b)
    assert {a, b, c} == {a, c}
    assert a != "Click"  # NotImplemented path for non-sequence


@pytest.mark.parametrize(
    "text",
    ["NotAButton", "Foo+Click", "Ctrl+NotAButton"],
    ids=["unknown_button", "unknown_modifier", "unknown_button_with_a_modifier"],
)
def test_mouse_sequence_rejects_bad_input(text):
    with pytest.raises(ValueError, match="Bad mouse sequence"):
        MouseButtonSequence(text)


def _mouse_event(
    event_type,
    button=Qt.MouseButton.LeftButton,
    modifiers=Qt.KeyboardModifier.NoModifier,
):
    return QMouseEvent(
        event_type,
        QPointF(0, 0),
        button,
        button,
        modifiers,
    )


def _wheel_event(dx=0, dy=0, modifiers=Qt.KeyboardModifier.NoModifier):
    return QWheelEvent(
        QPointF(0, 0),
        QPointF(0, 0),
        QPoint(0, 0),
        QPoint(dx, dy),
        Qt.MouseButton.NoButton,
        modifiers,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )


@pytest.mark.parametrize(
    ("event", "button", "modifier", "expected"),
    [
        (
            QEvent.Type.MouseButtonPress,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            "Click",
        ),
        (
            QEvent.Type.MouseButtonRelease,
            Qt.MouseButton.MiddleButton,
            Qt.KeyboardModifier.ShiftModifier,
            "Shift+Middle-Click",
        ),
        (
            QEvent.Type.MouseButtonDblClick,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.ControlModifier,
            "Ctrl+Double Click",
        ),
    ],
    ids=["press", "release", "double"],
)
def test_mouse_sequence_from_a_button(event, button, modifier, expected):
    made = MouseButtonSequence.from_event(_mouse_event(event, button, modifier))

    assert str(made) == expected


@pytest.mark.parametrize(
    ("turn", "expected"),
    [
        ({"dy": 120}, "Wheel-Up"),
        ({"dy": -120}, "Wheel-Down"),
        ({"dx": 120}, "Wheel-Left"),
        ({"dx": -120}, "Wheel-Right"),
        (
            {"dy": 120, "modifiers": Qt.KeyboardModifier.ShiftModifier},
            "Shift+Wheel-Up",
        ),
        (
            {"dy": -120, "modifiers": Qt.KeyboardModifier.ControlModifier},
            "Ctrl+Wheel-Down",
        ),
    ],
    ids=["up", "down", "left", "right", "shift_up", "ctrl_down"],
)
def test_mouse_sequence_from_wheel_directions(turn, expected):
    assert str(MouseButtonSequence.from_event(_wheel_event(**turn))) == expected


def test_a_wheel_event_with_no_turn_is_refused():
    with pytest.raises(ValueError, match="Empty wheel"):
        MouseButtonSequence.from_event(_wheel_event(dx=0, dy=0))


def test_a_key_event_is_no_mouse_sequence():
    key_ev = QKeyEvent(
        QEvent.Type.KeyPress, Qt.Key.Key_A, Qt.KeyboardModifier.NoModifier
    )
    with pytest.raises(ValueError, match="Unsupported"):
        MouseButtonSequence.from_event(key_ev)


def test_an_unknown_mouse_button_is_refused():
    bad = _mouse_event(QEvent.Type.MouseButtonPress, Qt.MouseButton(0))
    with pytest.raises(ValueError, match="Bad mouse"):
        MouseButtonSequence.from_event(bad)


def test_wheel_direction_enum_used_in_map():
    assert MouseButtonSequence.wheel_direction_map[WheelDirection.UP] == "Wheel-Up"


# ---------------------------------------------------------------------------
# Normalize / qkeysequences
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("text", ["", "   ", None, "not-a-real-key-xyz"])
def test_what_is_no_shortcut_normalizes_to_none(text):
    assert normalize_shortcut(text) is None


@pytest.mark.parametrize(
    ("text", "expected"), [("Click", "Click"), ("  Ctrl+Space  ", "Ctrl+Space")]
)
def test_a_shortcut_is_kept_without_the_spaces_round_it(text, expected):
    assert normalize_shortcut(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"), [("u", "U"), ("U", "U"), ("Ctrl+u", "Ctrl+U")]
)
def test_a_letters_case_makes_no_other_shortcut(text, expected):
    """Defaults use ``u``; capture produces ``U`` — must be the same chord."""

    assert normalize_shortcut(text) == expected


@pytest.mark.parametrize(
    ("shortcuts", "expected"),
    [(["u", "U", "Click"], ["U", "Click"]), (None, []), ([], [])],
    ids=["same_but_for_case", "none", "empty"],
)
def test_shortcuts_are_normalized_each_kept_once(shortcuts, expected):
    assert normalize_shortcuts(shortcuts) == expected


def test_a_shortcut_of_another_case_is_taken_from_its_first_owner():
    defaults = {
        "crop.left.more": ["U"],
        "stream.auto_reload": [],
    }
    bindings = {
        "crop.left.more": ["u"],
        "stream.auto_reload": ["U"],
    }
    cleaned = dedupe_keymap(bindings, defaults)
    owners = [aid for aid, scs in cleaned.items() if "U" in scs]
    assert owners == ["stream.auto_reload"]
    assert cleaned["crop.left.more"] == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [("Return", "Enter"), ("Enter", "Enter"), ("Ctrl+Return", "Ctrl+Enter")],
)
def test_enter_and_return_are_one_shortcut(text, expected):
    assert normalize_shortcut(text) == expected


def test_enter_is_heard_from_both_keys():
    seqs = qkeysequences_for_shortcut("Enter")
    codes = {s[0].toCombined() for s in seqs}
    assert codes == {
        QKeySequence("Return", QKeySequence.SequenceFormat.PortableText)[
            0
        ].toCombined(),
        QKeySequence("Enter", QKeySequence.SequenceFormat.PortableText)[0].toCombined(),
    }

    assert len(qkeysequences_for_shortcut("Ctrl+Enter")) == 2
    assert len(qkeysequences_for_shortcut("Return")) == 2


def test_an_ordinary_key_has_a_key_sequence():
    assert qkeysequences_for_shortcut("Space")


@pytest.mark.parametrize("text", ["Click", "not-a-real-key-xyz", ""])
def test_what_is_no_key_has_no_key_sequence(text):
    assert qkeysequences_for_shortcut(text) == []


def test_qkeysequences_skips_empty_count_and_duplicate_codes(monkeypatch):
    """Defensive continues: count()==0 and repeated key codes."""
    from gridplayer.utils import keymap as keymap_mod

    class _FakeSeq:
        def __init__(self, count: int, code: int, text: str):
            self._count = count
            self._code = code
            self._text = text

        def count(self):
            return self._count

        def __getitem__(self, _index):
            return QKeyCombination.fromCombined(self._code)

        def toString(self, *_args):
            return self._text

    real_qks = keymap_mod.QKeySequence

    class _FakeQKeySequence:
        SequenceFormat = real_qks.SequenceFormat

        def __new__(cls, *args, **kwargs):
            return cls._queue.pop(0)

    # Enter expands to two variants → two constructions
    _FakeQKeySequence._queue = [
        _FakeSeq(0, 0, ""),  # skipped: not seq.count()
        _FakeSeq(1, 50, "X"),  # kept
    ]
    monkeypatch.setattr(keymap_mod, "QKeySequence", _FakeQKeySequence)
    result = keymap_mod.qkeysequences_for_shortcut("Enter")
    assert len(result) == 1
    assert result[0].toString() == "X"

    # Both variants same key code → only first kept
    _FakeQKeySequence._queue = [
        _FakeSeq(1, 99, "First"),
        _FakeSeq(1, 99, "Dup"),
    ]
    monkeypatch.setattr(keymap_mod, "QKeySequence", _FakeQKeySequence)
    result2 = keymap_mod.qkeysequences_for_shortcut("Enter")
    assert len(result2) == 1
    assert result2[0].toString() == "First"


def test_convert_button_requires_button_or_wheel():
    with pytest.raises(ValueError, match="Bad mouse"):
        MouseButtonSequence._convert_button(
            button=None,
            is_double=False,
            wheel_direction=None,
            modifiers=Qt.KeyboardModifier.NoModifier,
        )


def test_normalize_key_sequence_and_from_event():
    assert normalize_key_sequence(QKeySequence()) == ""
    assert normalize_key_sequence(QKeySequence("Return")) == "Enter"
    assert normalize_key_sequence(QKeySequence("Ctrl+A, Ctrl+B")).startswith("Ctrl+A")

    # Modifier-only → incomplete
    for key in (
        Qt.Key.Key_Control,
        Qt.Key.Key_Shift,
        Qt.Key.Key_Alt,
        Qt.Key.Key_Meta,
        Qt.Key.Key_AltGr,
        Qt.Key.Key_unknown,
    ):
        ev = QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier)
        assert key_sequence_from_event(ev) is None

    letter = QKeyEvent(
        QEvent.Type.KeyPress, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier
    )
    assert key_sequence_from_event(letter) == "Ctrl+A"

    # Shift+Tab often arrives as Backtab
    backtab = QKeyEvent(
        QEvent.Type.KeyPress, Qt.Key.Key_Backtab, Qt.KeyboardModifier.ShiftModifier
    )
    assert key_sequence_from_event(backtab) in ("Shift+Tab", "Tab")
    # At least produces a sequence
    assert key_sequence_from_event(backtab)


# ---------------------------------------------------------------------------
# Defaults / merge / dedupe / sparse
# ---------------------------------------------------------------------------


def test_default_mouse_bindings():
    defaults = default_keymap()

    assert "Click" in defaults["playback.play_pause"]
    assert "Ctrl+Space" in defaults["playback.play_pause"]
    assert defaults["single_mode.toggle"] == ["Double Click"]
    assert "Wheel-Down" in defaults["seek.forward_percent.1"]
    assert "Wheel-Up" in defaults["seek.back_percent.1"]
    assert "Shift+Wheel-Down" in defaults["seek.forward_percent.5"]
    assert "Shift+Wheel-Up" in defaults["seek.back_percent.5"]
    assert defaults["view.zoom.in"] == ["+", "Ctrl+Wheel-Up"]
    assert defaults["view.zoom.out"] == ["-", "Ctrl+Wheel-Down"]


def test_default_keymap_has_no_duplicate_shortcuts():
    assert find_duplicate_shortcuts(default_keymap()) == {}


def test_close_takes_the_browsers_key_too_and_duplicate_its_own():
    defaults = default_keymap()
    # the first is the one the menu shows
    assert defaults["video.close"] == ["Ctrl+W", "Ctrl+F4"]
    assert defaults["video.duplicate"] == ["Ctrl+D"]


def test_a_key_of_ones_own_wins_over_a_new_default():
    # bound to something else before Close and Duplicate took them
    cleaned = merge_keymap(
        default_keymap(), {"video.reload": ["Ctrl+W"], "video.rename": ["Ctrl+D"]}
    )

    assert cleaned["video.reload"] == ["Ctrl+W"]
    assert cleaned["video.rename"] == ["Ctrl+D"]
    assert cleaned["video.close"] == ["Ctrl+F4"]
    assert cleaned["video.duplicate"] == []
    assert find_duplicate_shortcuts(cleaned) == {}


def test_default_keymap_skips_menu_generators():
    defaults = default_keymap()
    assert "stream.quality" not in defaults
    assert "video.track" not in defaults
    assert "audio.track" not in defaults


def test_default_shortcuts_key_shapes():
    assert default_shortcuts({"key": "F"}) == ["F"]
    assert default_shortcuts({"key": ["A", "B"]}) == ["A", "B"]
    assert default_shortcuts({"key": ("C",)}) == ["C"]
    assert default_shortcuts({"keys": "Z"}) == ["Z"]
    assert default_shortcuts({"keys": ["A", "Click"]}) == ["A", "Click"]
    assert default_shortcuts({}) == []
    assert default_shortcuts({"key": ""}) == []


def test_split_shortcuts():
    keyboard, mouse = split_shortcuts(["Ctrl+Space", "Click", "F", "Wheel-Up", "u"])
    assert keyboard == ["Ctrl+Space", "F", "U"]
    assert mouse == ["Click", "Wheel-Up"]


def test_find_duplicate_shortcuts_normalizes_case():
    dups = find_duplicate_shortcuts(
        {
            "A": ["u"],
            "B": ["U"],
        }
    )
    assert "U" in dups
    assert set(dups["U"]) == {"A", "B"}


def test_with_nothing_changed_the_keymap_is_the_defaults():
    assert merge_keymap({"A": ["1"]}, None)["A"] == ["1"]


def test_what_was_changed_is_laid_over_the_defaults():
    defaults = {"A": ["1"], "B": ["2"], "C": ["3"]}
    overrides = KeymapOverrides({"B": ["X"], "C": ["3"], "UnknownAction": ["Z"]})

    merged = merge_keymap(defaults, overrides)

    assert merged["A"] == ["1"]
    assert merged["B"] == ["X"]
    assert merged["C"] == ["3"]
    assert "UnknownAction" not in merged


def test_changes_are_taken_from_a_plain_dict():
    assert merge_keymap({"B": ["2"]}, {"B": ["Y"]})["B"] == ["Y"]


def test_with_no_defaults_given_they_are_the_apps():
    assert "playback.play_pause" in merge_keymap(None, None)


def test_merge_and_sparse_overrides():
    defaults = {
        "A": ["1"],
        "B": ["2", "Click"],
        "C": ["3"],
    }
    overrides = KeymapOverrides({"B": ["X"], "C": ["3"]})

    merged = merge_keymap(defaults, overrides)
    assert merged["A"] == ["1"]
    assert merged["B"] == ["X"]
    assert merged["C"] == ["3"]

    sparse = sparse_overrides(merged, defaults)
    assert sparse.root == {"B": ["X"]}
    assert not KeymapOverrides({})


def test_dedupe_prefers_non_default_owner():
    defaults = {
        "playback.play_pause": ["Ctrl+Space", "Click"],
        "Other": [],
    }
    bindings = {
        "playback.play_pause": ["Ctrl+Space", "Click"],
        "Other": ["Click"],
    }
    cleaned = dedupe_keymap(bindings, defaults)
    assert "Click" in cleaned["Other"]
    assert "Click" not in cleaned["playback.play_pause"]
    assert "Ctrl+Space" in cleaned["playback.play_pause"]


def test_dedupe_stable_order_when_all_default():
    defaults = {
        "A": ["X"],
        "B": ["X"],
    }
    cleaned = dedupe_keymap({"A": ["X"], "B": ["X"]}, defaults)
    assert cleaned["A"] == ["X"]
    assert cleaned["B"] == []


def test_dedupe_multiple_non_default_owners_first_in_order_wins():
    defaults = {
        "First": [],
        "Second": [],
    }
    bindings = {
        "First": ["K"],
        "Second": ["K"],
    }
    cleaned = dedupe_keymap(bindings, defaults)
    assert cleaned["First"] == ["K"]
    assert cleaned["Second"] == []


def test_dedupe_includes_actions_missing_from_defaults_order():
    defaults = {"A": ["1"]}
    bindings = {"A": ["1"], "Extra": ["Z"], "Also": ["Z"]}
    cleaned = dedupe_keymap(bindings, defaults)
    # Extra appears before Also when appended after defaults keys...
    # order: A, then Extra, then Also (insertion from bindings iteration)
    # winners among non-default: first in order among non_default_owners
    assert cleaned["Extra"] == ["Z"] or cleaned["Also"] == ["Z"]
    assert (cleaned["Extra"] == ["Z"]) != (cleaned["Also"] == ["Z"])


def test_sparse_overrides_dedupes_before_save():
    defaults = {
        "playback.play_pause": ["Ctrl+Space", "Click"],
        "Other": [],
    }
    bindings = {
        "playback.play_pause": ["Ctrl+Space", "Click"],
        "Other": ["Click"],
    }
    sparse = sparse_overrides(bindings, defaults)
    assert sparse.get("Other") == ["Click"]
    assert sparse.get("playback.play_pause") == ["Ctrl+Space"]


def test_sparse_overrides_empty_when_all_default():
    defaults = {"A": ["1"], "B": ["2"]}
    sparse = sparse_overrides(defaults, defaults)
    assert sparse.root == {}
    assert not sparse


@pytest.mark.parametrize(
    "action_id",
    [
        action_id
        for action_id, action in ACTIONS.items()
        if not action.get("menu_generator")
    ],
)
def test_the_shortcuts_list_never_shows_a_placeholder(action_id):
    """A title the menu fills in as it opens has a fixed one to be listed by."""

    assert "%v" not in title_of(ACTIONS[action_id])


# ---------------------------------------------------------------------------
# An action that shares its keys (Show Big)
# ---------------------------------------------------------------------------


def test_show_big_shares_the_double_click_with_single_mode():
    defaults = default_keymap()

    assert shares_keys("single_mode.show_big")
    assert not shares_keys("single_mode.toggle")
    assert defaults["single_mode.show_big"] == ["Double Click"]
    assert find_duplicate_shortcuts(defaults) == {}


def test_a_shared_key_is_kept_by_both():
    defaults = default_keymap()
    bindings = {**defaults, "single_mode.show_big": ["Click"]}

    cleaned = dedupe_keymap(bindings, defaults)

    assert cleaned["single_mode.show_big"] == ["Click"]
    assert "Click" in cleaned["playback.play_pause"]
    assert find_duplicate_shortcuts(cleaned) == {}


def test_two_that_do_not_share_still_cannot_have_one_key():
    defaults = default_keymap()
    bindings = {**defaults, "playback.stop": ["Click"]}

    assert find_duplicate_shortcuts(bindings) == {
        "Click": ["playback.play_pause", "playback.stop"]
    }
    cleaned = dedupe_keymap(bindings, defaults)
    assert cleaned["playback.stop"] == ["Click"]
    assert "Click" not in cleaned["playback.play_pause"]
    # and Show Big keeps its own
    assert cleaned["single_mode.show_big"] == ["Double Click"]
