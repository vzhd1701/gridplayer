"""The mpv driver: the picture's values and effects."""

import os
from pathlib import Path
from unittest.mock import patch

import pytest

from gridplayer.models.video_picture import VideoPicture
from gridplayer.mpv_player import abilities
from gridplayer.mpv_player import player as player_module
from tests.support.mpv import filters_sent, make_player, preloaded, software_player


def _picture_set(player) -> list[tuple]:
    return [
        command[1:]
        for command in player.mpv.commands
        if command[0] == "set"
        and command[1] in {"brightness", "contrast", "saturation", "hue", "gamma"}
    ]


def test_a_picture_as_it_is_tells_mpv_nothing():
    options = make_player().mpv.options

    assert not {"brightness", "contrast", "saturation", "hue", "gamma"} & set(options)


def test_mpv_starts_with_the_picture_changed():
    options = make_player(picture=VideoPicture(brightness=20, gamma=-10)).mpv.options

    assert options["brightness"] == 20
    assert options["gamma"] == -10
    assert "contrast" not in options


def test_a_picture_changed_sends_what_changed():
    player = make_player(picture=VideoPicture(brightness=20))

    player.set_picture(VideoPicture(brightness=20, hue=30))
    player.set_picture(VideoPicture(hue=30))

    assert _picture_set(player) == [("hue", 30), ("brightness", 0)]
    assert player.media_input.video.picture == VideoPicture(hue=30)


def test_the_software_renderer_starts_with_the_picture_in_its_filters():
    player = software_player(picture=VideoPicture(brightness=50))
    preloaded(player)

    assert filters_sent(player) == [
        "lavfi=[eq=brightness=0.5:contrast=1:saturation=1:gamma=1]"
    ]
    assert "gamma" not in player.mpv.options


def test_the_software_renderer_changes_its_filters():
    player = software_player(90)
    preloaded(player)

    player.set_picture(VideoPicture(hue=50))
    player.set_picture(VideoPicture())

    assert filters_sent(player) == [
        "lavfi=[transpose=clock]",
        "lavfi=[hue=h=-90],lavfi=[transpose=clock]",
        "lavfi=[transpose=clock]",
    ]
    assert _picture_set(player) == []


def test_the_software_renderer_without_eq_takes_lutyuv(monkeypatch):
    """As the Mac package's libmpv, which has no eq or hue."""

    monkeypatch.setattr(
        abilities,
        "_known",
        abilities.Abilities(frozenset({"lutyuv", "negate"}), frozenset()),
    )
    player = software_player()
    preloaded(player)

    player.set_picture(VideoPicture(brightness=10, hue=50))

    assert filters_sent(player)[-1].startswith("lavfi=[lutyuv=")
    assert "hue" not in filters_sent(player)[-1]


def _shaders_sent(player) -> list[tuple]:
    return [
        command[2:]
        for command in player.mpv.commands
        if command[:2] == ("change-list", "glsl-shaders")
    ]


@pytest.fixture
def cache_dir(tmp_path):
    with patch.object(player_module, "get_app_cache_dir", return_value=tmp_path):
        yield tmp_path


def test_grayscale_is_the_saturation_property():
    player = make_player()

    player.set_picture(VideoPicture(grayscale=True, saturation=30))

    assert _picture_set(player) == [("saturation", -100)]
    assert _shaders_sent(player) == []


def test_an_effect_is_a_shader_of_its_own(cache_dir):
    player = make_player()

    player.set_picture(VideoPicture(invert=True))

    (shader,) = cache_dir.glob("mpv_effects_*.hook")
    assert "1.0 - c.rgb" in shader.read_text()
    assert _shaders_sent(player) == [("append", str(shader))]


def test_the_same_shader_is_not_sent_again(cache_dir):
    player = make_player(picture=VideoPicture(invert=True))
    player.mpv.commands.clear()

    # an amount kept for an effect that's off
    player.set_picture(VideoPicture(invert=True, sepia_amount=40))

    assert _shaders_sent(player) == []


