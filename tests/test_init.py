"""Setup, entities, services and the clean loop inside Home Assistant."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any
from unittest.mock import patch

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events

from custom_components.xiaomi_humidifier_p3.clean import CleanTimings
from custom_components.xiaomi_humidifier_p3.const import DOMAIN, EVENT_CLEAN_STOPPED
from custom_components.xiaomi_humidifier_p3.coordinator import P3Coordinator
from custom_components.xiaomi_humidifier_p3.diagnostics import async_get_config_entry_diagnostics

from .fakes import HOST, TOKEN, UNIQUE_ID, FakeHumidifier

ENTRY_DATA = {
    "host": HOST,
    "token": TOKEN,
    "mac": UNIQUE_ID,
    "firmware": "2.2.2",
    "hardware": "RTL8720C",
}

HUMIDIFIER = "humidifier.xiaomi_humidifier_p3"
HUMIDITY = "sensor.xiaomi_humidifier_p3_humidity"
FILTER = "sensor.xiaomi_humidifier_p3_filter_life"
DRY_TIME = "sensor.xiaomi_humidifier_p3_filter_drying_time_left"
FAULT = "sensor.xiaomi_humidifier_p3_fault"
WATER = "binary_sensor.xiaomi_humidifier_p3_low_water"
LOCK = "switch.xiaomi_humidifier_p3_child_lock"
SCREEN = "switch.xiaomi_humidifier_p3_screen"
BUZZER = "switch.xiaomi_humidifier_p3_buzzer"
OVER_WET = "switch.xiaomi_humidifier_p3_over_wet_protection"
BRIGHTNESS = "select.xiaomi_humidifier_p3_screen_brightness"
OFF_TIMER = "number.xiaomi_humidifier_p3_switch_off_timer"
RESET_FILTER = "button.xiaomi_humidifier_p3_reset_filter_life"

PULSE_SLEEP = [("power", True), ("mode", 1), ("power", False)]
FAST = CleanTimings(mode_delay=0, on_time=0, settle=0, takeover_grace=0, off_retry_delay=0)


@pytest.fixture
def fake() -> Generator[FakeHumidifier]:
    device = FakeHumidifier()
    with patch("custom_components.xiaomi_humidifier_p3.MiioClient", side_effect=device.client):
        yield device


async def _setup(hass: HomeAssistant, entry: MockConfigEntry | None = None) -> MockConfigEntry:
    if entry is None:
        entry = MockConfigEntry(
            domain=DOMAIN, title="Xiaomi Humidifier P3", unique_id=UNIQUE_ID, data=ENTRY_DATA
        )
        entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    entry.runtime_data.clean.timings = FAST
    return entry


async def _unload(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED


async def _refresh(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


async def _pulse(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Wait for the running clean pulse and the reading that follows it."""
    coordinator: P3Coordinator = entry.runtime_data
    task = coordinator.clean._task
    if task is not None and not task.done():
        await task
    await hass.async_block_till_done()
    await _refresh(hass, entry)


async def _call(hass: HomeAssistant, domain: str, service: str, entity_id: str, **data: Any) -> None:
    await hass.services.async_call(domain, service, {"entity_id": entity_id, **data}, blocking=True)
    await hass.async_block_till_done()


def _device(hass: HomeAssistant, entry: MockConfigEntry) -> dr.DeviceEntry:
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    return device


def _take_writes(fake: FakeHumidifier) -> list[tuple[str, Any]]:
    writes, fake.writes = fake.writes, []
    return writes


# ------------------------------------------------------------------- setup


