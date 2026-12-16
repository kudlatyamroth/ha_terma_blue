# Terma Blue

Control Terma Blue electric heating elements from Home Assistant over Bluetooth Low Energy,
without the Terma BlueLine app. Developed and tested with the **Terma KTX 4 Blue**.

> [!WARNING]
> Tested only with the **Terma KTX 4 Blue** (V1 protocol, first device class).
> **MOA Blue** should work in theory but is not confirmed. Other Terma Blue heaters (SOA, SKT4,
> V2 models) are untested and may not work.
> Heaters with V2 firmware or of the second device class are **read-only**: readings may be wrong
> and all writes are blocked. Home Assistant shows a Repairs warning for every heater that is not
> the tested kind.

## Features

- Room and element thermostats with manual, schedule and timer presets
- Weekly schedule as editable text, timer, heating time and energy
- Clock sync, firmware version and diagnostics
- Automatic discovery; English and Polish

## Before You Start

- Bluetooth in Home Assistant (local adapter or ESPHome Bluetooth proxy)
- The heater paired once (passkey `123456`); see the README, section "Pairing"
- Close the Terma app while Home Assistant polls (one connection at a time)

⚠️ Never run the heating element dry: the radiator must always be filled with fluid.

[Documentation](https://github.com/kudlatyamroth/ha_terma_blue) ·
[Report an issue / help add your heater](https://github.com/kudlatyamroth/ha_terma_blue/issues) ·
[Credits](https://github.com/kudlatyamroth/ha_terma_blue/blob/main/CREDITS.md)

Unofficial integration, not affiliated with or endorsed by Terma. A fork of
[johnfromul/terma_moa_blue](https://github.com/johnfromul/terma_moa_blue).
