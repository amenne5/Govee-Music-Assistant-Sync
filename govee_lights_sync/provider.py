"""
Govee Lights Sync provider for Music Assistant.

Finds Govee lights on the LAN and creates a virtual Sendspin light player for each. When music plays
to a player, its light reacts.
"""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

from music_assistant_models.config_entries import ConfigActionResult
from music_assistant_models.enums import PlayerType

from music_assistant.models.plugin import PluginProvider

from . import config as conf
from .bridge import GoveeBridgeManager
from .entries import build, light_id, used_lights
from .lan import GoveeDevice, GoveeLanClient
from .targets import GoveeLanTarget

if TYPE_CHECKING:
    from music_assistant_models.config_entries import ConfigEntry, ProviderConfig
    from music_assistant_models.enums import ProviderFeature
    from music_assistant_models.provider import ProviderManifest

    from music_assistant.mass import MusicAssistant

LOGGER = logging.getLogger(__name__)
DISCOVERY_ATTEMPTS = 3
# after a load that missed a light, look again after these pauses (seconds)
RESCAN_DELAYS_S = (5, 10, 20, 30, 60, 60, 120, 120, 300, 300, 600, 600)


class GoveeLightsSyncProvider(PluginProvider):
    """Provider that syncs Govee lights to music via Sendspin."""

    def __init__(
        self,
        mass: MusicAssistant,
        manifest: ProviderManifest,
        config: ProviderConfig,
        supported_features: set[ProviderFeature],
    ) -> None:
        """Initialize the provider."""
        super().__init__(mass, manifest, config, supported_features)
        self._client: GoveeLanClient | None = None
        self._bridge_manager: GoveeBridgeManager | None = None
        self._devices: list[GoveeDevice] = []
        self._targets: list[GoveeLanTarget] = []
        self._rescan_task: asyncio.Task[None] | None = None

    def _get(self, key: str) -> object:
        """
        Return a saved setting.

        A light's own effect only has a settings entry once the light has been found, which is
        after the config was built at load; until then its value is read from storage.
        """
        if key in self.config.values:
            return self.config.get_value(key)
        return self.mass.config.get_raw_provider_config_value(self.instance_id, key)

    @property
    def settings(self) -> conf.Settings:
        """Return the current settings."""
        driven = [t.device for t in self._targets] or used_lights(self._devices, self._get)
        lights = tuple(light_id(d) for d in driven)
        return conf.read(self._get, lights)

    def _target(self, client: GoveeLanClient, device: GoveeDevice) -> GoveeLanTarget:
        """Create the target for a light, using the segment count set for it in the settings."""
        settings = conf.read(self._get, (light_id(device),))
        ids = (device.device_id, device.ip)
        return GoveeLanTarget(client, device, settings.segments_override(*ids), settings.name_for(*ids))

    def _speakers(self) -> list[tuple[str, str]]:
        """Return the (id, name) of the speakers the lights can follow: not lights or displays."""
        skip = tuple(
            t for n in ("LIGHT", "VISUALIZER", "DISPLAY", "SOURCE") if (t := getattr(PlayerType, n, None))
        )
        try:
            players = self.mass.players.iter_players(return_unavailable=False, return_disabled=False)
        except Exception:  # noqa: BLE001 - settings must still open
            return []
        # Music Assistant 2.11 dropped Player.display_name; name is the name the player is shown with
        return sorted(
            ((p.player_id, getattr(p, "display_name", None) or p.name) for p in players if p.type not in skip),
            key=lambda item: item[1].lower(),
        )

    async def get_config_entries(self) -> tuple[ConfigEntry, ...]:
        """Return the settings screen, with the lights found so far as the choices for Lights."""
        driven = [t.device for t in self._targets] if self._targets else None
        return build(self._devices, self._get, self._speakers(), driven)

    async def loaded_in_mass(self) -> None:
        """Find the lights and set up a light player for each."""
        settings = self.settings
        client = self._client = GoveeLanClient(settings.interval_ms / 1000)
        manager = self._bridge_manager = GoveeBridgeManager(self)
        try:
            await client.start()
            # a light on weak wifi can miss one scan, so scan again while a chosen one is missing
            wanted_ids = {v for v in settings.lights if ":" in v}
            for _ in range(DISCOVERY_ATTEMPTS):
                self._devices = await client.discover(timeout=2.0)
                found = {d.device_id for d in self._devices}
                self.logger.debug("Scan found %s", ", ".join(sorted(found)) or "nothing")
                if (self._devices and wanted_ids <= found) or self._bridge_manager is not manager:
                    break
        except OSError as err:
            self.logger.error("Cannot open the Govee LAN socket (port 4002 in use?): %s", err)
            self.available = False
            return
        if self._bridge_manager is not manager:
            return  # unloaded while the scan was running
        # a light is chosen by device id (stays right when its address changes) or by IP
        wanted = set(settings.lights)
        chosen = [d for d in self._devices if not wanted or d.ip in wanted or d.device_id in wanted]
        matched = {d.ip for d in chosen} | {d.device_id for d in chosen}
        for value in settings.lights:
            if value in matched:
                continue
            if ":" in value:  # a device id that did not answer the scan
                self.logger.warning("Govee light %s did not answer yet; still looking", value)
                continue
            # an IP that is not in the multicast scan: ask it directly so we still learn its model
            if self._bridge_manager is not manager:
                return  # unloaded while asking an earlier light
            try:
                device = await client.identify(value)
            except Exception:
                if self._bridge_manager is not manager:
                    return  # unloaded while asking: the socket was closed under us
                raise
            if self._bridge_manager is not manager:
                return
            if device is None:
                self.logger.warning(
                    "Govee light %s did not say which model it is; driving it as one color", value
                )
                device = GoveeDevice(value, "", "")
            chosen.append(device)
        if not chosen:
            self.logger.warning(
                "No Govee lights found yet; still looking. Enable LAN control per light in the Govee Home app."
            )
        else:
            self.logger.info("Govee lights: %s", ", ".join(f"{d.sku or '?'} {d.ip}" for d in chosen))
        self._targets = [self._target(client, device) for device in chosen]
        await manager.setup_bridges(self._targets)
        if self._bridge_manager is not manager:
            await manager.stop_all()  # unloaded while the players were being set up
            return
        self.available = True
        missing = {v for v in settings.lights if ":" in v} - {d.device_id for d in chosen}
        if missing or not chosen:
            self._rescan_task = asyncio.create_task(self._rescan(client, manager, missing))

    async def _rescan(self, client: GoveeLanClient, manager: GoveeBridgeManager, missing: set[str]) -> None:
        """Keep looking for lights that did not answer at load, and add each one when it does."""
        for delay in RESCAN_DELAYS_S:
            await asyncio.sleep(delay)
            if self._bridge_manager is not manager:
                return
            try:
                devices = await client.discover(timeout=2.0)
            except OSError:
                continue
            if self._bridge_manager is not manager:
                return
            known = {t.device.ip for t in self._targets}
            new = [
                d
                for d in devices
                if d.ip not in known and (d.device_id in missing or not self.settings.lights)
            ]
            self._devices = devices
            if not new:
                continue
            self.logger.info("Govee lights found later: %s", ", ".join(f"{d.sku or '?'} {d.ip}" for d in new))
            self._targets += [self._target(client, device) for device in new]
            await manager.setup_bridges(self._targets)
            missing -= {d.device_id for d in new}
            if not missing and self.settings.lights:
                return
            if not self.settings.lights:
                return  # every light that answers is used; one more found is enough

    async def handle_config_action(self, action: str) -> ConfigActionResult | None:
        """Run the "Test lights" button: the test pattern on every light not playing music."""
        if action != conf.CONF_TEST_LIGHTS:
            await super().handle_config_action(action)  # raises for an unknown action
        if not self._targets:
            return ConfigActionResult(message="No Govee lights found.")
        # all lights at once; a light that is playing music is skipped
        tested = await asyncio.gather(*(target.run_test() for target in self._targets))
        if not any(tested):
            return ConfigActionResult(message="No light is free to test. Pause the music and try again.")
        return None

    async def unload(self, is_removed: bool = False) -> None:
        """Handle unload/close of the provider."""
        if self._rescan_task is not None:
            self._rescan_task.cancel()
            self._rescan_task = None
        if self._bridge_manager:
            await self._bridge_manager.stop_all()
            self._bridge_manager = None
        if self._client:
            await self._client.close()
            self._client = None
        self._targets = []

    async def update_config(self, config: ProviderConfig, changed_keys: set[str]) -> None:
        """Apply setting changes in place where possible; anything else reloads."""
        live = all(key.startswith("values/") and conf.is_live(key.removeprefix("values/")) for key in changed_keys)
        if changed_keys and live and self._bridge_manager:
            self.config = config
            settings = self.settings
            self._bridge_manager.apply_settings(settings)
            if self._client:
                self._client.set_min_interval(settings.interval_ms / 1000)
            return
        await super().update_config(config, changed_keys)
