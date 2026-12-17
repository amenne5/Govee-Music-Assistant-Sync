"""
The effects engine: turns the music's features into one color per segment, once per render.

Each effect (see styles.py) is drawn from the same parts: a base that follows loudness, a kick punch
with an instant attack and a soft tail, a ripple that travels out from the middle, spectrum bars with
peak caps, comets that run along the strip, color blocks, and sparkles from the highs. Brightness
parts are combined with max() in light terms, gamma is applied once at the end, and colors are
mixed in OKLab. See docs/effects.md.
"""

from __future__ import annotations

import math
import random
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import Final

from . import colors
from .flash import FlashLimiter
from .layout import DEFAULT_LAYOUT, positions
from .signals import Frame, SignalTracker
from .styles import DEFAULT_STYLE, STYLES, Style, resolve

RGB8 = tuple[int, int, int]

GAMMA: Final = 1.5  # level -> light; unverified on Govee hardware, see docs/tested-devices.md
FLOOR_LIMITED: Final = 0.15  # darkest the strip gets while flashing is limited
FLOOR_FREE: Final = 0.0
FADE_IN_S: Final = 1.5
RIPPLE_SPEED: Final = 0.9  # strip lengths per second, from the middle outwards (0.5 is the edge)
RIPPLE_LIFE_S: Final = 0.9
SPARKLE_GAP_LIMITED_S: Final = 0.34  # at most 3 sparkles a second while flashing is limited
BAND_RANGE: Final = 13  # bins 0..12 are musical (up to about 3.5 kHz)
MIN_HIT: Final = 0.35  # weaker hits are ignored, except by effects that punch on every beat
CAP_HOLD_S: Final = 0.30  # a peak cap stays put this long, then falls
CAP_FALL_PER_S: Final = 0.9  # and falls this much of the bar's range per second
CAP_AFTERGLOW: Final = 0.5  # how bright the cap is compared with its height
COMET_SPEED: Final = (0.8, 1.8)  # strip lengths per second at intensity 1 and 10
COMET_TAIL: Final = 0.35  # length of the tail, in strip lengths
COMET_MAX: Final = 6
BLOCKS_SHORT, BLOCKS_LONG = 3, 5  # color blocks on a short strip and on a long one


@dataclass(slots=True)
class EffectSettings:
    """Everything the user can change that the engine cares about."""

    style: str = DEFAULT_STYLE
    intensity: int = 5  # 1..10
    brightness: int = 80  # 5..100
    palette: str = "album"  # album, warm, cool, rainbow or custom
    custom_colors: tuple[str, ...] = ()
    limit_flashing: bool = True
    layout: str = DEFAULT_LAYOUT
    reverse: bool = False


@dataclass(slots=True)
class _Ripple:
    age: float
    amp: float


@dataclass(slots=True)
class _Comet:
    head: float  # where the head is, 0..1 along the strip (it starts and ends past the edges)
    direction: int  # +1 runs from 0 to 1, -1 from 1 to 0
    hue: float  # palette position of its color
    amp: float


@dataclass(slots=True)
class _State:
    punch: float = 0.0
    punch_white: float = 0.0
    ripples: list[_Ripple] = field(default_factory=list)
    comets: list[_Comet] = field(default_factory=list)
    sparkles: dict[int, float] = field(default_factory=dict)
    caps: list[float] = field(default_factory=list)
    cap_hold: list[float] = field(default_factory=list)
    hue: float = 0.0
    hue_jump: float = 0.0
    kicks: int = 0
    elapsed: float = 0.0
    started_us: int | None = None
    last_sparkle_s: float = -10.0


