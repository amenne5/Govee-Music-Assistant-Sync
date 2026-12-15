"""
Turns the visualizer's raw features into what the effects need: band levels, loudness and hits.

Everything is keyed on the server clock. Features arrive ahead of the playhead, so they are queued
and only taken in once the render time reaches their timestamp; that keeps the light in step with
the audio and not with network arrival.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from typing import Final

_BASS_BINS: Final = slice(0, 3)  # about 20-130 Hz: kick body
_HIGH_BINS: Final = slice(11, 16)  # cymbals, hats, air
_LOUD_BINS: Final = slice(0, 13)

_KICK_REFRACTORY_US: Final = 130_000
_SPARKLE_REFRACTORY_US: Final = 80_000
# a hit needs positive flux above a share of the recent biggest flux (so dense, loud kicks still
# register) and above a floor (so noise does not); the memory halves in about 2 s at 20 Hz
_FLUX_SHARE: Final = 0.45
_FLUX_FLOOR: Final = 0.12
_FLUX_MEMORY: Final = 0.985
# how long after the last scheduled beat the schedule still counts as "the track has beats"
_BEAT_MODE_US: Final = 2_500_000

_GAIN_PEAK_DECAY_S: Final = 8.0  # per-band auto-level memory
_GAIN_FLOOR: Final = 0.12  # never amplify silence
_BAND_DECAY_S: Final = 0.15


@dataclass(frozen=True, slots=True)
class Hit:
    """A kick (or beat) the effects should punch on."""

    strength: float  # 0..1
    downbeat: bool = False


@dataclass(frozen=True, slots=True)
class Frame:
    """What the effects see for one render."""

    dt: float  # seconds since the previous render
    bands: tuple[float, ...]  # auto-levelled, 0..1, attack instant, decay about 150 ms
    loudness: float  # 0..1, slow
    hits: tuple[Hit, ...]
    sparkles: int  # number of high-band onsets since the previous render


class SignalTracker:
    """Queues features by timestamp and extracts bands, loudness and hits."""

    def __init__(self) -> None:
        """Start empty."""
        self.reset()

    def reset(self) -> None:
        """Forget everything (stream start, seek, stream end)."""
        self._spectrum: deque[tuple[int, list[int]]] = deque()
        self._peaks: deque[tuple[int, float]] = deque()
        self._beats: deque[tuple[int, bool]] = deque()
        self._last_now: int | None = None
        self._gain_peak: list[float] = []
        self._bands: list[float] = []
        self._loudness = 0.0
        self._bass_prev = 0.0
        self._high_prev = 0.0
        self._bass_flux_peak = [0.0]
        self._high_flux_peak = [0.0]
        self._last_kick_us = -10**12
        self._last_sparkle_us = -10**12
        self._last_beat_us = -10**12
        self._bass_level = 0.0

    def clear_beats(self) -> None:
        """Drop the beat schedule (a new track pushes a fresh one)."""
        self._beats.clear()
        self._last_beat_us = -10**12

    # -- intake --

    def push_spectrum(self, bins: list[int], timestamp_us: int) -> None:
        """Queue a spectrum frame (16-bit levels per mel bin)."""
        self._spectrum.append((timestamp_us, bins))

    def push_peak(self, strength: int, timestamp_us: int) -> None:
        """Queue a server onset (0-255); used for sparkles."""
        if strength >= 130:
            self._peaks.append((timestamp_us, strength / 255.0))

    def push_beats(self, beats: list[tuple[int, bool]]) -> None:
        """Queue scheduled beats as (timestamp_us, is_downbeat)."""
        self._beats.extend(beats)

    # -- output --

    def update(self, now_us: int) -> Frame:
        """Advance to ``now_us`` and return the frame to render."""
        dt = 0.0 if self._last_now is None else max(0.0, min(0.25, (now_us - self._last_now) / 1e6))
        self._last_now = now_us
        hits: list[Hit] = []
        sparkles = 0
        beat_hits = self._drain_beats(now_us)
        while self._spectrum and self._spectrum[0][0] <= now_us:
            ts, bins = self._spectrum.popleft()
            kick_strength, sparkle = self._consume(bins, ts)
            if kick_strength > 0 and not self._beat_mode(now_us):
                hits.append(Hit(kick_strength))
            sparkles += sparkle
        while self._peaks and self._peaks[0][0] <= now_us:
            _, strength = self._peaks.popleft()
            if now_us - self._last_sparkle_us > _SPARKLE_REFRACTORY_US and strength > 0.5:
                sparkles += 1
        hits.extend(beat_hits)
        self._decay(dt)
        return Frame(dt, tuple(self._bands), self._loudness, tuple(hits), min(sparkles, 3))

    def _beat_mode(self, now_us: int) -> bool:
        """Return True while the track has a beat schedule; hits then come from the beats, not the bass."""
        if self._beats and self._beats[0][0] - now_us < _BEAT_MODE_US:
            return True
        return now_us - self._last_beat_us < _BEAT_MODE_US

    def _drain_beats(self, now_us: int) -> list[Hit]:
        hits: list[Hit] = []
        while self._beats and self._beats[0][0] <= now_us:
            ts, downbeat = self._beats.popleft()
            if now_us - ts > 400_000:
                continue  # a stale beat from before a stall; do not replay it
            self._last_beat_us = ts
            # a beat with a bass hit under it is a kick; one without is a lighter tap
            strength = min(1.0, 0.45 + 0.55 * self._bass_level + (0.15 if downbeat else 0.0))
            hits.append(Hit(strength, downbeat))
        return hits

    def _consume(self, raw: list[int], timestamp_us: int) -> tuple[float, int]:
        """Take one spectrum frame in; return (kick strength or 0, sparkle count)."""
        levels = [max(0, min(65535, b)) / 65535.0 for b in raw]
        if len(self._gain_peak) != len(levels):
            self._gain_peak = [_GAIN_FLOOR] * len(levels)
            self._bands = [0.0] * len(levels)
        normalized: list[float] = []
        for i, level in enumerate(levels):
            self._gain_peak[i] = max(level, self._gain_peak[i] * 0.995, _GAIN_FLOOR)
            normalized.append(min(1.0, level / self._gain_peak[i]))
        for i, value in enumerate(normalized):
            self._bands[i] = max(self._bands[i], value)  # instant attack
        bass = _mean(normalized[_BASS_BINS])
        high = _mean(normalized[_HIGH_BINS])
        self._bass_level = bass
        loud = _mean(normalized[_LOUD_BINS])
        # per 20 Hz frame: rises in about 0.2 s, falls in about 1 s
        self._loudness += (loud - self._loudness) * (0.3 if loud > self._loudness else 0.05)
        kick = 0.0
        if self._onset(bass - self._bass_prev, self._bass_flux_peak) and (
            timestamp_us - self._last_kick_us > _KICK_REFRACTORY_US
        ):
            self._last_kick_us = timestamp_us
            kick = min(1.0, 0.55 + (bass - self._bass_prev) * 2.5)
        sparkle = 0
        if self._onset(high - self._high_prev, self._high_flux_peak) and (
            timestamp_us - self._last_sparkle_us > _SPARKLE_REFRACTORY_US
        ):
            self._last_sparkle_us = timestamp_us
            sparkle = 1
        self._bass_prev, self._high_prev = bass, high
        return kick, sparkle

    @staticmethod
    def _onset(delta: float, memory: list[float]) -> bool:
        """Positive flux above a share of the recent biggest flux, and above the floor."""
        flux = max(0.0, delta)
        fired = flux > max(_FLUX_FLOOR, _FLUX_SHARE * memory[0])
        memory[0] = max(flux, memory[0] * _FLUX_MEMORY)
        return fired

    def _decay(self, dt: float) -> None:
        if dt <= 0:
            return
        keep = math.exp(-dt / _BAND_DECAY_S)
        self._bands = [b * keep for b in self._bands]


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0
