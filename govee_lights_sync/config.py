"""Setting keys, choices, defaults and reading them back. No Music Assistant dependencies."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any, Final

from .effects import DEFAULT_LAYOUT, LAYOUTS, EffectSettings
from .effects.colors import PRESETS
from .effects.styles import resolve

CONF_LIGHTS: Final = "lights"
CONF_FOLLOW_PLAYER: Final = "follow_player"
CONF_STYLE: Final = "style"  # shown as "Effect"; the key is kept so saved settings carry over
CONF_INTENSITY: Final = "intensity"
CONF_BRIGHTNESS: Final = "brightness"
CONF_COLORS: Final = "colors"
CONF_CUSTOM_COLORS: Final = "custom_colors"
CONF_LIMIT_FLASHING: Final = "limit_flashing"
CONF_LAYOUT: Final = "layout"
CONF_LATENCY_MS: Final = "latency_ms"
CONF_UPDATE_RATE: Final = "update_rate"
CONF_REVERSE: Final = "reverse"
CONF_TEST_LIGHTS: Final = "test_lights"
LIGHT_EFFECT_PREFIX: Final = "effect_"  # one per light: "effect_" + light_slug(light)
LIGHT_SEGMENTS_PREFIX: Final = "segments_"  # one per light: "segments_" + light_slug(light)
LIGHT_NAME_PREFIX: Final = "name_"  # one per light: "name_" + light_slug(light)
AUTO_SEGMENTS: Final = 0  # a light's Segments setting when the plugin should work it out
MAX_SEGMENTS: Final = 200
SAME_EFFECT: Final = ""  # a light's own effect when it follows the main one

# the settings that can change while music plays; anything else reloads the plugin
LIVE_KEYS: Final = frozenset(
    {
        CONF_FOLLOW_PLAYER,
        CONF_STYLE,
        CONF_INTENSITY,
        CONF_BRIGHTNESS,
        CONF_COLORS,
        CONF_CUSTOM_COLORS,
        CONF_LIMIT_FLASHING,
        CONF_LAYOUT,
        CONF_LATENCY_MS,
        CONF_UPDATE_RATE,
        CONF_REVERSE,
    }
)

DEFAULT_INTENSITY: Final = 5
DEFAULT_BRIGHTNESS: Final = 80
# Light latency: segment updates reach the light about 250-385 ms after they are sent (measured
# on an H61C5), so rendering about 300 ms ahead lines the light up with the audio.
DEFAULT_LATENCY_MS: Final = 300
DEFAULT_COLORS: Final = "album"
DEFAULT_CUSTOM_COLORS: Final = ("red", "orange", "blue")

# value -> (title, milliseconds between updates)
UPDATE_RATES: Final[dict[str, tuple[str, int]]] = {
    "fast": ("Fast (about 20 a second)", 50),
    "balanced": ("Balanced (10 a second)", 100),
    "safe": ("Safe (5 a second)", 200),
}
DEFAULT_UPDATE_RATE: Final = "fast"

# value -> title; "album" and "custom" are not ready-made sets but belong in the same list
COLOR_CHOICES: Final[dict[str, str]] = {
    "album": "Album art",
    **{key: title for key, (title, _) in PRESETS.items()},
    "custom": "Custom",
}

SPECTRUM_BINS: Final = 17
SPECTRUM_SCALE: Final = "mel"
SPECTRUM_F_MIN: Final = 20
SPECTRUM_F_MAX: Final = 20000


def light_slug(light: str) -> str:
    """Return a light's id (device id or IP) as it appears in its own setting's key."""
    return re.sub(r"[^0-9a-z]", "", light.lower())


def light_effect_key(light: str) -> str:
    """Return the key of the setting that holds one light's own effect."""
    return LIGHT_EFFECT_PREFIX + light_slug(light)


def light_segments_key(light: str) -> str:
    """Return the key of the setting that holds one light's segment count."""
    return LIGHT_SEGMENTS_PREFIX + light_slug(light)


def light_name_key(light: str) -> str:
    """Return the key of the setting that holds one light's own name."""
    return LIGHT_NAME_PREFIX + light_slug(light)


def is_live(key: str) -> bool:
    """Return True when a change to this setting can be applied while music plays."""
    return key in LIVE_KEYS or key.startswith(LIGHT_EFFECT_PREFIX)


