"""What a plugin adds to the app's own lists: settings, their fields and page,
actions, menu items, managers and parts of a video block."""

import pytest

from gridplayer import settings
from gridplayer.models.keymap_overrides import KeymapOverrides
from gridplayer.params import actions, menu, settings_pages
from gridplayer.params.settings_fields import registry
from gridplayer.params.settings_fields.general import KeymapField
from gridplayer.params.settings_fields.kinds import Applies, CheckboxField, Page
from gridplayer.player import player
from gridplayer.player.managers.base import ManagerBase
from gridplayer.player.wiring import PLATFORMS
from gridplayer.utils.keymap import default_keymap
from gridplayer.widgets import video_block_parts
from gridplayer.widgets.settings_editors import EDITORS
from gridplayer.widgets.settings_form import SettingsForm
from gridplayer.widgets.video_block_guards import VideoBlockPart

ACTION = {"title": "Try", "icon": "empty", "key": "Ctrl+Alt+Y", "func": "trial.go"}


@pytest.fixture(autouse=True)
def _put_back():
    """Every list as it was, for the tests after."""

    tables = (
        settings._default_settings,
        registry._fields,
        actions._actions,
        video_block_parts._registered,
    )
    lists = (player._registered, *menu.SECTIONS.values())
    tables_before = [dict(table) for table in tables]
    lists_before = [list(items) for items in lists]
    pages_before = [group.pages for group in settings_pages.PAGES]

    yield

    for table, before in zip(tables, tables_before, strict=True):
        table.clear()
        table.update(before)
    for items, before in zip(lists, lists_before, strict=True):
        items[:] = before
    for group, before in zip(settings_pages.PAGES, pages_before, strict=True):
        group.pages = before


class TestSettings:
    def test_one_is_read_and_set_as_any_other(self, tmp_path, monkeypatch):
        monkeypatch.setenv("GP_USER_DATA_DIR", str(tmp_path))
        settings.register({"trial/count": 3})
        own = settings._Settings()

        assert own.get("trial/count") == 3

        own.set("trial/count", 5)

        assert own.get("trial/count") == 5
        assert own.get_all()["trial/count"] == 5

    def test_one_there_already_is_refused_and_none_added(self):
        with pytest.raises(ValueError, match="player/language"):
            settings.register({"trial/count": 3, "player/language": "x"})

        assert "trial/count" not in settings._default_settings


class TestFields:
    def test_one_is_shown_on_its_page(self):
        settings.register({"trial/on": True})
        registry.register([CheckboxField(settings_key="trial/on", label="On")])
        page = Page("trial", "Trial", "trial/on")
        settings_pages.register(page, after="sponsorblock")

        form = SettingsForm(page.items)
        form.set_values({"trial/on": True})

        assert form.widget("trial/on").isChecked()

    def test_when_it_applies_is_known(self):
        registry.register(
            [CheckboxField(settings_key="trial/on", applies=Applies.RESTART)]
        )

        assert "trial/on" in registry.settings_applied(Applies.RESTART)

    def test_one_there_already_is_refused(self):
        with pytest.raises(ValueError, match="player/keymap"):
            registry.register([KeymapField(settings_key="player/keymap")])


class TestPages:
    def test_it_goes_after_the_one_named(self):
        settings_pages.register(Page("trial", "Trial"), after="sponsorblock")

        ids = [page.id for group in settings_pages.PAGES for page in group.pages]
        assert ids[ids.index("sponsorblock") + 1] == "trial"

    @pytest.mark.parametrize(
        ("page_id", "after"), [("sponsorblock", "cookies"), ("trial", "nowhere")]
    )
    def test_a_wrong_one_is_refused(self, page_id, after):
        with pytest.raises(ValueError, match=r"already|No page"):
            settings_pages.register(Page(page_id, "Trial"), after=after)


