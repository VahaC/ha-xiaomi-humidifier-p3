# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-18

First version.

### Added

- Integration `xiaomi_humidifier_p3` for the Xiaomi Humidifier P3 (`xiaomi.humidifier.p3`):
  local control over miIO (UDP 54321) with its own client, no Xiaomi cloud and no extra Python
  packages.
- Setup from the UI with the IP address and the token; other models are refused. The messages
  tell a wrong address, a wrong token and a wrong model apart. DHCP discovery follows a changed
  address; **Reconfigure** changes the address or the token.
- `humidifier` entity with target humidity (40–70 %) and the modes Constant humidity, Sleep,
  Strong, Clean sleep and Clean strong.
- Clean loop inside the integration: it keeps the humidifier in its fan-only filter drying by
  pulsing it on and off, checks on every reading, survives a restart of Home Assistant, and
  stops on low water, after five pulses that did not start drying, or when somebody turns the
  humidifier on by hand. A stop fires the event `xiaomi_humidifier_p3_clean_stopped` with the
  reason; low water, giving up and an unreachable device also create a notification.
- Sensors: humidity, filter life, filter drying time left, fault; binary sensor: low water.
- Switches: child lock, screen, buzzer, over-wet protection; select: screen brightness; number:
  switch-off timer; button: reset filter life.
- Diagnostics with the address, the token and the MAC address redacted.
- English and Ukrainian translations.
- Dashboard card `custom:xiaomi-humidifier-p3-card`, shipped with the integration and
  registered automatically: three layouts (ring, compact, tank), mode and clean buttons, target
  humidity, chips for water, filter, child lock and screen. It needs only the humidifier entity.
- `tools/probe.py`: a read-only check of the connection without Home Assistant.
- Integration icon, and screenshots of the card in the README.

[0.1.0]: https://github.com/VahaC/ha-xiaomi-humidifier-p3/releases/tag/v0.1.0
