"""The patterns table, driven the way a person drives it.

Its buttons are the part worth clicking rather than calling: a clicked
signal carries whether the button is checked, and a slot that takes a row
of data would be handed that bool instead.
"""

import pytest
from PyQt6.QtCore import QMimeData, QPointF, Qt
from PyQt6.QtGui import QDropEvent

from gridplayer.models.resolver_patterns import (
    ResolverPattern,
    ResolverPatterns,
    ResolverPatternType,
)
from gridplayer.params.static import URLResolver
from gridplayer.widgets import resolver_patterns_list
from gridplayer.widgets.resolver_patterns_list import ResolverPatternsList


def _pattern(pattern="*.example.com"):
    return ResolverPattern(
        pattern=pattern,
        pattern_type=ResolverPatternType.WILDCARD_HOST,
        resolver=URLResolver.YT_DLP,
    )


@pytest.fixture
def patterns():
    widget = ResolverPatternsList()

    yield widget

    widget.deleteLater()


class TestTheButtons:
    def test_add_gives_a_row_to_fill_in(self, patterns):
        patterns.add_button.click()

        assert patterns.table.rowCount() == 1
        assert patterns.rows_data()[0].pattern == ""

    def test_add_twice_does_not_leave_two_blank_rows(self, patterns):
        patterns.add_button.click()
        patterns.add_button.click()

        assert patterns.table.rowCount() == 1

    def test_remove_is_not_offered_with_nothing_picked(self, patterns):
        assert not patterns.remove_button.isEnabled()

    def test_remove_takes_the_selected_row_out(self, patterns):
        patterns.setDataRows(ResolverPatterns([_pattern()]))

        patterns.table.selectRow(0)
        patterns.remove_button.click()

        assert patterns.table.rowCount() == 0


def test_the_question_mark_shows_examples(patterns, monkeypatch):
    """In a box of its own, rather than folded out over the table."""

    seen = {}
    monkeypatch.setattr(
        resolver_patterns_list.QCustomMessageBox,
        "information",
        classmethod(
            lambda cls, parent, title, text, info="": seen.update(text=text, info=info)
        ),
    )

    patterns.help_button.click()

    assert seen["text"] == "Pattern examples"
    assert "*.youtube.com" in seen["info"]


class TestABrokenRegexIsMarked:
    def _regex(self, pattern):
        return ResolverPattern(
            pattern=pattern,
            pattern_type=ResolverPatternType.REGEX,
            resolver=URLResolver.YT_DLP,
        )

    def test_as_it_is_loaded(self, patterns):
        patterns.set_rows(ResolverPatterns([self._regex("(bad")]))

        assert "missing )" in patterns.table.item(0, 0).toolTip()

    def test_and_unmarked_once_mended(self, patterns):
        patterns.set_rows(ResolverPatterns([self._regex("(bad")]))

        patterns.table.item(0, 0).setText("(good)")

        assert patterns.table.item(0, 0).toolTip() == ""

    def test_once_its_type_is_regex(self, patterns):
        patterns.set_rows(ResolverPatterns([_pattern("(bad")]))
        assert patterns.table.item(0, 0).toolTip() == ""

        combo = patterns.table.cellWidget(0, 1)
        combo.setCurrentIndex(combo.findData(ResolverPatternType.REGEX))

        assert "missing )" in patterns.table.item(0, 0).toolTip()

    def test_marking_is_not_an_edit(self, patterns):
        patterns.set_rows(ResolverPatterns([self._regex("(bad")]))

        told = []
        patterns.changed.connect(lambda: told.append(True))
        patterns.mark_broken()

        assert told == []


class TestWhatIsLoadedComesBack:
    def test_a_row_survives_the_round_trip(self, patterns):
        patterns.setDataRows(ResolverPatterns([_pattern("*.example.com")]))

        row = patterns.rows_data()[0]

        assert row.pattern == "*.example.com"
        assert row.pattern_type is ResolverPatternType.WILDCARD_HOST
        assert row.resolver is URLResolver.YT_DLP

    def test_several_of_them_keep_their_order(self, patterns):
        patterns.setDataRows(
            ResolverPatterns([_pattern("one.example"), _pattern("two.example")])
        )

        assert [row.pattern for row in patterns.rows_data()] == [
            "one.example",
            "two.example",
        ]


