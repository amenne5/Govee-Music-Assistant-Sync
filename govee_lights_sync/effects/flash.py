"""Flash limiting: no more than a few full flashes a second (WCAG 2.3.1 keeps it at three)."""

from __future__ import annotations

from collections import deque
from typing import Final

MAX_FLASHES: Final = 3
WINDOW_S: Final = 1.0
SOFTENED: Final = 0.4  # strength of a hit that would be a fourth flash


class FlashLimiter:
    """Lets at most ``MAX_FLASHES`` strong hits through per second; softens the rest."""

    def __init__(self) -> None:
        """Start with no flashes recorded."""
        self._times: deque[float] = deque()

    def reset(self) -> None:
        """Forget earlier flashes."""
        self._times.clear()

    def scale(self, now_s: float, strength: float) -> float:
        """Return the factor to apply to a hit of this strength at this time."""
        while self._times and now_s - self._times[0] > WINDOW_S:
            self._times.popleft()
        if strength < 0.6:
            return 1.0  # a small hit is not a full flash
        if len(self._times) >= MAX_FLASHES:
            return SOFTENED
        self._times.append(now_s)
        return 1.0
