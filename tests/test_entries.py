"""Tests for the settings screen."""

from __future__ import annotations

import pytest

pytest.importorskip("music_assistant_models")

from govee_lights_sync.entries import build  # noqa: E402
from govee_lights_sync.lan import GoveeDevice  # noqa: E402

STRIP = GoveeDevice("10.0.0.46", "AA:BB:CC:DD:EE:FF:00:11", "H61C5")
LAMP = GoveeDevice("10.0.0.47", "", "H6008")


def keys(entries: tuple) -> list[str]:
    """Return the keys of the entries that are shown."""
    return [e.key for e in entries if not e.hidden]


def test_first_screen_is_short() -> None:
    """The first screen holds at most eight settings, plus the notice."""
    entries = build([STRIP])
    basic = [e.key for e in entries if not e.advanced and not e.hidden and e.key not in ("photosensitivity", "version")]
    assert basic == ["lights", "follow_player", "style", "colors", "intensity", "brightness", "limit_flashing"]
    advanced = [e.key for e in entries if e.advanced]
    assert advanced == ["segments_aabbccddeeff0011", "name_aabbccddeeff0011", "layout", "reverse", "latency_ms", "update_rate", "test_lights"]


def test_version_and_light_names() -> None:
    """The settings start with the version; a name set for a light shows in the lists."""
    import tomllib  # noqa: PLC0415
    from pathlib import Path  # noqa: PLC0415

    from govee_lights_sync import __version__  # noqa: PLC0415

    entries = build([STRIP, LAMP], {"name_aabbccddeeff0011": "  Floor   lamp "}.get)
    assert entries[0].key == "version"
    assert entries[0].label == f"Govee Lights Sync v{__version__}"
    pyproject = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text())
    assert pyproject["project"]["version"] == __version__
    lights = next(e for e in entries if e.key == "lights")
    assert [o.title for o in lights.options] == ["Floor lamp (H61C5, 10.0.0.46)", "H6008 (10.0.0.47)"]
    assert {e.key: e.label for e in entries}["segments_aabbccddeeff0011"] == "Segments on Floor lamp (H61C5, 10.0.0.46)"
    assert {e.key: e.label for e in entries}["name_100047"] == "Name for H6008 (10.0.0.47)"


def test_each_light_gets_a_segments_setting() -> None:
    """Every light in use has its own Segments setting, automatic (0) by default."""
    entries = build([STRIP, LAMP])
    labels = {e.key: e.label for e in entries}
    assert labels["segments_100047"] == "Segments on H6008 (10.0.0.47)"
    entry = next(e for e in entries if e.key == "segments_100047")
    assert entry.default_value == 0
    assert entry.advanced
    assert entry.requires_reload
    chosen = {"lights": ["10.0.0.47"]}.get
    assert [k for k in keys(build([STRIP, LAMP], chosen)) if k.startswith("segments_")] == ["segments_100047"]


def test_every_entry_has_a_label() -> None:
    """Every entry has a label from strings.json."""
    for entry in build([STRIP, LAMP]):
        assert entry.label
    assert next(e for e in build() if e.key == "style").label == "Effect"


def test_each_light_gets_its_own_effect_when_there_are_two() -> None:
    """With two lights, each can have its own effect, right below Effect."""
    shown = keys(build([STRIP, LAMP]))
    assert shown[shown.index("style") + 1 : shown.index("colors")] == ["effect_aabbccddeeff0011", "effect_100047"]
    labels = {e.key: e.label for e in build([STRIP, LAMP])}
    assert labels["effect_100047"] == "Effect on H6008 (10.0.0.47)"
    options = next(e for e in build([STRIP, LAMP]) if e.key == "effect_100047").options
    assert options[0].title == "Same as Effect"
    assert len(options) == 7


def test_one_light_has_no_light_effects() -> None:
    """A single light (or a single chosen light) has nothing to pick separately."""
    assert not [k for k in keys(build([STRIP])) if k.startswith("effect_")]
    chosen = {"lights": ["10.0.0.47"]}.get
    assert not [k for k in keys(build([STRIP, LAMP], chosen)) if k.startswith("effect_")]


def test_custom_colors_only_show_for_custom() -> None:
    """Custom colors only show when Colors is Custom."""
    assert "custom_colors" not in keys(build([STRIP]))
    assert "custom_colors" in keys(build([STRIP], {"colors": "custom"}.get))


def test_no_presets_left() -> None:
    """The preset list and the custom slots are gone."""
    all_keys = [e.key for e in build([STRIP, LAMP])]
    assert "preset" not in all_keys
    assert not [k for k in all_keys if k.startswith("custom") and k != "custom_colors"]
