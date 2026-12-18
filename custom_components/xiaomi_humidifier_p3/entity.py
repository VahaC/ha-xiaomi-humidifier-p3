"""Base entity."""

from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

try:
    from homeassistant.helpers.entity_platform import (
        AddConfigEntryEntitiesCallback as AddEntitiesCallback,
    )
except ImportError:  # Home Assistant < 2025.3
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, MANUFACTURER, MODEL_NAME
from .coordinator import P3Coordinator
from .device import MODEL

__all__ = ["AddEntitiesCallback", "P3Entity"]


class P3Entity(CoordinatorEntity[P3Coordinator]):
    """Common device info and unique id."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: P3Coordinator, key: str) -> None:
        """Initialize."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        unique_id = entry.unique_id or entry.entry_id
        self._attr_unique_id = f"{unique_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, unique_id)},
            connections={(CONNECTION_NETWORK_MAC, entry.unique_id)} if entry.unique_id else set(),
            name=entry.title,
            manufacturer=MANUFACTURER,
            model=MODEL_NAME,
            model_id=MODEL,
            sw_version=coordinator.info.firmware,
            hw_version=coordinator.info.hardware,
        )
