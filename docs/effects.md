# How the effects work

There are six effects, ordered from calm to wild. Each one is meant to be told apart from the others
with the sound off.

| Effect | Along the strip | On a one-color light, or "All segments together" |
|---|---|---|
| Glow | Slow color waves roll along the strip and breathe with the loudness. Kicks only swell it a little. | A slow breathing color that drifts through the palette. |
| Spectrum bars | Every segment is a bar of the sound, bass at one end and treble at the other, with a whiter peak cap that holds and then falls slowly. | Brightness follows the level, and the color follows the pitch: low sounds take one end of the palette, high ones the other. |
| Pulse | Dark between hits. Each kick bursts out from the middle as a ripple, and the highs sparkle on random segments. | A short punch on each kick, in a color that shifts a little each time. |
| Comets | Each kick fires a comet of the next palette color, from alternating ends, with a fading tail. Comets cross each other. | A long glowing fade in a new color on each kick. |
| Party | The strip is split into blocks of different colors. On each kick the colors move one block over, and alternating blocks take the big pump, so the strip rocks side to side. | Bright, with a full color change and a pump on every kick. |
| Strobe (strong flashing) | Dark, with a hard full-strip flash that goes toward white on every beat. | The same. |

All six are drawn from the same parts, combined with `max()` in light terms. A gamma curve is applied
once at the end, and colors are mixed in OKLab so blends stay clean and do not go grey.

| Part | What it does |
|---|---|
| Base | Brightness follows the loudness slowly, with a slight sway along the strip. |
| Kick punch | Instant attack on a kick, then a soft tail. Intensity makes the tail shorter. |
| Ripple | A pulse that starts in the middle and travels out (Pulse). |
| Bars and caps | One band per segment; every band is levelled on its own so quiet and loud songs both use the full range (Spectrum bars). |
| Comets | A bright head with a tail about a third of the strip long; Intensity makes them faster. |
| Blocks | Three blocks on a short strip, five on a long one (Party). |
| Sparkle | Onsets in the high band light a random segment briefly. |

Kicks come from the track's beat schedule when Music Assistant has one, weighted by the bass energy
at the beat. Without a schedule they come from the bass flux: a rise in the 20 to 130 Hz bins that
is a large share of the recent biggest rise, with a 130 ms refractory period.

## Per light

With two or more lights, each light gets an "Effect on ..." setting under Effect. "Same as Effect"
follows the main one. Colors, Intensity, Brightness and the advanced settings are shared.

## Safety

"Limit flashing" is on by default. It lets at most three full flashes through per second (the
WCAG 2.3.1 limit), softens the rest, and keeps the strip above a floor instead of going fully dark.
Only Strobe is labelled "strong flashing"; the default effect is Glow, and the lights fade in over
1.5 seconds when playback starts.

## Colors

"Album art" uses the cover's colors, dropping greys and near-blacks. If a cover has no usable color,
a built-in pink, purple and blue set is used so the lights never wash out to white. Warm, Cool and
Rainbow are fixed sets, and Custom takes any of thirteen named colors in the order picked.

## Settings from earlier versions

Saved styles map to the closest effect: Smooth and Ambient become Glow, Spectrum and Winamp bars
become Spectrum bars, Energetic becomes Pulse, Party stays Party, Kick and Flashing become Strobe.
