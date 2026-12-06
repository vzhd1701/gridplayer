"""What subtitles look like: each video's style, New Videos' as it is made,
told to its player. On VLC as variables of its media player, all of it,
before it plays and as it changes: what the text renderer reads only as it
is made shows once the output opens again (a blink, as a CPU filter's).
"""

import logging
from functools import partial
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QEvent, QSettings
from PyQt6.QtWidgets import QApplication, QLabel

from gridplayer.dialogs.settings import SettingsDialog
from gridplayer.models.subtitle_style import STYLE_FIELDS, SubtitleStyle
from gridplayer.params.settings_bindings import PLAYLIST_ATTRS, VIDEO_DEFAULT_ATTRS
from gridplayer.params.settings_fields.subtitles import SUBTITLE_STYLE_FIELDS
from gridplayer.params.static import SubtitleOutline
from gridplayer.params.subtitle_style import vlc_values
from gridplayer.player.managers.settings import SettingsManager
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings, _default_settings
from gridplayer.vlc_player import subtitle_style as vlc_style
from gridplayer.vlc_player.instance import InstanceVLC, typed_option_names
from gridplayer.widgets.video_frame_vlc_base import VideoFrameVLC


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    settings = Settings()
    real_settings = settings.settings

    settings.settings = QSettings(
        str(tmp_path / "test.ini"), QSettings.Format.IniFormat
    )

    yield

    settings.settings = real_settings
    PlaylistSettings().clear()


def _init_options(vlc_options=()):
    instance = InstanceVLC(0, list(vlc_options))
    instance._logger = logging.getLogger("test")

    return instance.init_options


# the style's settings, New Videos'
STYLE_SETTINGS = tuple(f"video_defaults/{field}" for field in STYLE_FIELDS.values())


def _told(**style):
    return vlc_values(SubtitleStyle(**style))


def _is_style_option(option):
    return option.startswith(("--freetype-", "--sub-text-scale", "--sub-margin"))


class TestVLCsOwnAsItsDefaults:
    """Every default here is VLC's own: taken by rendering a subtitled frame
    and comparing it against one rendered with the option given by hand."""

    def test_the_defaults_are_what_vlc_draws_untold(self):
        assert vlc_values(SubtitleStyle()) == {
            "freetype-font": "",
            "sub-text-scale": 100,
            "freetype-color": 0xFFFFFF,
            "freetype-bold": False,
            "freetype-outline-thickness": 4,
            "freetype-outline-color": 0x000000,
            "freetype-shadow-opacity": 128,
            "freetype-shadow-color": 0x000000,
            "freetype-background-opacity": 0,
            "freetype-background-color": 0x000000,
            "sub-margin": 0,
        }

    @pytest.mark.parametrize("setting", STYLE_SETTINGS)
    def test_the_stored_default_survives_being_read_back(self, setting):
        """An enum that does not round-trip reads as the default forever."""

        Settings().set(setting, _default_settings[setting])

        assert Settings().get(setting) == _default_settings[setting]


class TestEachKnobNamesWhatVLCTakes:
    @pytest.mark.parametrize(
        ("style", "variable", "value"),
        [
            ({"font": "Comic Sans MS"}, "freetype-font", "Comic Sans MS"),
            ({"size": 200}, "sub-text-scale", 200),
            ({"color": "#ff8800"}, "freetype-color", 0xFF8800),
            ({"bold": True}, "freetype-bold", True),
            ({"outline": SubtitleOutline.NONE}, "freetype-outline-thickness", 0),
            ({"outline": SubtitleOutline.THIN}, "freetype-outline-thickness", 2),
            ({"outline": SubtitleOutline.THICK}, "freetype-outline-thickness", 6),
            ({"outline_color": "#00ff00"}, "freetype-outline-color", 0x00FF00),
            ({"shadow": False}, "freetype-shadow-opacity", 0),
            ({"shadow_color": "#0000ff"}, "freetype-shadow-color", 0x0000FF),
            ({"background": True}, "freetype-background-opacity", 255),
            ({"background_color": "#202020"}, "freetype-background-color", 0x202020),
            ({"margin": 120}, "sub-margin", 120),
        ],
    )
    def test_the_variable_it_sets(self, style, variable, value):
        assert _told(**style)[variable] == value

    def test_something_that_is_not_a_colour_is_the_default(self):
        """VLC reads anything it cannot parse as black, which looks chosen."""

        assert _told(color="not a colour")["freetype-color"] == 0xFFFFFF