class TestActions:
    def test_its_keys_are_among_the_defaults(self):
        actions.register({"trial.go": ACTION})

        assert default_keymap()["trial.go"] == ["Ctrl+Alt+Y"]

    def test_one_there_already_is_refused(self):
        with pytest.raises(ValueError, match=r"playback\.stop"):
            actions.register({"playback.stop": ACTION})


class TestMenu:
    @pytest.fixture(autouse=True)
    def _action(self):
        actions.register({"trial.go": ACTION})

    def test_after_an_action_in_a_section(self):
        menu.register(["---", "trial.go"], after="playback.stop")

        section = menu.SECTIONS["video_active"]
        at = section.index("playback.stop")
        assert section[at + 1 : at + 3] == ["---", "trial.go"]

    def test_after_an_action_in_a_submenu(self):
        menu.register(["trial.go"], after="playlist.add.clipboard")

        add = next(i for i in menu.SECTIONS["program"] if i[0] == "Add")
        assert add == (
            "Add",
            "playlist.add.files",
            "playlist.add.folder",
            "playlist.add.urls",
            "playlist.add.clipboard",
            "trial.go",
            "playlist.add.recent",
        )

    def test_after_an_action_two_submenus_down(self):
        menu.register(["trial.go"], after="audio.delay.reset")

        audio = next(i for i in menu.SECTIONS["video_active"] if i[0] == "Audio")
        delay = next(i for i in audio if i[0] == "Audio Delay")
        assert delay[-2:] == ("audio.delay.reset", "trial.go")
        assert isinstance(audio, tuple)
        assert isinstance(delay, tuple)

    def test_after_a_submenu(self):
        menu.register(["trial.go"], after="Recently Closed")

        section = menu.SECTIONS["program"]
        assert section[1][0] == "Recently Closed"
        assert section[2] == "trial.go"

    def test_the_rest_of_the_menu_stays(self):
        before = {name: list(items) for name, items in menu.SECTIONS.items()}

        menu.register(["trial.go"], after="playlist.save")

        program = list(menu.SECTIONS["program"])
        program.remove("trial.go")
        assert {**menu.SECTIONS, "program": program} == before

    @pytest.mark.parametrize(
        ("item", "after"), [("trial.gone", "playback.stop"), ("trial.go", "nowhere")]
    )
    def test_a_wrong_name_is_refused(self, item, after):
        with pytest.raises(ValueError, match=r"No action|no 'nowhere'"):
            menu.register([item], after=after)


class _Trial(ManagerBase):
    name = "trial"


class TestManagers:
    @pytest.mark.parametrize("platform", PLATFORMS)
    def test_it_is_made_before_the_actions_that_look_its_commands_up(self, platform):
        own = list(player.declared(platform).managers)

        player.register(_Trial)

        names = list(player.declared(platform).managers)
        assert names[names.index("trial") + 1] == "actions"
        assert [name for name in names if name != "trial"] == own

    @pytest.mark.parametrize(
        ("wrong", "error"),
        [
            ({"platforms": frozenset({"macos"})}, "every system"),
            ({"after": ("menu",)}, "after the actions"),
            ({"after": ("nowhere",)}, "no manager"),
        ],
    )
    def test_one_its_actions_could_not_count_on_is_refused(self, wrong, error):
        with pytest.raises(ValueError, match=error):
            player.register(type("Wrong", (_Trial,), wrong))

        assert "trial" not in player.declared("windows").managers

    def test_it_can_be_after_another_registered(self):
        player.register(_Trial)
        player.register(
            type("Next", (ManagerBase,), {"name": "next", "after": ("trial",)})
        )

        names = list(player.declared("linux").managers)
        assert names.index("trial") < names.index("next") < names.index("actions")

    def test_a_name_taken_is_refused(self):
        player.register(_Trial)

        for taken in (_Trial, type("Grid", (ManagerBase,), {"name": "grid"})):
            with pytest.raises(ValueError, match="twice"):
                player.register(taken)