class EffectEngine:
    """Renders one color per segment from the music's features."""

    def __init__(self, segments: int, seed: int | None = None) -> None:
        """Create an engine for a light with ``segments`` segments (1 for a single color)."""
        self.segments = max(1, segments)
        self.signals = SignalTracker()
        self._limiter = FlashLimiter()
        self._rng = random.Random(seed)  # noqa: S311  # visual variety, not security
        self._state = _State()
        self._server_palette: dict[str, tuple[int, int, int] | None] = {}
        self._palette_cache: colors.Palette | None = None
        self.settings = EffectSettings()

    # -- configuration --

    def configure(self, settings: EffectSettings) -> None:
        """Apply new settings; safe while playing."""
        style = resolve(settings.style)
        if style != settings.style:
            settings = replace(settings, style=style)
        if style != self.settings.style:
            # what one effect leaves behind (comets, caps) means nothing to the next
            self._state.ripples.clear()
            self._state.comets.clear()
            self._state.caps.clear()
        self.settings = settings
        self._palette_cache = None

    def set_album_palette(self, update: Mapping[str, tuple[int, int, int] | None]) -> None:
        """Merge a color update from the server (the cover's colors)."""
        self._server_palette.update(update)
        self._palette_cache = None

    def reset(self) -> None:
        """Start over: stream start, seek or stream end."""
        self.signals.reset()
        self._limiter.reset()
        self._state = _State()

    # -- rendering --

    def render(self, now_us: int) -> list[RGB8]:
        """Return one 8-bit color per segment for server-clock time ``now_us``."""
        st, cfg = self._state, self.settings
        style = STYLES[cfg.style]
        frame = self.signals.update(now_us)
        if st.started_us is None:
            st.started_us = now_us
        st.elapsed = (now_us - st.started_us) / 1e6
        strength = (max(1, min(10, cfg.intensity)) - 1) / 9
        amp = 0.6 + 0.4 * math.sqrt(strength)  # intensity scales every part
        n = self.segments
        spots = positions(cfg.layout, n, cfg.reverse)
        spread = cfg.layout != "together" and n > 1

        self._advance(frame, style, amp, strength, now_us / 1e6, spread)
        palette = self._palette()
        across = style.spread * len(palette) if spread else 0.0
        floor = FLOOR_LIMITED if cfg.limit_flashing else FLOOR_FREE
        fade = min(1.0, st.elapsed / FADE_IN_S)
        scale = max(5, min(100, cfg.brightness)) / 100.0
        loud = frame_loudness(frame)
        base = style.base[0] + (style.base[1] - style.base[0]) * min(1.0, loud * (0.7 + 0.3 * amp))
        # along a strip the ripple carries the hit, so the whole-strip punch is only its backdrop
        punch_share = 0.6 if spread and style.ripple > 0 else 1.0
        blocks = (BLOCKS_SHORT if n < 10 else BLOCKS_LONG) if spread else 1

        out: list[RGB8] = []
        for i in range(n):
            x = spots[i]
            hue = st.hue + st.hue_jump + x * across
            sway = 1.0 - style.sway + style.sway * math.cos(x * math.tau + st.elapsed * (0.4 + 0.4 * amp))
            level = base * sway
            white = 0.0
            if style.kind == "blocks":
                block = min(blocks - 1, int(x * blocks))
                hue = st.hue + st.hue_jump + block
                # neighbouring blocks take turns on the big pump, so the strip rocks side to side
                share = 1.0 if (block + st.kicks) % 2 == 0 or blocks == 1 else 0.45
                level = max(level, st.punch * share)
            elif style.swell:
                level = min(1.0, level + st.punch * (1.0 - level))
            else:
                level = max(level, st.punch * punch_share)
            for ripple in st.ripples:
                level = max(level, ripple.amp * _ripple_profile(ripple.age, x, n))
            if style.kind == "bars":
                if not spread:
                    # one color for the whole light: the color follows the pitch of the sound
                    hue = st.hue + _centroid(frame) * style.spread * len(palette)
                bar = min(1.0, amp * 1.15 * _band_at(frame, x, spread, smooth=False))
                cap = self._cap(i, bar, frame.dt)
                level = max(level, bar, CAP_AFTERGLOW * cap)
                if bar < cap - 0.05:
                    white = 0.35 * st.cap_hold[i] / CAP_HOLD_S  # the cap shows as a whiter tip
            if style.kind == "comets" and st.comets:
                lit, comet_hue = _comets_at(st.comets, x, n)
                if lit > level:
                    level, hue = lit, comet_hue
                    white = 0.25 * lit
            level = max(level, st.sparkles.get(i, 0.0))
            level = floor + (1.0 - floor) * min(1.0, level) if level > 0 or floor > 0 else 0.0
            white = max(white, min(0.6, style.flash_white * st.punch_white * level))
            if i in st.sparkles:
                white = max(white, 0.4 * min(1.0, st.sparkles[i] * 2))
            color = colors.to_white(palette.at(hue), white)
            drive = (level * fade) ** GAMMA * scale  # brightness is a share of the light output
            out.append(_to8(color, drive))
        return out

    def _cap(self, i: int, bar: float, dt: float) -> float:
        """Track segment ``i``'s peak cap: it jumps up with the bar, holds, then falls slowly."""
        st = self._state
        if len(st.caps) != self.segments:
            st.caps = [0.0] * self.segments
            st.cap_hold = [0.0] * self.segments
        if bar >= st.caps[i]:
            st.caps[i], st.cap_hold[i] = bar, CAP_HOLD_S
        elif st.cap_hold[i] > 0:
            st.cap_hold[i] = max(0.0, st.cap_hold[i] - dt)
        else:
            st.caps[i] = max(bar, st.caps[i] - CAP_FALL_PER_S * dt)
        return st.caps[i]

    def _advance(  # noqa: PLR0913
        self, frame: Frame, style: Style, amp: float, strength: float, now_s: float, spread: bool
    ) -> None:
        st, cfg = self._state, self.settings
        dt = frame.dt
        tau = style.punch_tau[0] + (style.punch_tau[1] - style.punch_tau[0]) * strength
        if style.kind == "comets" and not spread:
            tau *= 2  # without room to run, a comet is a long glowing fade in its own color
        st.punch *= math.exp(-dt / tau)
        st.punch_white *= math.exp(-dt / tau)
        st.hue += style.hue_speed * (0.5 + strength) * dt
        for ripple in st.ripples:
            ripple.age += dt
        st.ripples = [r for r in st.ripples if r.age < RIPPLE_LIFE_S]
        speed = COMET_SPEED[0] + (COMET_SPEED[1] - COMET_SPEED[0]) * strength
        for comet in st.comets:
            comet.head += comet.direction * speed * dt
        st.comets = [c for c in st.comets if -COMET_TAIL <= c.head <= 1 + COMET_TAIL]
        for index in list(st.sparkles):
            st.sparkles[index] *= math.exp(-dt / 0.18)
            if st.sparkles[index] < 0.03:
                del st.sparkles[index]
        for hit in frame.hits:
            power = hit.strength
            if not style.every_beat and power < MIN_HIT:
                continue
            if cfg.limit_flashing:
                power *= self._limiter.scale(now_s, power)
            st.kicks += 1
            st.hue_jump += style.kick_step
            if style.kind == "comets" and spread:
                direction = 1 if st.kicks % 2 else -1
                start = -0.05 if direction > 0 else 1.05
                st.comets.append(_Comet(start, direction, st.hue + st.hue_jump, min(1.0, amp * (0.6 + 0.4 * power))))
                del st.comets[:-COMET_MAX]
                continue
            depth = min(1.0, style.punch * amp * (0.6 + 0.4 * power) + (0.1 if hit.downbeat else 0.0) * style.punch)
            if depth > 0:
                st.punch = max(st.punch, depth)
                if not style.swell:
                    st.punch_white = max(st.punch_white, depth)
            if spread and style.ripple > 0:
                st.ripples.append(_Ripple(0.0, min(1.0, style.ripple * amp * power)))
            elif style.ripple > 0:
                st.punch = max(st.punch, min(1.0, style.ripple * amp * power))
        if style.sparkle > 0 and frame.sparkles:
            for _ in range(frame.sparkles):
                # with the limit on, sparkles are rationed like flashes; on a light that shows
                # one color for the whole strip they are also half as bright
                if cfg.limit_flashing and now_s - st.last_sparkle_s < SPARKLE_GAP_LIMITED_S:
                    continue
                st.last_sparkle_s = now_s
                level = style.sparkle * amp * (1.0 if spread else 0.5)
                targets = [self._rng.randrange(self.segments)] if spread else range(self.segments)
                for t in targets:
                    st.sparkles[t] = max(st.sparkles.get(t, 0.0), level)

    def _palette(self) -> colors.Palette:
        if self._palette_cache is not None:
            return self._palette_cache
        cfg = self.settings
        if cfg.palette == "custom":
            picked = colors.named(cfg.custom_colors)
        elif cfg.palette in colors.PRESETS:
            picked = colors.preset(cfg.palette)
        else:
            picked = colors.from_album(self._server_palette)
        self._palette_cache = colors.Palette(picked or colors.FALLBACK)
        return self._palette_cache


