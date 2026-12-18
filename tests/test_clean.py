"""The clean loop state machine, with a fake device and a fake clock."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from custom_components.xiaomi_humidifier_p3.clean import CleanLoop, CleanTimings, StopReason
from custom_components.xiaomi_humidifier_p3.device import Mode, P3Device

from .fakes import FakeHumidifier

PULSE_SLEEP = [("power", True), ("mode", 1), ("power", False)]
PULSE_STRONG = [("power", True), ("mode", 2), ("power", False)]


class Harness:
    """A loop wired to a fake humidifier; ``sleep`` only moves the fake clock."""

    def __init__(self) -> None:
        self.fake = FakeHumidifier()
        self.device = P3Device(self.fake)
        self.time = 1000.0
        self.changes = 0
        self.stopped: list[StopReason] = []
        self.hold: asyncio.Event | None = None
        self.loop = CleanLoop(
            self.device,
            on_change=self._changed,
            on_stopped=self.stopped.append,
            timings=CleanTimings(),
            sleep=self._sleep,
            now=lambda: self.time,
        )

    def _changed(self) -> None:
        self.changes += 1

    async def _sleep(self, seconds: float) -> None:
        if self.hold is not None:
            await self.hold.wait()
        self.time += seconds
        await asyncio.sleep(0)

    async def pulse_done(self) -> None:
        """Wait for the running pulse."""
        task = self.loop._task
        if task is not None:
            await task
        await asyncio.sleep(0)

    async def tick(self, advance: float = 0) -> None:
        """Advance the clock and feed a fresh reading to the loop."""
        self.time += advance
        await self.loop.async_process(await self.device.async_get_state())

    async def started(self, mode: Mode = Mode.SLEEP) -> None:
        await self.loop.async_start(mode)
        await self.pulse_done()

    def take_writes(self) -> list[tuple[str, Any]]:
        writes, self.fake.writes = self.fake.writes, []
        return writes


async def test_start_pulses_at_once_and_drying_begins() -> None:
    h = Harness()
    await h.started(Mode.SLEEP)
    assert h.take_writes() == PULSE_SLEEP
    assert h.loop.active and not h.loop.pulsing
    assert h.loop.retries == 0
    assert h.fake.values["power"] is False
    assert h.fake.values["fan_dry_time"] == 30
    # 3 s before the mode, 6 s on.
    assert h.time == pytest.approx(1009.0)


async def test_strong_mode_pulses_in_strong() -> None:
    h = Harness()
    await h.started(Mode.STRONG)
    assert h.take_writes() == PULSE_STRONG


async def test_constant_mode_is_rejected() -> None:
    h = Harness()
    with pytest.raises(ValueError):
        await h.loop.async_start(Mode.CONSTANT)
    assert not h.loop.active


async def test_nothing_happens_while_drying_has_time_left() -> None:
    h = Harness()
    await h.started()
    h.take_writes()
    for minutes_left in (30, 21, 20, 15, 10):
        h.fake.values["fan_dry_time"] = minutes_left
        await h.tick(300)
        assert h.take_writes() == []
    assert h.loop.active


async def test_pulses_again_when_drying_is_about_to_end() -> None:
    h = Harness()
    await h.started()
    h.take_writes()
    h.fake.values["fan_dry_time"] = 9
    await h.tick(300)
    await h.pulse_done()
    assert h.take_writes() == PULSE_SLEEP
    assert h.loop.retries == 1
    # The pulse worked (30 minutes again), so the counter is cleared.
    await h.tick(300)
    assert h.loop.retries == 0
    assert h.take_writes() == []


async def test_low_reading_right_after_a_pulse_is_not_trusted() -> None:
    h = Harness()
    await h.started()
    h.take_writes()
    h.fake.values["fan_dry_time"] = 0
    await h.tick(60)
    await h.tick(60)
    assert h.take_writes() == []
    await h.tick(61)  # 181 s after the pulse
    await h.pulse_done()
    assert h.take_writes() == PULSE_SLEEP


async def test_gives_up_after_five_pulses_that_do_not_start_drying() -> None:
    h = Harness()
    h.fake.dry_after_off = 0
    await h.started()
    pulses = 1
    for _ in range(10):
        await h.tick(200)
        await h.pulse_done()
        if not h.loop.active:
            break
        pulses += 1
    assert pulses == 5
    assert h.stopped == [StopReason.GAVE_UP]
    assert not h.loop.active
    assert h.fake.values["power"] is False


async def test_low_water_stops_the_loop() -> None:
    h = Harness()
    await h.started()
    h.take_writes()
    h.fake.values["water_status"] = 1
    await h.tick(10)
    assert h.stopped == [StopReason.LOW_WATER]
    assert not h.loop.active
    assert h.take_writes() == []  # the device was already off


async def test_low_water_during_a_pulse_switches_the_device_off() -> None:
    h = Harness()
    h.hold = asyncio.Event()
    await h.loop.async_start(Mode.SLEEP)
    await asyncio.sleep(0)
    assert h.fake.values["power"] is True  # in the on phase, waiting
    h.fake.values["water_status"] = 1
    await h.tick()
    assert h.stopped == [StopReason.LOW_WATER]
    assert h.fake.values["power"] is False
    assert h.take_writes() == [("power", True), ("power", False)]
    assert not h.loop.pulsing


async def test_device_on_outside_a_pulse_is_a_takeover() -> None:
    h = Harness()
    await h.started()
    h.take_writes()
    h.fake.values["power"] = True  # somebody pressed the button
    await h.tick(30)
    assert h.stopped == [StopReason.MANUAL]
    assert not h.loop.active
    assert h.take_writes() == []  # the device is left alone
    assert h.fake.values["power"] is True


async def test_device_on_right_after_a_pulse_is_not_a_takeover() -> None:
    h = Harness()
    await h.started()
    h.fake.values["power"] = True  # a reading taken while the pulse was still on
    await h.tick(5)
    assert h.loop.active
    assert h.stopped == []


async def test_user_stop_is_silent_and_resets_the_counter() -> None:
    h = Harness()
    await h.started()
    h.loop.retries = 3
    changes = h.changes
    await h.loop.async_stop(StopReason.USER)
    assert not h.loop.active
    assert h.loop.retries == 0
    assert h.stopped == []
    assert h.changes == changes + 1
    await h.tick(1000)
    assert h.loop.snapshot()["active"] is False


async def test_user_stop_during_a_pulse_can_leave_the_device_to_the_caller() -> None:
    h = Harness()
    h.hold = asyncio.Event()
    await h.loop.async_start(Mode.SLEEP)
    await asyncio.sleep(0)
    await h.loop.async_stop(StopReason.USER, turn_off=False)
    assert h.take_writes() == [("power", True)]
    assert h.fake.values["power"] is True


async def test_changing_the_mode_pulses_again_and_keeps_the_counter() -> None:
    h = Harness()
    await h.started(Mode.SLEEP)
    h.take_writes()
    h.loop.retries = 2
    await h.started(Mode.STRONG)
    assert h.take_writes() == PULSE_STRONG
    assert h.loop.mode is Mode.STRONG
    assert h.loop.retries == 2


async def test_failed_step_still_switches_off() -> None:
    h = Harness()
    h.fake.fail_writes = {"mode"}
    await h.started()
    assert h.take_writes() == [("power", True), ("power", False)]
    assert h.loop.active
    assert h.stopped == []


async def test_unreachable_device_stops_the_loop() -> None:
    h = Harness()
    h.fake.fail_writes = {"power"}
    await h.started()
    assert h.stopped == [StopReason.UNREACHABLE]
    assert not h.loop.active
    # One switch-on and three switch-off attempts, none of them reached the device.
    power_calls = [params for method, params in h.fake.calls if method == "set_properties"]
    assert len(power_calls) == 4


async def test_snapshot_and_restore() -> None:
    h = Harness()
    await h.started(Mode.STRONG)
    h.loop.retries = 2
    snapshot = h.loop.snapshot()
    assert snapshot == {"active": True, "mode": 2, "retries": 2, "pulsing": False}

    other = Harness()
    other.loop.restore(snapshot)
    assert other.loop.active
    assert other.loop.mode is Mode.STRONG
    assert other.loop.retries == 2


@pytest.mark.parametrize(
    "data",
    [None, {}, {"active": False, "mode": 1}, {"active": True, "mode": 0}, {"active": True, "mode": 9}],
)
async def test_restore_ignores_unusable_data(data: dict[str, Any] | None) -> None:
    h = Harness()
    h.loop.restore(data)
    assert not h.loop.active


async def test_restart_in_the_middle_of_a_pulse_finishes_it() -> None:
    h = Harness()
    h.fake.values["power"] = True  # the pulse had switched it on when Home Assistant stopped
    h.loop.restore({"active": True, "mode": 1, "retries": 1, "pulsing": True})
    await h.tick()
    assert h.take_writes() == [("power", False)]
    assert h.loop.active
    assert h.stopped == []
    # From here on it is a normal settle period.
    h.fake.values["fan_dry_time"] = 0
    await h.tick(60)
    assert h.take_writes() == []


async def test_restart_between_pulses_continues() -> None:
    h = Harness()
    h.fake.values["fan_dry_time"] = 4
    h.loop.restore({"active": True, "mode": 1, "retries": 0, "pulsing": False})
    await h.tick()
    await h.pulse_done()
    assert h.take_writes() == PULSE_SLEEP
    assert h.loop.retries == 0


async def test_restart_with_the_device_on_is_a_takeover() -> None:
    h = Harness()
    h.fake.values["power"] = True
    h.loop.restore({"active": True, "mode": 1, "retries": 0, "pulsing": False})
    await h.tick()
    assert h.stopped == [StopReason.MANUAL]
    assert h.take_writes() == []


async def test_shutdown_finishes_the_pulse_and_keeps_the_loop() -> None:
    h = Harness()
    h.hold = asyncio.Event()
    await h.loop.async_start(Mode.SLEEP)
    await asyncio.sleep(0)
    await h.loop.async_shutdown()
    assert h.fake.values["power"] is False
    assert h.loop.snapshot() == {"active": True, "mode": 1, "retries": 0, "pulsing": False}


async def test_shutdown_that_cannot_switch_off_leaves_the_pulse_to_the_next_start() -> None:
    h = Harness()
    h.hold = asyncio.Event()
    await h.loop.async_start(Mode.SLEEP)
    await asyncio.sleep(0)
    h.fake.fail_writes = {"power"}
    await h.loop.async_shutdown()
    snapshot = h.loop.snapshot()
    assert snapshot["active"] is True
    assert snapshot["pulsing"] is True


async def test_inactive_loop_ignores_readings() -> None:
    h = Harness()
    h.fake.values.update(power=True, water_status=1)
    await h.tick()
    assert h.stopped == []
    assert h.fake.writes == []
