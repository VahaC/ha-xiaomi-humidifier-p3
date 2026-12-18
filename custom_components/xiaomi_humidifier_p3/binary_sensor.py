"""Binary sensor: low water."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant

from . import P3ConfigEntry
from .coordinator import P3Coordinator
from .entity import AddEntitiesCallback, P3Entity


async def async_setup_entry(
    hass: HomeAssistant, entry: P3ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add the binary sensor."""
    async_add_entities([P3WaterLow(entry.runtime_data)])


class P3WaterLow(P3Entity, BinarySensorEntity):
    """On when the tank needs a refill."""

    _attr_translation_key = "water_low"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: P3Coordinator) -> None:
        """Initialize."""
        super().__init__(coordinator, "water_low")

    @property
    def is_on(self) -> bool | None:
        """True when the device reports low water."""
        if self.coordinator.data.water_status is None:
            return None
        return self.coordinator.data.water_low
