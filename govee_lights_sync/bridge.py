"""
Govee Lights Sync bridge — in-process Sendspin visualizer client.

Each light target registers as an external Sendspin client whose
bridge roles run the server's visualizer feature extraction on the group's
audio and receive color palette updates directly — no WebSocket involved.
The effects engine queues features by playback timestamp, renders them to light
colors at render time, and streams them to the target's lights.
"""

from __future__ import annotations

import asyncio
import copy
import logging
import time
from contextlib import suppress
from typing import TYPE_CHECKING, cast

from aiosendspin.models import visualizer as _viz
from aiosendspin.models.core import ClientHelloPayload
from aiosendspin.models.core import DeviceInfo as SendspinDeviceInfo
from aiosendspin.models.types import UndefinedField
from aiosendspin.models.visualizer import (
    ClientHelloVisualizerSupport,
    StreamStartVisualizer,
    VisualizerStatePayload,
)
from aiosendspin.server.roles.visualizer.features import VisualizerFeatureExtractor
from music_assistant_models.enums import (
    ContentType,
    MediaType,
    PlaybackState,
    PlayerType,
    ProviderType,
)
from music_assistant_models.media_items import AudioFormat

from music_assistant.helpers.colors import get_palette_for_url
from music_assistant.providers.sendspin.bridge_role import (
    COLOR_BRIDGE_ROLE_ID,
    VISUALIZER_BRIDGE_ROLE_ID,
    BridgeColorRole,
    BridgeVisualizerRole,
)

from .config import (
    SPECTRUM_BINS,
    SPECTRUM_F_MAX,
    SPECTRUM_F_MIN,
    SPECTRUM_SCALE,
    Settings,
)
from .effects import EffectEngine
from .follow import CHANNELS, SAMPLE_RATE, FollowTap, Snapshot
from .targets import TargetUnavailableError

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Sequence

    from aiosendspin.models.core import ServerStatePayload
    from aiosendspin.models.visualizer import BeatTiming
    from aiosendspin.server import (
        ExternalStreamStartRequest,
        SendspinClient,
        SendspinServer,
    )
    from aiosendspin.server.roles.visualizer.features import ExtractedFrame
    from music_assistant_models.queue_item import QueueItem

    from music_assistant.providers.sendspin.provider import SendspinProvider

    from .provider import GoveeLightsSyncProvider
    from .targets import LightTarget

# The spectrum request model was renamed between aiosendspin releases; accept both.
_SpectrumRequest = getattr(_viz, "VisualizerSpectrum", None) or _viz.ClientHelloVisualizerSpectrum

LOGGER = logging.getLogger(__name__)

# Render rate of the loop; the LAN client rate-limits what actually goes to each device.
_RENDER_RATE_HZ = 30
_RENDER_PERIOD_S = 1.0 / _RENDER_RATE_HZ
# Visualizer feature rate requested from the extraction pipeline. Bridge
# filters (channel rise/decay, bass baseline) are tuned for ~20 Hz spectrum
# input; the render loop runs faster and interpolates.
_VISUALIZER_RATE_HZ = 20

# Session start retries when the bridge is slow to answer.
_START_ATTEMPTS = 6
_BEAT_ATTEMPTS = 30  # about 90 s for the beat analysis of a new track to land
_START_BACKOFF_S = 1.5


