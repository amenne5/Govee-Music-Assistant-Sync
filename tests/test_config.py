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
    assert s.effect.style == "smooth"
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
    assert s.effect.style == "smooth"  # an unknown style falls back to the default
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
    assert titles[0] == "Smooth"
    assert [t for t in titles if "strong flashing" in t] == titles[-2:]


def test_only_h61c5_is_tested() -> None:
    """Only h61c5 is tested."""
    assert devices.is_tested("H61C5")
    assert devices.segments_for("H61C5") == 15
    assert not devices.is_tested("H6000")
    assert devices.segments_for("H6000") == 1
    assert devices.segments_for("") == 1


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


def test_built_in_preset_overrides_the_manual_settings() -> None:
    """Built in preset overrides the manual settings."""
    values = {"preset": "chill", "style": "party", "intensity": 9, "brightness": 100}
    effect = config.read(values.get).effect
    assert (effect.style, effect.intensity, effect.brightness, effect.palette) == (
        "ambient",
        3,
        60,
        "warm",
    )


def test_custom_slot_uses_its_own_values() -> None:
    """Custom slot uses its own values."""
    values = {
        "preset": "custom2",
        "style": "smooth",
        "custom2_style": "kick",
        "custom2_intensity": 7,
        "custom2_brightness": 55,
        "custom2_colors": "custom",
        "custom2_custom_colors": ["red", "blue"],
    }
    effect = config.read(values.get).effect
    assert (effect.style, effect.intensity, effect.brightness) == ("kick", 7, 55)
    assert effect.palette == "custom"
    assert effect.custom_colors == ("red", "blue")


def test_manual_preset_uses_the_plain_settings() -> None:
    """Manual preset uses the plain settings."""
    assert config.read({"preset": "manual", "intensity": 8}.get).effect.intensity == 8


def test_built_in_preset_colors_can_be_overridden() -> None:
    """Built in preset colors can be overridden."""
    chill = {"preset": "chill", "colors": "rainbow"}
    assert config.read(chill.get).effect.palette == "rainbow"
    assert config.read({"preset": "chill", "colors": "preset"}.get).effect.palette == "warm"
    custom = {"preset": "chill", "colors": "custom", "custom_colors": ["red", "blue"]}
    effect = config.read(custom.get).effect
    assert effect.palette == "custom"
    assert effect.custom_colors == ("red", "blue")
    # Manual treats "follow the preset" as album art
    assert config.read({"preset": "manual", "colors": "preset"}.get).effect.palette == "album"
