"""The follow tap: reads a speaker, decodes its track on its own, and stamps frames on the clock."""

from __future__ import annotations

import asyncio

from govee_lights_sync import config as conf
from govee_lights_sync.follow import BYTES_PER_SECOND, FollowTap, Snapshot


class _Extractor:
    def process_chunk(self, pcm: bytes, ts: int) -> list[tuple[int, int]]:
        return [(ts, len(pcm))]


def _tap(state: dict, frames: list, active: list, opened: list, clock: list[int]) -> FollowTap:
    async def open_pcm(item, seek):
        opened.append((item, seek))
        for _ in range(3):
            yield b"\0" * BYTES_PER_SECOND

    return FollowTap(
        read=lambda _pid: state.get("snap"),
        open_pcm=open_pcm,
        now_us=lambda: clock[0],
        make_extractor=_Extractor,
        on_frame=frames.append,
        on_active=active.append,
        on_reset=lambda: None,
    )


def test_follow_decodes_from_the_speakers_position_and_stamps_on_the_clock() -> None:
    """Follow decodes from the speakers position and stamps on the clock."""
    async def run() -> None:
        frames: list = []
        active: list = []
        opened: list = []
        clock = [10_000_000]
        state = {"snap": Snapshot("q/1", 12.5, "item")}
        tap = _tap(state, frames, active, opened, clock)
        tap.set_player("speaker")
        await asyncio.sleep(0.4)
        await tap.stop()
        assert active[0] is True
        assert active[-1] is False
        assert opened == [("item", 12)]
        # the decode started at 12 s, 0.5 s before the speaker's position
        assert frames[0][0] == 10_000_000 - 500_000
        assert [f[0] - frames[0][0] for f in frames] == [0, 1_000_000, 2_000_000]

    asyncio.run(run())


def test_follow_goes_dark_when_the_speaker_stops_and_is_idle_without_a_player() -> None:
    """Follow goes dark when the speaker stops and is idle without a player."""
    async def run() -> None:
        active: list = []
        state: dict = {"snap": Snapshot("q/1", 0.0, "item")}
        tap = _tap(state, [], active, [], [0])
        tap.set_player("speaker")
        await asyncio.sleep(0.1)
        state["snap"] = None
        await asyncio.sleep(0.4)
        assert active == [True, False]
        tap.set_player("")
        await tap.stop()

    asyncio.run(run())


def test_follow_player_setting() -> None:
    """Follow player setting."""
    assert conf.read(lambda _k: None).follow_player == ""
    assert conf.read({conf.CONF_FOLLOW_PLAYER: " sonos_1 "}.get).follow_player == "sonos_1"
    assert conf.CONF_FOLLOW_PLAYER in conf.LIVE_KEYS
