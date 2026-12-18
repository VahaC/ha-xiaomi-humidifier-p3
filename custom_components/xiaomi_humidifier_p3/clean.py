"""The clean loop: keeps the humidifier in its filter-drying phase.

The device has no command for this. After a switch-off it runs the fan for a while to
dry the filter (``fan-dry-time`` counts the minutes down). The loop restarts that phase
whenever it is about to end, with a short pulse: switch on, select the mode, switch off.
The mode of the pulse (Sleep or Strong) sets the fan speed of the drying phase.

The rules, checked on every reading of the device:

- low water stops the loop;
- the device being on outside a pulse means somebody took over, so the loop stops and
  leaves the device alone;
- after a pulse the loop waits ``settle`` seconds, then pulses again when less than
  ``restart_below`` minutes of drying are left;
- ``max_retries`` pulses in a row that do not start the drying phase stop the loop.

No Home Assistant imports; the coordinator supplies the device and the callbacks.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Coroutine
import contextlib
from dataclasses import dataclass
from enum import StrEnum
import logging
import time
from typing import Any, Protocol

from .device import Mode, P3State
from .miio import MiioError

_LOGGER = logging.getLogger(__name__)


class StopReason(StrEnum):
    """Why the loop ended."""

    USER = "user"
    MANUAL = "manual"
    LOW_WATER = "low_water"
    GAVE_UP = "gave_up"
    UNREACHABLE = "unreachable"


@dataclass(frozen=True, slots=True)
class CleanTimings:
    """Timing of the loop. The defaults are the values proven on a real device."""

    mode_delay: float = 3.0
    """Seconds between switching on and selecting the mode."""
    on_time: float = 6.0
    """Seconds the device stays on after the mode is selected."""
    settle: float = 180.0
    """Seconds after a pulse before the remaining drying time is trusted."""
    takeover_grace: float = 20.0
    """Seconds after a pulse during which "the device is on" is not a takeover."""
    off_retry_delay: float = 5.0
    """Seconds between attempts to switch off after a failed pulse."""
    restart_below: int = 10
    """Pulse again when fewer minutes of drying are left."""
    healthy_above: int = 20
    """More minutes than this prove that the last pulse worked."""
    max_retries: int = 4
    """Failed pulses in a row, after the first one, before the loop gives up."""
    off_attempts: int = 3


class CleanDevice(Protocol):
    """What the loop needs from the device."""

    async def async_set(self, name: str, value: Any) -> None:
        """Write one property."""


class CleanLoop:
    """State machine of the clean loop for one device."""

    def __init__(
        self,
        device: CleanDevice,
        *,
        on_change: Callable[[], None],
        on_stopped: Callable[[StopReason], None],
        create_task: Callable[[Coroutine[Any, Any, None]], asyncio.Task[None]] | None = None,
        timings: CleanTimings | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        now: Callable[[], float] = time.monotonic,
    ) -> None:
        """Initialize. ``on_change`` is called whenever :meth:`snapshot` would differ."""
        self._device = device
        self._on_change = on_change
        self._on_stopped = on_stopped
        self._create_task = create_task or asyncio.create_task
        self.timings = timings or CleanTimings()
        self._sleep = sleep
        self._now = now

        self.active = False
        self.mode: Mode = Mode.SLEEP
        self.retries = 0
        self.pulsing = False
        self._interrupted = False
        self._device_on = False
        self._pulse_end: float | None = None
        self._task: asyncio.Task[None] | None = None

    # ------------------------------------------------------------ persistence

    def snapshot(self) -> dict[str, Any]:
        """State to keep across a restart."""
        return {
            "active": self.active,
            "mode": int(self.mode),
            "retries": self.retries,
            "pulsing": self.pulsing,
        }

    def restore(self, data: dict[str, Any] | None) -> None:
        """Load a snapshot. A pulse that was cut short is finished on the next reading."""
        if not data or not data.get("active"):
            return
        try:
            self.mode = Mode(int(data.get("mode", Mode.SLEEP)))
        except ValueError:
            return
        if self.mode is Mode.CONSTANT:
            return
        self.active = True
        self.retries = int(data.get("retries", 0))
        self._interrupted = bool(data.get("pulsing"))

    # ---------------------------------------------------------------- control

    async def async_start(self, mode: Mode) -> None:
        """Start the loop, or change the mode of a running one. Pulses at once."""
        if mode is Mode.CONSTANT:
            raise ValueError("the clean loop runs in Sleep or Strong mode")
        if not self.active:
            self.retries = 0
        self.active = True
        self.mode = mode
        self._interrupted = False
        await self._cancel_pulse(turn_off=False)
        self._start_pulse()

    async def async_stop(self, reason: StopReason, *, turn_off: bool = True) -> None:
        """Stop the loop.

        ``turn_off`` switches the device off when a pulse had it on; pass ``False`` when
        the caller sends its own command right after.
        """
        if not self.active:
            return
        self.active = False
        self.retries = 0
        self._interrupted = False
        await self._cancel_pulse(turn_off=turn_off)
        self._on_change()
        if reason is not StopReason.USER:
            _LOGGER.info("Clean loop stopped: %s", reason.value)
            self._on_stopped(reason)

    async def async_shutdown(self) -> None:
        """Cancel a running pulse and keep the loop itself (unload, reload).

        A pulse that had the device on is finished by switching it off. If that fails,
        the snapshot still says "pulsing" and the next start finishes it.
        """
        task, self._task = self._task, None
        if task is not None and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        if not self.pulsing:
            return
        if self._device_on:
            try:
                await self._device.async_set("power", False)
            except MiioError:
                return
        self._device_on = False
        self.pulsing = False

    async def async_process(self, state: P3State) -> None:
        """Apply the rules to a fresh reading of the device."""
        if not self.active:
            return
        if state.water_low:
            await self.async_stop(StopReason.LOW_WATER)
            return
        if self.pulsing:
            return

        if self._interrupted:
            # A pulse was cut short by a restart: finish it.
            self._interrupted = False
            if state.power:
                try:
                    await self._device.async_set("power", False)
                except MiioError:
                    self._interrupted = True
                    return
            self._pulse_end = self._now()
            self._on_change()
            return

        since_pulse = None if self._pulse_end is None else self._now() - self._pulse_end
        if state.power:
            if since_pulse is None or since_pulse >= self.timings.takeover_grace:
                await self.async_stop(StopReason.MANUAL, turn_off=False)
            return
        if since_pulse is not None and since_pulse < self.timings.settle:
            return

        left = state.fan_dry_time or 0
        if left > self.timings.healthy_above:
            if self.retries:
                self.retries = 0
                self._on_change()
        elif left < self.timings.restart_below:
            if self.retries >= self.timings.max_retries:
                await self.async_stop(StopReason.GAVE_UP)
                return
            if self._pulse_end is not None:
                self.retries += 1
            self._start_pulse()

    # ------------------------------------------------------------------ pulse

    def _start_pulse(self) -> None:
        self.pulsing = True
        self._device_on = False
        self._on_change()
        self._task = self._create_task(self._pulse())

    async def _cancel_pulse(self, *, turn_off: bool) -> None:
        task, self._task = self._task, None
        if task is not None and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        was_on = self._device_on
        self.pulsing = False
        self._device_on = False
        if turn_off and was_on:
            try:
                await self._device.async_set("power", False)
            except MiioError:
                _LOGGER.warning("Could not switch the humidifier off after stopping the clean loop")

    async def _pulse(self) -> None:
        timings = self.timings
        unreachable = False
        try:
            await self._device.async_set("power", True)
            self._device_on = True
            await self._sleep(timings.mode_delay)
            await self._device.async_set("mode", int(self.mode))
            await self._sleep(timings.on_time)
        except MiioError as err:
            _LOGGER.debug("Clean pulse failed: %s", err)
        # Always try to switch off, also after a failed step: the device may be on.
        for attempt in range(timings.off_attempts):
            try:
                await self._device.async_set("power", False)
                self._device_on = False
                break
            except MiioError as err:
                _LOGGER.debug("Switch-off after the pulse failed: %s", err)
                if attempt + 1 < timings.off_attempts:
                    await self._sleep(timings.off_retry_delay)
        else:
            unreachable = True
        self._task = None
        self.pulsing = False
        self._pulse_end = self._now()
        self._on_change()
        if unreachable:
            await self.async_stop(StopReason.UNREACHABLE, turn_off=False)
