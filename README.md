# Govee Lights Sync

A Music Assistant plugin that makes your [Govee](https://www.govee.com/) lights move with the music,
inspired by the [Hue Lights Sync](https://www.music-assistant.io/plugins/hue-entertainment/) plugin which does the
same for Hue. It talks to the lights over the Govee **LAN API**, so nothing goes through the cloud.

**Status: experimental.** Confirmed on real lights so far: the H61C5 and H6022. See [tested devices](docs/tested-devices.md).

**Requires Music Assistant 2.10 or newer** (tested on 2.10 and 2.11). Older versions lack the Sendspin features the
plugin builds on, and it will not load there.

## How it works

Each Govee light shows up in Music Assistant as a virtual light player. Join it to a Sendspin player
or group and the light follows the music with one of six effects, each with its own look: Glow, Spectrum
bars, Pulse, Comets, Party and Strobe. With more than one light, each light can run its own effect.
The effects are built for this plugin; see [how the effects work](docs/effects.md).

You can also leave the lights out of any group and set **Follow speaker** instead. The lights then react to
whatever that speaker plays, and the speaker keeps its own DSP and EQ because nothing joins its group. Plugin
sources (such as a Spotify Connect receiver) can not be read a second time, so for those the lights only show
the cover colors.

## Setup

1. In the Govee Home app, open each light's settings and turn on **LAN Control**.
2. In Music Assistant, open Settings, Plugins, Marketplace, search for **Govee** and add **Govee Lights Sync**.
   (To test a branch by hand, see [install](docs/install.md).)
3. Either join a Govee light player to a playing Sendspin player or group, or pick a speaker under
   **Follow speaker** in the plugin's settings.

## More

- [Install guide](docs/install.md), including installing by hand and network notes
- [Security policy](SECURITY.md), [changelog](CHANGELOG.md), [releasing](docs/releasing.md), [submitting upstream](docs/upstream.md)
- Own a different model? Send a [device report](../../issues/new?template=device_report.yml).

## Settings

Everyday settings:

| Setting | What it does |
|---|---|
| Lights | Which lights to use. Empty means every light that is found. |
| Follow speaker | React to this speaker without joining its group. None means the lights are used as a group member. |
| Effect | Glow, Spectrum bars, Pulse, Comets, Party or Strobe (calm to wild). |
| Effect on (each light) | Shown when there are two or more lights: give a light its own effect, or keep it the same as Effect. |
| Colors | Album art, Warm, Cool, Rainbow, or Custom (then pick your own colors). |
| Intensity | 1 gentle to 10 dramatic. Never raises the flash rate above the flash limit. |
| Brightness | Overall brightness. |
| Limit flashing | On by default. At most three full flashes a second, and the strip never goes fully dark. |

Advanced settings (turn on "Show advanced settings"): **Name** and **Segments** for each light, Layout (along the strip, all
segments together, repeating pattern), Reverse direction, Light latency, Update rate, and a **Test lights** button that
shows a short pattern so you can check the order of the segments.

### Segments: lighting a light zone by zone

A light with several zones (a strip, a lamp with segments) can show a different color in each zone. The plugin has a
list of models it knows. If yours is in [the list](docs/tested-devices.md), nothing to do: it is on by default.

If your model is not listed, it is driven as one color until you tell the plugin how many segments it has:

1. Open the plugin settings and turn on **Show advanced settings**.
2. Find **Segments on your light** and enter the number of segments (see the Govee Home app or the product page).
3. Save. The plugin reloads.
4. Press **Test lights**. A white dot should walk from one end to the other, then red, green and blue thirds show.
   If the dot never moves, your light does not take segment control: set Segments back to 0. If it stops early or
   skips, change the number.

Leave it at **0** to let the plugin decide. Please send a
[device report](https://github.com/amenne5/Govee-Music-Assistant-Sync/issues/new?template=device_report.yml) with what worked.

Strobe flashes strongly, and Pulse less so. Flashing lights can trigger seizures in people with photosensitive
epilepsy, so leave Limit flashing on if anyone nearby may be sensitive.

### A light is missing from the list

Turn on **LAN Control** for it in the Govee Home app (open the light, then its settings), then reload the plugin.
Some Govee models do not support LAN Control at all, and those cannot be used. Govee only reports a model code such
as H607C, so give each light a **Name** in the advanced settings to tell them apart.

## Reported devices

Models people have reported in [the issues](https://github.com/amenne5/Govee-Music-Assistant-Sync/issues), and what came of each.
The models confirmed working are in [tested devices](docs/tested-devices.md).

| Model | Issue | What was reported | Status |
|---|---|---|---|
| H6022 | [#8](https://github.com/amenne5/Govee-Music-Assistant-Sync/issues/8) | Works: 15 segments in the right order, latency 200 ms (plugin 0.1.3). | Confirmed, listed as tested. |
| H6076 | [#4](https://github.com/amenne5/Govee-Music-Assistant-Sync/issues/4) | Whole lamp changed as one color. The reporter drove the segments one by one outside Music Assistant, and found the lamp takes 7 or 14 segments. | Addressed in 0.1.2 (known as 14 segments, plus the Segments setting). The reporter has not confirmed it. |
| H1AA5 | [#5](https://github.com/amenne5/Govee-Music-Assistant-Sync/issues/5) | Whole light changed as one color; reported 80 segments. | Addressed in 0.1.2 (known as 80 segments, plus the Segments setting). The reporter has not confirmed it. |

## Known limits

- Confirmed so far: H61C5 and H6022. H6076 and H1AA5 are included but unconfirmed. Any other model is driven as one color until you set its **Segments**.
- Segment streaming is an unofficial Govee mode, not part of the documented LAN API.
- Port 4002 is fixed by Govee. When another program on the same host holds it (such as Home Assistant's Govee
  integration), the plugin reads the replies off the network interface, which needs the raw-network permission.
- Updates reach a light about 250 to 385 ms after they are sent, so Light latency defaults to 300 ms.

## Development

```
pip install -e '.[dev]'
pytest
```

The effects engine, the LAN client and the settings have no Music Assistant dependency and are
tested on their own. `provider.py`, `bridge.py` and `entries.py` need a Music Assistant server.

```
govee_lights_sync/
  effects/    the effects engine: signals, effects, colors, flash limiter
  lan/        Govee LAN protocol messages and the async client
  bridge.py   Sendspin glue: features in, frames out
  provider.py, entries.py, config.py, targets.py, devices.py, testpattern.py
```

## License

Apache License 2.0, see [LICENSE](LICENSE).
