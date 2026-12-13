"""Layouts: where on the strip each part of an effect shows."""

from __future__ import annotations

from typing import Final

LAYOUTS: Final[dict[str, str]] = {
    "strip": "Along the strip",
    "together": "All segments together",
    "repeat": "Repeating pattern",
}
DEFAULT_LAYOUT: Final = "strip"
REPEAT_BLOCK: Final = 5


def positions(layout: str, count: int, reverse: bool) -> list[float]:
    """
    Return each segment's place from 0 to 1.

    Along the strip spreads them over the strip; repeating pattern repeats short blocks of it;
    all together puts every segment in the middle, so they all do the same.
    """
    if count <= 1 or layout == "together":
        return [0.5] * count
    if layout == "repeat":
        block = min(REPEAT_BLOCK, count)
        spots = [(i % block) / (block - 1) for i in range(count)] if block > 1 else [0.5] * count
    else:
        spots = [i / (count - 1) for i in range(count)]
    return [1.0 - p for p in spots] if reverse else spots
