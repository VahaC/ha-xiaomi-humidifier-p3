"""Config flow: user, DHCP discovery and reconfigure."""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.xiaomi_humidifier_p3.const import DOMAIN

from .fakes import HOST, TOKEN, UNIQUE_ID, FakeHumidifier

USER_INPUT = {"host": HOST, "token": TOKEN}
ENTRY_DATA = {
    "host": HOST,
    "token": TOKEN,
    "mac": UNIQUE_ID,
    "firmware": "2.2.2",
    "hardware": "RTL8720C",
}


@pytest.fixture
def fake() -> Generator[FakeHumidifier]:
    device = FakeHumidifier()
    with patch("custom_components.xiaomi_humidifier_p3.config_flow.MiioClient", side_effect=device.client):
        yield device


@pytest.fixture(autouse=True)
def no_setup() -> Generator[None]:
    with patch("custom_components.xiaomi_humidifier_p3.async_setup_entry", return_value=True):
        yield


async def _start(hass: HomeAssistant) -> str:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert "token_guide_url" in result["description_placeholders"]
    return result["flow_id"]


async def test_user_flow_creates_an_entry(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    flow_id = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {"host": f" {HOST} ", "token": f"{TOKEN.upper()} "}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Xiaomi Humidifier P3"
    assert result["data"] == {**ENTRY_DATA, "token": TOKEN.upper()}
    assert result["result"].unique_id == UNIQUE_ID
    assert fake.hosts == [HOST]
    assert fake.closed == 1  # the probe connection is closed


@pytest.mark.parametrize(
    ("setup", "user_input", "error"),
    [
        ({"offline": True}, USER_INPUT, "cannot_connect"),
        ({"wrong_token": True}, USER_INPUT, "invalid_token"),
        ({}, {"host": HOST, "token": "1234"}, "invalid_token_format"),
        ({"model": "zhimi.humidifier.ca4"}, USER_INPUT, "wrong_model"),
        ({"mac": ""}, USER_INPUT, "unknown"),
    ],
)
async def test_user_flow_errors_and_recovery(
    hass: HomeAssistant, fake: FakeHumidifier, setup: dict, user_input: dict, error: str
) -> None:
    good = {name: getattr(fake, name) for name in setup}
    for name, value in setup.items():
        setattr(fake, name, value)
    flow_id = await _start(hass)
    result = await hass.config_entries.flow.async_configure(flow_id, user_input)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    for name, value in good.items():
        setattr(fake, name, value)
    result = await hass.config_entries.flow.async_configure(flow_id, USER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_same_device_twice_updates_the_first_entry(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id=UNIQUE_ID, data={**ENTRY_DATA, "host": "192.0.2.9"})
    entry.add_to_hass(hass)
    flow_id = await _start(hass)
    result = await hass.config_entries.flow.async_configure(flow_id, USER_INPUT)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data["host"] == HOST


async def test_dhcp_discovery_prefills_the_address(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_DHCP},
        data=DhcpServiceInfo(ip=HOST, hostname="xiaomi-humidifier-p3_mibt10fb", macaddress="c493bba010fb"),
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["data_schema"]({"token": TOKEN})["host"] == HOST

    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == UNIQUE_ID


async def test_dhcp_updates_the_address_of_a_known_device(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id=UNIQUE_ID, data=ENTRY_DATA)
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_DHCP},
        data=DhcpServiceInfo(
            ip="192.0.2.77", hostname="xiaomi-humidifier-p3_mibt10fb", macaddress="c493bba010fb"
        ),
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data["host"] == "192.0.2.77"
    assert entry.data["token"] == TOKEN


async def test_reconfigure_changes_address_and_token(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id=UNIQUE_ID, data=ENTRY_DATA)
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    assert result["data_schema"]({})["host"] == HOST

    fake.wrong_token = True
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["errors"] == {"base": "invalid_token"}

    fake.wrong_token = False
    new_token = "ffeeddccbbaa99887766554433221100"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "192.0.2.60", "token": new_token}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data["host"] == "192.0.2.60"
    assert entry.data["token"] == new_token
    assert entry.unique_id == UNIQUE_ID


async def test_reconfigure_refuses_another_device(hass: HomeAssistant, fake: FakeHumidifier) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id=UNIQUE_ID, data=ENTRY_DATA)
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    fake.mac = "AA:BB:CC:DD:EE:FF"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_device"
    assert entry.data == ENTRY_DATA
