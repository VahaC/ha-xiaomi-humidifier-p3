"""strings.json, en.json and uk.json stay in sync; every raised key is translated."""

from __future__ import annotations

import json
from pathlib import Path
import re

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "xiaomi_humidifier_p3"
PLATFORMS = ("binary_sensor", "button", "humidifier", "number", "select", "sensor", "switch")


def _load(name: str) -> dict:
    return json.loads((PKG / name).read_text(encoding="utf-8"))


def _source(*names: str) -> str:
    paths = [PKG / name for name in names] if names else sorted(PKG.glob("*.py"))
    return "\n".join(path.read_text(encoding="utf-8") for path in paths)


def _keys(data: object, prefix: str = "") -> set[str]:
    if isinstance(data, dict):
        out: set[str] = set()
        for key, value in data.items():
            out |= _keys(value, f"{prefix}.{key}" if prefix else key)
        return out
    return {prefix}


def _placeholders(data: object, prefix: str = "") -> dict[str, set[str]]:
    if isinstance(data, dict):
        out: dict[str, set[str]] = {}
        for key, value in data.items():
            out.update(_placeholders(value, f"{prefix}.{key}" if prefix else key))
        return out
    return {prefix: set(re.findall(r"\{(\w+)\}", str(data)))}


def test_en_matches_strings() -> None:
    assert _load("translations/en.json") == _load("strings.json")


def test_uk_has_same_keys_and_placeholders() -> None:
    strings, uk = _load("strings.json"), _load("translations/uk.json")
    assert _keys(uk) == _keys(strings)
    assert _placeholders(uk) == _placeholders(strings)


def test_every_raised_translation_key_exists() -> None:
    exceptions = set(_load("strings.json")["exceptions"])
    raised = set(re.findall(r"translation_key=\"([a-z_]+)\"", _source("__init__.py", "coordinator.py")))
    assert raised == exceptions


def test_every_config_flow_error_and_abort_exists() -> None:
    config = _load("strings.json")["config"]
    source = _source("config_flow.py")
    errors = set(re.findall(r"return None, \"([a-z_]+)\"", source))
    assert errors, "pattern found nothing"
    assert errors == set(config["error"])
    aborts = set(re.findall(r"reason=\"([a-z_]+)\"", source)) | {
        "already_configured",
        "reconfigure_successful",
    }
    assert aborts == set(config["abort"])


def test_every_entity_has_a_name_and_the_icons_match() -> None:
    entity = _load("strings.json")["entity"]
    icons = _load("icons.json")["entity"]
    for platform in PLATFORMS:
        source = _source(f"{platform}.py")
        used = set(re.findall(r"translation_key\s*=\s*\"([a-z_]+)\"", source))
        assert used, platform
        assert used == set(entity[platform]), platform
        assert set(icons.get(platform, {})) <= used, platform


def test_humidifier_modes_and_enum_states_are_translated() -> None:
    entity = _load("strings.json")["entity"]
    modes = entity["humidifier"]["humidifier"]["state_attributes"]["mode"]["state"]
    assert set(modes) == {"constant", "sleep", "strong", "clean_sleep", "clean_strong"}
    assert set(entity["sensor"]["fault"]["state"]) == {
        "no_faults",
        "motor_fault",
        "pump_fault",
        "pump_fail",
        "pause",
    }
    assert set(entity["select"]["screen_brightness"]["state"]) == {"dim", "normal"}


def test_no_urls_inside_translation_strings() -> None:
    """hassfest rejects URLs in strings; links go through description_placeholders."""
    for name in ("strings.json", "translations/en.json", "translations/uk.json"):
        text = (PKG / name).read_text(encoding="utf-8")
        assert "http://" not in text and "https://" not in text, name


def test_token_guide_is_linked_from_both_steps() -> None:
    for name in ("strings.json", "translations/uk.json"):
        steps = _load(name)["config"]["step"]
        for step in ("user", "reconfigure"):
            assert "{token_guide_url}" in steps[step]["description"], f"{name}: {step}"


def test_manifest_has_no_python_requirements() -> None:
    """The miIO client is part of the integration; only Home Assistant's own packages are used."""
    manifest = _load("manifest.json")
    assert manifest["requirements"] == []
    assert manifest["iot_class"] == "local_polling"
