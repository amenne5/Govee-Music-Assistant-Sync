"""Govee models this plugin knows about, and whether they have been tested."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True, slots=True)
class Model:
    """What is known about one Govee model."""

    sku: str
    segments: int
    tested: bool
    note: str


# Keep docs/tested-devices.md in step with this table.
MODELS: Final[dict[str, Model]] = {
    "H61C5": Model(
        "H61C5",
        15,
        True,
        "LAN control and segment streaming (15 segments) verified on real hardware.",
    ),
}


def segments_for(sku: str) -> int:
    """Return how many segments to drive; unknown models are driven as one color."""
    model = MODELS.get(sku)
    return model.segments if model else 1


def is_tested(sku: str) -> bool:
    """Return True when this model has been tried on real hardware."""
    model = MODELS.get(sku)
    return bool(model and model.tested)
