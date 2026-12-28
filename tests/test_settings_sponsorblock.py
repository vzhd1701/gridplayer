"""The SponsorBlock page, from the widgets to the ini and back."""

import pytest
from PyQt6.QtWidgets import QComboBox

from gridplayer.plugins.sponsorblock.categories import (
    CATEGORY_COLORS,
    HIGHLIGHT_CATEGORY,
    SPONSORBLOCK_SETTINGS,
    SponsorBlockMode,
    category_setting,
)


@pytest.fixture
def dialog(make_settings_dialog):
    return make_settings_dialog()


def _combo(dialog, category) -> QComboBox:
    return dialog.widget(category_setting(category))


def _choose(combo, value):
    combo.setCurrentIndex(combo.findData(value))


def _modes(combo):
    return [combo.itemData(index) for index in range(combo.count())]


class TestThePageIsWiredUp:
    @pytest.mark.parametrize("key", SPONSORBLOCK_SETTINGS)
    def test_every_setting_has_a_widget(self, dialog, key):
        assert dialog.form_of(key) is dialog.forms["sponsorblock"]

    def test_a_highlight_cannot_be_set_to_be_skipped(self, dialog):
        assert _modes(_combo(dialog, HIGHLIGHT_CATEGORY)) == [
            SponsorBlockMode.SHOW,
            SponsorBlockMode.OFF,
        ]

    def test_the_rest_can_be_set_to_anything(self, dialog):
        assert _modes(_combo(dialog, "sponsor")) == list(SponsorBlockMode)


class TestWhatIsStoredShowsUpOnThePage:
    def test_out_of_the_box_only_sponsors_are_skipped(self, dialog):
        skipped = [
            category
            for category in CATEGORY_COLORS
            if _combo(dialog, category).currentData() is SponsorBlockMode.SKIP
        ]

        assert skipped == ["sponsor"]

    def test_a_category_that_was_stored(self, settings, make_settings_dialog):
        settings.set("sponsorblock/intro", SponsorBlockMode.SKIP)

        dialog = make_settings_dialog()

        assert _combo(dialog, "intro").currentData() is SponsorBlockMode.SKIP


class TestWhatIsOnThePageIsStored:
    def test_a_category_changed(self, settings, dialog):
        _choose(_combo(dialog, "outro"), SponsorBlockMode.SKIP)

        dialog.save_settings()

        assert settings.get("sponsorblock/outro") is SponsorBlockMode.SKIP

    def test_the_plugin_switched_off_keeps_them(self, settings, make_settings_dialog):
        """Switching it back on should not mean choosing them all again."""

        settings.set("plugins/sponsorblock", True)
        settings.set("sponsorblock/outro", SponsorBlockMode.SKIP)

        dialog = make_settings_dialog()
        dialog.widget("plugins/sponsorblock").setChecked(False)

        dialog.save_settings()

        assert settings.get("plugins/sponsorblock") is False
        assert settings.get("sponsorblock/outro") is SponsorBlockMode.SKIP
