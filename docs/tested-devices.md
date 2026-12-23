# Tested devices

The plugin only claims what has been tried on real hardware. Everything else is driven as a single
color (the documented `colorwc` command) until someone confirms more.

| Model | Segments | Status | Notes |
|---|---|---|---|
| H61C5 | 15 | Tested | LAN control, segment streaming, color and brightness, restoring the previous state. Updates arrive 250 to 385 ms after they are sent. At 20 updates a second the light follows; slower rates are offered for safety. |

| H6022 | 15 | Tested (reported by a user, plugin 0.1.3, Music Assistant 2.11.1) | Per-segment color works, in the right order. Light latency 200 ms matched the music. Reported in [issue 8](https://github.com/amenne5/Govee-Music-Assistant-Sync/issues/8). |
| H60B0 | 9 | Tested (Judah's own lamp, plugin 0.1.4 plus the 0.1.5 re-send change, Music Assistant 2.11.1) | The Uplighter floor lamp (Ripple). Segments 1 to 8 are the ring around the head, in order around it; segment 9 is the ripple light on top, which spreads a mixed color or white into its separate red, green and blue streaks on the ceiling (a pure red, green or blue stays solid). The bottom light is a separate white light that segment frames do not reach. The lamp took frames at 10 a second with no gaps, and blinked when "segment mode on" was re-sent every 10 seconds, so it is sent only after frames stop for 3 seconds. Set the Segments setting to 9 on older versions. |
| H6076 | 14 | Not yet tested in the plugin | One reporter controlled the segments one by one outside Music Assistant. The lamp takes 7 or 14; 14 matches the product page. |
| H1AA5 | 80 | Not yet tested in the plugin | 80 segments as reported; not yet confirmed to take segment streaming. |

## Not tested

Every other Govee model. They are driven as one color, and the plugin logs that the model is
untested.

## Adding a model

1. Turn on LAN Control for the light in the Govee Home app.
2. Unknown models are driven as one color. Turn on **Show advanced settings** in the plugin settings and
   enter your segment count under **Segments** for your light (0 means automatic). The plugin reloads.
3. Press **Test lights**. A white dot should walk along the strip, then red, green and blue thirds
   should show. If the dot does not move, the model does not take segment streaming; if it skips or
   wraps early, adjust the segment count.
4. Play music with each Effect for a few minutes and check the timing with Light latency.
5. Open an issue or pull request with the model number, the segment count, and what worked. Then
   add it to `MODELS` in `govee_lights_sync/devices.py` and to the table above.
