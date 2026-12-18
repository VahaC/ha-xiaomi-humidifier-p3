"""Config flow: address and token, checked against the device."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_TOKEN
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
import voluptuous as vol

from .const import CONF_FIRMWARE, CONF_HARDWARE, CONF_MAC, DEFAULT_NAME, DOMAIN
from .device import MODEL, P3Device, P3Info
from .miio import MiioClient, MiioCommandTimeout, MiioError, MiioHandshakeError

TOKEN_GUIDE_URL = "https://github.com/VahaC/ha-xiaomi-humidifier-p3#getting-the-token"


def _schema(host: str = "", token: str = "") -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_HOST, default=host): TextSelector(),
            vol.Required(CONF_TOKEN, default=token): TextSelector(
                TextSelectorConfig(type=TextSelectorType.PASSWORD)
            ),
        }
    )


async def async_probe(host: str, token: str) -> tuple[P3Info | None, str | None]:
    """Talk to the device. Returns ``(info, None)`` or ``(None, error key)``."""
    try:
        client = MiioClient(host, token)
    except ValueError:
        return None, "invalid_token_format"
    device = P3Device(client)
    try:
        info = await device.async_info()
    except MiioHandshakeError:
        return None, "cannot_connect"
    except MiioCommandTimeout:
        return None, "invalid_token"
    except MiioError:
        return None, "unknown"
    finally:
        await device.async_close()
    if info.model != MODEL:
        return None, "wrong_model"
    if not info.mac:
        return None, "unknown"
    return info, None


def _entry_data(host: str, token: str, info: P3Info) -> dict[str, Any]:
    return {
        CONF_HOST: host,
        CONF_TOKEN: token,
        CONF_MAC: format_mac(info.mac),
        CONF_FIRMWARE: info.firmware,
        CONF_HARDWARE: info.hardware,
    }


class P3ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add or reconfigure one humidifier."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize."""
        self._discovered_host = ""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the address and the token."""
        errors: dict[str, str] = {}
        host = self._discovered_host
        token = ""
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            token = user_input[CONF_TOKEN].strip()
            info, error = await async_probe(host, token)
            if info is not None:
                await self.async_set_unique_id(format_mac(info.mac), raise_on_progress=False)
                self._abort_if_unique_id_configured(updates={CONF_HOST: host, CONF_TOKEN: token})
                return self.async_create_entry(title=DEFAULT_NAME, data=_entry_data(host, token, info))
            errors["base"] = error or "unknown"
        return self.async_show_form(
            step_id="user",
            data_schema=_schema(host, token),
            errors=errors,
            description_placeholders={"token_guide_url": TOKEN_GUIDE_URL},
        )

    async def async_step_dhcp(self, discovery_info: DhcpServiceInfo) -> ConfigFlowResult:
        """A humidifier appeared on the network, or a known one changed its address."""
        await self.async_set_unique_id(format_mac(discovery_info.macaddress))
        self._abort_if_unique_id_configured(updates={CONF_HOST: discovery_info.ip})
        self._discovered_host = discovery_info.ip
        self.context["title_placeholders"] = {"name": DEFAULT_NAME, "host": discovery_info.ip}
        return await self.async_step_user()

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Change the address or the token of an existing entry."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        host = entry.data[CONF_HOST]
        token = entry.data[CONF_TOKEN]
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            token = user_input[CONF_TOKEN].strip()
            info, error = await async_probe(host, token)
            if info is not None:
                await self.async_set_unique_id(format_mac(info.mac), raise_on_progress=False)
                self._abort_if_unique_id_mismatch(reason="wrong_device")
                return self.async_update_reload_and_abort(entry, data_updates=_entry_data(host, token, info))
            errors["base"] = error or "unknown"
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_schema(host, token),
            errors=errors,
            description_placeholders={"token_guide_url": TOKEN_GUIDE_URL},
        )
