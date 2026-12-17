"""
The effects: six looks that each move in their own way. Ordered from calm to wild.

Every effect is a handful of numbers that the engine mixes, plus a ``kind`` for the ones that draw
something the others do not (spectrum bars with peak caps, comets that run along the strip, color
blocks). Each one should be easy to tell apart from the others with the sound off.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True, slots=True)
class Style:
    """One effect."""

    title: str
    help: str
    base: tuple[float, float]  # brightness of the base at silence and at full loudness
    punch: float  # how hard a kick lifts the whole strip
    punch_tau: tuple[float, float]  # how long a kick's tail lasts at intensity 1 and 10 (seconds)
    ripple: float  # brightness of the pulse that travels out from the middle on a kick
    sparkle: float  # brightness of the high-frequency sparkles
    hue_speed: float  # palette positions per second the colors drift
    kick_step: float  # palette positions the colors jump on every kick
    spread: float  # share of the palette shown from one end of the strip to the other
    sway: float = 0.15  # how much the base rolls along the strip, slowly
    swell: bool = False  # kicks add to the base instead of lifting the strip to a level
    flash_white: float = 0.3  # how far a kick's peak goes toward white
    flashing: bool = False  # strong flashing: labelled in the list, never the default
    every_beat: bool = False  # punch on every beat, not only on strong kicks
    kind: str = "wash"  # wash, bars, comets or blocks


STYLES: Final[dict[str, Style]] = {
    "glow": Style(
        "Glow",
        "Slow color waves that breathe with the music. Calm, never flashes.",
        base=(0.30, 0.90), punch=0.30, punch_tau=(0.9, 0.5), ripple=0.0, sparkle=0.0,
        hue_speed=0.08, kick_step=0.0, spread=0.5, sway=0.35, swell=True,
    ),
    "spectrum": Style(
        "Spectrum bars",
        "Every segment is a bar of the sound, bass at one end and treble at the other, "
        "with peak caps that fall slowly.",
        base=(0.0, 0.0), punch=0.0, punch_tau=(0.3, 0.2), ripple=0.0, sparkle=0.0,
        hue_speed=0.01, kick_step=0.0, spread=0.75, sway=0.0, kind="bars",
    ),
    "pulse": Style(
        "Pulse",
        "Dark between hits; every kick bursts out from the middle and the highs sparkle.",
        base=(0.05, 0.30), punch=0.85, punch_tau=(0.34, 0.16), ripple=1.0, sparkle=0.5,
        hue_speed=0.08, kick_step=0.25, spread=0.3,
    ),
    "comets": Style(
        "Comets",
        "Every kick fires a comet of the next color down the strip, from alternating ends.",
        base=(0.03, 0.15), punch=0.9, punch_tau=(0.40, 0.20), ripple=0.0, sparkle=0.0,
        hue_speed=0.03, kick_step=1.0, spread=0.3, flash_white=0.0, kind="comets",
    ),
    "party": Style(
        "Party",
        "Blocks of different colors that swap places on every kick and pump with the beat.",
        base=(0.35, 0.65), punch=0.9, punch_tau=(0.30, 0.15), ripple=0.0, sparkle=0.6,
        hue_speed=0.05, kick_step=1.0, spread=0.0, flash_white=0.15, kind="blocks",
    ),
    "strobe": Style(
        "Strobe (strong flashing)",
        "Dark, with a hard full-strip flash on every beat.",
        base=(0.0, 0.04), punch=1.0, punch_tau=(0.22, 0.10), ripple=0.0, sparkle=0.0,
        hue_speed=0.0, kick_step=0.33, spread=0.0, flash_white=0.6, flashing=True, every_beat=True,
    ),
}
DEFAULT_STYLE: Final = "glow"

# the styles of earlier versions, so saved settings keep a close look after an update
OLD_STYLES: Final[dict[str, str]] = {
    "smooth": "glow",
    "ambient": "glow",
    "winamp": "spectrum",
    "energetic": "pulse",
    "kick": "strobe",
    "flashing": "strobe",
}


def resolve(name: str) -> str:
    """Return the effect for a saved name: itself, its successor, or the default."""
    name = OLD_STYLES.get(name, name)
    return name if name in STYLES else DEFAULT_STYLE
