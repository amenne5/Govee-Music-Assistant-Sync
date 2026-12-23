"""Tests for the Govee light target against a fake UDP device."""

from __future__ import annotations

import asyncio
import base64

import pytest

from govee_lights_sync import lan, targets
from govee_lights_sync.devices import mode_refresh_for, segments_for
from govee_lights_sync.targets import GoveeLanTarget


def _frame(message: dict) -> bytes:
    return base64.b64decode(message["data"]["pt"])


async def test_single_color_target_streams_and_restores(setup) -> None:
    """Single color target streams and restores."""
    client, device = setup
    target = GoveeLanTarget(client, lan.GoveeDevice("127.0.0.1", "AA:BB:CC", "H6000"))
    assert target.client_id == "govee-aabbcc"
    assert target.segments == 1

    target.send([(1, 2, 3)])  # ignored before start
    await target.start()
    target.send([(10, 20, 30)])
    await asyncio.sleep(0.15)
    cmds = [m["cmd"] for m in device.received]
    assert cmds[:3] == ["devStatus", "turn", "brightness"]
    sent = [m["data"]["color"] for m in device.received if m["cmd"] == "colorwc"]
    assert sent[0] == {"r": 10, "g": 20, "b": 30}

    await target.aclose()
    await target.aclose()  # safe to repeat
    assert not target.is_streaming


def test_segments_setting_drives_an_unknown_model_by_segment() -> None:
    """A model that is not in the table is driven by segment once its count is set."""
    client = None  # nothing is sent while a target is only being created
    unknown = GoveeLanTarget(client, lan.GoveeDevice("127.0.0.1", "AA:BB:CC", "H9999"))
    assert unknown.segments == 1
    set_by_owner = GoveeLanTarget(client, lan.GoveeDevice("127.0.0.1", "AA:BB:CC", "H9999"), 12)
    assert set_by_owner.segments == 12
    named = GoveeLanTarget(client, lan.GoveeDevice("127.0.0.1", "AA:BB:CC", "H9999"), 0, "Floor lamp")
    assert named.name == "Floor lamp (H9999)"
    assert unknown.name == "H9999 (127.0.0.1)"


async def test_segmented_target(setup) -> None:
    """Segmented target."""
    client, device = setup
    target = GoveeLanTarget(client, lan.GoveeDevice("127.0.0.1", "AA:BB:CC", "H61C5"))
    assert target.segments == 15

    await target.start()
    await asyncio.sleep(0.1)
    target.send([(i, 0, 0) for i in range(15)])
    await asyncio.sleep(0.15)
    await target.aclose()
    await asyncio.sleep(0.1)

    cmds = [m["cmd"] for m in device.received]
    assert cmds.index("colorwc") < cmds.index("razer")  # color mode first, or frames are ignored
    frames = [_frame(m) for m in device.received if m["cmd"] == "razer"]
    assert [f[3] for f in frames] == [0xB1, 0xB0, 0xB1]  # enter, one frame, leave
    assert frames[1][5] == 15
    assert list(frames[1][6:-1:3]) == list(range(15))
    assert frames[2][4] == 0


async def test_test_lights_pattern_shows_and_restores(setup) -> None:
    """Test lights pattern shows and restores."""
    client, device = setup
    target = GoveeLanTarget(client, lan.GoveeDevice("127.0.0.1", "AA:BB:CC", "H61C5"))
    client.set_min_interval(0.0)
    await target.run_test(step=0.02)
    await asyncio.sleep(0.2)
    assert not target.is_streaming
    frames = [_frame(m) for m in device.received if m["cmd"] == "razer"]
    assert frames[0][3] == 0xB1
    assert frames[0][4] == 1  # entered segment mode
    assert frames[-1][3] == 0xB1
    assert frames[-1][4] == 0  # and left it
    assert sum(1 for f in frames if f[3] == 0xB0) > 15  # the dot walked along the strip


async def test_test_lights_skips_a_streaming_light(setup) -> None:
    """Test lights skips a streaming light."""
    client, device = setup
    target = GoveeLanTarget(client, lan.GoveeDevice("127.0.0.1", "AA:BB:CC", "H6000"))
    await target.start()
    before = len(device.received)
    await target.run_test(step=0.0)
    assert len(device.received) == before
    await target.aclose()


