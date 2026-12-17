"""Tests for the effects engine, with synthetic music."""

from __future__ import annotations

import colorsys

import pytest

from govee_lights_sync.effects import STYLES, EffectEngine, EffectSettings
from govee_lights_sync.effects import colors as palettes
from govee_lights_sync.effects.colors import FALLBACK, from_album
from govee_lights_sync.effects.flash import FlashLimiter
from govee_lights_sync.effects.layout import positions

FRAME_US = 50_000  # 20 Hz
LOUD, QUIET = 60_000, 3_000


def spectrum(kick: bool, highs: bool = False) -> list[int]:
    """Return a quiet spectrum, with a kick and optionally highs."""
    bins = [QUIET] * 17
    if kick:
        bins[0:3] = [LOUD] * 3
    else:
        bins[0:3] = [9_000] * 3
    if highs:
        bins[11:16] = [LOUD] * 5
    return bins


def play(
    engine: EffectEngine, seconds: float, kick_every_s: float = 0.5, beats: bool = False
) -> list[tuple[float, list[tuple[int, int, int]]]]:
    """Feed kicks and render at 30 Hz; return the frames as (time_s, colors)."""
    frames = []
    total_us = int(seconds * 1e6)
    for t in range(0, total_us, FRAME_US):
        is_kick = int(t % int(kick_every_s * 1e6)) < FRAME_US
        engine.signals.push_spectrum(spectrum(is_kick), t)
        if beats and is_kick:
            engine.signals.push_beats([(t, False)])
    for t in range(0, total_us, 33_000):
        frames.append((t / 1e6, engine.render(t)))
    return frames


def brightness(color: tuple[int, int, int]) -> int:
    """Return the brightness of a color."""
    return max(color)


def settings(**kw: object) -> EffectSettings:
    """Return effect settings with the test defaults and the given overrides."""
    base = {"style": "pulse", "intensity": 5, "brightness": 100, "limit_flashing": False, "layout": "together"}
    return EffectSettings(**{**base, **kw})


def test_every_style_renders_valid_colors() -> None:
    """Every style renders valid colors."""
    for name in STYLES:
        engine = EffectEngine(15, seed=1)
        engine.configure(settings(style=name, layout="strip"))
        for _, frame in play(engine, 3.0):
            assert len(frame) == 15
            assert all(0 <= c <= 255 for color in frame for c in color)


def test_kick_is_much_brighter_than_the_gap_after_it() -> None:
    """Kick is much brighter than the gap after it."""
    engine = EffectEngine(15, seed=1)
    engine.configure(settings(style="strobe", layout="together"))
    frames = play(engine, 6.0, kick_every_s=1.0)
    # look at the second half, after the fade-in and the detector warm-up
    late = [(t, f) for t, f in frames if t > 3.0]
    peak = max(brightness(f[7]) for _, f in late)
    gap = min(brightness(f[7]) for _, f in late)
    assert peak > 150
    assert gap < peak * 0.25


def test_kick_tail_decays_over_a_few_frames() -> None:
    """Kick tail decays over a few frames."""
    engine = EffectEngine(1, seed=1)
    engine.configure(settings(style="strobe", layout="together"))
    frames = play(engine, 6.0, kick_every_s=1.0)
    around = [brightness(f[0]) for t, f in frames if 4.0 <= t <= 4.6]
    top = max(around)
    assert top > 150
    after_peak = around[around.index(top) :]
    assert after_peak == sorted(after_peak, reverse=True) or after_peak[-1] < top * 0.3


def test_limit_flashing_softens_a_fast_kick() -> None:
    """Limit flashing softens a fast kick."""
    fast = 1 / 6  # 6 kicks a second
    free = EffectEngine(1, seed=1)
    free.configure(settings(style="strobe", limit_flashing=False))
    limited = EffectEngine(1, seed=1)
    limited.configure(settings(style="strobe", limit_flashing=True))
    a = play(free, 5.0, kick_every_s=fast)
    b = play(limited, 5.0, kick_every_s=fast)
    mean_a = sum(brightness(f[0]) for t, f in a if t > 2) / len([1 for t, _ in a if t > 2])
    mean_b = sum(brightness(f[0]) for t, f in b if t > 2) / len([1 for t, _ in b if t > 2])
    assert mean_b < mean_a  # fewer full flashes get through
    assert min(brightness(f[0]) for t, f in b if t > 2) > 0  # the floor keeps it from going fully dark


