"""Sensors: humidity, filter life, drying time left, fault."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant

from . import P3ConfigEntry
from .coordinator import P3Coordinator
from .device import FAULTS, P3State
from .entity import AddEntitiesCallback, P3Entity


@dataclass(frozen=True, kw_only=True)
class P3SensorDescription(SensorEntityDescription):
    """Sensor with a value getter."""

    value_fn: Callable[[P3State], int | str | None]


SENSORS: tuple[P3SensorDescription, ...] = (
    P3SensorDescription(
        key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda state: state.humidity,
    ),
    P3SensorDescription(
        key="filter_life",
        translation_key="filter_life",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda state: state.filter_life,
    ),
    P3SensorDescription(
        key="fan_dry_time",
        translation_key="fan_dry_time",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value_fn=lambda state: state.fan_dry_time,
    ),
    P3SensorDescription(
        key="fault",
        translation_key="fault",
        device_class=SensorDeviceClass.ENUM,
        options=list(FAULTS.values()),
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda state: None if state.fault is None else FAULTS.get(state.fault),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: P3ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add the sensors."""
    async_add_entities(P3Sensor(entry.runtime_data, description) for description in SENSORS)


class P3Sensor(P3Entity, SensorEntity):
    """One value of the device."""

    entity_description: P3SensorDescription

    def __init__(self, coordinator: P3Coordinator, description: P3SensorDescription) -> None:
        """Initialize."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> int | str | None:
        """Current value."""
        return self.entity_description.value_fn(self.coordinator.data)
