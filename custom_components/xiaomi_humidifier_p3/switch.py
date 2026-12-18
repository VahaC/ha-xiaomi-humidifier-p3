"""Switches: child lock, screen, buzzer, over-wet protection."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant

from . import P3ConfigEntry
from .coordinator import P3Coordinator
from .entity import AddEntitiesCallback, P3Entity

# The key is both the property name of the device and the translation key.
SWITCHES: tuple[SwitchEntityDescription, ...] = (
    SwitchEntityDescription(key="child_lock", translation_key="child_lock"),
    SwitchEntityDescription(key="screen", translation_key="screen"),
    SwitchEntityDescription(key="buzzer", translation_key="buzzer"),
    SwitchEntityDescription(key="over_wet_protect", translation_key="over_wet_protect"),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: P3ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add the switches."""
    async_add_entities(P3Switch(entry.runtime_data, description) for description in SWITCHES)


class P3Switch(P3Entity, SwitchEntity):
    """One boolean setting of the device."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: P3Coordinator, description: SwitchEntityDescription) -> None:
        """Initialize."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        """Current value."""
        return getattr(self.coordinator.data, self.entity_description.key)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Switch the setting on."""
        await self.coordinator.async_set(self.entity_description.key, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Switch the setting off."""
        await self.coordinator.async_set(self.entity_description.key, False)
