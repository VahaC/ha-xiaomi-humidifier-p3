"""Polls the humidifier, runs the clean loop and sends commands."""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.components import persistent_notification
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .clean import CleanLoop, StopReason
from .const import (
    CLEAN_MODES,
    DOMAIN,
    EVENT_CLEAN_STOPPED,
    MAX_MISSED_UPDATES,
    MODE_CLEAN_SLEEP,
    MODE_CLEAN_STRONG,
    NATIVE_MODES,
    SCAN_INTERVAL,
    STORAGE_VERSION,
)
from .device import Mode, P3Device, P3Info, P3State
from .miio import MiioError

if TYPE_CHECKING:
    from . import P3ConfigEntry

_LOGGER = logging.getLogger(__name__)

_NOTIFICATIONS: dict[StopReason, str] = {
    StopReason.LOW_WATER: "Clean loop stopped: low water. Refill the tank to continue.",
    StopReason.GAVE_UP: (
        "Clean loop stopped: the filter drying phase would not restart. Most likely the"
        " water tank is empty or the humidifier reports a fault."
    ),
    StopReason.UNREACHABLE: (
        "Clean loop stopped: the humidifier did not answer the switch-off command. It may still be on."
    ),
}

_NATIVE_MODE_NAMES: dict[int, str] = {int(mode): name for name, mode in NATIVE_MODES.items()}


def storage_key(entry_id: str) -> str:
    """Key of the stored clean loop state of one config entry."""
    return f"{DOMAIN}.{entry_id}"


class P3Coordinator(DataUpdateCoordinator[P3State]):
    """One humidifier."""

    config_entry: P3ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: P3ConfigEntry, device: P3Device, info: P3Info) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title}",
            update_interval=SCAN_INTERVAL,
        )
        self.device = device
        self.info = info
        self._missed = 0
        self._processing = False
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, storage_key(entry.entry_id))
        self.clean = CleanLoop(
            device,
            on_change=self._clean_changed,
            on_stopped=self._clean_stopped,
            create_task=self._create_task,
        )

    @property
    def notification_id(self) -> str:
        """Id of the notification about a stopped clean loop."""
        return f"{DOMAIN}_{self.config_entry.entry_id}_clean"

    async def async_load(self) -> None:
        """Restore the clean loop state saved before the restart."""
        self.clean.restore(await self._store.async_load())

    async def async_stop(self) -> None:
        """Stop the tasks, keep the stored state and close the connection."""
        await self.clean.async_shutdown()
        await self._store.async_save(self.clean.snapshot())
        await self.device.async_close()

    # ------------------------------------------------------------- clean loop

    def _create_task(self, coro: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
        return self.config_entry.async_create_background_task(self.hass, coro, f"{DOMAIN} clean pulse")

    def _clean_changed(self) -> None:
        self._store.async_delay_save(self.clean.snapshot, 1)
        self.async_update_listeners()
        if not self._processing:
            # A pulse started or ended: read the device again soon.
            self.hass.async_create_task(self.async_request_refresh(), eager_start=False)

    def _clean_stopped(self, reason: StopReason) -> None:
        entry = self.config_entry
        # One config entry is one device. (async_get_device is deprecated since 2026.10.)
        devices = dr.async_entries_for_config_entry(dr.async_get(self.hass), entry.entry_id)
        self.hass.bus.async_fire(
            EVENT_CLEAN_STOPPED,
            {
                "entry_id": entry.entry_id,
                "device_id": devices[0].id if devices else None,
                "reason": reason.value,
            },
        )
        if (message := _NOTIFICATIONS.get(reason)) is not None:
            persistent_notification.async_create(
                self.hass, message, title=entry.title, notification_id=self.notification_id
            )

    @property
    def mode(self) -> str | None:
        """Current mode as Home Assistant sees it."""
        if self.clean.active:
            return MODE_CLEAN_STRONG if self.clean.mode is Mode.STRONG else MODE_CLEAN_SLEEP
        if self.data is None:
            return None
        return _NATIVE_MODE_NAMES.get(self.data.mode)

    # ---------------------------------------------------------------- polling

    async def _async_update_data(self) -> P3State:
        try:
            state = await self.device.async_get_state()
        except MiioError as err:
            self._missed += 1
            if self.data is not None and self._missed <= MAX_MISSED_UPDATES:
                _LOGGER.debug("Missed reading %s of %s: %s", self._missed, MAX_MISSED_UPDATES, err)
                return self.data
            raise UpdateFailed(str(err)) from err
        self._missed = 0
        self._processing = True
        try:
            await self.clean.async_process(state)
        finally:
            self._processing = False
        return state

    # --------------------------------------------------------------- commands

    async def async_set(self, name: str, value: Any) -> None:
        """Write one property and show the new value at once."""
        try:
            await self.device.async_set(name, value)
        except MiioError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        if self.data is not None:
            self.async_set_updated_data(self.data.with_value(name, value))
        await self.async_request_refresh()

    async def async_reset_filter(self) -> None:
        """Reset the filter life counter."""
        try:
            await self.device.async_reset_filter()
        except MiioError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        await self.async_request_refresh()

    async def async_turn_on(self) -> None:
        """Switch on in the last native mode. A running clean loop already counts as on."""
        if self.clean.active:
            return
        await self.async_set("power", True)

    async def async_turn_off(self) -> None:
        """Stop the clean loop and switch off."""
        await self.clean.async_stop(StopReason.USER, turn_off=False)
        await self.async_set("power", False)

    async def async_set_mode(self, mode: str) -> None:
        """Select a native mode (and switch on) or start the clean loop."""
        if (clean_mode := CLEAN_MODES.get(mode)) is not None:
            if self.data is not None and self.data.water_low:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="water_low")
            persistent_notification.async_dismiss(self.hass, self.notification_id)
            await self.clean.async_start(clean_mode)
            return
        if (native := NATIVE_MODES.get(mode)) is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_mode",
                translation_placeholders={"mode": mode},
            )
        await self.clean.async_stop(StopReason.USER, turn_off=False)
        await self.async_set("mode", int(native))
        if self.data is None or not self.data.power:
            await self.async_set("power", True)
