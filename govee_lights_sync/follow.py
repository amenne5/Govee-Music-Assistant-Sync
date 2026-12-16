"""
Follow a speaker without joining its group.

Joining a Music Assistant group makes the speaker play one shared stream, which skips the
speaker's own DSP. So the lights stay out of the group: this reads where the chosen speaker is in
its queue, decodes that same track on its own, and runs the analysis on that copy. The queue is
only read, never changed. The analysis frames are stamped on the server clock so the effects line
up with the music the same way they do for a grouped light.

Nothing here imports Music Assistant: the bridge hands in how to read the speaker and open audio.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Any, Final

LOGGER = logging.getLogger(__name__)

POLL_S: Final = 0.25
# how far ahead of the music the analysis may run; the effects drain features by timestamp
AHEAD_US: Final = 1_500_000
# the decode is restarted when the speaker is this far from where the decode thinks it is
DRIFT_S: Final = 1.0
SAMPLE_RATE: Final = 44100
CHANNELS: Final = 2
BYTES_PER_SECOND: Final = SAMPLE_RATE * CHANNELS * 2  # 16-bit samples


@dataclass(frozen=True, slots=True)
class Snapshot:
    """Where the followed speaker is right now."""

    key: str  # identifies the track (queue item), so a change restarts the decode
    position_s: float  # seconds into the track, advanced to the moment of the read
    item: Any  # whatever ``open_pcm`` needs to open the track


class FollowTap:
    """Turns one speaker's playback into analysis frames for the effects."""

    def __init__(
        self,
        *,
        read: Callable[[str], Snapshot | None],
        open_pcm: Callable[[Any, int], AsyncIterator[bytes]],
        now_us: Callable[[], int],
        make_extractor: Callable[[], Any],
        on_frame: Callable[[Any], None],
        on_active: Callable[[bool], None],
        on_reset: Callable[[], None],
        on_track: Callable[[Snapshot, int], None] | None = None,
    ) -> None:
        """Wire the tap; call :meth:`set_player` to start it."""
        self._read = read
        self._open_pcm = open_pcm
        self._now_us = now_us
        self._make_extractor = make_extractor
        self._on_frame = on_frame
        self._on_active = on_active
        self._on_reset = on_reset
        self._on_track = on_track
        self._player_id = ""
        self._task: asyncio.Task[None] | None = None
        self._decode: asyncio.Task[None] | None = None
        self._decode_key: str | None = None
        self._failed_key: str | None = None  # the track whose audio could not be read
        self._failures = 0
        self._decode_start_s = 0.0
        self._decode_started_us = 0
        self._active = False

    @property
    def player_id(self) -> str:
        """Return the followed speaker's id; empty when not following."""
        return self._player_id

    def set_player(self, player_id: str) -> None:
        """Follow another speaker (empty to stop). Safe to call while following."""
        if player_id == self._player_id and (self._task is not None) == bool(player_id):
            return
        self._player_id = player_id
        self._cancel_decode()
        self._set_active(False)
        if self._task is not None:
            self._task.cancel()
            self._task = None
        if player_id:
            self._task = asyncio.get_running_loop().create_task(self._run())

    async def stop(self) -> None:
        """Stop following and wait for the tasks to end."""
        tasks = [t for t in (self._task, self._decode) if t is not None]
        self._player_id = ""
        self._task = self._decode = None
        for task in tasks:
            task.cancel()
        for task in tasks:
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self._set_active(False)

    # -- internals --

    def _set_active(self, active: bool) -> None:
        if active != self._active:
            self._active = active
            self._on_active(active)

    def _cancel_decode(self) -> None:
        if self._decode is not None:
            self._decode.cancel()
            self._decode = None
        self._decode_key = None

    async def _run(self) -> None:
        while True:
            try:
                self._poll()
            except asyncio.CancelledError:
                raise
            except Exception:
                LOGGER.exception("Following %s failed; will retry", self._player_id)
            await asyncio.sleep(POLL_S)

    def _poll(self) -> None:
        snap = self._read(self._player_id)
        if snap is None:  # not playing
            self._cancel_decode()
            self._set_active(False)
            return
        self._set_active(True)
        # a decode that reached the end of the track is left alone while the speaker plays on
        alive = self._decode is not None and (
            not self._decode.done() or (not self._decode.cancelled() and self._decode_key is not None)
        )
        if alive and snap.key == self._decode_key:
            # where the decode expects the speaker to be, by the wall clock
            expected = self._decode_start_s + (self._now_us() - self._decode_started_us) / 1e6
            if abs(expected - snap.position_s) < DRIFT_S:
                return
        self._cancel_decode()
        self._on_reset()
        self._decode_key = snap.key
        self._decode_start_s = float(int(snap.position_s))
        # the decode starts at a whole second, so the time stamps are aligned to that
        self._decode_started_us = self._now_us() - int((snap.position_s - self._decode_start_s) * 1e6)
        if self._on_track is not None:
            # the server-clock time of the track's start, for anything keyed to the track's timeline
            self._on_track(snap, self._decode_started_us - int(self._decode_start_s * 1e6))
        self._decode = asyncio.get_running_loop().create_task(self._feed(snap))

    async def _feed(self, snap: Snapshot) -> None:
        start_s = int(self._decode_start_s)
        origin_us = self._decode_started_us
        extractor = self._make_extractor()
        sent = 0  # bytes of audio handed to the analysis
        try:
            stream = self._open_pcm(snap.item, start_s)
            async for chunk in stream:
                media_us = sent * 1_000_000 // BYTES_PER_SECOND
                ts_us = origin_us + media_us
                # do not run far ahead of the music: sleep until it is within reach
                wait = (ts_us - AHEAD_US - self._now_us()) / 1e6
                if wait > 0:
                    await asyncio.sleep(wait)
                # the FFT is CPU work: keep it off the server's event loop (one chunk at a time,
                # so the extractor is never used by two threads at once)
                frames = await asyncio.to_thread(extractor.process_chunk, chunk, ts_us)
                for frame in frames:
                    self._on_frame(frame)
                sent += len(chunk)
        except asyncio.CancelledError:
            raise
        except Exception as err:  # noqa: BLE001 - provider code; the lights just stay dark
            # warn once per track, then retry quietly and less often
            self._failures = self._failures + 1 if self._failed_key == snap.key else 1
            self._failed_key = snap.key
            log = LOGGER.warning if self._failures == 1 else LOGGER.debug
            log("Cannot read the audio of the followed speaker: %s", err)
            await asyncio.sleep(min(2.0 * 2 ** (self._failures - 1), 30.0))
            self._decode_key = None
