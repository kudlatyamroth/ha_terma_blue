# Terma Blue - Home Assistant Integration

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)
[![GitHub release](https://img.shields.io/github/release/kudlatyamroth/ha_terma_blue.svg)](https://github.com/kudlatyamroth/ha_terma_blue/releases)
[![License](https://img.shields.io/github/license/kudlatyamroth/ha_terma_blue.svg)](LICENSE)

Home Assistant custom integration for **Terma Blue** electric heating elements over Bluetooth Low
Energy, without the Terma BlueLine app. Developed and tested with the **Terma KTX 4 Blue**.

> [!WARNING]
> Tested only with the **Terma KTX 4 Blue** (V1 protocol, first device class).
> **MOA Blue** should work in theory but is not confirmed. Other Terma Blue heaters (SOA, SKT4,
> V2 models) are untested and may not work.
> Heaters with V2 firmware or of the second device class are **read-only**: readings may be wrong
> and all writes are blocked. Home Assistant shows a Repairs warning for every heater that is not
> the tested kind. Please help add yours: see [Help add your heater](#help-add-your-heater).

This is an unofficial integration, not affiliated with or endorsed by Terma.

## Features

- **Two thermostats:** room temperature (15–30 °C) and element temperature (30–60 °C), each with
  off / heat and the presets manual, schedule and timer.
- **Mode select:** off, manual or schedule, each by room or by element temperature.
  Timer and antifreeze modes are shown while they are active.
- **Timer:** start from the thermostat (`terma_blue.start_timer`) or with the timer entities
  (duration, room / element temperature, what to do at the end); stop button; time left sensor.
- **Weekly schedule:** read from the heater and shown as one line of text you can edit, e.g.
  `mo-fr 7-22 24; sa-su 7-23 24` (room 24 °C; `45g` = element 45 °C; Polish day names work too).
  Saving uploads the whole week and reads it back. Sensors for the current target, the next change
  and the early start.
- **Heating time and energy:** the heater's heating counter and energy = heating time × rated power
  (set the rated power of your element in the options); reset button.
- **Clock sync:** the heater clock is set from Home Assistant when it drifts.
- **Diagnostics:** firmware / hardware version on the device page, power regulator, PID value,
  watchdog resets, raw payloads of every characteristic (diagnostic entities, some disabled by
  default).
- **Discovery:** heaters advertising `KTX4…`, `KTX 4…` or `MOA…` are found automatically;
  others can be picked by hand.
- **Safe writes:** every write is read back and logged in hex.
- English and Polish.

## Requirements

- Home Assistant 2026.12 or newer with Bluetooth: a local adapter or an ESPHome Bluetooth proxy.
- The heater paired once with the adapter or proxy (see [Pairing](#pairing)).
- Only one Bluetooth connection at a time: close the Terma app when Home Assistant polls.

⚠️ Never run the heating element dry: the radiator must always be filled with fluid.

## Installation

### Marketplace / HACS

Home Assistant 2026.11 and newer has HACS built in as the **Marketplace**; older versions use
the HACS integration. The steps are the same:

1. Marketplace (or HACS) → three dots → **Custom repositories** → add
   `https://github.com/kudlatyamroth/ha_terma_blue`, type **Integration**.
2. Search for **Terma Blue**, download, restart Home Assistant.

### Manual

Copy `custom_components/terma_blue/` to `config/custom_components/terma_blue/` and restart
Home Assistant.

## Pairing

The heater needs a one-time Bluetooth pairing (passkey `123456`). Hold the power button 3–5 s until
the Bluetooth LED blinks slowly to enter pairing mode.

A one-time pairing from an ESP32 with ESPHome worked with the KTX 4; the ESP32 then stays as the
Bluetooth proxy Home Assistant uses for the heater (the bond lives only there). `bluetoothctl` on
the Home Assistant host did not work here but is kept as an alternative. Step by step:
**[docs/esphome/README.md](docs/esphome/README.md)**.

## Setup

1. Home Assistant shows a discovered **KTX4 Blue TERMA**; click **Add**.
   If not: Settings → Devices & Services → Add Integration → **Terma Blue**, pick the heater.
2. Options (Configure on the integration):
   - **Rated power** of the element, 120–1000 W (default 200 W), for the energy sensor.
   - **Schedule refresh interval**, 0–336 h (default 72 h; 0 = only with the Refresh Schedule
     button). A schedule read keeps the heater busy for about 2 s.

The heater is polled every 5 minutes (with a small random delay).

## Usage

Example entity IDs are for a heater named `KTX4 Blue TERMA` with no area. Yours depend on the
area and name (e.g. `climate.bathroom_ktx4_blue_terma_room_temperature`); check them on the device
page.

Both thermostats side by side:

```yaml
type: horizontal-stack
cards:
  - type: thermostat
    entity: climate.ktx4_blue_terma_element_temperature
  - type: thermostat
    entity: climate.ktx4_blue_terma_room_temperature
```

Heat by element temperature at 50 °C (manual mode; setpoints cannot be changed in schedule modes
yet):

```yaml
- action: climate.set_preset_mode
  target:
    entity_id: climate.ktx4_blue_terma_element_temperature
  data:
    preset_mode: manual
- action: climate.set_temperature
  target:
    entity_id: climate.ktx4_blue_terma_element_temperature
  data:
    temperature: 50
```

Heat the room to 24 °C for 30 minutes, then return to the previous mode:

```yaml
action: terma_blue.start_timer
target:
  entity_id: climate.ktx4_blue_terma_room_temperature
data:
  minutes: 30
  temperature: 24
  at_end: return_to_previous
```

Fields left out are taken from the Timer Duration, Timer Room / Heater Temperature and After Timer
entities.

## Troubleshooting

### Integration Not Showing in the List

Check that the files are in `custom_components/terma_blue/`, restart Home Assistant and reload
the browser page (Ctrl+F5).

### "Already configured"

The heater is already added. Remove the old entry in Settings → Devices & Services and add it
again.

### "Unable to connect"

The heater accepts only one Bluetooth connection at a time: close the Terma app on your phone.
If the heater was never paired with Home Assistant, pair it first (see [Pairing](#pairing)).

### Multiple Heaters

Pair and add each heater separately; each one gets its own device and entities.

### Debug Logging

```yaml
logger:
  default: info
  logs:
    custom_components.terma_blue: debug
```

Every read and write is logged with its raw hex bytes.

## Help Add Your Heater

Own another Terma Blue heater (MOA Blue, SOA, SKT4, a V2 model)? Open an
[issue](https://github.com/kudlatyamroth/ha_terma_blue/issues) with:

1. **HA debug log** (see [Debug Logging](#debug-logging)) covering a few polls.
2. **App diagnostics screenshots:** Terma Blue app → heater → Diagnostics, the whole screen with
   the "raw frame", in two states (heating and not heating), with the time of each.
3. **Android Bluetooth HCI snoop log**, if you can: Developer options → *Enable Bluetooth HCI
   snoop log*, turn Bluetooth off and on, use the app, then take a bug report from Developer
   options.
4. **Model, advertised name**, what works and what does not.

Close the app before Home Assistant polls (one connection at a time).

## How It Works

The heater exposes the GATT service `d97352b0-d19e-11e2-9e96-0800200c9a66`. Room and element
temperatures, mode, timer, heating counter, clock, schedule and diagnostics live in its
characteristics. Every byte layout, with its evidence (captures or the BlueLine app source), is in
[docs/protocol/KTX4_BLE.md](docs/protocol/KTX4_BLE.md).

## Development

Needs [uv](https://docs.astral.sh/uv/) and [just](https://just.systems/):

```bash
just sync       # dev environment (.venv)
just test       # tests
just py-check   # ruff + ty
just deploy     # copy to Home Assistant over SSH and restart
```

Work is spec-driven: see `AGENTS.md`, `PLAN.md` and `docs/specs/`.

### Releases

Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/) (`just cz check`
checks the branch, CI checks every pull request). Merging into `main` releases by itself: `fix:` /
`perf:` → patch, `feat:` → minor (`docs:`, `chore:`, `ci:`, `refactor:`, `test:` alone → no release).
The workflow bumps `pyproject.toml` and `manifest.json`, adds the CHANGELOG section, tags `vX.Y.Z`
and creates the GitHub release. Use a merge commit or rebase; with squash only the pull request
title counts, so it must be a Conventional Commit too.

To choose the version yourself (e.g. the first stable 1.0.0), add a footer line to one commit of
the pull request:

```
feat: first stable release

Release-As: 1.0.0
```

A breaking change (`feat!:` or a `BREAKING CHANGE:` footer) bumps the major version.

## Credits

A fork of [johnfromul/terma_moa_blue](https://github.com/johnfromul/terma_moa_blue) by
@johnfromul. Full thanks in [CREDITS.md](CREDITS.md).

## License

MIT, see [LICENSE](LICENSE). Use at your own risk.
