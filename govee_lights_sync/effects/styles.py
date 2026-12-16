"""Styles: how the layers are mixed. Ordered from calm to wild."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True, slots=True)
class Style:
    """The mix of layers that makes one style."""

    title: str
    help: str
    base: tuple[float, float]  # brightness of the breathing base at silence and at full loudness
    punch: float  # how hard a kick lifts the whole strip
    ripple: float  # how bright the pulse that travels out from the middle is
    bands: float  # how much the spectrum bars show
    sparkle: float  # how bright the high-frequency sparkles are
    hue_speed: float  # palette positions per second the colours drift
    kick_step: float  # palette positions the colours jump on every kick
    flashing: bool  # strong flashing: kept off the first run and labelled in the list
    every_beat: bool = False  # punch on every beat, not only on kicks
    peak_caps: bool = False  # bars keep a slowly falling peak marker, like a Winamp analyzer


STYLES: Final[dict[str, Style]] = {
    "smooth": Style("Smooth", "Gentle glow that follows the loudness, colors drift slowly.",
                    (0.40, 0.85), 0.20, 0.0, 0.0, 0.0, 0.03, 0.0, False),
    "ambient": Style("Ambient", "Very slow and low contrast, for relaxed listening.",
                     (0.35, 0.60), 0.0, 0.0, 0.0, 0.0, 0.015, 0.0, False),
    "spectrum": Style("Spectrum", "Each part of the strip shows a part of the sound.",
                      (0.06, 0.18), 0.0, 0.0, 1.0, 0.0, 0.02, 0.0, False),
    "winamp": Style("Winamp bars", "Every segment is a spectrum bar, bass to treble, with peak caps that fall slowly.",
                    (0.0, 0.0), 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, False, peak_caps=True),
    "energetic": Style("Energetic", "Dark between hits, bursts from the middle on the kick, sparkles on the highs.",
                       (0.05, 0.30), 0.85, 1.00, 0.0, 0.50, 0.08, 0.25, False),
    "party": Style("Party", "Fast color changes with punchy hits.",
                   (0.10, 0.40), 0.75, 0.80, 0.0, 0.60, 0.10, 0.50, False),
    "kick": Style("Kick (strong flashing)", "Almost dark, with a big flash on every kick.",
                  (0.0, 0.0), 1.00, 0.90, 0.0, 0.0, 0.03, 0.15, True),
    "flashing": Style("Flashing (strong flashing)", "A full-strip flash on every beat.",
                      (0.0, 0.05), 1.00, 0.0, 0.0, 0.0, 0.0, 0.33, True, every_beat=True),
}
DEFAULT_STYLE: Final = "smooth"
