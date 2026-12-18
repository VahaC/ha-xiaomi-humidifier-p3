"""Property map and typed access on top of a fake client."""

from __future__ import annotations

import pytest

from custom_components.xiaomi_humidifier_p3.device import MODEL, PROPERTIES, WRITABLE, P3Device
from custom_components.xiaomi_humidifier_p3.miio import MiioDeviceError, MiioProtocolError

from .fakes import MAC, FakeHumidifier


def test_property_map_follows_the_miot_spec() -> None:
    """Service and property ids of urn:miot-spec-v2:device:humidifier:0000A00E:xiaomi-p3:1."""
    assert PROPERTIES == {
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
    # Read-only in the spec: fault, humidity, filter life, water status, drying time.
    assert set(PROPERTIES) - WRITABLE == {"fault", "humidity", "filter_life", "water_status", "fan_dry_time"}


async def test_info() -> None:
    info = await P3Device(FakeHumidifier()).async_info()
    assert (info.model, info.mac, info.firmware, info.hardware) == (MODEL, MAC, "2.2.2", "RTL8720C")


async def test_state_is_read_in_chunks() -> None:
    fake = FakeHumidifier()
    fake.values.update(power=True, mode=0, humidity=41, water_status=1, fan_dry_time=0)
    state = await P3Device(fake).async_get_state()
    assert state.power is True
    assert state.mode == 0
    assert state.humidity == 41
    assert state.water_low is True
    assert state.drying is False

    requests = [params for method, params in fake.calls if method == "get_properties"]
    assert len(requests) == 2
    assert all(len(params) <= 8 for params in requests)
    asked = {(item["siid"], item["piid"]) for params in requests for item in params}
    assert asked == set(PROPERTIES.values())


async def test_drying_means_off_with_minutes_left() -> None:
    fake = FakeHumidifier()
    fake.values.update(power=False, fan_dry_time=25)
    assert (await P3Device(fake).async_get_state()).drying is True


async def test_a_property_the_device_refuses_is_none() -> None:
    fake = FakeHumidifier()
    fake.refuse = {"filter_life"}
    state = await P3Device(fake).async_get_state()
    assert state.filter_life is None
    assert state.humidity == 35


async def test_missing_power_is_an_error() -> None:
    fake = FakeHumidifier()
    fake.refuse = {"power"}
    with pytest.raises(MiioProtocolError):
        await P3Device(fake).async_get_state()


async def test_write() -> None:
    fake = FakeHumidifier()
    device = P3Device(fake)
    await device.async_set("target_humidity", 55)
    assert fake.values["target_humidity"] == 55
    method, params = fake.calls[-1]
    assert method == "set_properties"
    assert params == [{"did": "target_humidity", "siid": 2, "piid": 6, "value": 55}]


async def test_refused_write_raises() -> None:
    fake = FakeHumidifier()
    fake.refuse = {"mode"}
    with pytest.raises(MiioDeviceError):
        await P3Device(fake).async_set("mode", 1)


async def test_read_only_property_is_not_written() -> None:
    fake = FakeHumidifier()
    with pytest.raises(ValueError):
        await P3Device(fake).async_set("humidity", 50)
    assert fake.calls == []


async def test_reset_filter() -> None:
    fake = FakeHumidifier()
    await P3Device(fake).async_reset_filter()
    assert fake.filter_resets == 1
    assert fake.calls[-1] == ("action", {"did": "reset_filter", "siid": 8, "aiid": 1, "in": []})
