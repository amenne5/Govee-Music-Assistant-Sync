"""Light targets: one Govee light, driven over the LAN API."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Protocol

from .devices import MODELS, is_tested, mode_refresh_for, segments_for
from .lan import GoveeDevice, GoveeLanClient
from .testpattern import pattern

LOGGER = logging.getLogger(__name__)

RGB8 = tuple[int, int, int]

# The light drops out of segment streaming when left alone, so the mode is re-sent now and then.
# Models that blink on that message (see ``Model.mode_refresh_s``) get it only after frames stopped
# for this long.
_IDLE_RESEND_S = 3.0
_SETTLE_S = 0.25
# Any RGB color; sent to leave color temperature (white) mode, where segment frames do nothing.
_RGB_PRIME: RGB8 = (0, 0, 24)


class TargetUnavailableError(Exception):
    """The target can not stream now, and retrying right away will not change that."""


class LightTarget(Protocol):
    """Where a player streams its frames to."""

    client_id: str
    name: str
    product_name: str
    segments: int

    @property
    def is_streaming(self) -> bool:
        """Return True while frames reach the light."""

    async def start(self) -> None:
        """Take over the light."""

    def send(self, frame: list[RGB8]) -> None:
        """Queue one color per segment (8-bit); never raises."""

    async def aclose(self) -> None:
        """Give the light back the way it was; never raises and safe to call repeatedly."""


class GoveeLanTarget:
    """A single Govee light that is controlled over the LAN API."""

    def __init__(self, client: GoveeLanClient, device: GoveeDevice, segments: int = 0, name: str = "") -> None:
        """Initialize the target (no network I/O until :meth:`start`); ``segments`` 0 means automatic."""
        self._client = client
        self._device = device
        self._streaming = False
        # True from the first command we send until the light is given back; a start that is
        # cancelled half way still has to be undone, even though frames never flowed.
        self._taken = False
        # False while a restore is unfinished (it was cut short); the saved state is then kept,
        # because the light is still showing our colors rather than the user's.
        self._restore_done = True
        # start() and run_test() must not interleave, or one saves the other's colors as "before"
        self._lock = asyncio.Lock()
        self._previous: dict[str, Any] | None = None
        self._frame: list[RGB8] = []
        self._mode_sent = 0.0
        self._last_frame = 0.0
        self._mode_refresh_s = mode_refresh_for(device.sku)
        self.segments = segments_for(device.sku, segments)
        self.client_id = f"govee-{device.device_id.replace(':', '').lower() or device.ip}"
        self.name = f"{name} ({device.sku})" if name and device.sku else name or f"{device.sku or 'Govee'} ({device.ip})"
        self.product_name = device.sku or "Govee light"
        if self.segments == 1 and device.sku and device.sku not in MODELS:
            LOGGER.info(
                "%s is not a known model, so it is driven as one color. To light it segment by "
                "segment, set Segments for this light in the plugin settings.",
                device.sku,
            )
        elif device.sku and not is_tested(device.sku):
            LOGGER.info(
                "%s has not been fully tested with this plugin (%d segments). Please report how it goes.",
                device.sku,
                self.segments,
            )

    @property
    def device(self) -> GoveeDevice:
        """Return the light's identity."""
        return self._device

    @property
    def is_streaming(self) -> bool:
        """Return True while the light is being driven."""
        return self._streaming

    async def start(self) -> None:
        """Remember the light's state so it can be restored, then take it over."""
        async with self._lock:
            if self._taken:
                return
            await self._remember()
            await self._begin()

    def send(self, frame: list[RGB8]) -> None:
        """Send one color per segment (a single light takes the first)."""
        if not self._streaming:
            return
        self._frame = frame
        self._push(frame)

    async def aclose(self) -> None:
        """Stop driving the light and put it back as it was, when that is known."""
        if not self._taken:
            return
        self._taken = self._streaming = False
        await self._end()

    async def run_test(self, step: float = 1.0) -> bool:
        """Show the test pattern, then restore the light. Returns False when the light was busy."""
        if self._taken:
            return False
        async with self._lock:
            if self._taken:
                return False
            await self._remember()
            try:
                await self._begin()
                for seconds, frame in pattern(self.segments):
                    self._push(frame)
                    await asyncio.sleep(seconds * step)
            finally:
                self._taken = self._streaming = False
                await self._end()
        return True

    # -- internals --

    async def _remember(self) -> None:
        """Save the light's current state for the restore."""
        if not self._restore_done and self._previous is not None:
            return  # the last restore was cut short: keep the state from before that
        status = None
        for _ in range(3):
            status = await self._client.query_status(self._device.ip)
            if status is not None:
                break
        if status is None:
            LOGGER.warning(
                "%s did not report its state (is another app taking its LAN replies?); "
                "it will not be restored when the music stops",
                self.name,
            )
        self._previous = status

    async def _begin(self) -> None:
        self._taken = True
        self._restore_done = False
        # The light handles these one at a time and drops or reorders commands that arrive
        # together, so space them out; segment mode last, or a later command can end it.
        self._client.turn(self._device.ip, True)
        await asyncio.sleep(_SETTLE_S)
        # full brightness; the effects apply the user's brightness setting in the colors
        self._client.set_brightness(self._device.ip, 100)
        await asyncio.sleep(_SETTLE_S)
        if self.segments > 1:
            self._client.set_color(self._device.ip, *_RGB_PRIME)
            await asyncio.sleep(_SETTLE_S)
            self._enter_segment_mode()
            await asyncio.sleep(_SETTLE_S)
        self._streaming = True

    async def _end(self) -> None:
        """Leave segment mode, then put the light back as it was (on or off, color, brightness)."""
        ip = self._device.ip
        try:
            if self.segments > 1:
                self._client.set_segment_mode(ip, False)
                await asyncio.sleep(_SETTLE_S)
            if self._previous is not None:
                # one at a time: the light drops commands that arrive together
                for payload in self._client.restore_messages(self._previous):
                    self._client.send(ip, payload)
                    await asyncio.sleep(_SETTLE_S)
        except Exception:
            LOGGER.exception("Could not restore %s", self.name)
        self._restore_done = True

    def _push(self, frame: list[RGB8]) -> None:
        if self.segments == 1:
            self._client.set_color(self._device.ip, *(frame[0] if frame else (0, 0, 0)))
            return
        now = time.monotonic()
        if self._mode_refresh_s > 0:
            due = now - self._mode_sent > self._mode_refresh_s
        else:
            due = now - self._last_frame > _IDLE_RESEND_S
        if due:
            self._enter_segment_mode()
        self._last_frame = now
        self._client.set_segments(self._device.ip, frame)

    def _enter_segment_mode(self) -> None:
        self._client.set_segment_mode(self._device.ip, True)
        self._mode_sent = self._last_frame = time.monotonic()
