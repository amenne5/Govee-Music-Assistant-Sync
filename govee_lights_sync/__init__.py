"""
Govee Lights Sync plugin for Music Assistant.

Each Govee light appears as a virtual LIGHT player. Join it to a Sendspin player or group and
the light reacts to the music, driven over the Govee LAN API.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from music_assistant_models.config_entries import ProviderConfig
    from music_assistant_models.enums import ProviderFeature
    from music_assistant_models.provider import ProviderManifest

    from music_assistant.mass import MusicAssistant
    from music_assistant.models import ProviderInstanceType

__version__ = "0.1.4"  # keep equal to pyproject.toml; a test checks it

SUPPORTED_FEATURES: set[ProviderFeature] = set()


async def setup(
    mass: MusicAssistant,
    manifest: ProviderManifest,
    config: ProviderConfig,
) -> ProviderInstanceType:
    """Initialize provider(instance) with given configuration."""
    # imported here so the package (and its tests) load without a Music Assistant install
    from music_assistant.helpers.util import import_module_in_thread  # noqa: PLC0415

    module = await import_module_in_thread(".provider", "music_assistant.providers.govee_lights_sync")
    return cast(
        "ProviderInstanceType",
        module.GoveeLightsSyncProvider(mass, manifest, config, SUPPORTED_FEATURES),
    )

