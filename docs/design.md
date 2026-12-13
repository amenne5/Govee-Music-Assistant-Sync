# Govee Lights Sync: design note

Goal: a Music Assistant plugin, modelled on the Hue Lights Sync plugin, that makes Govee lights react to music.
Target device to start with: Govee H61C5 (LAN control).

## What the Hue plugin does (from its public docs)
- Each Hue entertainment area shows up in Music Assistant as a virtual `LIGHT` player.
- A light player is joined to a Sendspin player or group and follows its visualizer stream.
- Four modes: Smooth, Ambient, Flashing, Energetic. Settings: brightness (0-100), mode, light latency (ms, 0-3000, default 20).
- Beats come from the Smart Fades analysis when available, otherwise peak and onset detection.
- Plugin source is not linked from the docs. The Hue transport lives in the separate `music-assistant/hue-entertainment` library. We still need to read the plugin source in `music-assistant/server` (under `music_assistant/providers/`) before step 3. That repo is outside this project's GitHub access, so this is an open item.

## Govee LAN API (verified from public docs of third-party clients)
- Discovery: multicast UDP `239.255.255.250:4001`, replies arrive on local port `4002`.
- Control: unicast UDP to the device on port `4003`.
- Messages are JSON, shaped like `{"msg":{"cmd":"...","data":{...}}}`:
  - `scan` with `{"account_topic":"reserve"}`; reply has `ip`, `device`, `sku`.
  - `turn` with `{"value":0|1}`.
  - `brightness` with `{"value":1-100}`.
  - `colorwc` with `{"color":{"r","g","b"},"colorTemInKelvin":0}`.
  - `devStatus` returns `onOff`, `brightness`, `color`. State can lag several seconds, so use optimistic state.
- The LAN API must be enabled per device in the Govee Home app.
- Ports are fixed, so a single process per host should own 4002.

## Open questions
- Whether the H61C5 supports the `razer` streaming command (base64 packets, used for DreamView/Razer-style per-segment control). Not in the public docs I could reach, so treat it as unverified. Fall back to `colorwc` and `brightness` at a capped rate if it doesn't.
- The safe update rate for `colorwc` on a real device. This needs a measurement on the real light.

## Decisions
- Transport: LAN only.
- Build a standalone async client first, then wrap it in the plugin.
