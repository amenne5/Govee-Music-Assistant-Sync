"""Colours: named picks, presets, the cover-art palette, and OKLab mixing."""

from __future__ import annotations

import colorsys
import math
from collections.abc import Iterable, Mapping, Sequence
from typing import Final

RGB = tuple[float, float, float]  # each channel 0..1

# value -> (title, colour)
NAMED_COLORS: Final[dict[str, tuple[str, RGB]]] = {
    "red": ("Red", (1.0, 0.0, 0.05)),
    "orange": ("Orange", (1.0, 0.35, 0.0)),
    "yellow": ("Yellow", (1.0, 0.8, 0.0)),
    "lime": ("Lime", (0.5, 1.0, 0.0)),
    "green": ("Green", (0.0, 1.0, 0.1)),
    "teal": ("Teal", (0.0, 1.0, 0.55)),
    "cyan": ("Cyan", (0.0, 0.9, 1.0)),
    "blue": ("Blue", (0.05, 0.1, 1.0)),
    "purple": ("Purple", (0.5, 0.0, 1.0)),
    "magenta": ("Magenta", (1.0, 0.0, 0.9)),
    "pink": ("Pink", (1.0, 0.15, 0.5)),
    "warm_white": ("Warm white", (1.0, 0.65, 0.35)),
    "white": ("White", (1.0, 1.0, 1.0)),
}

# Presets offered next to "Album art" and "Custom".
PRESETS: Final[dict[str, tuple[str, tuple[str, ...]]]] = {
    "warm": ("Warm", ("red", "orange", "yellow", "pink")),
    "cool": ("Cool", ("blue", "cyan", "teal", "purple")),
    "rainbow": ("Rainbow", ("red", "orange", "yellow", "green", "cyan", "blue", "purple", "magenta")),
}

# Used when a cover has no usable colour (or there is no cover).
FALLBACK: Final[tuple[RGB, ...]] = ((1.0, 0.2, 0.35), (0.55, 0.2, 1.0), (0.1, 0.6, 1.0))

# below this a colour counts as grey; pale covers still have colours just above it
_FAINT_SATURATION: Final = 0.10
_VIVID_SATURATION: Final = 0.65
_ROLES: Final = ("primary", "accent", "background_light", "background_dark", "on_dark", "on_light")
_MIN_VALUE: Final = 0.25


def named(names: Iterable[str]) -> list[RGB]:
    """Return the colours for the picked names; unknown names are skipped."""
    return [NAMED_COLORS[n][1] for n in names if n in NAMED_COLORS]


def preset(name: str) -> list[RGB]:
    """Return a preset's colours."""
    return named(PRESETS[name][1]) if name in PRESETS else []


def from_album(server_palette: Mapping[str, tuple[int, int, int] | None]) -> list[RGB]:
    """
    Build a palette from the cover's colours (0..255 triples keyed by role).

    Whites, greys and near-blacks are dropped, because they make the lights look washed out.
    Pale covers only have a hint of colour, so the few colours that are there are picked out
    (most colourful first) and pushed to a vivid, full-brightness version of the same hue.
    """
    candidates: list[tuple[float, float, float]] = []  # (saturation, hue, value)
    for key in _ROLES:
        value = server_palette.get(key)
        if not value:
            continue
        hue, sat, val = colorsys.rgb_to_hsv(value[0] / 255.0, value[1] / 255.0, value[2] / 255.0)
        if sat >= _FAINT_SATURATION and val >= _MIN_VALUE:
            candidates.append((sat, hue, val))
    found: list[RGB] = []
    for sat, hue, _ in sorted(candidates, reverse=True):
        # a faint hint of colour becomes a clear one; strong colours stay as they are
        rgb = colorsys.hsv_to_rgb(hue, min(1.0, max(sat * 1.15, _VIVID_SATURATION)), 1.0)
        if all(_distance(rgb, other) > 0.12 for other in found):
            found.append(rgb)
    if len(found) == 1:
        hue, sat, _ = colorsys.rgb_to_hsv(*found[0])
        found.append(colorsys.hsv_to_rgb((hue + 0.09) % 1.0, sat, 1.0))
    return found or _greys(server_palette)


def _greys(server_palette: Mapping[str, tuple[int, int, int] | None]) -> list[RGB]:
    """Return whites, greys and blacks for a cover with no colour at all, as the cover looks."""
    greys: list[RGB] = []
    for key in _ROLES:
        value = server_palette.get(key)
        if value:
            grey = (value[0] / 255.0, value[1] / 255.0, value[2] / 255.0)
            if all(_distance(grey, other) > 0.12 for other in greys):
                greys.append(grey)
    return greys or list(FALLBACK)


def to_white(color: RGB, amount: float) -> RGB:
    """Mix a colour towards white, like a real light flash."""
    a = max(0.0, min(1.0, amount))
    return (color[0] + (1 - color[0]) * a, color[1] + (1 - color[1]) * a, color[2] + (1 - color[2]) * a)


class Palette:
    """A cyclic list of colours that can be sampled at a fractional position."""

    def __init__(self, colors: Sequence[RGB]) -> None:
        """Take at least one colour."""
        self._labs = [_to_oklab(c) for c in (colors or FALLBACK)]

    def __len__(self) -> int:
        """Return the number of colours."""
        return len(self._labs)

    def at(self, position: float) -> RGB:
        """Return the colour at ``position``; 1.0 is one colour further, and it wraps around."""
        count = len(self._labs)
        if count == 1:
            return _from_oklab(self._labs[0])
        pos = position % count
        index = int(pos)
        frac = pos - index
        a, b = self._labs[index], self._labs[(index + 1) % count]
        # hold each colour for a moment so the palette does not read as a constant blur
        frac = _smoothstep(max(0.0, min(1.0, (frac - 0.15) / 0.7)))
        return _full_value(_from_oklab(tuple(a[i] + (b[i] - a[i]) * frac for i in range(3))))  # type: ignore[arg-type]


def _full_value(color: RGB) -> RGB:
    """Scale a colour so its strongest channel is 1; how bright it is, is the effects' job."""
    top = max(color)
    return (color[0] / top, color[1] / top, color[2] / top) if top > 0.01 else color


def _smoothstep(x: float) -> float:
    return x * x * (3 - 2 * x)


def _distance(a: RGB, b: RGB) -> float:
    return math.dist(a, b)


def _lin(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _gam(c: float) -> float:
    c = max(0.0, min(1.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def _to_oklab(rgb: RGB) -> tuple[float, float, float]:
    r, g, b = (_lin(c) for c in rgb)
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b  # noqa: E741
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = math.cbrt(l), math.cbrt(m), math.cbrt(s)
    return (
        0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
        1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
        0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_,
    )


def _from_oklab(lab: tuple[float, float, float]) -> RGB:
    big_l, a, b = lab
    l_ = big_l + 0.3963377774 * a + 0.2158037573 * b
    m_ = big_l - 0.1055613458 * a - 0.0638541728 * b
    s_ = big_l - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_**3, m_**3, s_**3  # noqa: E741
    r = 4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    bl = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
    return (_gam(r), _gam(g), _gam(bl))
