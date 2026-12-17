# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/),
and versions follow [Semantic Versioning](https://semver.org/). Releases are git tags named `vX.Y.Z`.

## [Unreleased]

### Added
- Each light can have its own effect ("Effect on ..." appears when there are two or more lights).
- Two new effects: Comets (each kick fires a comet down the strip from alternating ends) and Spectrum bars with falling peak caps.
- `haos-install.sh uninstall` removes the plugin from the Music Assistant app and stops the watcher.

### Fixed
- Adding the plugin failed on Music Assistant 2.11 (`'Player' object has no attribute 'display_name'`); the speaker list now uses the player's name.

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