class GoveeBridge:
    """
    Manages the Govee Lights Sync bridge for a single light target.

    Registers with the local Sendspin server as an external visualizer
    client, receives extracted visualization features keyed to playback
    time, converts them to light colors, and streams them to the target.
    """

    def __init__(
        self,
        provider: GoveeLightsSyncProvider,
        target: LightTarget,
        sendspin_server: SendspinServer,
    ) -> None:
        """Initialize the bridge."""
        self.provider = provider
        self.mass = provider.mass
        self.target = target
        self.sendspin_server = sendspin_server
        self.logger = LOGGER.getChild(f"bridge.{target.name}")

        self._engine = EffectEngine(target.segments)
        self._sendspin_client: SendspinClient | None = None
        self._is_streaming = False
        self._stop_debounce_task: asyncio.Task[None] | None = None
        self._start_task: asyncio.Task[None] | None = None
        self._render_handle: asyncio.TimerHandle | None = None
        self._starting: bool = False
        self._latency_us = 0
        self._tap: FollowTap | None = None
        self._beats_task: asyncio.Task[None] | None = None
        self._palette_seen: object = None
        self._palette_url: str | None = None
        self._request: VisualizerStatePayload | None = None

    async def start(self) -> None:
        """Start the bridge — register as an in-process Sendspin visualizer client."""
        self.apply_settings(self.provider.settings)

        client_id = self.target.client_id

        # Register this client as a LIGHT player type with the Sendspin provider
        # so the resulting player shows up correctly in the UI
        sendspin_prov: SendspinProvider | None = self.mass.get_provider("sendspin")  # type: ignore[assignment]
        if sendspin_prov:
            sendspin_prov.register_bridge_player_type(client_id, PlayerType.LIGHT)

        # Beat + small bundle of periodic features. Each periodic frame
        # is ~20-30 bytes; one second's worth fits comfortably under
        # the buffer cap below.
        support = ClientHelloVisualizerSupport(buffer_capacity=2048)
        self._request = request = VisualizerStatePayload(
            rate_max=_VISUALIZER_RATE_HZ,
            # Peaks requested as a fallback for when beats aren't computed yet.
            types=["beat", "peak", "spectrum"],
            spectrum=_SpectrumRequest(
                n_disp_bins=SPECTRUM_BINS,
                scale=SPECTRUM_SCALE,
                f_min=SPECTRUM_F_MIN,
                f_max=SPECTRUM_F_MAX,
            ),
        )
        hello = ClientHelloPayload(
            client_id=client_id,
            name=f"Govee: {self.target.name}",
            version=1,
            supported_roles=[VISUALIZER_BRIDGE_ROLE_ID, COLOR_BRIDGE_ROLE_ID],
            device_info=SendspinDeviceInfo(
                manufacturer="Govee",
                product_name=self.target.product_name,
            ),
            visualizer_support=support,
        )
        self._sendspin_client = self.sendspin_server.register_external_player(
            hello, on_stream_start=self._on_external_stream_start
        )

        if viz_roles := self._sendspin_client.roles_by_family("visualizer"):
            viz_role = cast("BridgeVisualizerRole", viz_roles[0])
            viz_role.set_callbacks(
                on_frame=self._on_visualizer_frame,
                on_beats=self._on_beats,
                on_beats_clear=self._on_beats_clear,
                on_stream_start=self._on_stream_start,
                on_stream_clear=self._on_stream_clear,
                on_stream_end=self._on_stream_end,
            )
            viz_role.setup_visualizer(request)
        if color_roles := self._sendspin_client.roles_by_family("color"):
            color_role = cast("BridgeColorRole", color_roles[0])
            color_role.set_callbacks(on_color=self._on_color)
        # Subscribes the roles to the group's visualizer/color group roles,
        # which beat schedules and palette updates flow through.
        self._sendspin_client.attach_preinitialized_roles()

        self._tap = FollowTap(
            read=self._read_followed,
            open_pcm=self._open_followed_pcm,
            now_us=self.sendspin_server.clock.now_us,
            make_extractor=self._make_extractor,
            on_frame=self._on_visualizer_frame,
            on_active=self._on_follow_active,
            on_reset=self._on_stream_clear,
            on_track=self._on_follow_track,
        )
        self._tap.set_player(self.provider.settings.follow_player)

        self.logger.info(
            "Govee bridge started for '%s' (%d segments)",
            self.target.name,
            self.target.segments,
        )

    async def stop(self) -> None:
        """Stop the bridge."""
        if self._tap is not None:
            await self._tap.stop()
            self._tap = None
        self._cancel_beats()
        self._cancel_render_loop()
        if self._stop_debounce_task and not self._stop_debounce_task.done():
            self._stop_debounce_task.cancel()
            with suppress(asyncio.CancelledError):
                await self._stop_debounce_task
        self._stop_debounce_task = None

        if self._sendspin_client:
            await self.sendspin_server.remove_client(self._sendspin_client.client_id)
            self._sendspin_client = None

        # Cancel an in-flight start so it can't adopt a session after we stop.
        if self._start_task and not self._start_task.done():
            self._start_task.cancel()
            with suppress(asyncio.CancelledError):
                await self._start_task
        self._start_task = None

        await self._stop_streaming()
        self.logger.debug("Govee bridge stopped for '%s'", self.target.name)

    def apply_settings(self, settings: Settings) -> None:
        """Apply new settings without restarting the bridge."""
        device = getattr(self.target, "device", None)
        ids = (device.device_id, device.ip) if device is not None else ()
        self._engine.configure(settings.effect_for(*ids))
        self._latency_us = settings.latency_ms * 1000
        if self._tap is not None:
            self._tap.set_player(settings.follow_player)

    async def _start_streaming(self) -> None:
        """Open the target's stream, with retry."""
        # The target is only treated as streaming once its start succeeded; until
        # then it is closed in the finally so a failed - or cancelled - start never
        # leaks the stream or leaves the light taken over.
        adopted = False
        try:
            for attempt in range(_START_ATTEMPTS):
                try:
                    await self.target.start()
                    adopted = True
                    self._is_streaming = True
                    self._start_render_loop()
                    # a target that waits for busy lamps, or was taken over, logs that itself
                    if self.target.is_streaming:
                        self.logger.info(
                            "Streaming active for '%s'", self.target.name
                        )
                    return
                except TargetUnavailableError as err:
                    self.logger.error(
                        "Cannot start streaming for '%s': %s", self.target.name, err
                    )
                    return
                except Exception as err:  # noqa: BLE001 - any other failure is retried
                    self.logger.warning(
                        "Start attempt %d failed for '%s': %s",
                        attempt + 1,
                        self.target.name,
                        err,
                    )
                    if attempt + 1 < _START_ATTEMPTS:
                        await asyncio.sleep(_START_BACKOFF_S)

            self.logger.error(
                "Failed to start streaming for '%s' after %d attempts",
                self.target.name,
                _START_ATTEMPTS,
            )
        finally:
            self._starting = False
            if not adopted:
                await self.target.aclose()

    async def _stop_streaming(self) -> None:
        """Stop the target's stream and restore its lights."""
        self._is_streaming = False
        self._starting = False
        self._cancel_render_loop()
        self._engine.reset()
        await self.target.aclose()

    # -- Following a speaker without grouping --

    def _make_extractor(self) -> VisualizerFeatureExtractor:
        """Build the audio analysis the server would run for a grouped light."""
        config = StreamStartVisualizer.from_request(self._request)
        return VisualizerFeatureExtractor(sample_rate=SAMPLE_RATE, channels=CHANNELS, config=config)

    def _read_followed(self, player_id: str) -> Snapshot | None:
        """Read where the followed speaker is in its queue, or None when it is not playing."""
        try:
            queue = self.mass.player_queues.get_active_queue(player_id)
        except Exception:  # noqa: BLE001 - the speaker can vanish; treat as not playing
            return None
        item = getattr(queue, "current_item", None)
        if queue is None or queue.state != PlaybackState.PLAYING or item is None:
            return None
        if item.streamdetails is None:
            return None  # not resolved yet; the next poll tries again
        self._sync_palette()
        position = queue.elapsed_time + max(0.0, time.time() - queue.elapsed_time_last_updated)
        return Snapshot(key=f"{queue.queue_id}/{item.queue_item_id}", position_s=position, item=item)

    async def _open_followed_pcm(self, item: QueueItem, seek_s: int) -> AsyncGenerator[bytes]:
        """Decode the playing track a second time for the analysis; the queue is not touched."""
        pcm = AudioFormat(
            content_type=ContentType.PCM_S16LE,
            sample_rate=SAMPLE_RATE,
            bit_depth=16,
            channels=CHANNELS,
        )
        details = item.streamdetails
        if details is None or details.media_type == MediaType.PLUGIN_SOURCE:
            # a plugin source (such as a Connect receiver) can not be opened a second time;
            # the lights run on the cover colors alone
            return
        # a copy, so this read leaves the streamdetails the speaker is playing from alone
        details = copy.copy(details)
        async for chunk in self.mass.streams.audio.get_media_stream(
            streamdetails=details,
            pcm_format=pcm,
            seek_position=seek_s,
            source_wait_timeout=5.0,
        ):
            yield chunk

    def _cancel_beats(self) -> None:
        if self._beats_task is not None:
            self._beats_task.cancel()
            self._beats_task = None

    def _sync_palette(self) -> None:
        """Use the followed speaker's cover colors; they arrive a moment after the track starts."""
        player = self.mass.players.get_player(self._tap.player_id) if self._tap else None
        state = getattr(player, "state", None)
        media = getattr(state, "current_media", None) or getattr(player, "current_media", None)
        if media is None:
            return
        palette = getattr(media, "palette", None)
        if palette is None:
            # not attached to the player yet: work it out from the cover (cached by the server)
            url = getattr(media, "image_url", None)
            if url and url != self._palette_url:
                self._palette_url = url
                self.mass.create_task(self._fetch_palette(url))
            return
        self._apply_palette(palette)

    async def _fetch_palette(self, url: str) -> None:
        palette = await get_palette_for_url(self.mass, url)
        if palette is not None and url == self._palette_url:
            self._apply_palette(palette)

    def _apply_palette(self, palette: object) -> None:
        if palette == self._palette_seen:
            return
        self._palette_seen = palette
        self._engine.set_album_palette(
            {
                name: tuple(value)
                for name in (
                    "background_dark",
                    "background_light",
                    "primary",
                    "accent",
                    "on_dark",
                    "on_light",
                )
                if (value := getattr(palette, name, None)) is not None
            }
        )
        self.logger.debug("Cover colors applied for '%s'", self.target.name)

    def _on_follow_track(self, snap: Snapshot, origin_us: int) -> None:
        """Handle a new track (or a re-sync) being followed: set its colors and beat schedule."""
        self._cancel_beats()
        self._sync_palette()
        self._beats_task = self.mass.create_task(self._load_beats(snap.item, origin_us))

    async def _load_beats(self, item: QueueItem, origin_us: int) -> None:
        """Fetch the track's beat analysis (it may still be running) and schedule the beats."""
        details = item.streamdetails
        if details is None or not any(
            p.available and p.domain == "smart_fades"
            for p in self.mass.get_providers(ProviderType.AUDIO_ANALYSIS)
        ):
            return  # no beat source: the peaks drive the hits, as for a grouped light
        for _ in range(_BEAT_ATTEMPTS):
            analysis = await self.mass.streams.audio_analysis.get_audio_analysis(
                details.item_id,
                details.provider,
                media_type=details.media_type,
                priority=("smart_fades",),
            )
            if analysis is not None and analysis.beats is not None and len(analysis.beats) > 0:
                downbeats = {float(d) for d in (analysis.downbeats or [])}
                now_us = self.sendspin_server.clock.now_us()
                beats = [
                    (origin_us + int(float(b) * 1_000_000), float(b) in downbeats)
                    for b in analysis.beats
                ]
                self._engine.signals.clear_beats()
                self._engine.signals.push_beats([b for b in beats if b[0] >= now_us])
                return
            await asyncio.sleep(3.0)

    def _on_follow_active(self, active: bool) -> None:
        """Handle the followed speaker starting or stopping: bring the lights up or let go."""
        if active:
            self._on_stream_start()
        else:
            self._on_stream_end()

    def _on_external_stream_start(self, request: ExternalStreamStartRequest) -> None:
        """Handle playback dialing this client."""
        self.logger.debug(
            "Sendspin stream start request for '%s' (reason=%s)",
            self.target.name,
            getattr(request, "connection_reason", None),
        )

    def _on_stream_start(self) -> None:
        """Handle stream start — start streaming to the lights proactively."""
        # Cancel any pending stop from a previous stream end (track transition)
        if self._stop_debounce_task and not self._stop_debounce_task.done():
            self._stop_debounce_task.cancel()
            self._stop_debounce_task = None
        if not self._is_streaming and not self._starting:
            self._starting = True
            self.logger.info("Stream starting for '%s', connecting...", self.target.name)
            self._start_task = self.mass.create_task(self._start_streaming())

    def _on_stream_end(self) -> None:
        """Handle stream end — debounce to survive track transitions."""
        # Also act while a start is still in flight: the stream can end before
        # the target's start() completes, and that late start would otherwise leave
        # a stream that runs forever.
        starting = self._start_task is not None and not self._start_task.done()
        if self._is_streaming or starting:
            if self._stop_debounce_task and not self._stop_debounce_task.done():
                self._stop_debounce_task.cancel()
            self._stop_debounce_task = self.mass.create_task(self._debounced_stop())

    def _on_stream_clear(self) -> None:
        """Handle seek — queued features belong to pre-seek audio, drop them."""
        self._engine.reset()

    async def _debounced_stop(self) -> None:
        """Wait briefly before stopping — a new stream may start (track change)."""
        await asyncio.sleep(2.0)
        # Cancel a still-running start first (its finally closes the not-yet-adopted
        # target); if the start already completed, tear the live stream down.
        if self._start_task is not None and not self._start_task.done():
            self._start_task.cancel()
            with suppress(asyncio.CancelledError):
                await self._start_task
        if self._is_streaming:
            self.logger.info("Visualizer stream ended for '%s'", self.target.name)
            await self._stop_streaming()

    def _on_visualizer_frame(self, frame: ExtractedFrame) -> None:
        """Queue spectrum and onset-peak features for the renderer."""
        # Frames arrive ahead of the playhead (in-process delivery follows the audio push);
        # the engine queues them by timestamp and drains at render time. Gated so the
        # queues only fill while the lights are up or coming up: a lost stream or a parked
        # Zigbee target skips the render that drains them.
        if not (self.target.is_streaming or self._starting):
            return
        if frame.spectrum is not None:
            self._engine.signals.push_spectrum(frame.spectrum.tolist(), frame.timestamp_us)
        if frame.peak is not None:
            self._engine.signals.push_peak(frame.peak, frame.timestamp_us)

    def _on_beats(self, beats: list[BeatTiming]) -> None:
        """Append a beat schedule segment."""
        # Not gated on streaming: the schedule lands once per track and may arrive while
        # the lights are still starting; the renderer prunes past beats and track changes
        # replace the schedule.
        self._engine.signals.push_beats([(b.timestamp_us, b.is_downbeat) for b in beats])

    def _on_beats_clear(self) -> None:
        """Drop the beat schedule (a track change re-pushes a fresh one)."""
        self._engine.signals.clear_beats()

    def _on_color(self, payload: ServerStatePayload) -> None:
        """Forward color palette updates from the Sendspin server to the engine."""
        if payload.color is None:
            return
        update: dict[str, tuple[int, int, int] | None] = {}
        for name in (
            "background_dark",
            "background_light",
            "primary",
            "accent",
            "on_dark",
            "on_light",
        ):
            value = getattr(payload.color, name)
            if isinstance(value, UndefinedField):
                continue
            update[name] = value
        if update:
            self._engine.set_album_palette(update)

    # -- Render loop --

    def _start_render_loop(self) -> None:
        """Begin the fixed-rate render+send loop."""
        if self._render_handle is not None:
            return
        self._render_handle = self.mass.loop.call_later(_RENDER_PERIOD_S, self._render_tick)

    def _cancel_render_loop(self) -> None:
        """Cancel the fixed-rate render+send loop."""
        if self._render_handle is not None:
            self._render_handle.cancel()
            self._render_handle = None

    def _render_tick(self) -> None:
        """One render+send iteration, then reschedule while streaming."""
        self._render_handle = None
        if not self._is_streaming:
            return
        try:
            # Skip this tick when not ready (stream down) but keep the loop
            # alive so it recovers once the connection is back.
            if self.target.is_streaming:
                # Render slightly ahead of the playhead to compensate for the light lag.
                server_now = self.sendspin_server.clock.now_us() + self._latency_us
                self.target.send(self._engine.render(server_now))
        except Exception:
            # One bad tick must not kill the loop: log and reschedule below.
            self.logger.exception("Govee render tick failed for '%s'", self.target.name)
        finally:
            if self._is_streaming:
                self._render_handle = self.mass.loop.call_later(_RENDER_PERIOD_S, self._render_tick)


