"""Xiaomi Humidifier P3 (``xiaomi.humidifier.p3``) on top of the miIO client.

The property map follows the public MIoT specification
``urn:miot-spec-v2:device:humidifier:0000A00E:xiaomi-p3:1``. No Home Assistant imports.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import IntEnum
from typing import Any

from .miio import MiioClient, MiioDeviceError, MiioProtocolError

MODEL = "xiaomi.humidifier.p3"

MIN_HUMIDITY = 40
MAX_HUMIDITY = 70
MAX_OFF_DELAY = 480

# Properties asked for in one ``get_properties`` call.
_CHUNK = 8


class Mode(IntEnum):
    """Native device modes."""

    CONSTANT = 0
    SLEEP = 1
    STRONG = 2


FAULTS: dict[int, str] = {
    0: "no_faults",
    1: "motor_fault",
    2: "pump_fault",
    3: "pump_fail",
    4: "pause",
}

BRIGHTNESS: dict[int, str] = {0: "dim", 1: "normal"}

# name -> (siid, piid)
PROPERTIES: dict[str, tuple[int, int]] = {
    "power": (2, 1),
    "fault": (2, 2),
    "mode": (2, 3),
    "target_humidity": (2, 6),
    "humidity": (3, 1),
    "buzzer": (4, 1),
    "child_lock": (5, 1),
    "screen": (7, 1),
    "screen_brightness": (7, 2),
    "filter_life": (8, 1),
    "off_delay": (6, 1),
    "water_status": (6, 2),
    "over_wet_protect": (6, 4),
    "fan_dry_time": (6, 5),
}

WRITABLE = frozenset(
    {
        "power",
        "mode",
        "target_humidity",
        "buzzer",
        "child_lock",
        "screen",
        "screen_brightness",
        "off_delay",
        "over_wet_protect",
    }
)

# (siid, aiid)
ACTION_RESET_FILTER = (8, 1)


@dataclass(frozen=True, slots=True)
class P3Info:
    """Answer to ``miIO.info``."""

    model: str
    mac: str
    firmware: str | None
    hardware: str | None


@dataclass(frozen=True, slots=True)
class P3State:
    """One reading of the device. A value the device did not return is ``None``."""

    power: bool
    mode: int
    fault: int | None = None
    target_humidity: int | None = None
    humidity: int | None = None
    buzzer: bool | None = None
    child_lock: bool | None = None
    screen: bool | None = None
    screen_brightness: int | None = None
    filter_life: int | None = None
    off_delay: int | None = None
    water_status: int | None = None
    over_wet_protect: bool | None = None
    fan_dry_time: int | None = None

    @property
    def water_low(self) -> bool:
        """True when the tank needs a refill."""
        return self.water_status == 1

    @property
    def drying(self) -> bool:
        """True while the fan dries the filter after a switch-off."""
        return not self.power and (self.fan_dry_time or 0) > 0

    def with_value(self, name: str, value: Any) -> P3State:
        """Copy with one property changed (optimistic update after a write)."""
        return replace(self, **{name: value})


class P3Device:
    """Typed access to one humidifier."""

    def __init__(self, client: MiioClient) -> None:
        """Initialize."""
        self.client = client

    async def async_info(self) -> P3Info:
        """Model, MAC address and versions."""
        result = await self.client.async_send("miIO.info")
        if not isinstance(result, dict) or "model" not in result:
            raise MiioProtocolError(f"unexpected miIO.info answer: {result!r}")
        return P3Info(
            model=str(result["model"]),
            mac=str(result.get("mac", "")),
            firmware=str(result["fw_ver"]) if result.get("fw_ver") else None,
            hardware=str(result["hw_ver"]) if result.get("hw_ver") else None,
        )

    async def async_get_state(self) -> P3State:
        """Read every property."""
        names = list(PROPERTIES)
        values: dict[str, Any] = {}
        for start in range(0, len(names), _CHUNK):
            chunk = names[start : start + _CHUNK]
            params = [
                {"did": name, "siid": PROPERTIES[name][0], "piid": PROPERTIES[name][1]} for name in chunk
            ]
            result = await self.client.async_send("get_properties", params)
            if not isinstance(result, list):
                raise MiioProtocolError(f"unexpected get_properties answer: {result!r}")
            by_id = {(item.get("siid"), item.get("piid")): item for item in result if isinstance(item, dict)}
            for name in chunk:
                item = by_id.get(PROPERTIES[name])
                if item is not None and item.get("code", 0) == 0 and "value" in item:
                    values[name] = item["value"]
        if "power" not in values or "mode" not in values:
            raise MiioProtocolError("the device did not report power and mode")
        return P3State(**values)

    async def async_set(self, name: str, value: Any) -> None:
        """Write one property; raises :class:`MiioDeviceError` when the device refuses it."""
        if name not in WRITABLE:
            raise ValueError(f"{name} is not writable")
        siid, piid = PROPERTIES[name]
        result = await self.client.async_send(
            "set_properties", [{"did": name, "siid": siid, "piid": piid, "value": value}]
        )
        code = result[0].get("code", 0) if isinstance(result, list) and result else 0
        if code != 0:
            raise MiioDeviceError(code, f"the device refused {name}={value!r}")

    async def async_reset_filter(self) -> None:
        """Reset the filter life counter."""
        siid, aiid = ACTION_RESET_FILTER
        result = await self.client.async_send(
            "action", {"did": "reset_filter", "siid": siid, "aiid": aiid, "in": []}
        )
        code = result.get("code", 0) if isinstance(result, dict) else 0
        if code != 0:
            raise MiioDeviceError(code, "the device refused the filter reset")

    async def async_close(self) -> None:
        """Close the connection."""
        await self.client.async_close()