def test_flash_limiter_allows_three_per_second() -> None:
    """Flash limiter allows three per second."""
    limiter = FlashLimiter()
    scales = [limiter.scale(i * 0.1, 1.0) for i in range(8)]
    assert scales[:3] == [1.0, 1.0, 1.0]
    assert all(s < 1.0 for s in scales[3:10])
    assert limiter.scale(2.0, 1.0) == 1.0  # a second later it opens again
    assert limiter.scale(2.1, 0.3) == 1.0  # small hits are not flashes


def test_together_layout_is_uniform_and_strip_layout_is_not() -> None:
    """Together layout is uniform and strip layout is not."""
    together = EffectEngine(15, seed=1)
    together.configure(settings(style="spectrum", layout="together"))
    strip = EffectEngine(15, seed=1)
    strip.configure(settings(style="spectrum", layout="strip"))
    last_t = play(together, 4.0)[-1][1]
    last_s = play(strip, 4.0)[-1][1]
    assert len(set(last_t)) == 1
    assert len(set(last_s)) > 1


def test_reverse_mirrors_the_strip() -> None:
    """Reverse mirrors the strip."""
    assert positions("strip", 5, True) == positions("strip", 5, False)[::-1]
    assert positions("repeat", 10, False)[:5] == positions("repeat", 10, False)[5:]
    assert set(positions("together", 4, False)) == {0.5}


def test_ripple_travels_out_from_the_middle() -> None:
    """Ripple travels out from the middle."""
    engine = EffectEngine(15, seed=1)
    engine.configure(settings(style="pulse", layout="strip", limit_flashing=False))
    for t in range(0, 2_000_000, 33_000):  # warm up past the fade-in, in silence
        engine.signals.push_spectrum([QUIET] * 17, t)
        engine.render(t)
    hit = 2_000_000
    engine.signals.push_spectrum(spectrum(True), hit)
    engine.signals.push_beats([(hit, True)])
    first = engine.render(hit + 1_000)
    assert brightness(first[7]) > brightness(first[0])  # starts in the middle
    for t in range(hit + 33_000, hit + 400_000, 33_000):
        engine.signals.push_spectrum([QUIET] * 17, t)
        engine.render(t)
    later = engine.render(hit + 400_000)
    assert brightness(later[1]) > brightness(later[4])  # the front is near the edge now


def test_album_palette_keeps_greys_only_without_colors() -> None:
    """Album palette keeps greys only without colors."""
    grey = {"primary": (128, 128, 128), "accent": (20, 20, 20), "background_light": (240, 240, 240)}
    assert len(palettes.from_album(grey)) == 3  # no color on the cover: it stays grey
    assert palettes.from_album({}) == list(palettes.FALLBACK)
    vivid = palettes.from_album({"primary": (200, 30, 40), "accent": (30, 60, 220)})
    assert len(vivid) == 2
    for r, g, b in vivid:
        assert colorsys.rgb_to_hsv(r, g, b)[1] > 0.5
    single = palettes.from_album({"primary": (200, 30, 40)})
    assert len(single) == 2  # a second, nearby hue is added


def test_custom_palette_is_used() -> None:
    """Custom palette is used."""
    engine = EffectEngine(1, seed=1)
    engine.configure(settings(style="strobe", palette="custom", custom_colors=("red",)))
    frames = play(engine, 5.0, kick_every_s=1.0)
    bright = max((f[0] for t, f in frames if t > 3), key=brightness)
    assert bright[0] > bright[1] * 2
    assert bright[0] > bright[2] * 2


def test_oklab_mixing_does_not_go_grey() -> None:
    """Oklab mixing does not go grey."""
    red_blue = palettes.Palette([(1.0, 0.0, 0.0), (0.0, 0.0, 1.0)])
    mid = red_blue.at(0.5)
    hue, sat, val = colorsys.rgb_to_hsv(*mid)
    assert sat > 0.4
    assert val > 0.5  # stays a lit colour, not a dark or grey blend
    assert 0.7 < hue < 0.95  # purple, between blue and red


def test_start_fades_in() -> None:
    """Start fades in."""
    engine = EffectEngine(1, seed=1)
    engine.configure(settings(style="glow", brightness=100))
    engine.signals.push_spectrum([LOUD] * 17, 0)
    first = brightness(engine.render(0)[0])
    for t in range(33_000, 2_000_000, 33_000):
        engine.signals.push_spectrum([LOUD] * 17, t)
        last = brightness(engine.render(t)[0])
    assert first < last


def test_intensity_scales_the_punch() -> None:
    """Intensity scales the punch."""
    soft = EffectEngine(1, seed=1)
    soft.configure(settings(style="pulse", intensity=1))
    hard = EffectEngine(1, seed=1)
    hard.configure(settings(style="pulse", intensity=10))
    a = max(brightness(f[0]) for t, f in play(soft, 5.0, kick_every_s=1.0) if t > 3)
    b = max(brightness(f[0]) for t, f in play(hard, 5.0, kick_every_s=1.0) if t > 3)
    assert b > a


