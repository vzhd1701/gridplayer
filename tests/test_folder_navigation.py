"""A cell moving on to the next, previous or a random file of its folder, or
of the folders under the one it started in."""

import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from PyQt6.QtWidgets import QApplication

from gridplayer.models.audio_selection import AudioExternal
from gridplayer.models.media_list import ListItem, MediaList
from gridplayer.models.playlist import Playlist
from gridplayer.models.video import Video
from gridplayer.params.static import (
    FolderKinds,
    VideoEndAction,
    VideoInitialState,
)
from gridplayer.player.managers.video_blocks import VideoBlocks, VideoBlocksManager
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.utils.media_lists.folder_index import FolderIndex, folder_index
from gridplayer.widgets.cell_phase import CellPhase
from tests.support.blocks import block_context, dummy_frame
from tests.support.files import touch
from tests.support.managers import menu_item_names
from tests.support.qt import wait_until

_Frame = dummy_frame(length=60000)


def _scan_now(index, key):
    index._on_scanned("", index._scan(key), None)


@pytest.fixture
def scans_at_once(mocker):
    """Folder trees looked through there and then, not on a thread."""

    mocker.patch.object(FolderIndex, "_start_scan", _scan_now)


@pytest.fixture
def make_block(make_video_block):
    def _make(uri: Path, context=None, **video_kwargs):
        block = make_video_block(_Frame, context)

        video_kwargs.setdefault("end_action", VideoEndAction.NEXT_FILE)

        block.set_video(
            Video(uri=uri, playback_state=VideoInitialState.PAUSED, **video_kwargs)
        )

        block.notices = []
        block.info_change.connect(block.notices.append)

        return block

    return _make


@pytest.fixture
def tree(tmp_path):
    root = tmp_path / "videos"

    touch(root, "a.mp4", "b.mp4", "s1/c.mp4", "s1/deep/d.mp4", "s2/e.mp4")

    return root


def _uri(block):
    return block.video_params.uri


class TestOneFolder:
    def test_next_stays_in_the_folder(self, make_block, tree):
        block = make_block(tree / "b.mp4")

        block.navigation.next()

        assert _uri(block) == tree / "a.mp4"

    def test_previous_stays_in_the_folder(self, make_block, tree):
        block = make_block(tree / "s1" / "c.mp4")

        block.navigation.previous()

        assert _uri(block) == tree / "s1" / "c.mp4"

    def test_none_of_the_kinds_picked_it_stays(self, make_block, tree):
        block = make_block(tree / "a.mp4", folder_kinds=FolderKinds.PICTURES)

        block.navigation.next()

        # not taken for a file gone
        assert _uri(block) == tree / "a.mp4"
        assert not block.is_error
        assert block.notices == ["No other files to play here"]