class TestChangesAreToldOnceMade:
    """The settings page reads every row on a change; a row half made, empty
    or taken out to be moved, can't be read."""

    @pytest.fixture
    def told(self, patterns):
        rows = []
        patterns.changed.connect(lambda: rows.append(patterns.rows_data()))
        return rows

    def test_add(self, patterns, told):
        patterns.add_button.click()

        assert [[row.pattern for row in rows] for rows in told] == [[""]]

    def test_load(self, patterns, told):
        patterns.set_rows(ResolverPatterns([_pattern("a"), _pattern("b")]))

        assert [[row.pattern for row in rows] for rows in told] == [["a", "b"]]

    def test_move(self, patterns, told):
        patterns.set_rows(ResolverPatterns([_pattern("a"), _pattern("b")]))
        told.clear()

        patterns.table.selectRow(1)
        patterns.table.move_selected_up()

        assert [[row.pattern for row in rows] for rows in told] == [["b", "a"]]

    def test_remove(self, patterns, told):
        patterns.set_rows(ResolverPatterns([_pattern("a"), _pattern("b")]))
        told.clear()

        patterns.table.selectRow(0)
        patterns.remove_button.click()

        assert [[row.pattern for row in rows] for rows in told] == [["b"]]

    def test_a_pattern_typed_in(self, patterns, told):
        patterns.set_rows(ResolverPatterns([_pattern("a")]))
        told.clear()

        patterns.table.item(0, 0).setText("b")

        assert [[row.pattern for row in rows] for rows in told] == [["b"]]

    def test_a_resolver_picked(self, patterns, told):
        patterns.set_rows(ResolverPatterns([_pattern("a")]))
        told.clear()

        combo = patterns.table.cellWidget(0, 2)
        combo.setCurrentIndex(combo.findData(URLResolver.DIRECT))

        assert [rows[0].resolver for rows in told] == [URLResolver.DIRECT]


class TestDroppingARow:
    """Where a row dragged onto another lands: before it from its upper
    half, after it from its lower half."""

    @staticmethod
    def _dropped_at(table, y):
        event = QDropEvent(
            QPointF(10, y),
            Qt.DropAction.MoveAction,
            QMimeData(),
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        return table._drop_on(event)

    @pytest.fixture
    def table(self, patterns):
        patterns.setDataRows(
            ResolverPatterns([_pattern("one.example"), _pattern("two.example")])
        )
        patterns.resize(600, 300)
        patterns.show()
        return patterns.table

    def test_on_the_upper_half_it_goes_before(self, table):
        rect = table.visualRect(table.model().index(1, 0))

        assert self._dropped_at(table, rect.top() + rect.height() // 4) == 1

    def test_on_the_lower_half_it_goes_after(self, table):
        rect = table.visualRect(table.model().index(0, 0))

        assert self._dropped_at(table, rect.bottom() - rect.height() // 4) == 1


def test_rows_saved_after_a_blank_one_are_loaded(patterns):
    """A blank row moved up and saved once hid the rows after it."""

    patterns.set_rows(
        ResolverPatterns(
            [_pattern("one.example"), _pattern(""), _pattern("two.example")]
        )
    )

    assert [row.pattern for row in patterns.rows_data()] == [
        "one.example",
        "",
        "two.example",
    ]


def test_a_broken_regex_tooltip_shows_the_whole_message(patterns):
    """Python's message for (?<a has "<a" in it, read as a link's start."""

    from PyQt6.QtGui import QTextDocument

    patterns.set_rows(
        ResolverPatterns(
            [
                ResolverPattern(
                    pattern="(?<a",
                    pattern_type=ResolverPatternType.REGEX,
                    resolver=URLResolver.YT_DLP,
                )
            ]
        )
    )

    shown = QTextDocument()
    shown.setHtml(patterns.table.item(0, 0).toolTip())

    assert "?<a at position" in shown.toPlainText()
