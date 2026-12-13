# Install

The plugin is a folder, `govee_lights_sync/`, that has to sit in Music Assistant's `providers`
folder. Music Assistant does not load plugins from anywhere else yet.

## Before you start

1. In the Govee Home app, open each light's settings and turn on **LAN Control**. Not every model has it;
   if the switch is missing, the light cannot be used.
2. Get the plugin: download the latest release from the
   [releases page](https://github.com/amenne5/Govee-Music-Assistant-Sync/releases), or clone the repository.
   You need only the `govee_lights_sync/` folder.

## Running Music Assistant in Docker

Copying the folder into a running container works until the container is recreated, and an update
recreates it. To keep the plugin across updates, keep the folder on the host and mount it into the
container.

1. Put `govee_lights_sync/` next to your Compose file.
2. Find the providers path in the container (run once):

   ```
   docker exec <container> python -c "import music_assistant.providers as p; print(p.__path__[0])"
   ```

3. Add a volume to the Music Assistant service. This example uses the path that recent images print,
   so replace it with yours if it differs:

   ```yaml
   services:
     music-assistant:
       image: ghcr.io/music-assistant/server:latest
       container_name: music-assistant
       restart: unless-stopped
       network_mode: host # see "Networking" below
       cap_add:
         - DAC_READ_SEARCH
         - SYS_ADMIN
       security_opt:
         - apparmor:unconfined
       volumes:
         - ./data:/data/
         - ./govee_lights_sync:/app/venv/lib/python3.13/site-packages/music_assistant/providers/govee_lights_sync:ro
   ```

4. Recreate the container: `docker compose up -d`.

To update the plugin, replace the folder on the host and restart the container. To remove it, delete
the volume line and the folder.

## Home Assistant add-on and other installs

Copy `govee_lights_sync/` into `music_assistant/providers/` of your Music Assistant installation and
restart the server. Add-on installs may lose the copy on an add-on update, so check after updating.

## Turn it on

Settings, Plugins, Add a plugin, Govee Lights Sync. Then join a Govee light player to a playing
Sendspin player or group. See the [README](../README.md) for the settings.

## Networking

The plugin finds lights by multicast on `239.255.255.250:4001`, listens for replies on UDP `4002`, and
sends commands to the light on UDP `4003`. If no lights show up:

- **Docker bridge networking** blocks multicast. Use `network_mode: host` for Music Assistant.
- **Same network.** Music Assistant and the lights must be on the same subnet. Guest networks, IoT VLANs and
  Wi-Fi "client isolation" stop discovery; allow multicast between them or put them together.
- **Tailscale** or another VPN on the host can steal the multicast route. If the host runs Tailscale, check that
  the multicast traffic leaves through the LAN interface, not the tailnet.
- **Port 4002 is shared.** Govee fixes the reply port, so another program listening on it (for example Home
  Assistant's Govee integration on the same host) can take the replies. Run only one at a time, or run
  Music Assistant on a different host from that integration. If both must stay, Home Assistant's integration
  can be the one that sees the replies, so check its logs when discovery fails.
- **Firewall.** Allow UDP 4001, 4002 and 4003 on the host.



## Troubleshooting

- The plugin is not in the list: the folder is in the wrong place, or the container was not restarted. Check
  that `providers/govee_lights_sync/manifest.json` exists inside the container.
- The light shows up but does not react: the Sendspin player or group must be playing, and the light player
  must be joined to it.
- The effect is late or early: change **Light latency** in the advanced settings. A late light means raise it.
- Only one color shows: your model is driven as one color until its segments are confirmed. Please send a
  [device report](https://github.com/amenne5/Govee-Music-Assistant-Sync/issues/new?template=device_report.yml).
