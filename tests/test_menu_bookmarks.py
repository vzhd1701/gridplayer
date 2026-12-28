"""Where the bookmark actions live: the menu, the keymap, and every video at once."""

from pathlib import Path
from types import SimpleNamespace

from PyQt6.QtGui import QStandardItemModel
from PyQt6.QtWidgets import QWidget

from gridplayer.params.actions import ACTIONS
from gridplayer.params.menu import SECTIONS, SUBMENUS
from gridplayer.params.settings_fields.playlist import PLAYLIST_FIELDS
from gridplayer.player.managers.active_block import ActiveBlockManager
from gridplayer.player.managers.bookmarks import BookmarksManager
from gridplayer.player.managers.video_blocks import VideoBlocksManager
from gridplayer.utils import later
from gridplayer.widgets.keymap_model import DATA_ACTION_ID, fill_keymap_model
from tests.support.blocks import is_block_command
from tests.support.managers import command_names, named_commands

BOOKMARK_ACTIONS = (
    "bookmarks.add",
    "bookmarks.previous",
    "bookmarks.next",
    "bookmarks.manage",
    "bookmarks.previous.all",
    "bookmarks.next.all",
)

ICONS = Path(__file__).parent.parent / "gridplayer" / "resources" / "icons"


def _submenu(items, *path):
    for name in path:
        items = next(i for i in items if isinstance(i, tuple) and i[0] == name)[1:]

    return list(items)


class TestWhereTheyAre:
    def test_bookmarks_sit_in_playback_right_after_the_chapters(self):
        playback = _submenu(SECTIONS["video_active"], "Playback")
        names = [item[0] for item in playback if isinstance(item, tuple)]

        assert names.index("Bookmarks") == names.index("Chapters") + 1

    def test_adding_jumping_and_the_manager_come_first_then_the_list(self):
        bookmarks = _submenu(SECTIONS["video_active"], "Playback", "Bookmarks")

        assert bookmarks == [
            "bookmarks.add",
            "bookmarks.previous",
            "bookmarks.next",
            "bookmarks.manage",
            "---",
            "bookmarks.list",
        ]

    def test_the_manager_is_there_whenever_one_can_be_added(self):
        assert (
            ACTIONS["bookmarks.manage"]["show_if"]
            == ACTIONS["bookmarks.add"]["show_if"]
        )

    def test_every_video_at_once_can_only_jump(self):
        playback = _submenu(SECTIONS["video_all"], "[ALL]", "Playback")

        assert _submenu(playback, "Bookmarks") == [
            "bookmarks.previous.all",
            "bookmarks.next.all",
        ]


class TestTheirKeys:
    def test_none_come_with_a_key(self):
        for name in BOOKMARK_ACTIONS:
            assert "key" not in ACTIONS[name], name
            assert "keys" not in ACTIONS[name], name

    def test_all_can_be_given_one_in_the_keymap(self):
        model = QStandardItemModel()
        fill_keymap_model(model)

        action_ids = set()
        pending = [model.item(row) for row in range(model.rowCount())]

        while pending:
            item = pending.pop()
            action_ids.add(item.data(DATA_ACTION_ID))
            pending += [item.child(row) for row in range(item.rowCount())]

        assert set(BOOKMARK_ACTIONS) <= action_ids
        # the bookmarks of one video are nothing to bind a key to
        assert "bookmarks.list" not in action_ids


class TestWhatTheyCall:
    def test_the_active_video_has_what_they_call(self):
        for name in BOOKMARK_ACTIONS:
            if name.endswith(".all"):
                continue

            func = ACTIONS[name]["func"]
            method = func[2] if func[1] == "manual_seek" else func[1]

            assert is_block_command(method), name

    def test_jumps_on_the_active_video_are_seeks_the_others_follow(self):
        for name in ("bookmarks.previous", "bookmarks.next"):
            assert ACTIONS[name]["func"][1] == "manual_seek", name

    def test_every_video_is_wired_up_for_them(self):
        for name, method in (
            ("bookmarks.previous.all", "bookmarker.previous"),
            ("bookmarks.next.all", "bookmarker.next"),
        ):
            assert ACTIONS[name]["func"] == ("video_blocks.do", method), name
            assert is_block_command(method), name

    def test_what_decides_when_they_show_is_there(self):
        commands = command_names(ActiveBlockManager, VideoBlocksManager)

        for name in (*BOOKMARK_ACTIONS, "bookmarks.list"):
            for key in ("show_if", "enable_if", "menu_generator"):
                command = ACTIONS[name].get(key)

                if isinstance(command, str):
                    assert command in commands, (name, key)


class TestTheirIcons:
    def test_every_one_has_its_icon_in_both_themes(self):
        icon_ids = {ACTIONS[name]["icon"] for name in BOOKMARK_ACTIONS}
        icon_ids.add(SUBMENUS["Bookmarks"]["icon"])
        # Rename's, in a marker's menu and the manager's
        icon_ids.add("bookmark-rename")

        for icon_id in icon_ids:
            for theme in ("light", "dark"):
                assert (ICONS / theme / "scalable" / f"{icon_id}.svg").is_file(), (
                    icon_id,
                    theme,
                )


class TestThePlaylists:
    def test_they_sit_in_playlist_settings_after_editing_them(self):
        settings = _submenu(SECTIONS["playlist"], "Playlist Settings")

        assert settings[:6] == [
            "playlist.settings",
            "---",
            "lists.in_playlist",
            "bookmarks.in_playlist",
            "bookmarks.share",
            "---",
        ]

    def test_they_are_there_with_no_video_open(self):
        for name in ("bookmarks.in_playlist", "bookmarks.share"):
            assert "show_if" not in ACTIONS[name], name
            assert "enable_if" not in ACTIONS[name], name

    def test_what_they_call_is_there(self):
        parent = QWidget()
        manager = BookmarksManager(context=SimpleNamespace(), parent=parent)
        commands = named_commands(manager)

        assert ACTIONS["bookmarks.in_playlist"]["func"] in commands
        assert ACTIONS["bookmarks.share"]["func"] in commands
        assert ACTIONS["bookmarks.share"]["check_if"] in commands

    def test_sharing_reads_as_it_does_in_the_settings(self):
        field = next(
            spec
            for spec in PLAYLIST_FIELDS
            if spec.settings_key == "playlist/bookmarks_shared"
        )

        assert field.label == later.shown(ACTIONS["bookmarks.share"]["title"])
