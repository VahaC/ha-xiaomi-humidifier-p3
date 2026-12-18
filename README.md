# Xiaomi Humidifier P3

[![Version 0.1.0](https://img.shields.io/badge/version-0.1.0-blue)](CHANGELOG.md)
[![Validate](https://github.com/VahaC/ha-xiaomi-humidifier-p3/actions/workflows/validate.yml/badge.svg)](https://github.com/VahaC/ha-xiaomi-humidifier-p3/actions/workflows/validate.yml)
[![Tests](https://github.com/VahaC/ha-xiaomi-humidifier-p3/actions/workflows/tests.yml/badge.svg)](https://github.com/VahaC/ha-xiaomi-humidifier-p3/actions/workflows/tests.yml)

A Home Assistant custom integration for the **Xiaomi Humidifier P3** (`xiaomi.humidifier.p3`,
the Mijia Pure Smart Humidifier 3). It controls the humidifier **over your local network**, with
no Xiaomi cloud in the path, and ships with its own dashboard card.

What you get:

- one `humidifier` entity with the modes **Constant humidity**, **Sleep**, **Strong** and two
  extra ones, **Clean sleep** and **Clean strong**, which run the filter-drying fan in a loop
  (see [The clean loop](#the-clean-loop));
- sensors for humidity, filter life, drying time left, faults and low water;
- switches for the child lock, the screen, the buzzer and the over-wet protection, the screen
  brightness, the switch-off timer and a button that resets the filter counter;
- a dashboard card with three layouts that needs nothing but the humidifier entity.

The integration talks miIO (UDP port 54321) with its own small client. It needs no extra Python
packages and no other integration.

![The card in its three layouts: ring, compact and tank](docs/images/card-layouts.png)

More in [Screenshots](#screenshots).

## Requirements

- Home Assistant 2025.1 or newer (tested with 2026.10). The integration icon is shown from
  Home Assistant 2026.3.
- A Xiaomi Humidifier P3, model `xiaomi.humidifier.p3`. Other Xiaomi humidifiers are refused
  during setup.
- The humidifier and Home Assistant in the same network, and a **fixed IP address** for the
  humidifier in your router.
- The humidifier's **token**: see [Getting the token](#getting-the-token).

## Installation

### Marketplace (Home Assistant 2026.11 and newer)

Since Home Assistant 2026.11 the community store is built in as the **Marketplace**
(Settings → Marketplace). Until this integration is in the Marketplace catalog, add it from its
link:

[![Open your Home Assistant instance and open a repository inside the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=VahaC&repository=ha-xiaomi-humidifier-p3&category=integration)

1. Click the button above, or go to **Settings** → **Marketplace**, select **Add from link** in
   the upper-right corner, enter `VahaC/ha-xiaomi-humidifier-p3` (or the full GitHub URL) under
   **GitHub link** and select **Add**. If you are asked for the type, choose *Integration*.
   Adding a repository by link needs GitHub to be connected to the Marketplace (Settings →
   Devices & services → Marketplace → ⋮ → Reconfigure).
2. On the repository page select **Install**, check the version and select **Install** again.
3. If Home Assistant needs a restart, a repair under **Settings** → **System** → **Repairs**
   asks for it and can restart for you. Then start the setup:

   [![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=xiaomi_humidifier_p3)

   or Settings → Devices & services → *Add integration* → **Xiaomi Humidifier P3**.

The dashboard card is part of the integration and registers itself; there is nothing to install
for it separately.

> **Home Assistant 2026.10 or older:** use HACS → ⋮ → *Custom repositories*, add
> `https://github.com/VahaC/ha-xiaomi-humidifier-p3` with the type *Integration*, download
> **Xiaomi Humidifier P3** and restart Home Assistant
> ([open in HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=VahaC&repository=ha-xiaomi-humidifier-p3&category=integration)).

### Manual

1. Download the source code of the latest
   [release](https://github.com/VahaC/ha-xiaomi-humidifier-p3/releases) (or of the `main`
   branch).
2. Copy the folder `custom_components/xiaomi_humidifier_p3` into `<config>/custom_components/`,
   so that `<config>/custom_components/xiaomi_humidifier_p3/manifest.json` exists. The dashboard
   card is already inside it (`frontend/xiaomi-humidifier-p3-card.js`).
3. Restart Home Assistant and add the integration as above.

## Setup

Add the integration and enter two values:

| Field      | What to enter                                                        |
|------------|----------------------------------------------------------------------|
| IP address | The humidifier's address in your network, for example `192.168.1.50` |
| Token      | 32 hexadecimal characters, see below                                 |

Home Assistant asks the humidifier for its model before it saves anything. The messages tell
the three usual problems apart: no answer at all (wrong address or another network), an answer
but not to this token (wrong token), or a device that is not a P3.

When the humidifier gets a new address from the router, Home Assistant follows it on its own
(DHCP discovery). To change the address or the token by hand, open the integration →
⋮ → **Reconfigure**.

### Getting the token

The token is a secret that the humidifier shares with the Mi Home app. It is created when the
humidifier is paired, and **it changes every time you pair it with Mi Home again**. You need it
once.

- **With [Xiaomi Miot Auto](https://github.com/al-one/hass-xiaomi-miot) (hass-xiaomi-miot)
  installed and signed in to your Xiaomi account:** Developer tools → Actions →
  `xiaomi_miot.get_token`, put the humidifier's IP address or a part of its name into *name* and
  run it. The answer contains the token.
- **Without it:**
  [Xiaomi Cloud Tokens Extractor](https://github.com/PiotrMachowski/Xiaomi-cloud-tokens-extractor)
  signs in to your Xiaomi account and lists the token and the IP address of every device.

Both ways ask the Xiaomi cloud once, because that is where the token is stored. After that the
integration does not use the cloud.

## Entities

| Entity                                         | What it is                                                              |
|------------------------------------------------|-------------------------------------------------------------------------|
| `humidifier.xiaomi_humidifier_p3`              | On/off, mode, target humidity (40–70 %), current humidity               |
| `sensor.…_humidity`                            | Current humidity                                                        |
| `sensor.…_filter_drying_time_left`             | Minutes the fan keeps drying the filter after the humidifier turned off |
| `binary_sensor.…_low_water`                    | On when the tank needs a refill                                         |
| `sensor.…_filter_life`                         | Filter life left, %                                                     |
| `sensor.…_fault`                               | No faults, motor fault, pump fault, pump failure, paused                |
| `switch.…_child_lock`                          | Locks the buttons on the device                                         |
| `switch.…_screen`, `select.…_screen_brightness`| The display and its brightness (dim, normal)                            |
| `switch.…_buzzer`                              | The beep on commands                                                    |
| `switch.…_over_wet_protection`                 | The device's own protection against over-humidifying                    |
| `number.…_switch_off_timer`                    | Minutes until the device turns itself off (0–480, 0 = no timer)         |
| `button.…_reset_filter_life`                   | Sets the filter counter back to 100 % after you changed the filter      |

The state is read every 15 seconds. Two missed readings in a row are tolerated; after the third
the entities become unavailable until the humidifier answers again.

### Modes

`humidifier.set_mode` accepts these values:

| Mode           | What the device does                                                     |
|----------------|--------------------------------------------------------------------------|
| `constant`     | Holds the target humidity                                                |
| `sleep`        | Quiet, low output                                                        |
| `strong`       | Full output                                                              |
| `clean_sleep`  | Starts [the clean loop](#the-clean-loop) with quiet pulses               |
| `clean_strong` | Starts the clean loop with full-power pulses                             |

Selecting `constant`, `sleep` or `strong` also turns the humidifier on. `humidifier.turn_off`
turns it off and ends the clean loop.

```yaml
action: humidifier.set_mode
target:
  entity_id: humidifier.xiaomi_humidifier_p3
data:
  mode: clean_sleep
```

## The clean loop

When the P3 is turned off, its fan keeps running for about half an hour to dry the filter. The
**clean** modes use that: the humidifier is kept in this fan-only state for as long as you want,
which dries the filter and moves air without adding humidity.

The device has no command for it, so the integration does what you would do by hand:

1. It turns the humidifier on, selects *Sleep* or *Strong*, and turns it off again a few seconds
   later (a *pulse*). The device then starts its drying countdown.
2. It watches the countdown. When less than 10 minutes are left, it pulses again.
3. It repeats that until you stop it.

While the loop runs, the `humidifier` entity is **on**, its mode is `clean_sleep` or
`clean_strong` and its `action` attribute is `drying`, although the device itself reports
"off" between the pulses.

The loop stops:

| When                                                             | Reason        | Notification |
|------------------------------------------------------------------|---------------|--------------|
| You turn the humidifier off or select another mode in Home Assistant | `user`    | no           |
| Somebody turns the humidifier on with its button or in Mi Home   | `manual`      | no           |
| The tank runs out of water (the device will not dry without it)  | `low_water`   | yes          |
| Five pulses in a row did not start the drying countdown          | `gave_up`     | yes          |
| The humidifier could not be turned off after a pulse             | `unreachable` | yes          |

The loop is part of the integration, not a set of automations: it survives a restart of Home
Assistant and continues where it stopped. A clean mode cannot be started while the tank is
empty.

### Reacting to a stopped loop

Every stop except your own (`user`) fires the event `xiaomi_humidifier_p3_clean_stopped`:

```yaml
event_type: xiaomi_humidifier_p3_clean_stopped
data:
  entry_id: 01JF…
  device_id: 4f0c…
  reason: low_water   # manual, low_water, gave_up or unreachable
```

For example, a message to your phone when the loop ends because of water:

```yaml
automation:
  - alias: "Humidifier: clean loop stopped"
    triggers:
      - trigger: event
        event_type: xiaomi_humidifier_p3_clean_stopped
        event_data:
          reason: low_water
    actions:
      - action: notify.mobile_app_my_phone
        data:
          message: "The humidifier needs water, the clean loop stopped."
```

For a plain "refill the water" reminder that does not depend on the loop, trigger on
`binary_sensor.xiaomi_humidifier_p3_low_water` turning on.

## Card

The card finds everything it needs from the humidifier entity: water, filter, drying time, child
lock and screen belong to the same device and are looked up automatically.

Add it from the dashboard editor (**Add card** → *Xiaomi Humidifier P3*) or in YAML:

```yaml
type: custom:xiaomi-humidifier-p3-card
entity: humidifier.xiaomi_humidifier_p3
```

| Option           | Default        | What it does                                              |
|------------------|----------------|-----------------------------------------------------------|
| `entity`         | required       | The humidifier entity of this integration                 |
| `name`           | entity name    | Title of the card                                         |
| `layout`         | `ring`         | `ring`, `compact` or `tank`                               |
| `filter_warning` | `15`           | Filter life (%) below which the filter chip turns orange  |

The colours follow your theme. To override them, set these CSS variables in a theme or with
card-mod: `--p3-on-color`, `--p3-off-color`, `--p3-fan-color`, `--p3-clean-color`.

The card is in English and Ukrainian and follows the language of your Home Assistant profile.

### Screenshots

Every picture shows the three layouts side by side: `ring`, `compact` and `tank`.

**Strong mode**

![Strong mode in the three layouts](docs/images/card-layouts.png)

**Constant humidity**, with the target on the ring, on the bar and as a slider

![Constant humidity mode with the target humidity](docs/images/card-constant.png)

**Clean loop running**, with the minutes of filter drying that are left

![Clean sleep mode with 27 minutes of drying left](docs/images/card-clean.png)

**Turned off, the fan still dries the filter**

![The humidifier is off and dries its filter for 24 more minutes](docs/images/card-drying.png)

**Off with an empty tank**: the water chip turns into a warning

![The humidifier is off and asks for a water refill](docs/images/card-low-water.png)

**Dark theme**

![Constant humidity mode in the dark theme](docs/images/card-dark.png)

**Dark theme, Ukrainian, clean loop running**

![Clean loop in the dark theme with the Ukrainian translation](docs/images/card-dark-clean-uk.png)

## Migrating from xiaomi-p3-humidifier-card

The earlier setup around
[xiaomi-p3-humidifier-card](https://github.com/VahaC/xiaomi-p3-humidifier-card) used
hass-xiaomi-miot plus scripts, automations and helpers for the clean loop. This integration
replaces all of that. Both can run side by side, so you can switch without a gap:

1. Install this integration and set it up (the token is the same one hass-xiaomi-miot uses).
2. Turn the old clean loop off (`input_boolean.p3_clean_loop`) and **disable the old clean-loop
   automations** before you try the new clean modes. Two loops driving one device fight each
   other.
3. Add the new card (`custom:xiaomi-humidifier-p3-card`) next to the old one and check that the
   modes, the clean loop and the chips work.
4. Move your own automations to the new entities: the humidifier is now
   `humidifier.xiaomi_humidifier_p3`, low water is `binary_sensor.…_low_water`, and "start the
   clean loop" is `humidifier.set_mode` with `clean_sleep` or `clean_strong`.
5. Remove what is no longer needed:
   - scripts `p3_clean_pulse`, `p3_clean_start_sleep`, `p3_clean_start_strong`, `p3_clean_stop`,
     `p3_mode_constant`, `p3_mode_sleep`, `p3_mode_strong`;
   - automations `p3_clean_start`, `p3_clean_supervisor`, `p3_clean_give_up`,
     `p3_clean_low_water`, `p3_clean_human_takeover`, `p3_clean_cleanup`,
     `p3_clean_live_mode_switch`;
   - helpers `input_boolean.p3_clean_loop`, `input_boolean.p3_pulsing`,
     `input_select.p3_clean_mode`, `input_number.p3_clean_fail`;
   - template sensors `sensor.p3_fan_dry_time` and `sensor.p3_water_status`;
   - the old card and its dashboard resource;
   - the humidifier's entry in hass-xiaomi-miot, if nothing else uses it.

## Without the Xiaomi cloud

The integration never contacts the cloud: every command and every reading goes directly to the
humidifier. The humidifier itself still talks to Xiaomi's servers while it has internet access,
and Mi Home keeps working next to Home Assistant.

You can block the humidifier's internet access in your router. Two things to know first:

- Reject the connections instead of silently dropping them. Some Xiaomi devices stop answering
  local commands while they wait for a cloud connection that never times out.
- This has not been tested on the P3 by the author. Try it and watch whether the entities stay
  available for a day before you rely on it.

## Troubleshooting

**"No answer from this address."** The address is wrong, the humidifier is off the network, or
it is in another network or VLAN than Home Assistant. miIO needs UDP port 54321 from Home
Assistant to the humidifier.

**"The device answers, but not to this token."** The token is wrong. It changes whenever the
humidifier is paired with Mi Home again; get the new one and enter it with **Reconfigure**.

**The entities are unavailable after the humidifier was re-paired.** Same cause; the integration
keeps retrying and says in its entry that the stored token is not accepted.

**The clean loop stops with "gave up".** The drying countdown did not start after five pulses.
Check that there is water in the tank and that the device shows no fault, then start the clean
mode again.

**The card is missing from the card picker.** Reload the page (Ctrl+F5). On a dashboard in YAML
mode the card is loaded as an extra module on the next page load; in the default storage mode it
is added to Settings → Dashboards → ⋮ → Resources.

**Checking the connection without Home Assistant.** `tools/probe.py` reads the model and the
state with the same client the integration uses. It asks for the token with hidden input and
changes nothing on the device:

```
python tools/probe.py 192.168.1.50
```

It needs Python 3.12 or newer and the `cryptography` package.

## Development

```
# Integration: lint and tests (Linux or macOS; Python 3.14)
pip install -r requirements_test.txt
ruff check custom_components tests tools
python -m pytest tests -q

# Card
cd card
npm ci
npm run typecheck && npm test && npm run build   # writes the bundle into the integration
npm run demo                                     # the card with simulated entities, port 5180
```

The screenshots in `docs/images` are taken from that demo: with `npm run demo` running, run
`python tools/screenshots.py` (needs Chrome or Edge and the `pillow` package).

The Home Assistant test harness does not run on Windows. Use Docker there:

```
docker run --rm -v "${PWD}:/src" -w /src python:3.14-slim sh -c "pip install -q -r requirements_test.txt && python -m pytest tests -q"
```

The version lives in several places that a test keeps equal: `manifest.json`,
`card/package.json`, `CARD_VERSION` in the card source, the built bundle, the version badge at
the top of this file and the heading in `CHANGELOG.md`.

## License

[MIT](LICENSE)