@pytest.mark.usefixtures("scans_at_once")
class TestSubfolders:
    def test_next_goes_through_every_subfolder_and_round(self, make_block, tree):
        block = make_block(tree / "a.mp4", is_dir_recursive=True)

        seen = []
        for _ in range(5):
            block.navigation.next()
            seen.append(_uri(block).relative_to(tree).as_posix())

        assert seen == ["b.mp4", "s1/c.mp4", "s1/deep/d.mp4", "s2/e.mp4", "a.mp4"]

    def test_previous_goes_back_up(self, make_block, tree):
        block = make_block(tree / "s1" / "c.mp4", is_dir_recursive=True, dir_root=tree)

        block.navigation.previous()

        assert _uri(block) == tree / "b.mp4"

    def test_turned_on_it_is_the_folder_playing_that_is_gone_through(
        self, make_block, tree
    ):
        block = make_block(tree / "s1" / "c.mp4")

        block.navigation.set_dir_recursive(True)

        assert block.video_params.dir_root == tree / "s1"

        block.navigation.next()
        block.navigation.next()

        # round within s1, never up to the files beside it
        assert _uri(block) == tree / "s1" / "c.mp4"

    def test_the_root_stays_while_in_a_subfolder(self, make_block, tree):
        block = make_block(tree / "b.mp4")
        block.navigation.set_dir_recursive(True)

        block.navigation.next()
        block.navigation.next()

        assert _uri(block) == tree / "s1" / "deep" / "d.mp4"
        assert block.video_params.dir_root == tree

    def test_turned_off_the_root_is_forgotten(self, make_block, tree):
        block = make_block(tree / "b.mp4")
        block.navigation.set_dir_recursive(True)

        block.navigation.set_dir_recursive(False)

        assert block.video_params.dir_root is None

    def test_turned_on_again_it_is_not_moved(self, make_block, tree):
        block = make_block(tree / "b.mp4")
        block.navigation.set_dir_recursive(True)
        block.navigation.next()

        block.navigation.set_dir_recursive(True)

        assert block.video_params.dir_root == tree

    def test_on_by_default_it_starts_in_the_folder_it_was_added_from(
        self, make_block, tree
    ):
        block = make_block(tree / "b.mp4", is_dir_recursive=True)

        block.navigation.next()

        assert block.video_params.dir_root == tree
        assert _uri(block) == tree / "s1" / "c.mp4"

    def test_a_root_the_file_is_not_under_is_moved_to_its_folder(
        self, make_block, tree, tmp_path
    ):
        block = make_block(
            tree / "s2" / "e.mp4", is_dir_recursive=True, dir_root=tmp_path / "other"
        )

        block.navigation.next()

        assert block.video_params.dir_root == tree / "s2"

    def test_a_file_gone_since_the_tree_was_looked_through_is_passed_over(
        self, make_block, tree
    ):
        block = make_block(tree / "a.mp4", is_dir_recursive=True)
        block.navigation.next()

        (tree / "s1" / "c.mp4").unlink()
        block.navigation.next()

        assert _uri(block) == tree / "s1" / "deep" / "d.mp4"

    def test_too_many_files_is_said_once_the_next_one_shows(self, make_block, tree):
        # the four in the root, and none further down
        PlaylistSettings().set("playlist/folder_max_entries", 4)
        block = make_block(tree / "a.mp4", is_dir_recursive=True)

        block.navigation.next()
        block.navigation.next()

        assert block.notices == ["Stopped looking after 4 files and folders"]
        assert _uri(block) == tree / "a.mp4"

    def test_a_tree_gone_through_since_is_looked_through_again(self, make_block, tree):
        block = make_block(tree / "a.mp4", is_dir_recursive=True)
        block.navigation.next()

        for name in ("a.mp4", "s1/c.mp4", "s1/deep/d.mp4", "s2/e.mp4"):
            (tree / name).unlink()
        (fresh,) = touch(tree, "s3/new.mp4")

        with pytest.MonkeyPatch.context() as patch:
            patch.setattr("gridplayer.utils.media_lists.next_file.MAX_MISSING_FILES", 2)
            block.navigation.next()

        assert _uri(block) == fresh


class _HeldScans:
    """Folder trees left unlooked at until a test says so."""

    def __init__(self):
        self.keys = []

    def finish(self):
        index = folder_index()

        for key in self.keys:
            _scan_now(index, key)

        self.keys.clear()


@pytest.fixture
def held_scans(mocker):
    held = _HeldScans()
    mocker.patch.object(
        FolderIndex, "_start_scan", lambda _self, key: held.keys.append(key)
    )

    return held


