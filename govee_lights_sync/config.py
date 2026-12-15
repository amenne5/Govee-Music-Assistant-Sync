"""Setting keys, choices, defaults and reading them back. No Music Assistant dependencies."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Final

from .effects import DEFAULT_LAYOUT, DEFAULT_STYLE, LAYOUTS, STYLES, EffectSettings
from .effects.colors import PRESETS
from .presets import BUILT_IN, MANUAL, SLOT_FIELDS, SLOTS, slot_key

CONF_LIGHTS: Final = "lights"
CONF_FOLLOW_PLAYER: Final = "follow_player"
CONF_PRESET: Final = "preset"
CONF_STYLE: Final = "style"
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

# the settings that can change while music plays; anything else reloads the plugin
LIVE_KEYS: Final = frozenset(
    {
        CONF_FOLLOW_PLAYER,
        CONF_PRESET,
        *(slot_key(slot, field) for slot in SLOTS for field in SLOT_FIELDS),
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
# the main Colors setting's own default: follow the chosen preset (album art when Manual)
COLORS_FROM_PRESET: Final = "preset"

# value -> (title, milliseconds between updates)
UPDATE_RATES: Final[dict[str, tuple[str, int]]] = {
    "fast": ("Fast (about 20 a second)", 50),
    "balanced": ("Balanced (10 a second)", 100),
    "safe": ("Safe (5 a second)", 200),
}
DEFAULT_UPDATE_RATE: Final = "fast"

# value -> title; "album" and "custom" are not presets but belong in the same list
COLOR_CHOICES: Final[dict[str, str]] = {
    "album": "Album art",
    **{key: title for key, (title, _) in PRESETS.items()},
    "custom": "Custom",
}

# the main Colors setting also offers following the preset
MAIN_COLOR_CHOICES: Final[dict[str, str]] = {
    COLORS_FROM_PRESET: "Preset's own colors (album art for Manual)",
    **COLOR_CHOICES,
}

SPECTRUM_BINS: Final = 17
SPECTRUM_SCALE: Final = "mel"
SPECTRUM_F_MIN: Final = 20
SPECTRUM_F_MAX: Final = 20000


@dataclass(frozen=True, slots=True)
class Settings:
    """The plugin's settings, read from the config."""

    effect: EffectSettings
    latency_ms: int
    interval_ms: int
    lights: tuple[str, ...]  # device ids or IPs to use; empty means every light that is found
    follow_player: str = ""  # speaker to follow without grouping; empty means use grouping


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


def read(get: Callable[[str], Any]) -> Settings:
    """Read the settings through ``get(key)``, which returns None for a missing value."""
    preset = str(get(CONF_PRESET) or MANUAL)
    if preset in BUILT_IN:
        built_in = BUILT_IN[preset]
        values = {
            CONF_STYLE: built_in.style,
            CONF_INTENSITY: built_in.intensity,
            CONF_BRIGHTNESS: built_in.brightness,
            CONF_COLORS: built_in.colors,
        }
        chosen = str(get(CONF_COLORS) or COLORS_FROM_PRESET)

        def everyday(key: str) -> Any:
            # the user's own pick of colors wins over the preset's
            if key == CONF_COLORS and chosen in COLOR_CHOICES:
                return chosen
            if key == CONF_CUSTOM_COLORS:
                return get(key)
            return values.get(key)
    elif preset in SLOTS:

        def everyday(key: str) -> Any:
            return get(slot_key(preset, {CONF_CUSTOM_COLORS: "custom_colors"}.get(key, key)))

    else:

        def everyday(key: str) -> Any:
            value = get(key)
            return DEFAULT_COLORS if key == CONF_COLORS and value == COLORS_FROM_PRESET else value
    style = str(everyday(CONF_STYLE) or DEFAULT_STYLE)
    layout = str(get(CONF_LAYOUT) or DEFAULT_LAYOUT)
    palette = str(everyday(CONF_COLORS) or DEFAULT_COLORS)
    rate = str(get(CONF_UPDATE_RATE) or DEFAULT_UPDATE_RATE)
    effect = EffectSettings(
        style=style if style in STYLES else DEFAULT_STYLE,
        intensity=_int(everyday(CONF_INTENSITY), DEFAULT_INTENSITY, 1, 10),
        brightness=_int(everyday(CONF_BRIGHTNESS), DEFAULT_BRIGHTNESS, 5, 100),
        palette=palette if palette in COLOR_CHOICES else DEFAULT_COLORS,
        custom_colors=_list(everyday(CONF_CUSTOM_COLORS)),
        limit_flashing=_bool(get(CONF_LIMIT_FLASHING), True),
        layout=layout if layout in LAYOUTS else DEFAULT_LAYOUT,
        reverse=_bool(get(CONF_REVERSE), False),
    )
    return Settings(
        effect=effect,
        latency_ms=_int(get(CONF_LATENCY_MS), DEFAULT_LATENCY_MS, 0, 3000),
        interval_ms=UPDATE_RATES.get(rate, UPDATE_RATES[DEFAULT_UPDATE_RATE])[1],
        lights=_list(get(CONF_LIGHTS)),
        follow_player=str(get(CONF_FOLLOW_PLAYER) or "").strip(),
    )