async def test_light_goes_back_to_what_it_was_doing(setup) -> None:
    """Light goes back to what it was doing."""
    client, device = setup
    target = GoveeLanTarget(client, lan.GoveeDevice("127.0.0.1", "AA:BB:CC", "H6000"))
    await target.start()  # the fake device reports: on, brightness 50
    target._previous = {
        "onOff": 0,
        "brightness": 30,
        "color": {"r": 9, "g": 8, "b": 7},
        "colorTemInKelvin": 0,
    }
    device.received.clear()
    await target.aclose()
    assert [m["cmd"] for m in device.received] == ["colorwc", "brightness", "turn"]
    assert device.received[0]["data"]["color"] == {"r": 9, "g": 8, "b": 7}
    assert device.received[-1]["data"]["value"] == 0  # it was off before the music


async def test_a_start_cut_short_still_gives_the_light_back(setup) -> None:
    """A start cut short still gives the light back."""
    client, device = setup
    target = GoveeLanTarget(client, lan.GoveeDevice("127.0.0.1", "AA:BB:CC", "H61C5"))
    task = asyncio.create_task(target.start())
    await asyncio.sleep(0.4)  # part way through taking the light over
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    device.received.clear()
    await target.aclose()
    cmds = [m["cmd"] for m in device.received]
    assert "razer" in cmds
    assert "brightness" in cmds  # left segment mode and restored


async def test_an_unfinished_restore_keeps_the_saved_state(setup) -> None:
    """An unfinished restore keeps the saved state."""
    client, _ = setup
    target = GoveeLanTarget(client, lan.GoveeDevice("127.0.0.1", "AA:BB:CC", "H6000"))
    await target.start()
    saved = {"onOff": 0, "brightness": 30}
    target._previous = saved
    closing = asyncio.create_task(target.aclose())
    await asyncio.sleep(0.05)
    closing.cancel()  # music came back during the restore
    await asyncio.gather(closing, return_exceptions=True)
    await target.start()
    assert target._previous is saved
    await target.aclose()


async def test_music_waits_for_the_test_pattern(setup) -> None:
    """Music waits for the test pattern."""
    client, _ = setup
    target = GoveeLanTarget(client, lan.GoveeDevice("127.0.0.1", "AA:BB:CC", "H6000"))
    test = asyncio.create_task(target.run_test(step=0.02))
    await asyncio.sleep(0.05)
    await target.start()  # waits until the test has restored the light
    assert test.done()
    assert target.is_streaming
    await target.aclose()


def test_restore_ignores_a_bad_brightness() -> None:
    """Restore ignores a bad brightness."""
    messages = lan.GoveeLanClient.restore_messages({"brightness": None, "onOff": 1})
    assert messages == []


def test_h60b0_is_known_with_nine_segments() -> None:
    """The floor lamp has 8 ring segments and 1 ripple segment, and is not sent the mode message mid-stream."""
    assert segments_for("H60B0") == 9
    assert mode_refresh_for("H60B0") == 0
    assert mode_refresh_for("H61C5") == 10  # unchanged for the strip
    assert mode_refresh_for("H9999") == 10  # and for models that are not in the table


async def test_a_lamp_that_blinks_gets_the_mode_only_after_a_pause(setup, monkeypatch: pytest.MonkeyPatch) -> None:
    """Segment mode is not re-sent while frames flow, only when they resume after a gap."""
    monkeypatch.setattr(targets, "_IDLE_RESEND_S", 0.3)
    client, device = setup
    target = GoveeLanTarget(client, lan.GoveeDevice("127.0.0.1", "AA:BB:CC", "H60B0"))
    assert target.segments == 9

    await target.start()
    for _ in range(12):  # frames every 0.05 s for longer than the gap
        target.send([(i, 0, 0) for i in range(9)])
        await asyncio.sleep(0.05)
    steps = [_frame(m)[3] for m in device.received if m["cmd"] == "razer"]
    assert steps.count(0xB1) == 1  # only the one from taking the light over

    await asyncio.sleep(0.5)  # frames stop for a moment, then come back
    target.send([(1, 1, 1)] * 9)
    await asyncio.sleep(0.15)
    steps = [_frame(m)[3] for m in device.received if m["cmd"] == "razer"]
    assert steps.count(0xB1) == 2
    assert steps[-1] == 0xB0
    await target.aclose()
