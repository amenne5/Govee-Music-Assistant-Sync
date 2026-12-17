# Install

The plugin is a folder, `govee_lights_sync/`, that has to sit in Music Assistant's `providers`
folder. Music Assistant does not load plugins from anywhere else yet.

## Before you start

1. You need Music Assistant 2.10 or newer (tested on 2.10 and 2.11). The plugin will not load on older versions.
2. In the Govee Home app, open each light's settings and turn on **LAN Control**. Not every model has it;
   if the switch is missing, the light cannot be used.
3. Get the plugin: on the [releases page](https://github.com/amenne5/Govee-Music-Assistant-Sync/releases),
   download `govee_lights_sync-<version>.zip` from the latest release and unzip it. It holds just the
   `govee_lights_sync/` folder, which is all you need. (`main` can be ahead of the latest release and is not
   always tested on hardware.)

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

## Home Assistant OS (Music Assistant app)

The Music Assistant app only shares `/media` and `/ssl` with Home Assistant, and it reads plugins only from
inside its own container. So the plugin has to be copied into the container with Docker, and copied again
whenever the app is updated or recreated (a plain restart from the Home Assistant UI also recreates it). The
steps below set that up once and keep it going.

1. Install the **Advanced SSH & Web Terminal** app (Settings, Apps, App Store; it is in the Community
   Apps repository). In its Configuration, set `ssh.username` to `root` and add your public key to
   `ssh.authorized_keys` (or set a password). If the official **Terminal & SSH** app is running, stop it,
   because both use port 22.
2. On the app's Info tab, turn **Protection mode** off. This is what gives it access to Docker, which the
   install script needs. If you only want a one-off install, skip step 4, run step 3, and then turn Protection
   mode back on. The plugin then stays until Music Assistant is next updated or recreated, which removes it;
   to get it back, turn Protection mode off and run the install again. The watcher in step 4 is optional, but
   it needs Protection mode to stay off.
3. Open the web terminal (or `ssh root@homeassistant.local`) and run:

   ```
   mkdir -p /share/govee
   curl -fsSL https://raw.githubusercontent.com/amenne5/Govee-Music-Assistant-Sync/v0.1.1/scripts/haos-install.sh -o /share/govee/haos-install.sh
   bash /share/govee/haos-install.sh install
   ```

   The script is fetched from the `v0.1.1` release, the version that was tested, rather than from `main`. It
   fetches the latest release, copies it into the Music Assistant container, and restarts the app.
4. To have the plugin put back after updates, add this line under **init_commands** in the Advanced SSH app's
   Configuration, then restart that app:

   ```
   nohup bash /share/govee/haos-install.sh watch >/share/govee/watch.log 2>&1 &
   ```

   The watcher checks every 30 seconds. If the plugin is gone from the Music Assistant container, it copies it
   back and restarts Music Assistant once.

To update to the newest release, run `bash /share/govee/haos-install.sh install` again; the watcher only puts back
the version that was last installed. To install a specific release or branch instead, put `GOVEE_REF=<ref>` in
front of the install command, for example `GOVEE_REF=v0.1.1 bash /share/govee/haos-install.sh install` or
`GOVEE_REF=main` for the latest untested code.

To remove the plugin, run `bash /share/govee/haos-install.sh uninstall`. It stops the watcher, deletes the plugin
from the Music Assistant container and restarts the app. If you added the `watch` line to **init_commands**,
delete that line as well, then turn Protection mode back on.

The Home Assistant Govee integration listens on UDP port 4002 on the same machine, where the lights send their
replies. The plugin reads those replies straight off the network interface, so both work side by side in the
Music Assistant app. See Networking below.

## Other installs

Copy `govee_lights_sync/` into `music_assistant/providers/` of your Music Assistant installation and
restart the server.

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
  Assistant's Govee integration on the same host) takes the replies from the plugin's own socket. The plugin
  then reads them off the network interface instead, which needs the raw-network permission that the Music
  Assistant app on Home Assistant OS has. In a plain Docker setup without it, add `cap_add: [NET_RAW]` or run
  only one of the two.
- **Weak wifi.** A light that misses the scan at startup is looked for again in the background and added as soon
  as it answers, so give it a minute before you restart anything.
- **Firewall.** Allow UDP 4001, 4002 and 4003 on the host.



## Troubleshooting

- The plugin is not in the list: the folder is in the wrong place, or the container was not restarted. Check
  that `providers/govee_lights_sync/manifest.json` exists inside the container.
- The light shows up but does not react: the Sendspin player or group must be playing, and the light player
  must be joined to it.
- The effect is late or early: change **Light latency** in the advanced settings. A late light means raise it.
- Only one color shows: your model is driven as one color until its segments are confirmed. Please send a
  [device report](https://github.com/amenne5/Govee-Music-Assistant-Sync/issues/new?template=device_report.yml).
