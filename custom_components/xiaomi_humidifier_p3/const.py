"""Constants."""

from __future__ import annotations

from datetime import timedelta

from .device import Mode

DOMAIN = "xiaomi_humidifier_p3"

CONF_MAC = "mac"
CONF_FIRMWARE = "firmware"
CONF_HARDWARE = "hardware"

DEFAULT_NAME = "Xiaomi Humidifier P3"
MANUFACTURER = "Xiaomi"
MODEL_NAME = "Humidifier P3"

SCAN_INTERVAL = timedelta(seconds=15)
# Failed readings in a row that are tolerated before the entities become unavailable.
MAX_MISSED_UPDATES = 2

STORAGE_VERSION = 1

EVENT_CLEAN_STOPPED = f"{DOMAIN}_clean_stopped"

# Card served by the integration.
STATIC_URL_PATH = f"/{DOMAIN}_static"
CARD_FILENAME = "xiaomi-humidifier-p3-card.js"

# Humidifier modes as Home Assistant sees them.
MODE_CONSTANT = "constant"
MODE_SLEEP = "sleep"
MODE_STRONG = "strong"
MODE_CLEAN_SLEEP = "clean_sleep"
MODE_CLEAN_STRONG = "clean_strong"

NATIVE_MODES: dict[str, Mode] = {
    MODE_CONSTANT: Mode.CONSTANT,
    MODE_SLEEP: Mode.SLEEP,
    MODE_STRONG: Mode.STRONG,
}
CLEAN_MODES: dict[str, Mode] = {
    MODE_CLEAN_SLEEP: Mode.SLEEP,
    MODE_CLEAN_STRONG: Mode.STRONG,
}
MODES: list[str] = [*NATIVE_MODES, *CLEAN_MODES]
