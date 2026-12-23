"""Tests for reading settings, the device table and the test pattern."""

from __future__ import annotations

from collections.abc import Callable

from govee_lights_sync import config, devices, testpattern
from govee_lights_sync.effects import STYLES


def reader(values: dict[str, object]) -> Callable[[str], object]:
    """Return a config reader over the given values."""
    return lambda key: values.get(key)


def test_defaults_are_the_documented_ones() -> None:
    """Defaults are the documented ones."""
    s = config.read(reader({}))
    assert s.effect.style == "glow"
    assert (s.effect.intensity, s.effect.brightness) == (5, 80)
    assert s.effect.palette == "album"
    assert s.effect.limit_flashing is True
    assert s.effect.layout == "strip"
    assert s.latency_ms == 300
    assert s.interval_ms == 50
    assert s.lights == ()


def test_values_are_normalized() -> None:
    """Values are normalized."""
    s = config.read(
        reader(
            {
                "style": "nonsense",
                "intensity": "9.0",
                "brightness": 500,
                "colors": "custom",
                "custom_colors": ["red", "blue"],
                "limit_flashing": "false",
                "update_rate": "safe",
                "latency_ms": "-5",
                "lights": ["10.0.0.46"],
            }
        )
    )
    assert s.effect.style == "glow"  # an unknown style falls back to the default
    assert s.effect.intensity == 9
    assert s.effect.brightness == 100  # clamped
    assert s.effect.custom_colors == ("red", "blue")
    assert s.effect.limit_flashing is False
    assert s.interval_ms == 200
    assert s.latency_ms == 0
    assert s.lights == ("10.0.0.46",)


def test_safe_styles_come_first_and_flashing_ones_are_labelled() -> None:
    """Safe styles come first and flashing ones are labelled."""
    titles = [style.title for style in STYLES.values()]
    assert titles[0] == "Glow"
    assert [t for t in titles if "strong flashing" in t] == titles[-1:]
    assert [s.flashing for s in STYLES.values()].count(True) == 1


def test_tested_models() -> None:
    """H61C5 and H6022 are confirmed on real lights; everything else is not."""
    assert devices.is_tested("H61C5")
    assert devices.is_tested("H6022")
    assert devices.segments_for("H6022") == 15
    assert devices.segments_for("H61C5") == 15
    assert not devices.is_tested("H6000")
    assert devices.segments_for("H6000") == 1
    assert devices.segments_for("") == 1


def test_new_models_and_segments_setting() -> None:
    """H6076 and H1AA5 are known; a light's Segments setting beats the table; 0 means automatic."""
    assert devices.segments_for("H6076") == 14
    assert devices.segments_for("H1AA5") == 80
    assert not devices.is_tested("H6076")
    assert devices.segments_for("H6000", 12) == 12
    assert devices.segments_for("H61C5", 7) == 7
    assert devices.segments_for("H61C5", 0) == 15
    settings = config.read({"segments_100047": 14, "segments_aabb": "bad"}.get, ("10.0.0.47", "AA:BB"))
    assert settings.segments_override("", "10.0.0.47") == 14
    assert settings.segments_override("AA:BB", "10.0.0.9") == 0
    assert not config.is_live("segments_100047")


def test_light_names() -> None:
    """A light's name is tidied, found by any of its ids, and cannot be long."""
    settings = config.read({"name_aabb": "  Floor   lamp ", "name_100047": "x" * 99}.get, ("AA:BB", "10.0.0.47"))
    assert settings.name_for("AA:BB", "10.0.0.9") == "Floor lamp"
    assert settings.name_for("", "10.0.0.47") == "x" * 40
    assert settings.name_for("CC:DD") == ""
    assert not config.is_live("name_aabb")


def test_test_pattern_walks_the_strip_then_shows_thirds() -> None:
    """Test pattern walks the strip then shows thirds."""
    frames = testpattern.pattern(15)
    first_dots = [f.index((255, 255, 255)) for _, f in frames[:15]]
    assert first_dots == list(range(15))
    thirds = frames[-2][1]
    assert thirds[0] == (255, 0, 0)
    assert thirds[7] == (0, 255, 0)
    assert thirds[14] == (0, 0, 255)
    assert frames[-1][1] == [(255, 255, 255)] * 15
    assert all(len(f) == 15 for _, f in frames)
    assert len(testpattern.pattern(1)) == 2  # a single color light only gets the colors


def test_effects_of_earlier_versions_map_to_the_new_ones() -> None:
    """A style saved by an earlier version becomes the closest effect."""
    expected = {
        "smooth": "glow",
        "ambient": "glow",
        "spectrum": "spectrum",
        "winamp": "spectrum",
        "energetic": "pulse",
        "party": "party",
        "kick": "strobe",
        "flashing": "strobe",
    }
    for old, new in expected.items():
        assert config.read({"style": old}.get).effect.style == new


def test_a_light_can_have_its_own_effect() -> None:
    """A light with its own effect gets it; the others follow the main one."""
    values = {
        "style": "glow",
        "intensity": 7,
        "effect_aabbccddeeff0011": "strobe",
        "effect_100047": "",
    }
    s = config.read(values.get, ("AA:BB:CC:DD:EE:FF:00:11", "10.0.0.47"))
    assert s.effect.style == "glow"
    own = s.effect_for("AA:BB:CC:DD:EE:FF:00:11", "10.0.0.46")
    assert own.style == "strobe"
    assert own.intensity == 7  # everything else is shared
    assert s.effect_for("", "10.0.0.47").style == "glow"  # "same as Effect"
    assert s.effect_for().style == "glow"


def test_a_light_effect_from_an_earlier_version_is_mapped() -> None:
    """A light's own effect uses the same mapping as the main one."""
    s = config.read({"effect_100046": "kick"}.get, ("10.0.0.46",))
    assert s.effect_for("10.0.0.46").style == "strobe"


def test_light_effects_apply_live() -> None:
    """Changing a light's effect does not reload the plugin."""
    assert config.is_live(config.light_effect_key("10.0.0.46"))
    assert config.is_live("style")
    assert not config.is_live("lights")