def test_with_an_effect_on_brightness_is_the_shaders(cache_dir):
    """After the effects, as VLC: mpv's own comes before any shader."""

    player = make_player(picture=VideoPicture(brightness=20))
    player.mpv.commands.clear()

    player.set_picture(VideoPicture(invert=True, brightness=20))

    assert _picture_set(player) == [("brightness", 0)]
    ((_, shader_file),) = _shaders_sent(player)
    assert "+ 0.5 + 0.2" in Path(shader_file).read_text()

    player.mpv.commands.clear()
    player.set_picture(VideoPicture(brightness=20))

    assert _picture_set(player) == [("brightness", 20)]


def test_an_amount_changed_is_another_shader(cache_dir):
    """mpv reads a file once: the same name would never be read again."""

    player = make_player()

    player.set_picture(VideoPicture(sharpen=True, sharpen_amount=50))
    player.set_picture(VideoPicture(sharpen=True, sharpen_amount=60))

    first, second = (sent[1] for sent in _shaders_sent(player) if sent[0] == "append")
    assert first != second
    assert "* dot(c.rgb - around" in (cache_dir / second).read_text()


def test_the_effects_go_before_a_flip(cache_dir):
    player = make_player()
    player.set_flip_in_mpv((True, False))
    player.mpv.commands.clear()

    player.set_picture(VideoPicture(sepia=True))
    player.set_picture(VideoPicture())

    flip = str(cache_dir / "mpv_flip_across.hook")
    effects = next(cache_dir.glob("mpv_effects_*.hook"))
    assert _shaders_sent(player) == [
        ("remove", flip),
        ("append", str(effects)),
        ("append", flip),
        ("remove", str(effects)),
        ("remove", flip),
        ("append", flip),
    ]


def test_mpv_starts_with_its_effects(cache_dir):
    player = make_player(picture=VideoPicture(posterize=True))

    player.start((640, 360))

    effects = next(cache_dir.glob("mpv_effects_*.hook"))
    assert _shaders_sent(player) == [("append", str(effects))]


def test_mpv_confs_shaders_are_left(cache_dir):
    """Ours are taken out by name, never the whole list."""

    player = make_player()

    player.set_picture(VideoPicture(invert=True))
    player.set_picture(VideoPicture())

    assert all(sent[0] in ("append", "remove") for sent in _shaders_sent(player))


def test_a_shader_cleared_by_another_copy_is_written_again(cache_dir):
    picture = VideoPicture(invert=True)
    path = Path(player_module._effects_shader_file(picture))
    path.unlink()

    assert player_module._effects_shader_file(picture) == str(path)
    assert path.exists()


def test_the_gpu_renderer_has_no_picture_filter(cache_dir):
    """Its picture is properties and a shader: the filters sent for
    deinterlacing carry none of it."""

    player = make_player(picture=VideoPicture(brightness=30, invert=True))

    assert player._filter_chain() == ""


def test_old_effects_shaders_go(tmp_path):
    old = tmp_path / "mpv_effects_000000000000.hook"
    old.write_text("")
    os.utime(old, (0, 0))
    kept = tmp_path / "mpv_effects_111111111111.hook"
    kept.write_text("")

    with patch.object(player_module, "get_app_cache_dir", return_value=tmp_path):
        player_module._effects_shader_file(VideoPicture(invert=True))

    assert not old.exists()
    assert kept.exists()


def test_the_software_renderer_has_its_effects_as_filters(cache_dir):
    player = software_player()
    preloaded(player)

    player.set_picture(VideoPicture(invert=True, sharpen=True))

    assert filters_sent(player)[-1] == "lavfi=[unsharp=lx=3:ly=3:la=1,negate]"
    assert _shaders_sent(player) == []
    assert not list(cache_dir.glob("*.hook"))


def test_a_small_libmpv_leaves_sharpen_out(monkeypatch):
    """As the Mac package's: no unsharp."""

    monkeypatch.setattr(
        abilities,
        "_known",
        abilities.Abilities(frozenset({"lutyuv", "lutrgb", "negate"}), frozenset()),
    )
    player = software_player()
    preloaded(player)

    player.set_picture(VideoPicture(sharpen=True, sepia=True))

    assert filters_sent(player)[-1].startswith("lavfi=[lutyuv=u=")
    assert "unsharp" not in filters_sent(player)[-1]
