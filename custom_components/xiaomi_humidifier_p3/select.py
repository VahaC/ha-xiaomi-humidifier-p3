"""Select: screen brightness."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant

from . import P3ConfigEntry
from .coordinator import P3Coordinator
from .device import BRIGHTNESS
from .entity import AddEntitiesCallback, P3Entity

_VALUES: dict[str, int] = {name: value for value, name in BRIGHTNESS.items()}


async def async_setup_entry(
    hass: HomeAssistant, entry: P3ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add the select."""
    async_add_entities([P3ScreenBrightness(entry.runtime_data)])


class P3ScreenBrightness(P3Entity, SelectEntity):
    """Dim or normal screen."""

    _attr_translation_key = "screen_brightness"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: P3Coordinator) -> None:
        """Initialize."""
        super().__init__(coordinator, "screen_brightness")
        self._attr_options = list(_VALUES)

    @property
    def current_option(self) -> str | None:
        """Current brightness."""
        value = self.coordinator.data.screen_brightness
        return None if value is None else BRIGHTNESS.get(value)

    async def async_select_option(self, option: str) -> None:
        """Set the brightness."""
        await self.coordinator.async_set("screen_brightness", _VALUES[option])