class _Part(VideoBlockPart):
    pass


class TestParts:
    def test_it_is_made_after_the_blocks_own(self):
        own = list(video_block_parts.part_classes())

        video_block_parts.register("trial", _Part)

        assert list(video_block_parts.part_classes().items())[-1] == ("trial", _Part)
        assert list(video_block_parts.part_classes())[:-1] == own

    @pytest.mark.parametrize(
        "taken", ["audio", "seek", "streams", "overlay", "id", "video_driver"]
    )
    def test_a_name_the_block_has_is_refused(self, taken):
        with pytest.raises(ValueError, match=taken):
            video_block_parts.register(taken, _Part)


class TestShortcutsOfWhatIsNotThere:
    """A plugin's that is off, say."""

    def _editor(self):
        return EDITORS[KeymapField](KeymapField(settings_key="player/keymap"))

    def test_they_are_saved_with_the_rest(self):
        editor = self._editor()
        editor.set_value(KeymapOverrides({"trial.go": ["Ctrl+Alt+Z"]}))

        editor.widget.tree.set_action_shortcuts("playback.stop", ["Ctrl+Shift+P"])

        assert editor.value().root == {
            "trial.go": ["Ctrl+Alt+Z"],
            "playback.stop": ["Ctrl+Shift+P"],
        }

    def test_one_given_to_an_action_there_is_is_that_ones(self):
        """Play / Pause's own default, so nothing saved says it has it."""

        editor = self._editor()
        editor.set_value(
            KeymapOverrides(
                {"trial.go": ["Ctrl+Space", "F9"], "playback.play_pause": ["Click"]}
            )
        )
        assert editor.value().root["trial.go"] == ["Ctrl+Space", "F9"]

        editor.widget.tree.set_action_shortcuts(
            "playback.play_pause", default_keymap()["playback.play_pause"]
        )

        assert editor.value().root == {"trial.go": ["F9"]}

    def test_reset_all_resets_them_too(self):
        editor = self._editor()
        editor.set_value(
            KeymapOverrides({"trial.go": ["F9"], "playback.stop": ["F10"]})
        )

        editor.widget.reset_all()

        assert editor.value().root == {}

    def test_with_nothing_else_set_they_can_be_reset(self):
        editor = self._editor()
        editor.set_value(KeymapOverrides({"trial.go": ["F9"]}))
        assert editor.widget.reset_all_btn.isEnabled()

        editor.widget.reset_all()

        assert not editor.widget.reset_all_btn.isEnabled()

    def test_a_key_that_can_be_shared_is_not_taken(self):
        """Show Big's own, which another action can have too: given to this
        one, it was taken from Single Mode's, and that saved."""

        editor = self._editor()
        saved = {"trial.go": ["Double Click"], "single_mode.toggle": []}
        editor.set_value(KeymapOverrides(saved))
        assert "Double Click" in editor.widget.get_bindings()["single_mode.show_big"]

        assert editor.value().root == saved

    def test_one_of_an_action_in_no_menu_is_kept(self):
        actions.register({"trial.go": ACTION})
        editor = self._editor()

        editor.set_value(KeymapOverrides({"trial.go": ["F9"]}))

        assert editor.value().root == {"trial.go": ["F9"]}

    def test_they_are_not_kept_from_the_value_before(self):
        editor = self._editor()
        editor.set_value(KeymapOverrides({"trial.go": ["Ctrl+Alt+Z"]}))

        editor.set_value(KeymapOverrides({}))

        assert editor.value().root == {}

    def test_once_there_it_has_them(self):
        actions.register({"trial.go": ACTION})
        menu.register(["trial.go"], after="playback.stop")
        editor = self._editor()

        editor.set_value(KeymapOverrides({"trial.go": ["Ctrl+Alt+Z"]}))

        assert editor.widget.get_bindings()["trial.go"] == ["Ctrl+Alt+Z"]
