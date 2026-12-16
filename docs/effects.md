# How the effects work

Every style is a mix of the same layers. Each layer moves on its own timescale, they are combined
with `max()` in light terms, a gamma curve is applied once at the end, and colors are mixed in OKLab
so blends stay clean and do not go grey.

| Layer | What it does |
|---|---|
| Breathing base | Brightness follows the loudness slowly, with a slight sway along the strip. |
| Kick punch | Instant attack on a kick, then a soft tail of about 160 to 340 ms. The color goes a little toward white at the peak, like a real flash. |
| Kick ripple | A pulse that starts in the middle and travels out, so a part of the strip you can see always catches the kick. With the layout "All segments together" it becomes a stronger punch. |
| Spectrum bars | Each segment shows a part of the sound; every band is levelled on its own so quiet and loud songs both use the full range. |
| Sparkle | Onsets in the high band light a random segment briefly. |

Kicks come from the track's beat schedule when Music Assistant has one, weighted by the bass energy
at the beat. Without a schedule they come from the bass flux: a rise in the 20 to 130 Hz bins that
is a large share of the recent biggest rise, with a 130 ms refractory period.

## Styles

Smooth, Ambient and Spectrum are calm. Winamp bars is a classic analyzer: every segment is one
bar from bass to treble, and each bar keeps a peak cap that holds for about 0.3 s, then fades slowly.
It works best with the layout "Along the strip" on a segmented light. Energetic and Party react strongly but keep the strip dark
between hits. Kick and Flashing flash on every hit and are labelled "strong flashing".

## Safety

"Limit flashing" is on by default. It lets at most three full flashes through per second (the
WCAG 2.3.1 limit), softens the rest, and keeps the strip above a floor instead of going fully dark.
The first run starts in Smooth, and the lights fade in over 1.5 seconds when playback starts.

## Colors

"Album art" uses the cover's colors, dropping greys and near-blacks. If a cover has no usable color,
a built-in pink, purple and blue set is used so the lights never wash out to white. Warm, Cool and
Rainbow are fixed sets, and Custom takes any of thirteen named colors in the order picked.
