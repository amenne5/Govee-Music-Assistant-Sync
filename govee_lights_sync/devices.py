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
    "H6022": Model(
        "H6022",
        15,
        True,
        "15 segments in the right order, confirmed by a user on plugin 0.1.3 (issue 8).",
    ),
    "H6076": Model(
        "H6076",
        14,
        False,
        "Segments controlled one by one outside Music Assistant (issue 4). Takes 7 or 14; 14 matches the product page.",
    ),
    "H1AA5": Model(
        "H1AA5",
        80,
        False,
        "80 segments as reported in issue 5; not yet confirmed to take segment streaming.",
    ),
}


def segments_for(sku: str, override: int = 0) -> int:
    """
    Return how many segments to drive.

    ``override`` is the light's own Segments setting; 0 means automatic, which is the table's count,
    and one color for a model that is not in the table.
    """
    if override > 0:
        return override
    model = MODELS.get(sku)
    return model.segments if model else 1


def is_tested(sku: str) -> bool:
    """Return True when this model has been tried on real hardware."""
    model = MODELS.get(sku)
    return bool(model and model.tested)