class TestWhileTheTreeIsLookedThrough:
    def test_it_says_so(self, make_block, tree, held_scans):
        block = make_block(tree / "a.mp4", is_dir_recursive=True)

        block.navigation.next()

        assert block.notices == ["Scanning folders…"]

    @pytest.mark.parametrize(
        "action",
        [
            pytest.param(lambda block: block.seek.to(1000), id="seek"),
            pytest.param(lambda block: block.stop_playback(), id="stop"),
            pytest.param(
                lambda block: block.ending.set_action(VideoEndAction.LOOP_FILE),
                id="end action",
            ),
            pytest.param(
                lambda block: block.navigation.set_dir_recursive(False),
                id="subfolders off",
            ),
        ],
    )
    def test_the_viewer_doing_something_else_takes_no_step(
        self, make_block, tree, held_scans, action
    ):
        block = make_block(tree / "a.mp4", is_dir_recursive=True)
        block.navigation.next(is_end=True)

        action(block)
        held_scans.finish()

        assert _uri(block) == tree / "a.mp4"

    @pytest.mark.parametrize("is_end", [False, True])
    @pytest.mark.parametrize(
        ("asked", "is_paused"),
        [([True], True), ([True, False], False), ([False, True], True)],
        ids=["paused", "paused and played", "played and paused"],
    )
    def test_what_was_asked_meanwhile_is_said_of_the_next_one(
        self, make_block, tree, held_scans, is_end, asked, is_paused
    ):
        block = make_block(tree / "a.mp4", is_dir_recursive=True)
        block.set_pause(False)
        block.navigation.next(is_end=is_end)

        for paused in asked:
            block.set_pause(paused)
        held_scans.finish()

        assert _uri(block) == tree / "b.mp4"
        assert block.is_video_initialized
        assert block.video_params.is_paused == is_paused

    def test_paused_and_next_asked_for_again_the_next_one_plays(
        self, make_block, tree, held_scans
    ):
        block = make_block(tree / "a.mp4", is_dir_recursive=True)
        block.navigation.next()
        block.set_pause(True)

        block.navigation.next()
        held_scans.finish()

        assert _uri(block) == tree / "b.mp4"
        assert not block.video_params.is_paused

    def test_paused_meanwhile_the_one_after_the_next_plays(
        self, make_block, tree, held_scans
    ):
        block = make_block(tree / "a.mp4", is_dir_recursive=True)
        block.navigation.next()
        block.set_pause(True)
        held_scans.finish()

        block.navigation.next()

        assert _uri(block) == tree / "s1" / "c.mp4"
        assert not block.video_params.is_paused

    def test_held_for_the_others_meanwhile_the_next_one_plays(
        self, make_block, tree, held_scans
    ):
        """Paused by the sync, not by the viewer."""

        block = make_block(tree / "a.mp4", is_dir_recursive=True)
        block.set_pause(False)
        block.navigation.next()

        block.set_own_pause(True)
        held_scans.finish()

        assert _uri(block) == tree / "b.mp4"
        assert not block.video_params.is_paused

    @pytest.mark.parametrize(
        "pause",
        [
            pytest.param(lambda block: block.ending.pause_at_start(), id="end"),
            pytest.param(lambda block: block.still._end(), id="picture's end"),
        ],
    )
    def test_paused_by_the_app_meanwhile_the_next_one_plays(
        self, make_block, tree, held_scans, pause
    ):
        block = make_block(
            tree / "a.mp4", is_dir_recursive=True, end_action=VideoEndAction.PAUSE
        )
        block.navigation.next()

        pause(block)
        held_scans.finish()

        assert _uri(block) == tree / "b.mp4"
        assert not block.video_params.is_paused

    def test_paused_just_as_it_came_to_its_end_again_the_next_one_is_paused(
        self, make_block, tree, held_scans
    ):
        """The player says it wrapped around before the pause has landed."""

        block = make_block(tree / "a.mp4", is_dir_recursive=True)
        block.set_pause(False)
        block.ending.wrapped()

        block.set_pause(True)
        block.ending.wrapped()
        held_scans.finish()

        assert _uri(block) == tree / "b.mp4"
        assert block.video_params.is_paused

    @pytest.mark.parametrize("is_playing", [True, False])
    def test_minimized_meanwhile_the_next_one_is_paused_where_this_one_played(
        self, make_block, tree, held_scans, is_playing
    ):
        """It plays again as the window is back; one paused would not."""

        block = make_block(tree / "a.mp4", is_dir_recursive=True)
        block.set_pause(not is_playing)
        blocks = VideoBlocks()
        blocks.append(block)
        block.navigation.next()

        VideoBlocksManager.pause_for_a_while(
            SimpleNamespace(_ctx=SimpleNamespace(video_blocks=blocks))
        )
        held_scans.finish()

        assert _uri(block) == tree / "b.mp4"
        assert block.video_params.is_paused == is_playing

    @pytest.fixture
    def deleted(self, make_block, tree, held_scans):
        """A cell whose file was deleted, its next one still looked for."""

        block = make_block(tree / "a.mp4", is_dir_recursive=True)
        block.let_go_of_file()
        (tree / "a.mp4").unlink()
        block.take_file_back()
        block.navigation.go_on_from_deleted()
        assert block.phase is CellPhase.WAITING

        return block

    @pytest.mark.parametrize(
        "change",
        [
            pytest.param(
                lambda block: block.ending.set_action(VideoEndAction.LOOP_FILE),
                id="end action",
            ),
            pytest.param(
                lambda block: block.navigation.set_dir_recursive(False),
                id="subfolders off",
            ),
        ],
    )
    def test_its_file_deleted_it_goes_on_whatever_is_set_meanwhile(
        self, deleted, tree, held_scans, change
    ):
        """There is nothing else for it to wait for."""

        change(deleted)
        held_scans.finish()

        assert _uri(deleted) == tree / "b.mp4"
        assert deleted.is_video_initialized

    def test_its_file_deleted_and_given_a_list_meanwhile_it_goes_on_along_it(
        self, deleted, tree, held_scans
    ):
        media_list = deleted.ctx.lists.add(
            MediaList(
                items=[
                    ListItem(uri=tree / "a.mp4"),
                    ListItem(uri=tree / "s2" / "e.mp4"),
                ]
            )
        )

        deleted.navigation.take_list(media_list.id, 0)
        held_scans.finish()

        assert _uri(deleted) == tree / "s2" / "e.mp4"
        assert deleted.is_video_initialized

    def test_its_file_deleted_and_there_again_with_no_other_it_is_played(
        self, deleted, tree, held_scans
    ):
        touch(tree, "a.mp4")
        deleted.navigation.set_folder_kinds(FolderKinds.PICTURES)

        held_scans.finish()

        assert _uri(deleted) == tree / "a.mp4"
        assert deleted.is_video_initialized
        assert deleted.notices[-1] == "No other files to play here"

    def test_bookmarks_edited_since_the_end_hold_the_video(
        self, make_block, tree, held_scans
    ):
        block = make_block(tree / "a.mp4", is_dir_recursive=True)
        block.navigation.next(is_end=True)

        block.bookmarker._is_editing_one = True
        held_scans.finish()
        block.bookmarker._is_editing_one = False

        assert _uri(block) == tree / "a.mp4"
        assert block.notices[-1].startswith("Paused at the start instead of")

    def test_a_step_the_viewer_asked_for_is_taken_all_the_same(
        self, make_block, tree, held_scans
    ):
        block = make_block(tree / "a.mp4", is_dir_recursive=True)
        block.navigation.next()

        block.bookmarker._is_editing_one = True
        held_scans.finish()
        block.bookmarker._is_editing_one = False

        assert _uri(block) == tree / "b.mp4"

    def test_a_tree_thrown_away_as_it_came_is_still_waited_for(
        self, make_block, tree, held_scans
    ):
        block = make_block(tree / "a.mp4", is_dir_recursive=True)
        block.navigation.next()
        (key,) = held_scans.keys

        folder_index().forget(key)
        folder_index().scanned.emit(key)

        assert block.navigation._folder_navigator.is_waiting

    def test_from_a_file_that_failed_the_next_is_gone_on_to(
        self, make_block, tree, held_scans
    ):
        block = make_block(tree / "a.mp4", is_dir_recursive=True)
        block.error()

        block.navigation.next()
        held_scans.finish()

        assert _uri(block) == tree / "b.mp4"
        assert not block.is_error

    def test_failed_as_the_tree_is_looked_through_the_step_is_taken(
        self, make_block, tree, held_scans
    ):
        block = make_block(tree / "a.mp4", is_dir_recursive=True)
        block.navigation.next()

        block.error()
        held_scans.finish()

        assert _uri(block) == tree / "b.mp4"

    def test_closed_as_the_tree_is_looked_through_no_step_is_taken(
        self, make_block, tree, held_scans
    ):
        block = make_block(tree / "a.mp4", is_dir_recursive=True)
        block.navigation.next()

        block.close()
        held_scans.finish()

        assert _uri(block) == tree / "a.mp4"

    def test_a_tree_just_looked_through_is_not_looked_through_twice(
        self, make_block, tmp_path, held_scans
    ):
        (only,) = touch(tmp_path, "root/a.mp4")
        block = make_block(only, is_dir_recursive=True)

        block.navigation.next()
        only.unlink()
        held_scans.finish()

        assert held_scans.keys == []
        assert block.is_error