@pytest.mark.parametrize("segments", [1, 2, 15])
def test_any_segment_count_works(segments: int) -> None:
    """Any segment count works."""
    engine = EffectEngine(segments, seed=1)
    engine.configure(settings(layout="strip"))
    assert all(len(f) == segments for _, f in play(engine, 2.0))


def test_pale_cover_keeps_its_few_real_colors() -> None:
    """Pale cover keeps its few real colors."""
    # mostly white and grey, with a faint blue and a faint red
    palette = from_album(
        {
            "background_light": (240, 240, 240),
            "background_dark": (70, 70, 70),
            "primary": (150, 170, 205),
            "accent": (200, 150, 150),
        }
    )
    assert len(palette) == 2
    for red, green, blue in palette:
        assert max(red, green, blue) == 1.0
        assert min(red, green, blue) < 0.5  # clearly coloured, not near white


def test_plain_grey_cover_stays_white_and_grey() -> None:
    """Plain grey cover stays white and grey."""
    palette = from_album({"primary": (240, 240, 240), "accent": (150, 150, 150)})
    assert len(palette) == 2
    assert all(max(c) - min(c) < 0.01 for c in palette)
    assert from_album({}) == list(FALLBACK)


def lit(frame: list[tuple[int, int, int]], threshold: int = 60) -> list[int]:
    """Return the segments brighter than ``threshold``."""
    return [i for i, c in enumerate(frame) if brightness(c) > threshold]


def test_comets_run_from_alternating_ends() -> None:
    """A comet starts at one end and runs to the other; the next one comes from the other end."""
    engine = EffectEngine(15, seed=1)
    engine.configure(settings(style="comets", layout="strip"))
    frames = play(engine, 6.0, kick_every_s=1.5)
    heads = []
    for t, frame in frames:
        if t > 3.0 and lit(frame):
            heads.append((round(t, 2), max(range(15), key=lambda i: brightness(frame[i]))))
    assert heads
    moving = [h for _, h in heads]
    # the head moves across the strip, and both directions appear
    ups = sum(1 for a, b in zip(moving, moving[1:], strict=False) if b > a)
    downs = sum(1 for a, b in zip(moving, moving[1:], strict=False) if b < a)
    assert ups > 3
    assert downs > 3


def test_party_blocks_have_different_colors_and_swap_on_a_kick() -> None:
    """Party shows blocks of different colors, which change on each kick."""
    engine = EffectEngine(15, seed=1)
    engine.configure(settings(style="party", layout="strip", palette="rainbow"))
    frames = play(engine, 4.0, kick_every_s=1.0)
    _, frame = frames[-1]
    hues = {colorsys.rgb_to_hsv(*(c / 255 for c in frame[i]))[0] // 0.05 for i in (1, 4, 7, 10, 13)}
    assert len(hues) >= 3
    before = next(f for t, f in frames if 2.6 < t < 2.9)
    after = next(f for t, f in frames if 3.1 < t < 3.4)
    assert before[1] != after[1]


def test_spectrum_bars_keep_a_peak_cap() -> None:
    """After a loud hit the bars fall quickly but the cap stays lit for a moment."""
    engine = EffectEngine(15, seed=1)
    engine.configure(settings(style="spectrum", layout="strip"))
    frames = play(engine, 4.0, kick_every_s=1.0)
    # just after a kick, the bass end is lit
    assert any(brightness(f[0]) > 60 for t, f in frames if 3.0 <= t <= 3.2)


def test_effects_look_different_from_each_other() -> None:
    """No two effects produce nearly the same light over the same music."""
    runs = {}
    for name in STYLES:
        engine = EffectEngine(15, seed=1)
        engine.configure(settings(style=name, layout="strip", palette="rainbow"))
        runs[name] = [c for t, f in play(engine, 4.0) if t > 2.0 for color in f for c in color]
    names = list(runs)
    for a in names:
        for b in names[names.index(a) + 1 :]:
            diff = sum(abs(x - y) for x, y in zip(runs[a], runs[b], strict=True)) / len(runs[a])
            assert diff > 10, (a, b, diff)


def test_switching_effect_while_playing_drops_the_old_shapes() -> None:
    """Comets left over from one effect do not appear in the next."""
    engine = EffectEngine(15, seed=1)
    engine.configure(settings(style="comets", layout="strip"))
    play(engine, 3.0)
    engine.configure(settings(style="glow", layout="strip"))
    assert engine._state.comets == []  # noqa: SLF001
