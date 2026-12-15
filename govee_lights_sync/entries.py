"""The settings screen: what Music Assistant shows, in the order it shows it."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from dataclasses import replace
from pathlib import Path
from typing import Any, Final

from music_assistant_models.config_entries import ConfigEntry, ConfigValueOption
from music_assistant_models.enums import ConfigEntryType

from .config import (
    COLOR_CHOICES,
    COLORS_FROM_PRESET,
    CONF_BRIGHTNESS,
    CONF_COLORS,
    CONF_CUSTOM_COLORS,
    CONF_FOLLOW_PLAYER,
    CONF_INTENSITY,
    CONF_LATENCY_MS,
    CONF_LAYOUT,
    CONF_LIGHTS,
    CONF_LIMIT_FLASHING,
    CONF_PRESET,
    CONF_REVERSE,
    CONF_STYLE,
    CONF_TEST_LIGHTS,
    CONF_UPDATE_RATE,
    DEFAULT_BRIGHTNESS,
    DEFAULT_COLORS,
    DEFAULT_INTENSITY,
    DEFAULT_LATENCY_MS,
    DEFAULT_UPDATE_RATE,
    MAIN_COLOR_CHOICES,
    UPDATE_RATES,
)
from .effects import DEFAULT_LAYOUT, DEFAULT_STYLE, LAYOUTS, NAMED_COLORS, STYLES
from .lan import GoveeDevice
from .presets import BUILT_IN, MANUAL, SLOTS, default_slot_name, slot_key

# Music Assistant only compiles the translations of its own providers, so the labels and
# descriptions of strings.json have to be put on the entries here
_STRINGS: Final = json.loads(Path(__file__).with_name("strings.json").read_text(encoding="utf-8"))[
    "config_entries"
]


def _labelled(entry: ConfigEntry) -> ConfigEntry:
    slot = next((s for s in SLOTS if entry.key.startswith(f"{s}_")), None)
    if slot:
        text = _STRINGS[f"slot_{entry.key.removeprefix(f'{slot}_')}"]
        text = {**text, "label": text["label"].format(n=slot.removeprefix("custom"))}
    else:
        text = _STRINGS[entry.key]
    button = {"action_label": text["label"]} if entry.action else {}
    return replace(entry, label=text["label"], description=text.get("description"), **button)


def build(
    lights: Iterable[GoveeDevice] = (),
    get: Callable[[str], Any] | None = None,
    players: Iterable[tuple[str, str]] = (),
) -> tuple[ConfigEntry, ...]:
    """
    Return the entries: the everyday ones first, the timing and hardware ones as advanced.

    Labels and descriptions come from strings.json; only the option titles are set here.
    ``get(key)`` reads the saved settings: only the fields of the chosen preset are shown.
    Music Assistant only greys out a field whose ``depends_on`` is unmet, so the others are
    marked hidden; it asks for the entries again after each immediately applied change.
    """
    get = get or (lambda _key: None)
    slot_names = {slot: str(get(slot_key(slot, "name")) or "") for slot in SLOTS}
    return tuple(
        _labelled(replace(entry, hidden=_hidden(entry.key, get)))
        for entry in _entries(lights, slot_names, players)
    )


def _hidden(key: str, get: Callable[[str], Any]) -> bool:
    preset = str(get(CONF_PRESET) or MANUAL)
    if preset not in BUILT_IN and preset not in SLOTS:
        preset = MANUAL
    if key in (CONF_STYLE, CONF_INTENSITY, CONF_BRIGHTNESS):
        return preset != MANUAL
    # Colors also overrides a built-in preset's colors; a custom slot has its own
    if key == CONF_COLORS:
        return preset in SLOTS
    if key == CONF_CUSTOM_COLORS:
        return preset in SLOTS or get(CONF_COLORS) != "custom"
    for slot in SLOTS:
        if key.startswith(f"{slot}_"):
            if key == slot_key(slot, "custom_colors"):
                return preset != slot or get(slot_key(slot, "colors")) != "custom"
            return preset != slot
    return False


def _entries(
    lights: Iterable[GoveeDevice],
    slot_names: dict[str, str],
    players: Iterable[tuple[str, str]] = (),
) -> tuple[ConfigEntry, ...]:
    light_options = [ConfigValueOption(d.device_id or d.ip, title=f"{d.sku or 'Govee'} ({d.ip})") for d in lights]
    return (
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
            options=light_options,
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
            immediate_apply=True,
            category="settings",
        ),
        ConfigEntry(
            key=CONF_PRESET,
            type=ConfigEntryType.STRING,
            default_value=MANUAL,
            options=[
                ConfigValueOption(MANUAL, title="Manual (use the settings below)"),
                *(ConfigValueOption(key, title=p.title) for key, p in BUILT_IN.items()),
                *(
                    ConfigValueOption(slot, title=slot_names.get(slot) or default_slot_name(slot))
                    for slot in SLOTS
                ),
            ],
            immediate_apply=True,
            category="settings",
        ),
        ConfigEntry(
            key=CONF_STYLE,
            type=ConfigEntryType.STRING,
            default_value=DEFAULT_STYLE,
            options=[ConfigValueOption(key, title=style.title) for key, style in STYLES.items()],
            depends_on=CONF_PRESET,
            depends_on_value=MANUAL,
            immediate_apply=True,
            category="settings",
        ),
        ConfigEntry(
            key=CONF_INTENSITY,
            type=ConfigEntryType.INTEGER,
            default_value=DEFAULT_INTENSITY,
            range=(1, 10),
            depends_on=CONF_PRESET,
            depends_on_value=MANUAL,
            immediate_apply=True,
            category="settings",
        ),
        ConfigEntry(
            key=CONF_BRIGHTNESS,
            type=ConfigEntryType.INTEGER,
            default_value=DEFAULT_BRIGHTNESS,
            range=(5, 100),
            depends_on=CONF_PRESET,
            depends_on_value=MANUAL,
            immediate_apply=True,
            category="settings",
        ),
        ConfigEntry(
            key=CONF_COLORS,
            type=ConfigEntryType.STRING,
            default_value=COLORS_FROM_PRESET,
            options=[ConfigValueOption(key, title=title) for key, title in MAIN_COLOR_CHOICES.items()],
            immediate_apply=True,
            category="settings",
        ),
        ConfigEntry(
            key=CONF_CUSTOM_COLORS,
            type=ConfigEntryType.STRING,
            multi_value=True,
            default_value=["red", "orange", "blue"],
            required=False,
            options=[ConfigValueOption(key, title=title) for key, (title, _) in NAMED_COLORS.items()],
            depends_on=CONF_COLORS,
            depends_on_value="custom",
            immediate_apply=True,
            category="settings",
        ),
        *_slot_entries(),
        ConfigEntry(
            key=CONF_LIMIT_FLASHING,
            type=ConfigEntryType.BOOLEAN,
            default_value=True,
            immediate_apply=True,
            category="settings",
        ),
        ConfigEntry(
            key=CONF_LAYOUT,
            type=ConfigEntryType.STRING,
            default_value=DEFAULT_LAYOUT,
            options=[ConfigValueOption(key, title=title) for key, title in LAYOUTS.items()],
            immediate_apply=True,
            advanced=True,
            category="settings",
        ),
        ConfigEntry(
            key=CONF_LATENCY_MS,
            type=ConfigEntryType.INTEGER,
            default_value=DEFAULT_LATENCY_MS,
            range=(0, 3000),
            immediate_apply=True,
            advanced=True,
            category="settings",
        ),
        ConfigEntry(
            key=CONF_UPDATE_RATE,
            type=ConfigEntryType.STRING,
            default_value=DEFAULT_UPDATE_RATE,
            options=[ConfigValueOption(key, title=title) for key, (title, _) in UPDATE_RATES.items()],
            immediate_apply=True,
            advanced=True,
            category="settings",
        ),
        ConfigEntry(
            key=CONF_REVERSE,
            type=ConfigEntryType.BOOLEAN,
            default_value=False,
            immediate_apply=True,
            advanced=True,
            category="settings",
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


def _slot_entries() -> tuple[ConfigEntry, ...]:
    """Return the custom presets: each has a name and its own style, intensity, brightness and colors."""
    entries: list[ConfigEntry] = []
    for slot in SLOTS:
        shown = {"depends_on": CONF_PRESET, "depends_on_value": slot}
        common = {"immediate_apply": True, "category": "settings"}
        entries += [
            ConfigEntry(
                key=slot_key(slot, "name"),
                type=ConfigEntryType.STRING,
                default_value=default_slot_name(slot),
                required=False,
                category="settings",
                **shown,
            ),
            ConfigEntry(
                key=slot_key(slot, "style"),
                type=ConfigEntryType.STRING,
                default_value=DEFAULT_STYLE,
                options=[ConfigValueOption(k, title=v.title) for k, v in STYLES.items()],
                **shown,
                **common,
            ),
            ConfigEntry(
                key=slot_key(slot, "intensity"),
                type=ConfigEntryType.INTEGER,
                default_value=DEFAULT_INTENSITY,
                range=(1, 10),
                **shown,
                **common,
            ),
            ConfigEntry(
                key=slot_key(slot, "brightness"),
                type=ConfigEntryType.INTEGER,
                default_value=DEFAULT_BRIGHTNESS,
                range=(5, 100),
                **shown,
                **common,
            ),
            ConfigEntry(
                key=slot_key(slot, "colors"),
                type=ConfigEntryType.STRING,
                default_value=DEFAULT_COLORS,
                options=[ConfigValueOption(k, title=t) for k, t in COLOR_CHOICES.items()],
                **shown,
                **common,
            ),
            ConfigEntry(
                key=slot_key(slot, "custom_colors"),
                type=ConfigEntryType.STRING,
                multi_value=True,
                default_value=["red", "orange", "blue"],
                required=False,
                options=[ConfigValueOption(k, title=t) for k, (t, _) in NAMED_COLORS.items()],
                depends_on=slot_key(slot, "colors"),
                depends_on_value="custom",
                **common,
            ),
        ]
    return tuple(entries)