class TestOffTheInterfaceThread:
    def test_the_step_is_taken_once_the_tree_has_been_looked_through(
        self, make_block, tree
    ):
        block = make_block(tree / "b.mp4", is_dir_recursive=True)

        block.navigation.next()

        wait_until(lambda: _uri(block) != tree / "b.mp4")

        assert _uri(block) == tree / "s1" / "c.mp4"

    def test_a_file_that_came_meanwhile_is_left_alone(self, make_block, tree):
        block = make_block(tree / "a.mp4", is_dir_recursive=True)

        block.navigation.next()
        block.navigation.switch_video(tree / "s2" / "e.mp4")

        deadline = time.monotonic() + 1
        while time.monotonic() < deadline:
            QApplication.processEvents()

        assert _uri(block) == tree / "s2" / "e.mp4"


@pytest.mark.usefixtures("scans_at_once")
class TestRandom:
    def test_every_file_once_before_any_comes_again(self, make_block, tree):
        block = make_block(
            tree / "a.mp4",
            is_dir_recursive=True,
            end_action=VideoEndAction.SHUFFLE_FILE,
        )

        played = []
        for _ in range(4):
            block.navigation.shuffle()
            played.append(_uri(block))

        assert sorted(played) == sorted(
            [
                tree / "b.mp4",
                tree / "s1" / "c.mp4",
                tree / "s1" / "deep" / "d.mp4",
                tree / "s2" / "e.mp4",
            ]
        )

    def test_play_previous_goes_back_through_those_played(self, make_block, tree):
        block = make_block(tree / "a.mp4", end_action=VideoEndAction.SHUFFLE_FILE)

        block.navigation.next()
        first = _uri(block)

        block.navigation.previous()
        assert _uri(block) == tree / "a.mp4"

        block.navigation.next()
        assert _uri(block) == first

    def test_play_random_file_while_looping_the_file(self, make_block, tree):
        block = make_block(tree / "a.mp4", end_action=VideoEndAction.LOOP_FILE)

        block.navigation.shuffle()
        first = _uri(block)
        block.navigation.shuffle()

        assert first == tree / "b.mp4"
        assert _uri(block) == tree / "a.mp4"
        assert block.video_params.end_action == VideoEndAction.LOOP_FILE

    def test_with_none_played_before_previous_starts_it_over(self, make_block, tree):
        block = make_block(tree / "a.mp4", end_action=VideoEndAction.SHUFFLE_FILE)

        block.navigation.previous()

        assert _uri(block) == tree / "a.mp4"

    def test_previous_passes_over_a_file_gone_since_it_played(
        self, make_block, tmp_path
    ):
        touch(tmp_path, "a.mp4", "b.mp4", "c.mp4", "d.mp4")
        block = make_block(tmp_path / "a.mp4", end_action=VideoEndAction.SHUFFLE_FILE)

        block.navigation.next()
        gone = _uri(block)
        block.navigation.next()

        gone.unlink()
        block.navigation.previous()

        assert _uri(block) == tmp_path / "a.mp4"

    def test_a_file_open_in_another_cell_is_put_off(self, make_block, tmp_path):
        PlaylistSettings().set("playlist/shuffle_avoid_open", True)
        a, b, _c = touch(tmp_path, "a.mp4", "b.mp4", "c.mp4")

        blocks = []
        context = block_context(video_blocks=blocks)
        block = make_block(a, context=context, end_action=VideoEndAction.SHUFFLE_FILE)
        other = make_block(b, context=context, end_action=VideoEndAction.LOOP_FILE)
        blocks.extend([block, other])

        for _ in range(10):
            block.navigation.shuffle()
            assert _uri(block) != b

    def test_with_avoiding_off_any_file_may_come(self, make_block, tmp_path):
        a, b = touch(tmp_path, "a.mp4", "b.mp4")

        blocks = []
        context = block_context(video_blocks=blocks)
        block = make_block(a, context=context, end_action=VideoEndAction.SHUFFLE_FILE)
        other = make_block(b, context=context, end_action=VideoEndAction.LOOP_FILE)
        blocks.extend([block, other])

        block.navigation.shuffle()

        assert _uri(block) == b


