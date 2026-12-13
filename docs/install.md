# Install

The plugin is a folder, `govee_lights_sync/`, that has to sit in Music Assistant's `providers`
folder. Music Assistant does not load plugins from anywhere else yet.

## Running Music Assistant in Docker

Copying the folder into the container works until the container is recreated, and an update
recreates it. To keep the plugin across updates, keep the folder on the host and mount it into the
container. In your Docker Compose file, under the Music Assistant service's `volumes`:

```yaml
volumes:
  - ./govee_lights_sync:<providers path in the container>/govee_lights_sync:ro
```

Find the providers path by running this once:

```
docker exec <container> python -c "import music_assistant.providers as p; print(p.__path__[0])"
```

Then recreate the container (`docker compose up -d`). To update the plugin, replace the folder on the
host and restart the container. To remove it, delete the line and the folder.

## Other installs

Copy `govee_lights_sync/` into `music_assistant/providers/` of your Music Assistant installation and
restart the server.

## Then

Settings, Plugins, Add a plugin, Govee Lights Sync. See the [README](../README.md) for the settings.
