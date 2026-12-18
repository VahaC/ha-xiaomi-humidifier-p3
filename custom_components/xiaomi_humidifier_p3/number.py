"""Number: switch-off timer."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant

from . import P3ConfigEntry
from .coordinator import P3Coordinator
from .device import MAX_OFF_DELAY
from .entity import AddEntitiesCallback, P3Entity


async def async_setup_entry(
    hass: HomeAssistant, entry: P3ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add the number."""
    async_add_entities([P3OffDelay(entry.runtime_data)])


class P3OffDelay(P3Entity, NumberEntity):
    """Minutes until the device switches itself off; 0 means no timer."""

    _attr_translation_key = "off_delay"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_native_min_value = 0
    _attr_native_max_value = MAX_OFF_DELAY
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: P3Coordinator) -> None:
        """Initialize."""
        super().__init__(coordinator, "off_delay")

    @property
    def native_value(self) -> int | None:
        """Minutes left."""
        return self.coordinator.data.off_delay

    async def async_set_native_value(self, value: float) -> None:
        """Set the timer."""
        await self.coordinator.async_set("off_delay", int(value))
