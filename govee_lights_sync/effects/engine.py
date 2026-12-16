"""
The effects engine: layers that move on different timescales, mixed into one frame per render.

Layers (see docs/effects.md): a breathing base that follows loudness, a kick punch with an instant
attack and a soft tail, a ripple that travels out from the middle on each kick, spectrum bars, and
sparkles from the highs. Brightness layers are combined with max() in light terms, gamma is applied
once at the end, and colors are mixed in OKLab.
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
from .styles import DEFAULT_STYLE, STYLES, Style

RGB8 = tuple[int, int, int]

GAMMA: Final = 1.5  # level -> light; unverified on Govee hardware, see docs/tested-devices.md
FLOOR_LIMITED: Final = 0.15  # darkest the strip gets while flashing is limited
FLOOR_FREE: Final = 0.0
FADE_IN_S: Final = 1.5
RIPPLE_SPEED: Final = 0.9  # strip lengths per second, from the middle outwards (0.5 is the edge)
RIPPLE_LIFE_S: Final = 0.9
PUNCH_TAU_S: Final = (0.34, 0.16)  # kick tail at intensity 1 and 10
SPARKLE_GAP_LIMITED_S: Final = 0.34  # at most 3 sparkles a second while flashing is limited
BAND_RANGE: Final = 13  # bins 0..12 are musical (up to about 3.5 kHz)
CAP_HOLD_S: Final = 0.30  # a peak cap stays put this long, then falls
CAP_FALL_PER_S: Final = 0.9  # and falls this much of the bar's range per second
CAP_AFTERGLOW: Final = 0.5  # how bright the cap's trail is compared with its height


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
class _State:
    punch: float = 0.0
    punch_white: float = 0.0
    ripples: list[_Ripple] = field(default_factory=list)
    sparkles: dict[int, float] = field(default_factory=dict)
    hue: float = 0.0
    hue_jump: float = 0.0
    elapsed: float = 0.0
    started_us: int | None = None
    last_sparkle_s: float = -10.0
    caps: list[float] = field(default_factory=list)
    cap_hold: list[float] = field(default_factory=list)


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
        if settings.style not in STYLES:
            settings = replace(settings, style=DEFAULT_STYLE)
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
        amp = 0.6 + 0.4 * math.sqrt((max(1, min(10, cfg.intensity)) - 1) / 9)  # intensity scales every layer
        n = self.segments
        spots = positions(cfg.layout, n, cfg.reverse)
        spread = cfg.layout != "together" and n > 1

        self._advance(frame, style, amp, now_us / 1e6, spread)
        palette = self._palette()
        floor = FLOOR_LIMITED if cfg.limit_flashing else FLOOR_FREE
        fade = min(1.0, st.elapsed / FADE_IN_S)
        scale = max(5, min(100, cfg.brightness)) / 100.0

        # along a strip the ripple carries the hit, so the whole-strip punch is only its backdrop
        punch_share = 0.6 if spread and style.ripple > 0 else 1.0
        out: list[RGB8] = []
        base = style.base[0] + (style.base[1] - style.base[0]) * min(1.0, frame_loudness(frame))
        for i in range(n):
            x = spots[i]
            level = base * (0.85 + 0.15 * math.cos(x * math.tau + st.elapsed * 0.5))  # slow breathing sway
            level = max(level, st.punch * punch_share)
            for ripple in st.ripples:
                level = max(level, ripple.amp * _ripple_profile(ripple.age, x, n))
            white_cap = 0.0
            if style.peak_caps:
                bar = min(1.0, style.bands * amp * _band_at(frame, x, spread, smooth=False))
                level = max(level, bar, CAP_AFTERGLOW * self._cap(i, bar, frame.dt))
                white_cap = 0.35 * st.cap_hold[i] / CAP_HOLD_S
            elif style.bands > 0:
                level = max(level, style.bands * amp * _band_at(frame, x, spread))
            level = max(level, st.sparkles.get(i, 0.0))
            level = floor + (1.0 - floor) * min(1.0, level) if level > 0 or floor > 0 else 0.0
            white = max(min(0.35, 0.3 * st.punch_white * level), white_cap if level > 0 else 0.0)
            if i in st.sparkles:
                white = max(white, 0.4 * min(1.0, st.sparkles[i] * 2))
            color = colors.to_white(palette.at(st.hue + st.hue_jump + (x * 0.6 if spread else 0.0)), white)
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

    def _advance(self, frame: Frame, style: Style, amp: float, now_s: float, spread: bool) -> None:
        st, cfg = self._state, self.settings
        dt = frame.dt
        tau = PUNCH_TAU_S[0] + (PUNCH_TAU_S[1] - PUNCH_TAU_S[0]) * (cfg.intensity - 1) / 9
        st.punch *= math.exp(-dt / tau)
        st.punch_white *= math.exp(-dt / tau)
        st.hue += style.hue_speed * dt
        for ripple in st.ripples:
            ripple.age += dt
        st.ripples = [r for r in st.ripples if r.age < RIPPLE_LIFE_S]
        for index in list(st.sparkles):
            st.sparkles[index] *= math.exp(-dt / 0.18)
            if st.sparkles[index] < 0.03:
                del st.sparkles[index]
        for hit in frame.hits:
            strength = hit.strength
            if not style.every_beat and strength < 0.35:
                continue
            if cfg.limit_flashing:
                strength *= self._limiter.scale(now_s, strength)
            depth = min(1.0, style.punch * amp * (0.6 + 0.4 * strength) + (0.1 if hit.downbeat else 0.0) * style.punch)
            if depth > 0:
                st.punch = max(st.punch, depth)
                st.punch_white = max(st.punch_white, depth)
            if spread and style.ripple > 0:
                st.ripples.append(_Ripple(0.0, min(1.0, style.ripple * amp * strength)))
            elif style.ripple > 0:
                st.punch = max(st.punch, min(1.0, style.ripple * amp * strength))
            st.hue_jump += style.kick_step
        if style.sparkle > 0 and frame.sparkles and self.segments > 0:
            for _ in range(frame.sparkles):
                # with the limit on, sparkles are rationed like flashes; on a light that shows
                # one color for the whole strip they are also half as bright
                if cfg.limit_flashing and now_s - st.last_sparkle_s < SPARKLE_GAP_LIMITED_S:
                    continue
                st.last_sparkle_s = now_s
                index = self._rng.randrange(self.segments) if spread else 0
                level = style.sparkle * amp * (1.0 if spread else 0.5)
                targets = [index] if spread else range(self.segments)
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


def _ripple_profile(age: float, x: float, n: int) -> float:
    """Return a soft pulse that moves out from the middle and fades."""
    radius = RIPPLE_SPEED * age
    width = max(1.5 / max(1, n - 1), 0.07)
    fade = math.exp(-age / 0.6)
    return fade * math.exp(-((abs(x - 0.5) - radius) ** 2) / (2 * width * width))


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
