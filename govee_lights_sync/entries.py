"""The settings screen: what Music Assistant shows, in the order it shows it."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from dataclasses import replace
from pathlib import Path
from typing import Any, Final

from music_assistant_models.config_entries import ConfigEntry, ConfigValueOption
from music_assistant_models.enums import ConfigEntryType

from . import __version__
from .config import (
    COLOR_CHOICES,
    CONF_BRIGHTNESS,
    CONF_COLORS,
    CONF_CUSTOM_COLORS,
    CONF_FOLLOW_PLAYER,
    CONF_INTENSITY,
    CONF_LATENCY_MS,
    CONF_LAYOUT,
    CONF_LIGHTS,
    CONF_LIMIT_FLASHING,
    CONF_REVERSE,
    CONF_STYLE,
    CONF_TEST_LIGHTS,
    CONF_UPDATE_RATE,
    AUTO_SEGMENTS,
    MAX_SEGMENTS,
    DEFAULT_BRIGHTNESS,
    DEFAULT_COLORS,
    DEFAULT_CUSTOM_COLORS,
    DEFAULT_INTENSITY,
    DEFAULT_LATENCY_MS,
    DEFAULT_UPDATE_RATE,
    LIGHT_EFFECT_PREFIX,
    LIGHT_NAME_PREFIX,
    LIGHT_SEGMENTS_PREFIX,
    SAME_EFFECT,
    UPDATE_RATES,
    light_effect_key,
    light_name_key,
    light_segments_key,
)
from .effects import DEFAULT_LAYOUT, DEFAULT_STYLE, LAYOUTS, NAMED_COLORS, STYLES
from .lan import GoveeDevice

# Music Assistant only compiles the translations of its own providers, so the labels and
# descriptions of strings.json have to be put on the entries here
_STRINGS: Final = json.loads(Path(__file__).with_name("strings.json").read_text(encoding="utf-8"))[
    "config_entries"
]


def light_id(device: GoveeDevice) -> str:
    """Return how a light is chosen in the settings: its device id, or its IP without one."""
    return device.device_id or device.ip


def light_title(device: GoveeDevice, name: str = "") -> str:
    """Return the name a light is shown with: the name given to it, then model and address."""
    if name:
        return f"{name} ({device.sku or 'Govee'}, {device.ip})"
    return f"{device.sku or 'Govee'} ({device.ip})"


def _labelled(entry: ConfigEntry, titles: dict[str, str]) -> ConfigEntry:
    if entry.key == "version":
        return replace(entry, label=_STRINGS["version"]["label"].format(version=__version__))
    if entry.key.startswith(LIGHT_NAME_PREFIX):
        text = _STRINGS["light_name"]
        text = {**text, "label": text["label"].format(light=titles.get(entry.key, "this light"))}
    elif entry.key.startswith(LIGHT_EFFECT_PREFIX):
        text = _STRINGS["light_effect"]
        text = {**text, "label": text["label"].format(light=titles.get(entry.key, "this light"))}
    elif entry.key.startswith(LIGHT_SEGMENTS_PREFIX):
        text = _STRINGS["light_segments"]
        text = {**text, "label": text["label"].format(light=titles.get(entry.key, "this light"))}
    else:
        text = _STRINGS[entry.key]
    button = {"action_label": text["label"]} if entry.action else {}
    return replace(entry, label=text["label"], description=text.get("description"), **button)


def used_lights(lights: Iterable[GoveeDevice], get: Callable[[str], Any]) -> list[GoveeDevice]:
    """Return the lights the plugin drives: the chosen ones, or every light found."""
    found = list(lights)
    chosen = {str(v) for v in (get(CONF_LIGHTS) or [])}
    if not chosen:
        return found
    return [d for d in found if d.device_id in chosen or d.ip in chosen]


def build(
    lights: Iterable[GoveeDevice] = (),
    get: Callable[[str], Any] | None = None,
    players: Iterable[tuple[str, str]] = (),
    driven: Iterable[GoveeDevice] | None = None,
) -> tuple[ConfigEntry, ...]:
    """
    Return the entries: the everyday ones first, the timing and hardware ones as advanced.

    Labels and descriptions come from strings.json; only the option titles are set here.
    ``get(key)`` reads the saved settings; ``driven`` are the lights in use, when known. Music Assistant only greys out a field whose
    ``depends_on`` is unmet, so those are also marked hidden; it asks for the entries again
    after each immediately applied change.
    """
    get = get or (lambda _key: None)
    found = list(lights)
    used = list(driven) if driven is not None else used_lights(found, get)
    # a light of its own only makes sense when there is more than one light
    own = used if len(used) > 1 else []
    names = {light_id(d): " ".join(str(get(light_name_key(light_id(d))) or "").split())[:40] for d in found}
    titles = {light_effect_key(light_id(d)): light_title(d, names[light_id(d)]) for d in own}
    titles |= {light_segments_key(light_id(d)): light_title(d, names[light_id(d)]) for d in used}
    titles |= {light_name_key(light_id(d)): light_title(d) for d in used}
    custom = get(CONF_COLORS) == "custom"
    return tuple(
        _labelled(replace(entry, hidden=entry.key == CONF_CUSTOM_COLORS and not custom), titles)
        for entry in _entries(found, own, used, players, names)
    )


def _entries(
    lights: list[GoveeDevice],
    own: list[GoveeDevice],
    used: list[GoveeDevice],
    players: Iterable[tuple[str, str]] = (),
    names: dict[str, str] | None = None,
) -> tuple[ConfigEntry, ...]:
    effects = [ConfigValueOption(key, title=style.title) for key, style in STYLES.items()]
    live = {"immediate_apply": True, "category": "settings"}
    return (
        ConfigEntry(key="version", type=ConfigEntryType.LABEL, required=False, category="settings"),
        ConfigEntry(
            key="photosensitivity",
            type=ConfigEntryType.ALERT,
            required=False,
            category="settings",
        ),
        ConfigEntry(
            key=CONF_LIGHTS,
            type=ConfigEntryType.STRING,
            multi_value=True,
            default_value=[],
            required=False,
            options=[ConfigValueOption(light_id(d), title=light_title(d, (names or {}).get(light_id(d), ""))) for d in lights],
            requires_reload=True,
            category="settings",
        ),
        ConfigEntry(
            key=CONF_FOLLOW_PLAYER,
            type=ConfigEntryType.STRING,
            default_value="",
            required=False,
            options=[
                ConfigValueOption("", title="None (lights react to the group they are in)"),
                *(ConfigValueOption(pid, title=name) for pid, name in players),
            ],
            **live,
        ),
        ConfigEntry(
            key=CONF_STYLE,
            type=ConfigEntryType.STRING,
            default_value=DEFAULT_STYLE,
            options=effects,
            **live,
        ),
        *(
            ConfigEntry(
                key=light_effect_key(light_id(d)),
                type=ConfigEntryType.STRING,
                default_value=SAME_EFFECT,
                required=False,
                options=[ConfigValueOption(SAME_EFFECT, title="Same as Effect"), *effects],
                **live,
            )
            for d in own
        ),
        ConfigEntry(
            key=CONF_COLORS,
            type=ConfigEntryType.STRING,
            default_value=DEFAULT_COLORS,
            options=[ConfigValueOption(key, title=title) for key, title in COLOR_CHOICES.items()],
            **live,
        ),
        ConfigEntry(
            key=CONF_CUSTOM_COLORS,
            type=ConfigEntryType.STRING,
            multi_value=True,
            default_value=list(DEFAULT_CUSTOM_COLORS),
            required=False,
            options=[ConfigValueOption(key, title=title) for key, (title, _) in NAMED_COLORS.items()],
            depends_on=CONF_COLORS,
            depends_on_value="custom",
            **live,
        ),
        ConfigEntry(
            key=CONF_INTENSITY,
            type=ConfigEntryType.INTEGER,
            default_value=DEFAULT_INTENSITY,
            range=(1, 10),
            **live,
        ),
        ConfigEntry(
            key=CONF_BRIGHTNESS,
            type=ConfigEntryType.INTEGER,
            default_value=DEFAULT_BRIGHTNESS,
            range=(5, 100),
            **live,
        ),
        ConfigEntry(
            key=CONF_LIMIT_FLASHING,
            type=ConfigEntryType.BOOLEAN,
            default_value=True,
            **live,
        ),
        *(
            ConfigEntry(
                key=light_segments_key(light_id(d)),
                type=ConfigEntryType.INTEGER,
                default_value=AUTO_SEGMENTS,
                range=(AUTO_SEGMENTS, MAX_SEGMENTS),
                required=False,
                requires_reload=True,
                advanced=True,
                category="settings",
            )
            for d in used
        ),
        *(
            ConfigEntry(
                key=light_name_key(light_id(d)),
                type=ConfigEntryType.STRING,
                default_value="",
                required=False,
                requires_reload=True,
                advanced=True,
                category="settings",
            )
            for d in used
        ),
        ConfigEntry(
            key=CONF_LAYOUT,
            type=ConfigEntryType.STRING,
            default_value=DEFAULT_LAYOUT,
            options=[ConfigValueOption(key, title=title) for key, title in LAYOUTS.items()],
            advanced=True,
            **live,
        ),
        ConfigEntry(
            key=CONF_REVERSE,
            type=ConfigEntryType.BOOLEAN,
            default_value=False,
            advanced=True,
            **live,
        ),
        ConfigEntry(
            key=CONF_LATENCY_MS,
            type=ConfigEntryType.INTEGER,
            default_value=DEFAULT_LATENCY_MS,
            range=(0, 3000),
            advanced=True,
            **live,
        ),
        ConfigEntry(
            key=CONF_UPDATE_RATE,
            type=ConfigEntryType.STRING,
            default_value=DEFAULT_UPDATE_RATE,
            options=[ConfigValueOption(key, title=title) for key, (title, _) in UPDATE_RATES.items()],
            advanced=True,
            **live,
        ),
        ConfigEntry(
            key=CONF_TEST_LIGHTS,
            type=ConfigEntryType.ACTION,
            action=CONF_TEST_LIGHTS,
            required=False,
            advanced=True,
            category="settings",
        ),
    )
