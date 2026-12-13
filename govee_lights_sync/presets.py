"""Ready-made presets and the custom preset slots. No Music Assistant dependencies."""

from __future__ import annotations

from typing import Final, NamedTuple


class Preset(NamedTuple):
    """The everyday settings a preset sets."""

    title: str
    style: str
    intensity: int
    brightness: int
    colors: str


MANUAL: Final = "manual"
SLOT_COUNT: Final = 4
SLOTS: Final = tuple(f"custom{n}" for n in range(1, SLOT_COUNT + 1))

BUILT_IN: Final[dict[str, Preset]] = {
    "chill": Preset("Chill", "ambient", 3, 60, "warm"),
    "party": Preset("Party", "party", 8, 90, "rainbow"),
    "rock_edm": Preset("Rock / EDM", "energetic", 8, 100, "album"),
    "acoustic": Preset("Acoustic", "smooth", 4, 70, "warm"),
    "focus": Preset("Focus", "ambient", 2, 40, "cool"),
}

# the settings every custom slot has, prefixed with its slot id ("custom1_style")
SLOT_FIELDS: Final = ("name", "style", "intensity", "brightness", "colors", "custom_colors")


def slot_key(slot: str, field: str) -> str:
    """Return the config key of one field of a custom slot."""
    return f"{slot}_{field}"


def default_slot_name(slot: str) -> str:
    """Return the name a custom slot has until it is renamed."""
    return f"Custom {slot.removeprefix('custom')}"