def frame_loudness(frame: Frame) -> float:
    """Return the frame's loudness, shaped so quiet passages sit low and loud ones use the range."""
    return float(max(0.0, min(1.0, frame.loudness)) ** 1.3)


def _band_at(frame: Frame, x: float, spread: bool, *, smooth: bool = True) -> float:
    bands = frame.bands[:BAND_RANGE]
    if not bands:
        return 0.0
    if not spread:
        return sum(bands) / len(bands)
    pos = x * (len(bands) - 1)
    if not smooth:
        return bands[round(pos)]  # one bar per segment, no blending between neighbours
    lo = int(pos)
    hi = min(lo + 1, len(bands) - 1)
    return bands[lo] + (bands[hi] - bands[lo]) * (pos - lo)


def _centroid(frame: Frame) -> float:
    """Return where the sound's energy sits, from 0 (bass) to 1 (treble)."""
    bands = frame.bands[:BAND_RANGE]
    total = sum(bands)
    if len(bands) < 2 or total <= 0:
        return 0.0
    return sum(i * b for i, b in enumerate(bands)) / total / (len(bands) - 1)


def _ripple_profile(age: float, x: float, n: int) -> float:
    """Return a soft pulse that moves out from the middle and fades."""
    radius = RIPPLE_SPEED * age
    width = max(1.5 / max(1, n - 1), 0.07)
    fade = math.exp(-age / 0.6)
    return fade * math.exp(-((abs(x - 0.5) - radius) ** 2) / (2 * width * width))


def _comets_at(comets: list[_Comet], x: float, n: int) -> tuple[float, float]:
    """Return the brightest comet's light at ``x`` and its palette position."""
    head_width = max(0.7 / max(1, n - 1), 0.04)
    best, hue = 0.0, 0.0
    for comet in comets:
        behind = (comet.head - x) * comet.direction  # > 0: in the tail
        lit = math.exp(-3.0 * behind / COMET_TAIL) if behind >= 0 else math.exp(-((behind / head_width) ** 2))
        lit *= comet.amp
        if lit > best:
            best, hue = lit, comet.hue
    return best, hue


def _to8(color: colors.RGB, drive: float) -> RGB8:
    return (
        max(0, min(255, round(color[0] * drive * 255))),
        max(0, min(255, round(color[1] * drive * 255))),
        max(0, min(255, round(color[2] * drive * 255))),
    )


def settings_from(values: Iterable[tuple[str, object]]) -> EffectSettings:
    """Build settings from (name, value) pairs, ignoring unknown names."""
    known = set(EffectSettings.__slots__)
    return EffectSettings(**{k: v for k, v in values if k in known})  # type: ignore[arg-type]