async def test_setup_creates_the_device_and_entities(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    fake.values.update(fault=4, filter_life=4)
    entry = await _setup(hass)

    state = hass.states.get(HUMIDIFIER)
    assert state.state == "off"
    assert state.attributes["mode"] == "strong"
    assert state.attributes["action"] == "off"
    assert state.attributes["humidity"] == 60
    assert state.attributes["current_humidity"] == 35
    assert state.attributes["min_humidity"] == 40
    assert state.attributes["max_humidity"] == 70
    assert state.attributes["available_modes"] == [
        "constant",
        "sleep",
        "strong",
        "clean_sleep",
        "clean_strong",
    ]

    assert hass.states.get(HUMIDITY).state == "35"
    assert hass.states.get(FILTER).state == "4"
    assert hass.states.get(DRY_TIME).state == "0"
    assert hass.states.get(FAULT).state == "pause"
    assert hass.states.get(WATER).state == "off"
    assert hass.states.get(LOCK).state == "off"
    assert hass.states.get(SCREEN).state == "on"
    assert hass.states.get(BUZZER).state == "on"
    assert hass.states.get(OVER_WET).state == "off"
    assert hass.states.get(BRIGHTNESS).state == "normal"
    assert hass.states.get(OFF_TIMER).state == "0"
    assert hass.states.get(RESET_FILTER) is not None

    device = _device(hass, entry)
    assert device.name == "Xiaomi Humidifier P3"
    assert device.manufacturer == "Xiaomi"
    assert device.model_id == "xiaomi.humidifier.p3"
    assert device.sw_version == "2.2.2"
    assert (dr.CONNECTION_NETWORK_MAC, UNIQUE_ID) in device.connections

    # The card finds the other entities of the device by these keys.
    registry = er.async_get(hass)
    keys = {
        entity.entity_id: entity.translation_key
        for entity in er.async_entries_for_config_entry(registry, entry.entry_id)
    }
    assert keys[WATER] == "water_low"
    assert keys[FILTER] == "filter_life"
    assert keys[DRY_TIME] == "fan_dry_time"
    assert keys[LOCK] == "child_lock"
    assert keys[SCREEN] == "screen"
    await _unload(hass, entry)
    assert fake.closed == 1


@pytest.mark.parametrize(
    ("setup", "expected"),
    [
        ({"offline": True}, ConfigEntryState.SETUP_RETRY),
        ({"wrong_token": True}, ConfigEntryState.SETUP_RETRY),
        ({"model": "zhimi.humidifier.ca4"}, ConfigEntryState.SETUP_ERROR),
    ],
)
async def test_setup_failures_close_the_connection(
    hass: HomeAssistant, fake: FakeHumidifier, setup: dict, expected: ConfigEntryState
) -> None:
    for name, value in setup.items():
        setattr(fake, name, value)
    entry = MockConfigEntry(domain=DOMAIN, title="Xiaomi Humidifier P3", unique_id=UNIQUE_ID, data=ENTRY_DATA)
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is expected
    assert fake.closed == 1
    assert hass.states.get(HUMIDIFIER) is None
    if "wrong_token" in setup:
        assert "token" in (entry.reason or "")
    # Stop the retry timer.
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_firmware_change_is_stored(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Xiaomi Humidifier P3",
        unique_id=UNIQUE_ID,
        data={**ENTRY_DATA, "firmware": "2.2.1"},
    )
    entry.add_to_hass(hass)
    await _setup(hass, entry)
    assert entry.data["firmware"] == "2.2.2"
    await _unload(hass, entry)


# -------------------------------------------------------------- humidifier


async def test_turn_on_and_off(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    entry = await _setup(hass)
    await _call(hass, "humidifier", "turn_on", HUMIDIFIER)
    assert _take_writes(fake) == [("power", True)]
    state = hass.states.get(HUMIDIFIER)
    assert state.state == "on"
    assert state.attributes["action"] == "humidifying"

    await _call(hass, "humidifier", "turn_off", HUMIDIFIER)
    assert _take_writes(fake) == [("power", False)]
    assert hass.states.get(HUMIDIFIER).state == "off"
    # The fan keeps drying the filter for a while.
    assert hass.states.get(DRY_TIME).state == "30"
    await _unload(hass, entry)


async def test_native_mode_is_selected_and_switches_on(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    entry = await _setup(hass)
    await _call(hass, "humidifier", "set_mode", HUMIDIFIER, mode="sleep")
    assert _take_writes(fake) == [("mode", 1), ("power", True)]
    state = hass.states.get(HUMIDIFIER)
    assert state.state == "on"
    assert state.attributes["mode"] == "sleep"

    # Already on: only the mode changes.
    await _call(hass, "humidifier", "set_mode", HUMIDIFIER, mode="constant")
    assert _take_writes(fake) == [("mode", 0)]
    assert hass.states.get(HUMIDIFIER).attributes["mode"] == "constant"
    await _unload(hass, entry)


async def test_constant_mode_is_idle_at_the_target(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    fake.values.update(power=True, mode=0, humidity=60, target_humidity=60)
    entry = await _setup(hass)
    assert hass.states.get(HUMIDIFIER).attributes["action"] == "idle"
    fake.values["humidity"] = 52
    await _refresh(hass, entry)
    assert hass.states.get(HUMIDIFIER).attributes["action"] == "humidifying"
    await _unload(hass, entry)


async def test_set_humidity(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    entry = await _setup(hass)
    await _call(hass, "humidifier", "set_humidity", HUMIDIFIER, humidity=55)
    assert _take_writes(fake) == [("target_humidity", 55)]
    assert hass.states.get(HUMIDIFIER).attributes["humidity"] == 55
    await _unload(hass, entry)


async def test_failed_command_is_reported(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    entry = await _setup(hass)
    fake.fail_writes = {"power"}
    with pytest.raises(HomeAssistantError):
        await _call(hass, "humidifier", "turn_on", HUMIDIFIER)
    assert hass.states.get(HUMIDIFIER).state == "off"
    await _unload(hass, entry)


# -------------------------------------------------------------- clean loop


async def test_clean_mode_pulses_and_shows_drying(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    entry = await _setup(hass)
    await _call(hass, "humidifier", "set_mode", HUMIDIFIER, mode="clean_sleep")
    await _pulse(hass, entry)
    assert _take_writes(fake) == PULSE_SLEEP

    state = hass.states.get(HUMIDIFIER)
    assert state.state == "on"  # the loop counts as on although the device is off
    assert state.attributes["mode"] == "clean_sleep"
    assert state.attributes["action"] == "drying"
    assert hass.states.get(DRY_TIME).state == "30"

    # Switching to the other clean mode pulses again in that mode.
    await _call(hass, "humidifier", "set_mode", HUMIDIFIER, mode="clean_strong")
    await _pulse(hass, entry)
    assert _take_writes(fake) == [("power", True), ("mode", 2), ("power", False)]
    assert hass.states.get(HUMIDIFIER).attributes["mode"] == "clean_strong"
    await _unload(hass, entry)


async def test_turn_off_stops_the_clean_loop(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    entry = await _setup(hass)
    events = async_capture_events(hass, EVENT_CLEAN_STOPPED)
    await _call(hass, "humidifier", "set_mode", HUMIDIFIER, mode="clean_sleep")
    await _pulse(hass, entry)
    _take_writes(fake)

    await _call(hass, "humidifier", "turn_off", HUMIDIFIER)
    assert _take_writes(fake) == [("power", False)]
    state = hass.states.get(HUMIDIFIER)
    assert state.state == "off"
    assert state.attributes["mode"] == "sleep"
    assert not entry.runtime_data.clean.active
    assert events == []  # the user's own decision is not announced
    await _unload(hass, entry)


async def test_native_mode_ends_the_clean_loop(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    entry = await _setup(hass)
    await _call(hass, "humidifier", "set_mode", HUMIDIFIER, mode="clean_strong")
    await _pulse(hass, entry)
    _take_writes(fake)

    await _call(hass, "humidifier", "set_mode", HUMIDIFIER, mode="strong")
    assert _take_writes(fake) == [("mode", 2), ("power", True)]
    assert not entry.runtime_data.clean.active
    state = hass.states.get(HUMIDIFIER)
    assert state.attributes["mode"] == "strong"
    assert state.attributes["action"] == "humidifying"
    await _unload(hass, entry)


async def test_turn_on_during_the_clean_loop_changes_nothing(
    hass: HomeAssistant, fake: FakeHumidifier
) -> None:
    entry = await _setup(hass)
    await _call(hass, "humidifier", "set_mode", HUMIDIFIER, mode="clean_sleep")
    await _pulse(hass, entry)
    _take_writes(fake)
    await _call(hass, "humidifier", "turn_on", HUMIDIFIER)
    assert _take_writes(fake) == []
    assert entry.runtime_data.clean.active
    await _unload(hass, entry)


async def test_clean_loop_is_refused_with_an_empty_tank(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    fake.values["water_status"] = 1
    entry = await _setup(hass)
    assert hass.states.get(WATER).state == "on"
    with pytest.raises(ServiceValidationError):
        await _call(hass, "humidifier", "set_mode", HUMIDIFIER, mode="clean_sleep")
    assert not entry.runtime_data.clean.active
    assert fake.writes == []
    await _unload(hass, entry)


async def test_low_water_stops_the_loop_with_event_and_notification(
    hass: HomeAssistant, fake: FakeHumidifier
) -> None:
    entry = await _setup(hass)
    events = async_capture_events(hass, EVENT_CLEAN_STOPPED)
    await _call(hass, "humidifier", "set_mode", HUMIDIFIER, mode="clean_sleep")
    await _pulse(hass, entry)

    fake.values["water_status"] = 1
    await _refresh(hass, entry)

    assert hass.states.get(HUMIDIFIER).state == "off"
    assert hass.states.get(WATER).state == "on"
    device = _device(hass, entry)
    assert [event.data for event in events] == [
        {"entry_id": entry.entry_id, "device_id": device.id, "reason": "low_water"}
    ]
    notifications = persistent_notification._async_get_or_create_notifications(hass)
    notification = notifications[entry.runtime_data.notification_id]
    assert "low water" in notification["message"]
    assert notification["title"] == "Xiaomi Humidifier P3"

    # Starting the loop again clears the notification.
    fake.values["water_status"] = 0
    await _refresh(hass, entry)
    await _call(hass, "humidifier", "set_mode", HUMIDIFIER, mode="clean_sleep")
    await _pulse(hass, entry)
    assert entry.runtime_data.notification_id not in notifications
    await _unload(hass, entry)


async def test_takeover_is_an_event_without_a_notification(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    entry = await _setup(hass)
    events = async_capture_events(hass, EVENT_CLEAN_STOPPED)
    await _call(hass, "humidifier", "set_mode", HUMIDIFIER, mode="clean_sleep")
    await _pulse(hass, entry)
    _take_writes(fake)

    fake.values.update(power=True, fan_dry_time=0)  # somebody pressed the button
    await _refresh(hass, entry)
    assert [event.data["reason"] for event in events] == ["manual"]
    assert _take_writes(fake) == []
    state = hass.states.get(HUMIDIFIER)
    assert state.state == "on"
    assert state.attributes["mode"] == "sleep"
    assert persistent_notification._async_get_or_create_notifications(hass) == {}
    await _unload(hass, entry)


async def test_gives_up_when_drying_never_starts(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    fake.dry_after_off = 0
    entry = await _setup(hass)
    events = async_capture_events(hass, EVENT_CLEAN_STOPPED)
    await _call(hass, "humidifier", "set_mode", HUMIDIFIER, mode="clean_sleep")
    for _ in range(10):
        await _pulse(hass, entry)
        if not entry.runtime_data.clean.active:
            break
    assert [event.data["reason"] for event in events] == ["gave_up"]
    assert [write for write in fake.writes if write == ("power", True)] == [("power", True)] * 5
    assert hass.states.get(HUMIDIFIER).state == "off"
    await _unload(hass, entry)


async def test_clean_loop_survives_a_reload(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    entry = await _setup(hass)
    await _call(hass, "humidifier", "set_mode", HUMIDIFIER, mode="clean_strong")
    await _pulse(hass, entry)
    await _unload(hass, entry)
    _take_writes(fake)

    await _setup(hass, entry)
    state = hass.states.get(HUMIDIFIER)
    assert state.state == "on"
    assert state.attributes["mode"] == "clean_strong"
    assert entry.runtime_data.clean.active
    assert _take_writes(fake) == []  # 30 minutes of drying left, nothing to do

    fake.values["fan_dry_time"] = 3
    await _refresh(hass, entry)
    await _pulse(hass, entry)
    assert _take_writes(fake) == [("power", True), ("mode", 2), ("power", False)]
    await _unload(hass, entry)


async def test_removing_the_entry_deletes_the_stored_state(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    entry = await _setup(hass)
    await _call(hass, "humidifier", "set_mode", HUMIDIFIER, mode="clean_sleep")
    await _pulse(hass, entry)
    store = entry.runtime_data._store
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert await store.async_load() is None


# ---------------------------------------------------------- other entities


@pytest.mark.parametrize(
    ("entity_id", "name"),
    [(LOCK, "child_lock"), (SCREEN, "screen"), (BUZZER, "buzzer"), (OVER_WET, "over_wet_protect")],
)
async def test_switches(hass: HomeAssistant, fake: FakeHumidifier, entity_id: str, name: str) -> None:
    entry = await _setup(hass)
    await _call(hass, "switch", "turn_on", entity_id)
    await _call(hass, "switch", "turn_off", entity_id)
    assert _take_writes(fake) == [(name, True), (name, False)]
    assert hass.states.get(entity_id).state == "off"
    await _unload(hass, entry)


async def test_screen_brightness(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    entry = await _setup(hass)
    assert hass.states.get(BRIGHTNESS).attributes["options"] == ["dim", "normal"]
    await _call(hass, "select", "select_option", BRIGHTNESS, option="dim")
    assert _take_writes(fake) == [("screen_brightness", 0)]
    assert hass.states.get(BRIGHTNESS).state == "dim"
    await _unload(hass, entry)


async def test_switch_off_timer(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    entry = await _setup(hass)
    await _call(hass, "number", "set_value", OFF_TIMER, value=90)
    assert _take_writes(fake) == [("off_delay", 90)]
    assert hass.states.get(OFF_TIMER).state == "90"
    await _unload(hass, entry)


async def test_reset_filter(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    fake.values["filter_life"] = 4
    entry = await _setup(hass)
    await _call(hass, "button", "press", RESET_FILTER)
    assert fake.filter_resets == 1
    assert hass.states.get(FILTER).state == "100"
    await _unload(hass, entry)


# ----------------------------------------------------------- availability


async def test_two_missed_readings_are_tolerated(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    entry = await _setup(hass)
    fake.offline = True
    for _ in range(2):
        await _refresh(hass, entry)
        assert hass.states.get(HUMIDIFIER).state == "off"
    await _refresh(hass, entry)
    assert hass.states.get(HUMIDIFIER).state == "unavailable"
    assert hass.states.get(HUMIDITY).state == "unavailable"

    fake.offline = False
    fake.values["humidity"] = 44
    await _refresh(hass, entry)
    assert hass.states.get(HUMIDIFIER).state == "off"
    assert hass.states.get(HUMIDITY).state == "44"
    await _unload(hass, entry)


async def test_diagnostics_hide_the_token(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    entry = await _setup(hass)
    data = await async_get_config_entry_diagnostics(hass, entry)
    text = str(data)
    assert TOKEN not in text
    assert HOST not in text
    assert UNIQUE_ID not in text.lower()
    assert data["state"]["humidity"] == 35
    assert data["clean_loop"]["active"] is False
    await _unload(hass, entry)