class TestNotAnOptionOfTheProcess:
    def test_no_style_option_reaches_the_instance(self):
        Settings().set("video_defaults/subtitle_size", 150)
        Settings().set("video_defaults/subtitle_background", True)

        assert [opt for opt in _init_options() if _is_style_option(opt)] == []

    def test_what_was_typed_by_hand_is_left_to_it(self):
        """Typed last on the command line, it went over the style before."""

        Settings().set(
            "misc/vlc_options", "--freetype-color=0x00ff00 --no-freetype-bold"
        )

        assert {"freetype-color", "freetype-bold"} <= typed_option_names()


class TestChangingItOpensNothingAgain:
    """New Videos' changed: no video is opened again."""

    @pytest.mark.parametrize("setting", STYLE_SETTINGS)
    def test_no_reload(self, setting):
        assert not _is_reload_needed_for(setting)


def _is_reload_needed_for(setting) -> bool:
    previous = Settings().get_all()
    Settings().set(setting, _other_than(Settings().get(setting)))

    manager = Mock(spec=SettingsManager)
    manager._setting_changes = partial(SettingsManager._setting_changes, manager)
    manager._ctx = SimpleNamespace(
        video_blocks=[SimpleNamespace(driver_class=VideoFrameVLC)]
    )

    return SettingsManager._is_reload_needed(manager, previous)


def _other_than(value):
    """Any value of the same type that is not the one given."""

    if isinstance(value, SubtitleOutline):
        return (
            SubtitleOutline.THICK
            if value is SubtitleOutline.THIN
            else (SubtitleOutline.THIN)
        )

    if isinstance(value, bool):
        return not value

    if isinstance(value, int):
        return value + 1

    return f"{value}x"


class TestThePageIsWiredToTheSettings:
    def test_every_setting_has_a_row(self):
        on_page = {field.settings_key for field in SUBTITLE_STYLE_FIELDS}

        assert on_page == set(STYLE_SETTINGS)

    def test_it_is_a_new_video_s(self):
        """Each video's own once made, as New Videos has it then."""

        keys = {field.settings_key for field in SUBTITLE_STYLE_FIELDS}
        assert keys <= set(VIDEO_DEFAULT_ATTRS)
        assert keys.isdisjoint(PLAYLIST_ATTRS)


@pytest.fixture
def dialog():
    dialog = SettingsDialog(None)

    yield dialog

    # nothing owns a dialog made here, so it has to be taken down on the
    # spot rather than left for the garbage collector to drop mid-test
    dialog.close()
    dialog.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


class TestThePageItIsSetOn:
    def test_what_is_picked_on_the_page_is_what_is_saved(self, dialog):
        dialog.forms["video"].set_values(
            {
                "video_defaults/subtitle_size": 140,
                "video_defaults/subtitle_background": True,
                "video_defaults/subtitle_outline": SubtitleOutline.THICK,
            }
        )

        dialog.save_settings()

        assert Settings().get("video_defaults/subtitle_size") == 140
        assert Settings().get("video_defaults/subtitle_background") is True
        assert (
            Settings().get("video_defaults/subtitle_outline") is SubtitleOutline.THICK
        )

    def test_a_colour_nobody_would_see_is_greyed_out(self, dialog):
        form = dialog.forms["video"]

        form.set_values(
            {
                "video_defaults/subtitle_outline": SubtitleOutline.NONE,
                "video_defaults/subtitle_shadow": False,
                "video_defaults/subtitle_background": False,
            }
        )

        assert not form.is_enabled("video_defaults/subtitle_outline_color")
        assert not form.is_enabled("video_defaults/subtitle_shadow_color")
        assert not form.is_enabled("video_defaults/subtitle_background_color")

    def test_a_colour_that_would_be_drawn_can_be_picked(self, dialog):
        form = dialog.forms["video"]

        form.set_values(
            {
                "video_defaults/subtitle_outline": SubtitleOutline.THIN,
                "video_defaults/subtitle_shadow": True,
                "video_defaults/subtitle_background": True,
            }
        )

        assert form.is_enabled("video_defaults/subtitle_outline_color")
        assert form.is_enabled("video_defaults/subtitle_shadow_color")
        assert form.is_enabled("video_defaults/subtitle_background_color")

    def test_the_page_says_that_ass_subtitles_style_themselves(self, dialog):
        """Otherwise styling an anime release looks like a bug in this."""

        page = dialog.pages["video"]
        notes = [
            label.text() for label in page.findChildren(QLabel) if "ASS" in label.text()
        ]

        assert notes