class TestSwitching:
    def test_the_audio_file_picked_for_the_last_one_stays_with_it(
        self, make_block, tmp_path
    ):
        a, _b, commentary = touch(tmp_path, "a.mp4", "b.mp4", "commentary.mka")
        block = make_block(
            a,
            external_audio=[commentary],
            audio_selection=AudioExternal(file=commentary),
        )

        block.navigation.next()

        assert block.video_params.external_audio == []
        assert not isinstance(block.video_params.audio_selection, AudioExternal)


class TestPlaylist:
    def test_the_root_is_kept_relative_to_the_playlist(self, tmp_path):
        Settings().set("playlist/save_paths_relative", True)
        video_file, *_ = touch(tmp_path, "videos/sub/a.mp4")

        playlist = Playlist(
            videos=[
                Video(
                    uri=video_file,
                    is_dir_recursive=True,
                    dir_root=tmp_path / "videos",
                )
            ]
        )

        text = playlist.dumps(base_dir=tmp_path)

        assert '"dir_root": "videos"' in text

        (video,) = Playlist.parse(text, base_dir=tmp_path).videos

        assert video.dir_root == tmp_path / "videos"
        assert video.is_dir_recursive

    def test_an_old_playlist_has_no_root(self, tmp_path):
        (video_file,) = touch(tmp_path, "a.mp4")

        text = Playlist(videos=[Video(uri=video_file)]).dumps(base_dir=tmp_path)

        (video,) = Playlist.parse(text, base_dir=tmp_path).videos

        assert video.dir_root is None


def test_the_menu_offers_it():
    offered = menu_item_names()

    assert "navigation.include_subfolders" in offered
    assert "navigation.random_file" in offered
    assert "navigation.random_file.all" in offered
    assert "navigation.include_subfolders.on.all" in offered
    assert "navigation.include_subfolders.off.all" in offered
