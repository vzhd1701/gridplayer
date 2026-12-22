"""The next, previous or a random file, and which files of a folder those are."""

from types import MappingProxyType

from gridplayer.params.static import FolderKinds, MediaKind
from gridplayer.utils import later
from gridplayer.utils.command_helpers import AND, NOT

# the Play From Folder menu's kinds to tick, by their ids
_FOLDER_KIND_ITEMS = (
    (
        "navigation.folder_files.videos",
        MediaKind.VIDEO,
        later.translate("Play From Folder", "Videos"),
    ),
    (
        "navigation.folder_files.music",
        MediaKind.AUDIO,
        later.translate("Play From Folder", "Music"),
    ),
    (
        "navigation.folder_files.pictures",
        MediaKind.PICTURE,
        later.translate("Play From Folder", "Pictures"),
    ),
)

# and for all: one pick each, with no ticks to mix
_ALL_FOLDER_KINDS_ITEMS = (
    ("same_kind", FolderKinds.SAME, later.translate("Play From Folder", "Same Kind")),
    ("videos", FolderKinds.VIDEOS, later.translate("Play From Folder", "Videos")),
    ("music", FolderKinds.MUSIC, later.translate("Play From Folder", "Music")),
    ("pictures", FolderKinds.PICTURES, later.translate("Play From Folder", "Pictures")),
    (
        "everything",
        FolderKinds.EVERYTHING,
        later.translate("Play From Folder", "Everything"),
    ),
)

NAVIGATION_ACTIONS = MappingProxyType(
    {
        "navigation.previous_file": {
            "title": later.translate("Actions", "Play Previous File"),
            "key": "PgUp",
            "icon": "previous-video-file",
            "func": ("active_block.do", "navigation.previous"),
            "show_if": "active_block.is_navigable",
        },
        "navigation.previous_file.all": {
            "title": later.translate("Actions", "Play Previous File"),
            "key": "Shift+PgUp",
            "icon": "previous-video-file",
            "func": ("video_blocks.do", "navigation.previous"),
            "show_if": "video_blocks.any_is_navigable",
        },
        "navigation.next_file": {
            "title": later.translate("Actions", "Play Next File"),
            "key": "PgDown",
            "icon": "next-video-file",
            "func": ("active_block.do", "navigation.next"),
            "show_if": "active_block.is_navigable",
        },
        "navigation.next_file.all": {
            "title": later.translate("Actions", "Play Next File"),
            "key": "Shift+PgDown",
            "icon": "next-video-file",
            "func": ("video_blocks.do", "navigation.next"),
            "show_if": "video_blocks.any_is_navigable",
        },
        "navigation.random_file": {
            "title": later.translate("Actions", "Play Random File"),
            "icon": "loop-dir-shuffle",
            "func": ("active_block.do", "navigation.shuffle"),
            "show_if": "active_block.is_navigable",
        },
        "navigation.random_file.all": {
            "title": later.translate("Actions", "Play Random File"),
            "icon": "loop-dir-shuffle",
            "func": ("video_blocks.do", "navigation.shuffle"),
            "show_if": "video_blocks.any_is_navigable",
        },
        "navigation.include_subfolders": {
            "title": later.translate("Folder Navigation", "Include Subfolders"),
            "icon": "folder-tree",
            "func": ("active_block.do", "navigation.toggle_dir_recursive"),
            "check_if": ("active_block.has_param", "is_dir_recursive", True),
            # a list goes its own way, not through the folder
            "show_if": AND("active_block.is_local_file", NOT("lists.active_has_list")),
        },
        "navigation.include_subfolders.on.all": {
            "title": later.translate("Actions", "On"),
            "icon": "empty",
            "func": ("video_blocks.do", "navigation.set_dir_recursive", True),
            "check_if": ("video_blocks.all_have_param", "is_dir_recursive", True),
            "is_choice": True,
            "show_if": "video_blocks.any_is_local_file",
        },
        "navigation.include_subfolders.off.all": {
            "title": later.translate("Actions", "Off"),
            "icon": "empty",
            "func": ("video_blocks.do", "navigation.set_dir_recursive", False),
            "check_if": ("video_blocks.all_have_param", "is_dir_recursive", False),
            "is_choice": True,
            "show_if": "video_blocks.any_is_local_file",
        },
        # one pick, beside the kinds ticked
        **{
            f"navigation.folder_files.{name}": {
                "title": title,
                "icon": "empty",
                "func": ("active_block.do", "navigation.set_folder_kinds", kinds),
                "check_if": ("active_block.has_param", "folder_kinds", kinds),
                "is_choice": True,
                "show_if": AND(
                    "active_block.is_local_file", NOT("lists.active_has_list")
                ),
            }
            for name, kinds, title in _ALL_FOLDER_KINDS_ITEMS
            if kinds in {FolderKinds.SAME, FolderKinds.EVERYTHING}
        },
        **{
            f"navigation.folder_files.{name}.all": {
                "title": title,
                "icon": "empty",
                "func": ("video_blocks.do", "navigation.set_folder_kinds", kinds),
                "check_if": ("video_blocks.all_have_param", "folder_kinds", kinds),
                "is_choice": True,
                "show_if": "video_blocks.any_is_local_file",
            }
            for name, kinds, title in _ALL_FOLDER_KINDS_ITEMS
        },
        **{
            name: {
                "title": title,
                "icon": "empty",
                "func": ("active_block.do", "navigation.toggle_folder_kind", kind),
                "check_if": ("active_block.ask", "navigation.is_folder_kind", kind),
                "show_if": AND(
                    "active_block.is_local_file", NOT("lists.active_has_list")
                ),
            }
            for name, kind, title in _FOLDER_KIND_ITEMS
        },
    }
)
