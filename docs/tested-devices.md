# Tested devices

The plugin only claims what has been tried on real hardware. Everything else is driven as a single
color (the documented `colorwc` command) until someone confirms more.

| Model | Segments | Status | Notes |
|---|---|---|---|
| H61C5 | 15 | Tested | LAN control, segment streaming, color and brightness, restoring the previous state. Updates arrive 250 to 385 ms after they are sent. At 20 updates a second the light follows; slower rates are offered for safety. |

## Not tested

Every other Govee model. They are driven as one color, and the plugin logs that the model is
untested.

## Adding a model

1. Turn on LAN Control for the light in the Govee Home app.
2. Unknown models are driven as one color, so first add the model to `MODELS` in
   `govee_lights_sync/devices.py` with your guess at the segment count (marked `tested=False`), and
   reload the plugin.
3. Press **Test lights**. A white dot should walk along the strip, then red, green and blue thirds
   should show. If the dot does not move, the model does not take segment streaming; if it skips or
   wraps early, adjust the segment count.
4. Play music with each Effect for a few minutes and check the timing with Light latency.
5. Open an issue or pull request with the model number, the segment count, and what worked. Then
   mark it tested in `govee_lights_sync/devices.py` and add it to the table above.
