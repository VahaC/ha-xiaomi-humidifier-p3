"""The humidifier: on/off, target humidity, three native modes and two clean modes."""

from __future__ import annotations

from typing import Any

from homeassistant.components.humidifier import (
    HumidifierAction,
    HumidifierDeviceClass,
    HumidifierEntity,
    HumidifierEntityFeature,
)
from homeassistant.core import HomeAssistant

from . import P3ConfigEntry
from .const import MODES
from .coordinator import P3Coordinator
from .device import MAX_HUMIDITY, MIN_HUMIDITY, Mode
from .entity import AddEntitiesCallback, P3Entity


async def async_setup_entry(
    hass: HomeAssistant, entry: P3ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add the humidifier."""
    async_add_entities([P3Humidifier(entry.runtime_data)])


class P3Humidifier(P3Entity, HumidifierEntity):
    """Xiaomi Humidifier P3.

    A running clean loop counts as "on": the device itself is off most of that time and
    only its fan runs.
    """

    _attr_name = None
    _attr_translation_key = "humidifier"
    _attr_device_class = HumidifierDeviceClass.HUMIDIFIER
    _attr_supported_features = HumidifierEntityFeature.MODES
    _attr_available_modes = MODES
    _attr_min_humidity = MIN_HUMIDITY
    _attr_max_humidity = MAX_HUMIDITY

    def __init__(self, coordinator: P3Coordinator) -> None:
        """Initialize."""
        super().__init__(coordinator, "humidifier")

    @property
    def is_on(self) -> bool:
        """On when the device humidifies or the clean loop runs."""
        return self.coordinator.data.power or self.coordinator.clean.active

    @property
    def mode(self) -> str | None:
        """Native mode, or the clean mode while the loop runs."""
        return self.coordinator.mode

    @property
    def action(self) -> HumidifierAction:
        """What the device does right now."""
        state = self.coordinator.data
        if self.coordinator.clean.active:
            if state.power:
                return HumidifierAction.HUMIDIFYING
            return HumidifierAction.DRYING if state.drying else HumidifierAction.IDLE
        if not state.power:
            return HumidifierAction.OFF
        if (
            state.mode == Mode.CONSTANT
            and state.humidity is not None
            and state.target_humidity is not None
            and state.humidity >= state.target_humidity
        ):
            return HumidifierAction.IDLE
        return HumidifierAction.HUMIDIFYING

    @property
    def current_humidity(self) -> int | None:
        """Humidity measured by the device."""
        return self.coordinator.data.humidity

    @property
    def target_humidity(self) -> int | None:
        """Target of the constant humidity mode."""
        return self.coordinator.data.target_humidity

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Switch on."""
        await self.coordinator.async_turn_on()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Switch off and stop the clean loop."""
        await self.coordinator.async_turn_off()

    async def async_set_mode(self, mode: str) -> None:
        """Select a mode; a native mode also switches the device on."""
        await self.coordinator.async_set_mode(mode)

    async def async_set_humidity(self, humidity: int) -> None:
        """Set the target of the constant humidity mode."""
        await self.coordinator.async_set("target_humidity", int(humidity))