class GoveeBridgeManager:
    """Manages Govee Lights Sync bridges for all light targets."""

    def __init__(self, provider: GoveeLightsSyncProvider) -> None:
        """Initialize the bridge manager."""
        self.provider = provider
        self.mass = provider.mass
        self.logger = LOGGER.getChild("bridge_manager")
        self._bridges: dict[str, GoveeBridge] = {}

    @property
    def sendspin_server(self) -> SendspinServer | None:
        """Get the Sendspin server if available."""
        provider = cast("SendspinProvider | None", self.mass.get_provider("sendspin"))
        if provider is not None:
            return provider.server_api
        return None

    async def setup_bridges(self, targets: Sequence[LightTarget]) -> None:
        """Set up bridges for all light targets."""
        sendspin_server = self.sendspin_server
        if sendspin_server is None:
            self.logger.warning("Sendspin provider not available, cannot set up Govee bridges")
            return

        # Remove bridges for targets that no longer exist
        current_ids = {target.client_id for target in targets}
        for client_id in list(self._bridges.keys()):
            if client_id not in current_ids:
                bridge = self._bridges.pop(client_id)
                with suppress(Exception):
                    await bridge.stop()

        for target in targets:
            if target.client_id in self._bridges:
                continue
            if target.segments < 1:
                continue

            bridge = GoveeBridge(self.provider, target, sendspin_server)
            try:
                await bridge.start()
            except Exception:
                self.logger.warning(
                    "Failed to start bridge for '%s'", target.name, exc_info=True
                )
                with suppress(Exception):
                    await bridge.stop()
                continue

            self._bridges[target.client_id] = bridge
            self.logger.info("Bridge created for '%s'", target.name)

    def apply_settings(self, settings: Settings) -> None:
        """Apply new settings on all bridges."""
        for bridge in self._bridges.values():
            bridge.apply_settings(settings)

    async def stop_all(self) -> None:
        """Stop all bridges."""
        for bridge in list(self._bridges.values()):
            with suppress(Exception):
                await bridge.stop()
        self._bridges.clear()
