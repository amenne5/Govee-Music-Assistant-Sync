---
title: Govee Lights Sync Plugin
description: Make your Govee lights change colour in time with whatever is playing.
pluginGroup: visuals
---

# Govee Lights Sync

This plugin makes your <a href="https://www.govee.com/" target="_blank" rel="noopener noreferrer">Govee</a> lights react to whatever is playing. Each Govee light on your network turns up in Music Assistant as if it were a speaker, and you group it with the player the music is coming from. It talks to the lights over the Govee LAN API, so nothing goes through the cloud.

> [!CAUTION]
> This plugin is marked experimental. It has only been tested on the Govee H61C5 strip light. Other models are driven as a single colour until someone confirms they work with more.

## Features

- Lights change with the music: they breathe with the loudness, punch on every kick, send a ripple out from the middle and sparkle on the high notes
- Seven styles from calm to wild: Smooth, Ambient, Spectrum, Energetic, Party, Kick and Flashing
- Ready-made presets (Chill, Party, Rock / EDM, Acoustic, Focus) and four custom presets you can name and set up yourself
- Colours from the album cover, a warm, cool or rainbow set, or your own colours
- Segmented strips can show a different part of the sound along their length, or act as one
- Flash limiter, on by default
- The light goes back to what it was doing when the music stops

## Configuration

- The lights can only follow a [Sendspin](/player-support/sendspin/) player, so you need at least one of those. Sendspin is built into Music Assistant, and the web player in your browser is one
- In the Govee Home app, open the settings of each light and turn on **LAN Control**
- In Music Assistant, go to **Settings → Plugins → Add a plugin** and select **Govee Lights Sync**
- Leave **Lights** empty to use every light that is found, or pick the ones you want
- Click SAVE. Each light appears as a Light player
- Join a Govee light player to any active Sendspin player or group and the light starts reacting to the music

Music Assistant has to be on the same network as the lights, and UDP multicast must get through (ports 4001, 4002 and 4003). Another integration that listens on port 4002, such as the Home Assistant Govee integration, can compete with this plugin for replies.

### Settings

- <b>Preset.</b> A ready-made look. Choose Manual to set the style yourself.
- <b>Style.</b> Smooth, Ambient, Spectrum, Energetic, Party, Kick or Flashing.
- <b>Intensity.</b> From 1 (gentle) to 10 (dramatic).
- <b>Brightness.</b> Overall brightness.
- <b>Colors.</b> Album art, Warm, Cool, Rainbow or Custom.
- <b>Limit flashing.</b> On by default. Keeps big brightness changes to three a second or fewer and never goes fully dark.
- <b>Advanced:</b> layout across the strip, light latency (how far ahead of the audio the lights are rendered, `300` ms by default), update rate, reverse direction, and a **Test lights** button that shows a short pattern so you can check the order of the segments.

> [!CAUTION]
> Some styles, Kick and Flashing in particular, produce rapid flashing. Keep **Limit flashing** on, and avoid those styles, if you or anyone present is sensitive to flashing lights.

## Known Issues / Notes

- Govee light players are virtual `LIGHT` players that use the Sendspin visualizer stream; they can only be joined to Sendspin players or groups
- Updates reach a light a quarter of a second or more after they are sent. If the lights lag behind the music, raise **Light latency**
- Segment streaming is an unofficial Govee mode, not part of the documented LAN API, and it is only used on models that have been confirmed
- Beat effects use the track's beat analysis from the [Smart Fades](/audio-analysis/smart-fades) provider when available, otherwise the lights fall back to loudness and bass detection
