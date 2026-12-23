# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/),
and versions follow [Semantic Versioning](https://semver.org/). Releases are git tags named `vX.Y.Z`.

## [Unreleased]

## [0.1.5] - 2026-12-23

### Added
- H60B0 (Uplighter floor lamp, 9 segments: 8 around the ring, 1 for the ripple light on top) is known and listed as tested. The bottom light is not part of segment streaming.

### Fixed
- The H60B0 blinked for an instant now and then because "segment mode on" was re-sent every 10 seconds while frames flowed. A model can now ask for it to be sent only after frames stopped for a moment; the H60B0 does, and every other model keeps the 10-second re-send.

## [0.1.4] - 2026-12-23

### Added
- H6022 (15 segments) is confirmed working by a user report, and is listed as tested.

### Changed
- The README no longer says the plugin is tested on one model only.

## [0.1.3] - 2026-12-19

### Added
- The settings start with the plugin version.
- An optional **Name** for each light (advanced settings), shown in the Lights list and as the player's name, because Govee only reports model codes such as H607C.
- A note in the Lights setting about lights that do not show up: turn on LAN Control for them in the Govee Home app.

### Changed
- "Get help" and "Known issues" now open this project's issues instead of Music Assistant's support repository (`support_url` in the manifest).

## [0.1.2] - 2026-12-19

### Added
- A **Segments** setting for each light (advanced): owners of models the plugin does not know can enter their segment count and light the strip zone by zone. 0 keeps the automatic behavior.
- H6076 (14 segments) and H1AA5 (80 segments) are known, so they are lit by segment by default. Both are still unconfirmed.

### Changed
- Install guide leads with the Marketplace now that the plugin is in the community catalog; installing by hand is kept short, for testing branches.

## [0.1.1] - 2026-12-16

### Added
- Each light can have its own effect ("Effect on ..." appears when there are two or more lights).
- Two new effects: Comets (each kick fires a comet down the strip from alternating ends) and Spectrum bars with falling peak caps.
- `haos-install.sh uninstall` removes the plugin from the Music Assistant app and stops the watcher.

### Fixed
- Adding the plugin failed on Music Assistant 2.11 (`'Player' object has no attribute 'display_name'`); the speaker list now uses the player's name.
- "No Govee lights found" when Home Assistant's Govee integration runs on the same machine: it holds the port the lights answer on, so the plugin now also reads their replies straight off the network interface.
- A light on weak wifi that missed the scan at startup stayed missing until the next restart. The plugin now scans again, and keeps looking in the background until it answers.

### Changed
- Fewer, more distinct effects: Glow, Spectrum bars, Pulse, Comets, Party and Strobe replace the seven old styles. Saved styles map to the closest new effect (Smooth and Ambient become Glow, Energetic becomes Pulse, Kick and Flashing become Strobe).
- Settings screen cleaned up: seven everyday settings, the rest under Advanced. Presets and the four custom presets are gone; Colors no longer has a "Preset's own colors" choice.
- Follow speaker runs the audio analysis in a worker thread, so it no longer holds Music Assistant's event loop.
- Install guide fetches the script from the release tag, and explains installing once and turning Protection mode back on (the watcher is optional).

## [0.1.0] - 2026-12-15

First release.

### Added
- Govee LAN client: discovery, on/off, brightness, color, and segment streaming.
- Effects engine with seven styles from Smooth to Flashing, a flash limiter, and album-art colors.
- Presets: built-in looks and four renameable custom presets.
- "Follow speaker" setting: the lights react to a chosen speaker without joining its group, so the speaker keeps its own DSP and the queue is untouched. Switchable at any time.
- Test lights button, Light latency and Update rate settings.
- The light is restored when the music stops.
- Install script and guide for Home Assistant OS, with a watcher that puts the plugin back after Music Assistant updates.
- GitHub Actions CI (lint and tests), issue templates, and an expanded install guide.
- Tested on the H61C5 only.
