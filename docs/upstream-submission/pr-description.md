# Pull request description draft (music-assistant/server, base branch dev)

The Open Home Foundation AI policy says you must be able to explain the PR in your own words, and
that unreviewed AI-written descriptions get closed. Treat this as notes: read it, check each claim
against the code, and rewrite it so it says what you understand. Delete this paragraph.

Use the server's PR template (`.github/PULL_REQUEST_TEMPLATE.md`): tick **New music/player/metadata/plugin
provider**, and tick every checklist box that is true. Do not tick one you have not done.

---

## What does this implement/fix?

Adds `govee_lights_sync`, a plugin that makes Govee lights follow the music, like `hue_entertainment`
does for Hue. Each Govee light found on the LAN becomes a `LIGHT` player; joining it to a Sendspin
player or group makes it react to the visualizer stream.

- Discovery and control use the Govee LAN API over UDP (multicast scan, control on 4003), so no cloud
  account is needed. Segmented strips are streamed with Govee's unofficial segment frames; this is only
  enabled for models confirmed on hardware (H61C5 so far, see `devices.py`). Other models are driven
  as a single colour with the documented `colorwc` command.
- Same bridge structure as `hue_entertainment`: an in-process Sendspin client with the visualizer and
  color roles, a render loop and a per-target light client.
- Provider type `plugin`, stage `experimental`, no new requirements.

**Where it differs from `hue_entertainment`, and why:** it has its own effects engine
(`effects/`) and does not use `sendspin_lights.analyzer.AudioAnalyzer`. <!-- Say in your own words why:
six effects with a per-light choice, a flash limiter, a layout across 15 segments, a custom colour list. Be ready to be asked
whether these belong in the shared analyzer, or whether you should use it as is. -->

**Related issue:** <link to the feature request discussion>

**Docs PR:** <link to the music-assistant.io PR>

## Testing

- Tested on a Govee H61C5 (15 segments), Music Assistant <version>, <Docker / HAOS add-on>.
- Unit tests under `tests/providers/govee_lights_sync/` cover the effects engine, the LAN client
  against a fake device on localhost, the settings and the light targets. Not covered: the bridge and
  provider, which need a running server.
- `pre-commit run --all-files` and `pytest`: <paste your result>

## Flashing

Strobe and Pulse flash quickly. "Limit flashing" is on by default (at most three full flashes a second) and
the docs page carries a warning.
