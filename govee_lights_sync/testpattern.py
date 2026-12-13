"""The "Test lights" pattern: shows which light is which and that every segment answers."""

from __future__ import annotations

from typing import Final

RGB8 = tuple[int, int, int]

_SWEEP_STEP_S: Final = 0.15
_BLOCK_S: Final = 1.0
_DOT: Final = (255, 255, 255)
_DIM: Final = (0, 0, 24)


def pattern(segments: int) -> list[tuple[float, list[RGB8]]]:
    """
    Return the frames as (seconds to show, one color per segment).

    A white dot walks along the strip (so you can see the order of the segments), then the strip
    shows red, green and blue in thirds, then white.
    """
    frames: list[tuple[float, list[RGB8]]] = []
    if segments > 1:
        frames.extend((_SWEEP_STEP_S, [_DOT if i == pos else _DIM for i in range(segments)]) for pos in range(segments))
        frames.extend((_SWEEP_STEP_S, [_DOT if i == pos else _DIM for i in range(segments)]) for pos in range(segments - 2, 0, -1))
    thirds = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]
    frames.append((_BLOCK_S * 1.5, [thirds[min(2, i * 3 // max(1, segments))] for i in range(segments)]))
    frames.append((_BLOCK_S * 0.6, [(255, 255, 255)] * segments))
    return frames