class _Core:
    """libvlccore's variables, as core_vars reaches them: the player's and
    its output's."""

    def __init__(self, has_output=True):
        self.player = {}
        self.output = {"sub-margin": 0} if has_output else {}
        self.calls = []

    def set_own(self, _player, name, value):
        self.player[name] = value
        self.calls.append((name, value))
        return True

    def set_integer_on_outputs(self, _player, name, value):
        if name not in self.output:
            return 0
        self.output[name] = value
        return 1


@pytest.fixture
def core(monkeypatch):
    core = _Core()
    for name in ("set_own", "set_integer_on_outputs"):
        monkeypatch.setattr(vlc_style.core_vars, name, getattr(core, name))
    return core


def _style(**style):
    return SubtitleStyle(**style)


class TestAVLCPlayerTold:
    def test_all_of_it_first(self, core):
        vlc_style.VlcSubtitleStyle().apply(object(), _style())

        assert core.player == vlc_values(SubtitleStyle())

    def test_then_only_what_changed(self, core):
        style = vlc_style.VlcSubtitleStyle()
        player = object()
        style.apply(player, _style())
        core.calls.clear()

        style.apply(player, _style(size=150, color="#00ff00"))

        assert core.calls == [("sub-text-scale", 150), ("freetype-color", 0x00FF00)]

    def test_the_raise_on_the_output_open_too(self, core):
        vlc_style.VlcSubtitleStyle().apply(object(), _style(margin=60))

        assert core.output["sub-margin"] == 60

    @pytest.mark.parametrize(
        "change",
        [
            {"font": "Arial"},
            {"bold": True},
            {"outline": SubtitleOutline.THICK},
            {"outline_color": "#ff0000"},
            {"shadow": False},
            {"shadow_color": "#0000ff"},
        ],
    )
    def test_what_shows_once_the_output_opens(self, core, change):
        style = vlc_style.VlcSubtitleStyle()
        player = object()
        style.apply(player, _style())

        assert style.apply(player, _style(**change))

    @pytest.mark.parametrize(
        "change",
        [
            {"size": 150},
            {"color": "#ff0000"},
            {"background": True},
            {"background_color": "#202020"},
            {"margin": 30},
        ],
    )
    def test_what_shows_as_it_plays(self, core, change):
        style = vlc_style.VlcSubtitleStyle()
        player = object()
        style.apply(player, _style())

        assert not style.apply(player, _style(**change))

    def test_a_new_player_told_all_again(self, core):
        style = vlc_style.VlcSubtitleStyle()
        style.apply(object(), _style(size=150))
        core.player.clear()

        style.apply(object(), _style(size=150))

        assert core.player == vlc_values(_style(size=150))

    def test_what_an_option_typed_by_hand_names_left_alone(self, core):
        style = vlc_style.VlcSubtitleStyle(typed=frozenset({"freetype-color"}))

        style.apply(object(), _style(color="#ff0000"))

        assert "freetype-color" not in core.player

    def test_nothing_due_where_libvlccore_takes_nothing(self, monkeypatch):
        monkeypatch.setattr(vlc_style.core_vars, "set_own", lambda *_args: False)
        style = vlc_style.VlcSubtitleStyle()

        assert not style.apply(object(), _style(bold=True))


def _player(*, is_due=True, has_vout=True, is_paused=False):
    """A VLC player as _show_subtitle_style sees it."""

    from gridplayer.vlc_player.libvlc import vlc

    media_player = Mock()
    media_player.has_vout.return_value = 1 if has_vout else 0
    media_player.get_state.return_value = (
        vlc.State.Paused if is_paused else vlc.State.Playing
    )
    return SimpleNamespace(
        _media_player=media_player,
        _subtitle_vars=Mock(apply=Mock(return_value=is_due)),
        _styled=SubtitleStyle,
        _restart_video_output=Mock(),
        _is_output_restart_due=False,
    )


class TestWhatShowsOnlyAsTheOutputOpens:
    """Opened again, as for a CPU filter: at once, or once it plays."""

    def _show(self, player):
        from gridplayer.vlc_player.player_base import VlcPlayerBase

        VlcPlayerBase._show_subtitle_style(player)

    def test_at_once_as_it_plays(self):
        player = _player()

        self._show(player)

        player._restart_video_output.assert_called_once()

    def test_once_it_plays_when_paused(self):
        player = _player(is_paused=True)

        self._show(player)

        player._restart_video_output.assert_not_called()
        assert player._is_output_restart_due

    def test_not_with_no_output_yet(self):
        player = _player(has_vout=False)

        self._show(player)

        player._restart_video_output.assert_not_called()
        assert not player._is_output_restart_due

    def test_not_for_what_shows_as_it_plays(self):
        player = _player(is_due=False)

        self._show(player)

        player._restart_video_output.assert_not_called()