@dataclass(frozen=True, slots=True)
class Settings:
    """The plugin's settings, read from the config."""

    effect: EffectSettings
    latency_ms: int
    interval_ms: int
    lights: tuple[str, ...]  # device ids or IPs to use; empty means every light that is found
    follow_player: str = ""  # speaker to follow without grouping; empty means use grouping
    light_effects: tuple[tuple[str, str], ...] = ()  # (light slug, effect) where it differs
    light_segments: tuple[tuple[str, int], ...] = ()  # (light slug, count) where one is set
    light_names: tuple[tuple[str, str], ...] = ()  # (light slug, name) where one is set

    def name_for(self, *ids: str) -> str:
        """Return the name given to the light known by any of ``ids``; empty when it has none."""
        own = dict(self.light_names)
        for light in ids:
            name = own.get(light_slug(light)) if light else None
            if name:
                return name
        return ""

    def segments_override(self, *ids: str) -> int:
        """Return the Segments setting of the light known by any of ``ids``; 0 means automatic."""
        own = dict(self.light_segments)
        for light in ids:
            count = own.get(light_slug(light)) if light else None
            if count:
                return count
        return AUTO_SEGMENTS

    def effect_for(self, *ids: str) -> EffectSettings:
        """Return the effect settings of the light known by any of ``ids`` (device id, IP)."""
        own = dict(self.light_effects)
        for light in ids:
            style = own.get(light_slug(light)) if light else None
            if style:
                return replace(self.effect, style=style)
        return self.effect


def _int(value: Any, default: int, low: int, high: int) -> int:
    try:
        # stored numbers can come back as float or str, so normalize before truncating
        number = int(float(str(value)))
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def _bool(value: Any, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def _list(value: Any) -> tuple[str, ...]:
    return tuple(str(v) for v in value) if isinstance(value, list | tuple) else ()


def read(get: Callable[[str], Any], known_lights: tuple[str, ...] = ()) -> Settings:
    """
    Read the settings through ``get(key)``, which returns None for a missing value.

    ``known_lights`` are the ids (device id or IP) of the lights whose own effect to look up.
    """
    layout = str(get(CONF_LAYOUT) or DEFAULT_LAYOUT)
    palette = str(get(CONF_COLORS) or DEFAULT_COLORS)
    rate = str(get(CONF_UPDATE_RATE) or DEFAULT_UPDATE_RATE)
    custom = _list(get(CONF_CUSTOM_COLORS))
    effect = EffectSettings(
        style=resolve(str(get(CONF_STYLE) or "")),
        intensity=_int(get(CONF_INTENSITY), DEFAULT_INTENSITY, 1, 10),
        brightness=_int(get(CONF_BRIGHTNESS), DEFAULT_BRIGHTNESS, 5, 100),
        palette=palette if palette in COLOR_CHOICES else DEFAULT_COLORS,
        custom_colors=custom if get(CONF_CUSTOM_COLORS) is not None else DEFAULT_CUSTOM_COLORS,
        limit_flashing=_bool(get(CONF_LIMIT_FLASHING), True),
        layout=layout if layout in LAYOUTS else DEFAULT_LAYOUT,
        reverse=_bool(get(CONF_REVERSE), False),
    )
    own: list[tuple[str, str]] = []
    for light in known_lights:
        value = str(get(light_effect_key(light)) or SAME_EFFECT)
        if value != SAME_EFFECT:
            own.append((light_slug(light), resolve(value)))
    counts: list[tuple[str, int]] = []
    for light in known_lights:
        count = _int(get(light_segments_key(light)), AUTO_SEGMENTS, AUTO_SEGMENTS, MAX_SEGMENTS)
        if count:
            counts.append((light_slug(light), count))
    names = [
        (light_slug(light), name)
        for light in known_lights
        if (name := " ".join(str(get(light_name_key(light)) or "").split())[:40])
    ]
    return Settings(
        effect=effect,
        latency_ms=_int(get(CONF_LATENCY_MS), DEFAULT_LATENCY_MS, 0, 3000),
        interval_ms=UPDATE_RATES.get(rate, UPDATE_RATES[DEFAULT_UPDATE_RATE])[1],
        lights=_list(get(CONF_LIGHTS)),
        follow_player=str(get(CONF_FOLLOW_PLAYER) or "").strip(),
        light_effects=tuple(own),
        light_segments=tuple(counts),
        light_names=tuple(names),
    )
