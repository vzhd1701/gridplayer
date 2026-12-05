"""A video's own subtitle look: the model, Settings' look under it, and what
VLC's media player is told (its libvlccore calls faked)."""

import pytest

from gridplayer.models.subtitle_look import SubtitleLook, with_look
from gridplayer.models.video import Video
from gridplayer.params.subtitle_style import SUBTITLE_STYLE_DEFAULTS
from gridplayer.vlc_player import subtitle_look as vlc_look


def test_none_of_its_own_is_settings_look():
    assert with_look(SUBTITLE_STYLE_DEFAULTS, SubtitleLook()) == SUBTITLE_STYLE_DEFAULTS
    assert not SubtitleLook().is_set


def test_its_own_over_settings():
    style = with_look(
        {**SUBTITLE_STYLE_DEFAULTS, "subtitles/bold": True},
        SubtitleLook(size=150, margin=20, color="#00ff00"),
    )

    assert style["subtitles/size_scale"] == 150
    assert style["subtitles/margin"] == 20
    assert style["subtitles/color"] == "#00ff00"
    assert style["subtitles/bold"] is True


def test_a_margin_of_0_is_its_own():
    look = SubtitleLook(margin=0)

    assert look.is_set
    assert with_look({"subtitles/margin": 40}, look)["subtitles/margin"] == 0


@pytest.mark.parametrize(
    ("color", "kept"),
    [("#FFAA00", "#ffaa00"), ("ffaa00", "#ffaa00"), ("orange", None), ("", None)],
)
def test_a_colour_that_isn_t_one_is_settings(color, kept):
    assert SubtitleLook(color=color).color == kept


def test_saved_with_the_video():
    video = Video(uri="a.mp4", subtitle_look=SubtitleLook(size=80, color="#123456"))

    data = video.model_dump(mode="json", exclude_none=True)

    assert data["subtitle_look"] == {"size": 80, "color": "#123456"}
    assert Video.model_validate(data).subtitle_look == video.subtitle_look


def test_an_old_playlist_s_video_has_none():
    assert Video.model_validate({"uri": "a.mp4"}).subtitle_look == SubtitleLook()


class _Core:
    """libvlccore's variables, as core_vars reaches them: the player's,
    made with what VLC's options give, and its output's."""

    def __init__(self, options=None, has_output=True):
        self.options = {
            "sub-text-scale": 100,
            "sub-margin": 0,
            "freetype-color": 0xFFFFFF,
        }
        self.options.update(options or {})
        self.player = {}
        self.output = {"sub-margin": self.options["sub-margin"]} if has_output else {}
        self.calls = []

    def create_integer(self, _player, name):
        self.player.setdefault(name, self.options[name])
        return self.player[name]

    def set_integer(self, _player, name, value):
        if name not in self.player:
            return False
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
    for name in ("create_integer", "set_integer", "set_integer_on_outputs"):
        monkeypatch.setattr(vlc_look.core_vars, name, getattr(core, name))
    return core


def test_vlc_told_nothing_for_settings_look(core):
    vlc_look.VlcSubtitleLook().apply(object(), SubtitleLook())

    assert core.player == {}


def test_vlc_its_own_on_the_player(core):
    vlc_look.VlcSubtitleLook().apply(object(), SubtitleLook(size=150, color="#ff8800"))

    assert core.player == {"sub-text-scale": 150, "freetype-color": 0xFF8800}


def test_vlc_the_raise_on_the_output_open_too(core):
    vlc_look.VlcSubtitleLook().apply(object(), SubtitleLook(margin=60))

    assert core.player["sub-margin"] == 60
    assert core.output["sub-margin"] == 60


def test_vlc_back_to_what_settings_gave(core):
    core.options["freetype-color"] = 0xFFFF00
    look = vlc_look.VlcSubtitleLook()
    player = object()
    look.apply(player, SubtitleLook(color="#ff0000", margin=30))

    look.apply(player, SubtitleLook())

    assert core.player == {"freetype-color": 0xFFFF00, "sub-margin": 0}
    assert core.output["sub-margin"] == 0


def test_vlc_only_what_changed(core):
    look = vlc_look.VlcSubtitleLook()
    player = object()
    look.apply(player, SubtitleLook(size=150))
    look.apply(player, SubtitleLook(size=150))
    look.apply(player, SubtitleLook(size=150, color="#00ff00"))

    assert core.calls == [("sub-text-scale", 150), ("freetype-color", 0x00FF00)]


def test_vlc_a_new_player_told_again(core):
    look = vlc_look.VlcSubtitleLook()
    look.apply(object(), SubtitleLook(size=150))
    core.player.clear()

    look.apply(object(), SubtitleLook(size=150))

    assert core.player == {"sub-text-scale": 150}


def test_vlc_without_libvlccore_nothing(monkeypatch):
    monkeypatch.setattr(vlc_look.core_vars, "create_integer", lambda *_args: None)
    sets = []
    monkeypatch.setattr(
        vlc_look.core_vars, "set_integer", lambda *args: sets.append(args)
    )

    vlc_look.VlcSubtitleLook().apply(object(), SubtitleLook(size=150))

    assert sets == []
