# Install

## Before you start

1. You need Music Assistant 2.10 or newer (tested on 2.10 and 2.11). The plugin will not load on older versions.
2. In the Govee Home app, open each light's settings and turn on **LAN Control**. Not every model has it;
   if the switch is missing, the light cannot be used.

## From the Marketplace (recommended)

Govee Lights Sync is in the Music Assistant community catalog. In Music Assistant, open **Settings, Plugins,
Marketplace**, search for **Govee**, and add **Govee Lights Sync**. Music Assistant keeps it across updates
and offers new releases, on Docker and on Home Assistant OS alike.

Then join a Govee light player to a playing Sendspin player or group, or pick a speaker under
**Follow speaker**. See the [README](../README.md) for the settings.

If you installed the plugin by hand before, remove that copy first (see below), so only one is left.

## By hand (testing a branch, or no Marketplace)

The plugin is the `govee_lights_sync/` folder of a release zip (from the
[releases page](https://github.com/amenne5/Govee-Music-Assistant-Sync/releases)) or of any branch. Copy it into
`music_assistant/providers/` of your Music Assistant installation and restart the server. A copy made inside a
container is lost when the container is recreated, which every update does.

**Docker:** keep the folder on the host and mount it, so it survives updates. Find the providers path with
`docker exec <container> python -c "import music_assistant.providers as p; print(p.__path__[0])"`, then add a
volume such as `./govee_lights_sync:<that path>/govee_lights_sync:ro` to the Music Assistant service and run
`docker compose up -d`. Remove the volume line to go back to the Marketplace version.

**Home Assistant OS:** the Music Assistant app reads plugins only from inside its own container, so a copy needs
Docker access: the **Advanced SSH & Web Terminal** app with **Protection mode** off. From its terminal:

```
mkdir -p /share/govee
curl -fsSL https://raw.githubusercontent.com/amenne5/Govee-Music-Assistant-Sync/main/scripts/haos-install.sh -o /share/govee/haos-install.sh
GOVEE_REF=<branch or tag> bash /share/govee/haos-install.sh install
```

It copies that version into the Music Assistant container and restarts the app. Run
`bash /share/govee/haos-install.sh uninstall` to remove the copy and go back to the Marketplace version, then
turn Protection mode back on.

## Networking

The plugin finds lights by multicast on `239.255.255.250:4001`, listens for replies on UDP `4002`, and
sends commands to the light on UDP `4003`. If no lights show up:

- **Docker bridge networking** blocks multicast. Use `network_mode: host` for Music Assistant.
- **Same network.** Music Assistant and the lights must be on the same subnet. Guest networks, IoT VLANs and
  Wi-Fi "client isolation" stop discovery; allow multicast between them or put them together.
- **Tailscale** or another VPN on the host can steal the multicast route. If the host runs Tailscale, check that
  the multicast traffic leaves through the LAN interface, not the tailnet.
- **Port 4002 is shared.** Govee fixes the reply port, so another program listening on it (for example Home
  Assistant's Govee integration on the same host) takes the replies from the plugin's own socket. The plugin
  then reads them off the network interface instead, which needs the raw-network permission that the Music
  Assistant app on Home Assistant OS has. In a plain Docker setup without it, add `cap_add: [NET_RAW]` or run
  only one of the two.
- **Weak wifi.** A light that misses the scan at startup is looked for again in the background and added as soon
  as it answers, so give it a minute before you restart anything.
- **Firewall.** Allow UDP 4001, 4002 and 4003 on the host.

## Troubleshooting

- The plugin is not in the Marketplace: update Music Assistant. For a copy made by hand, check that
  `providers/govee_lights_sync/manifest.json` exists inside the container and that it was restarted.
- The light shows up but does not react: the Sendspin player or group must be playing, and the light player
  must be joined to it.
- The effect is late or early: change **Light latency** in the advanced settings. A late light means raise it.
- Only one color shows: your model is not in the plugin's list, so it is driven as one color. In the plugin settings
  turn on **Show advanced settings**, enter your light's segment count under **Segments**, and press **Test lights**
  (see the README). Please send a
  [device report](https://github.com/amenne5/Govee-Music-Assistant-Sync/issues/new?template=device_report.yml).
