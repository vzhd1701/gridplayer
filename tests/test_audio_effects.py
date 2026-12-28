"""A video's sound effects: the model, and what VLC and mpv are told."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from gridplayer.models.audio_effects import (
    EQ_BANDS_HZ,
    EQ_CUSTOM,
    EQ_OFF,
    EQ_PRESETS,
    FLAT_BANDS,
    AudioEffects,
    Levelling,
    band_names,
)
from gridplayer.models.video import Video, new_video_effects
from gridplayer.mpv_player import abilities as mpv_abilities
from gridplayer.mpv_player import audio_effects as mpv_effects
from gridplayer.mpv_player.abilities import Abilities
from gridplayer.mpv_player.player import audio_chain
from gridplayer.params.actions import ACTIONS
from gridplayer.params.actions.audio import EQUALIZER_ITEMS, LEVELLING_ITEMS
from gridplayer.params.settings_fields.choices import eq_presets
from gridplayer.params.static import AudioChannelMode
from gridplayer.player.managers.video_blocks import VideoBlocksManager
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.utils.players.media_libs import MediaLib
from gridplayer.vlc_player import audio_effects as vlc_effects
from gridplayer.widgets.video_block_audio import AudioControl

ROCK = AudioEffects().with_preset("rock")


class TestTheModel:
    def test_a_preset_is_vlc_s_with_its_preamp_in_plain_db(self):
        assert ROCK.eq_preset == "rock"
        # VLC's 5 dB, 12 its none
        assert ROCK.eq_preamp == -7.0
        assert ROCK.eq_bands[0] == 8.0
        assert EQ_PRESETS["flat"] == (0.0, FLAT_BANDS)

    def test_every_preset_named_and_off_and_custom_too(self):
        names = eq_presets()

        assert set(names) == {*EQ_PRESETS, EQ_OFF, EQ_CUSTOM}
        assert next(iter(names)) == EQ_OFF

    def test_a_band_moved_is_custom_and_on(self):
        moved = AudioEffects().with_band(4, -6.04)

        assert moved.eq_preset == EQ_CUSTOM
        assert moved.is_eq_on
        assert moved.eq_bands[4] == -6.0

    def test_held_to_the_ranges(self):
        assert AudioEffects().with_band(0, 30).eq_bands[0] == 20.0
        assert AudioEffects().with_preamp(15).eq_preamp == 8.0
        assert AudioEffects().with_preamp(-40).eq_preamp == -20.0

    def test_off_keeps_the_bands_for_custom_to_bring_back(self):
        off = ROCK.with_preset(EQ_OFF)

        assert not off.is_eq_on
        assert off.eq_bands == ROCK.eq_bands
        assert off.with_preset(EQ_CUSTOM).eq_bands == ROCK.eq_bands

    def test_a_new_video_s_the_defaults_for_new_videos(self):
        settings = PlaylistSettings()
        settings.set("video_defaults/audio_levelling", Levelling.LIGHT)
        settings.set("video_defaults/night_mode", True)
        settings.set("video_defaults/equalizer", "rock")

        effects = Video(uri="file:///a.mkv").audio_effects

        assert effects == ROCK.model_copy(
            update={"levelling": Levelling.LIGHT, "is_night_mode": True}
        )

    def test_a_preset_no_longer_there_off(self):
        PlaylistSettings().set("video_defaults/equalizer", "gone")

        assert not new_video_effects().is_eq_on

    def test_saved_ones_kept_whatever_the_defaults(self):
        saved = Video(uri="file:///a.mkv").model_dump(mode="json")
        PlaylistSettings().set("video_defaults/night_mode", True)

        assert not Video.model_validate(saved).audio_effects.is_night_mode

    def test_saved_with_the_video(self):
        video = Video(
            uri="file:///a.mkv",
            audio_effects=ROCK.model_copy(update={"levelling": Levelling.STRONG}),
        )

        loaded = Video.model_validate(video.model_dump(mode="json"))

        assert loaded.audio_effects == video.audio_effects

    def test_a_name_under_each_band(self):
        assert band_names() == (
            "60",
            "170",
            "310",
            "600",
            "1K",
            "3K",
            "6K",
            "12K",
            "14K",
            "16K",
        )
        assert len(EQ_BANDS_HZ) == len(FLAT_BANDS)


class TestVlc:
    def test_none_leaves_the_sound_as_it_is(self):
        values = vlc_effects.vlc_values(AudioEffects())

        assert values["equalizer-preamp"] == 12.0
        assert values["equalizer-bands"] == " ".join(["0.0"] * 10)
        # past what any sound reaches
        assert values["norm-max-level"] == 50.0
        assert values["compressor-ratio"] == 1.0
        assert values["compressor-makeup-gain"] == 0.0

    def test_the_equalizer_s_values_vlc_s_preamp(self):
        values = vlc_effects.vlc_values(ROCK)

        assert values["equalizer-preamp"] == 5.0
        assert values["equalizer-bands"].startswith("8.0 4.8 -5.6")

    def test_off_flat_though_its_bands_are_kept(self):
        values = vlc_effects.vlc_values(ROCK.with_preset(EQ_OFF))

        assert values["equalizer-preamp"] == 12.0
        assert set(values["equalizer-bands"].split()) == {"0.0"}

    def test_night_mode_compresses_and_brings_quiet_parts_up(self):
        values = vlc_effects.vlc_values(AudioEffects(is_night_mode=True))

        assert values["compressor-threshold"] == -30.0
        assert values["compressor-ratio"] == 6.0
        assert values["compressor-makeup-gain"] == 12.0

    @pytest.mark.parametrize(
        ("levelling", "level", "gain"),
        [(Levelling.LIGHT, 2.5, 6.0), (Levelling.STRONG, 1.25, 12.0)],
    )
    def test_even_out_brings_loud_down_then_all_up(self, levelling, level, gain):
        values = vlc_effects.vlc_values(AudioEffects(levelling=levelling))

        assert values["norm-max-level"] == level
        assert values["compressor-makeup-gain"] == gain
        # the compressor keeping the peaks under the top
        assert values["compressor-threshold"] == -gain - 1.0
        assert values["compressor-ratio"] == 20.0

    @pytest.fixture
    def told(self, monkeypatch):
        calls = []
        for name in ("set_own", "set_float"):
            monkeypatch.setattr(
                vlc_effects.core_vars,
                name,
                lambda player, key, value, name=name: (
                    calls.append((name, key, value)) or True
                ),
            )
        outputs = []
        monkeypatch.setattr(
            vlc_effects.core_vars,
            "set_on_outputs",
            lambda player, key, value: outputs.append((key, value)) or 1,
        )
        monkeypatch.setattr(
            vlc_effects.core_vars,
            "get_string",
            lambda player, name: {key: value for _kind, key, value in calls}.get(name),
        )
        return calls, outputs

    def test_a_player_starts_with_the_three_in_its_chain(self, told):
        calls, outputs = told
        player = Mock()

        vlc_effects.VlcAudioEffects().start(player, AudioEffects())

        assert ("set_own", "audio-filter", vlc_effects.CHAIN) in calls
        # its sound output made with it, before it was
        assert ("audio-filter", vlc_effects.CHAIN) in outputs
        assert vlc_effects.CHAIN == "equalizer:normvol:compressor"
        told_names = {key for _kind, key, _value in calls}
        assert "equalizer-bands" in told_names
        assert "compressor-ratio" in told_names

    def test_a_change_sends_only_what_changed_to_the_player_and_its_output(self, told):
        calls, outputs = told
        player = Mock()
        effects = vlc_effects.VlcAudioEffects()
        effects.start(player, AudioEffects())
        calls.clear()
        outputs.clear()

        effects.apply(player, AudioEffects(is_night_mode=True))

        changed = {key for _kind, key, _value in calls}
        assert "audio-filter" not in changed
        assert "equalizer-bands" not in changed
        assert "compressor-ratio" in changed
        assert ("compressor-ratio", 6.0) in outputs

    def test_the_chain_once_a_player_the_output_started_over(self, told):
        _calls, outputs = told
        player = Mock()
        vlc_effects.VlcAudioEffects().start(player, AudioEffects())
        outputs.clear()

        vlc_effects.VlcAudioEffects().start(player, AudioEffects())

        assert all(key != "audio-filter" for key, _value in outputs)

    def test_a_typed_option_left_to_itself(self, told):
        calls, _outputs = told

        vlc_effects.VlcAudioEffects(frozenset({"audio-filter"})).start(
            Mock(), AudioEffects()
        )

        assert all(key != "audio-filter" for _kind, key, _value in calls)


class TestMpv:
    def test_none_puts_nothing_in(self):
        assert mpv_effects.effect_filters(AudioEffects(), None) == []

    def test_the_equalizer_a_curve_through_the_bands_and_its_preamp(self):
        preamp, eq = mpv_effects.effect_filters(ROCK, None)

        assert preamp == "@gp-preamp:lavfi=[volume=volume=-7.0dB]"
        assert eq.startswith("@gp-eq:lavfi=[firequalizer=gain_entry='entry(60,8.0);")
        assert "entry(16000,11.2)'" in eq

    def test_in_vlc_s_order(self):
        effects = ROCK.model_copy(
            update={"levelling": Levelling.LIGHT, "is_night_mode": True}
        )

        chain = mpv_effects.effect_filters(effects, None)

        assert [entry.split("[", 1)[1].split("=", 1)[0] for entry in chain] == [
            "volume",
            "firequalizer",
            "dynaudnorm",
            "acompressor",
        ]

    def test_one_this_libmpv_has_not_left_out(self):
        # the Mac package's
        no_compressor = Abilities(
            filters=frozenset({"firequalizer", "volume"}), demuxers=frozenset()
        )

        effects = ROCK.model_copy(
            update={"levelling": Levelling.LIGHT, "is_night_mode": True}
        )

        assert len(mpv_effects.effect_filters(effects, no_compressor)) == 2
        assert mpv_effects.unavailable_effects(no_compressor) == {
            "levelling",
            "is_night_mode",
        }

    def test_bands_moved_where_they_are(self):
        moved = ROCK.with_band(0, 2.0)

        (command,) = mpv_effects.eq_commands(ROCK, moved)

        assert command[:3] == ("af-command", "gp-eq", "gain_entry")
        assert command[3].startswith("entry(60,2.0);")
        # a filter of the graph named: "all" is refused
        assert command[4] == "Parsed_firequalizer_0"

    def test_the_preamp_moved_where_it_is(self):
        (command,) = mpv_effects.eq_commands(ROCK, ROCK.with_preamp(-3))

        assert command == (
            "af-command",
            "gp-preamp",
            "volume",
            "-3.0dB",
            "Parsed_volume_0",
        )

    @pytest.mark.parametrize(
        "now",
        [
            ROCK.with_preset(EQ_OFF),
            ROCK.model_copy(update={"is_night_mode": True}),
            ROCK.model_copy(update={"levelling": Levelling.STRONG}),
        ],
    )
    def test_the_rest_sets_the_chain_anew(self, now):
        assert mpv_effects.eq_commands(ROCK, now) is None

    def test_turned_on_sets_the_chain_anew(self):
        assert mpv_effects.eq_commands(AudioEffects(), ROCK) is None

    def test_after_the_channel_mode_s(self, monkeypatch):
        monkeypatch.setattr(
            "gridplayer.mpv_player.player.abilities.known", lambda: None
        )

        af = audio_chain(AudioChannelMode.MONO, 2, AudioEffects(is_night_mode=True))[
            "af"
        ]

        pan, night = af.rsplit(",lavfi=[acompressor", 1)
        assert "pan=stereo" in pan
        assert night.startswith("=threshold=-30dB")

    def test_with_none_as_it_was(self):
        assert audio_chain(AudioChannelMode.UNSET, 2, AudioEffects())["af"] == ""


class TestTheMenu:
    @pytest.fixture
    def block(self):
        block = Mock()
        block.video_params = Video(uri="file:///a.mkv")
        block.is_video_initialized = True
        block.audio = AudioControl(block)
        return block

    def test_each_effect_set_the_rest_kept(self, block):
        block.audio.set_effects(ROCK.with_band(0, 3))

        block.audio.set_levelling(Levelling.STRONG)
        block.audio.toggle_night_mode()

        effects = block.video_params.audio_effects
        assert (effects.levelling, effects.is_night_mode) == (Levelling.STRONG, True)
        assert effects.eq_bands[0] == 3.0
        block.video_driver.set_audio_effects.assert_called_with(effects)

        block.audio.toggle_night_mode()

        assert not block.video_params.audio_effects.is_night_mode

    def test_a_preset_with_its_bands_off_keeping_them(self, block):
        block.audio.set_eq_preset("rock")

        assert block.video_params.audio_effects == ROCK

        block.audio.set_eq_preset(EQ_OFF)

        assert block.video_params.audio_effects == ROCK.with_preset(EQ_OFF)

    def test_its_items_resolve_and_tick(self):
        names = {name for name, _ in LEVELLING_ITEMS + EQUALIZER_ITEMS}

        assert "audio.even_out_volume.strong" in names
        assert "audio.equalizer.full_bass_treble" in names
        names.add("audio.equalizer.custom")
        for name in names | {f"{name}.all" for name in names} | {"audio.night_mode"}:
            assert name in ACTIONS, name

    @pytest.mark.parametrize(
        ("libs", "is_possible"),
        [((MediaLib.VLC,), True), ((MediaLib.VLC, MediaLib.MPV), False)],
    )
    def test_all_greyed_out_where_one_plays_on_an_mpv_without_it(
        self, monkeypatch, libs, is_possible
    ):
        monkeypatch.setattr(
            mpv_abilities,
            "known",
            lambda: Abilities(filters=frozenset({"volume"}), demuxers=frozenset()),
        )
        blocks = [Mock(video_driver=Mock(media_lib=lib)) for lib in libs]
        manager = SimpleNamespace(
            _ctx=SimpleNamespace(video_blocks=SimpleNamespace(initialized=blocks))
        )

        possible = VideoBlocksManager.is_all_audio_effect_possible

        assert possible(manager, "levelling") is is_possible
        assert possible(manager, "is_night_mode") is is_possible
