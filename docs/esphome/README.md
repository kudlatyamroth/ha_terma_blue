# Pairing a Terma KTX 4 Blue with an ESP32 (ESPHome)

The heater accepts commands only over an encrypted, bonded Bluetooth link (passkey `123456`,
MITM protection). The bond is made once. This guide makes it from an ESP32 running ESPHome,
the way it worked with the KTX 4 here, and keeps the older `bluetoothctl` method as an
alternative.

Marked **(not tested)** = not tried on a real heater yet.

## How It Fits Together

```
Home Assistant (Terma Blue integration)
        │  ESPHome API
        ▼
ESP32 — active Bluetooth proxy, holds the bond
        │  encrypted BLE
        ▼
Terma KTX 4 Blue
```

- The bond is stored **only on the ESP32 that paired**. The integration asks that ESP32 to
  encrypt before every operation; without the bond every read fails.
- So the heater works only through that ESP32. A second Bluetooth adapter on the HA host never
  connected here.
- The heater takes **one connection at a time**: the Terma app on your phone keeps working
  (it has its own bond), but close it while Home Assistant polls.

## Requirements

- An ESP32 with ESPHome (tested with 2026.11.2 on an SMLIGHT SLZB-06mg24), added to Home
  Assistant as an **active** Bluetooth proxy, in range of the heater.
- The heater's MAC: Settings → Devices & Services → Bluetooth → Configure → Advertisement
  monitor, look for `KTX4 Blue TERMA`.
- If the Terma Blue integration is already added, disable it while pairing (not tested; avoids a
  second connection).

## 1. Add the Pairing Blocks

Take [`ktx4-pairing.yaml`](ktx4-pairing.yaml), set `ktx4_mac` and add its blocks to your ESP32
node config. Merge `substitutions:` and `logger:` with the ones you already have.

The blocks do three things:
- `esp32_ble: io_capability: keyboard_only` + `on_passkey_request` → reply `123456`;
- `on_connect` forces MITM encryption;
- a `ble_client` **sensor reading `d97352b1`**: reading a protected characteristic is what makes
  the heater ask for the passkey. Without it no pairing ever happens.

### SMLIGHT SLZB-06 (vendor Bluetooth package)

The node config that stays after pairing (owner's, key removed):

```yaml
substitutions:
  name: slzb-06mg24-ble
  friendly_name: SLZB-06mg24 - ble
  ktx4_mac: "XX:XX:XX:XX:XX:XX" # added for pairing

packages:
  SMLIGHT.SLZB-06(Bluetooth-only): "github://smlight-dev/slzb-06-fw-esphome/configs/bt.yaml"

esphome:
  name: ${name}
  name_add_mac_suffix: false
  friendly_name: ${friendly_name}

api:
  encryption:
    key: !secret api_key

# + logger, esp32_ble, ble_client and sensor from ktx4-pairing.yaml
```

### Plain ESP32 (not tested)

Same blocks on a node that is an active Bluetooth proxy:

```yaml
esp32:
  board: esp32dev

wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password

api:
  encryption:
    key: !secret api_key

ota:
  - platform: esphome

bluetooth_proxy:
  active: true

# + substitutions, logger, esp32_ble, ble_client and sensor from ktx4-pairing.yaml
```

## 2. Pair

1. Close the Terma app on your phone.
2. Put the heater into pairing mode: hold the **power button 3–5 s** until the **Bluetooth LED
   blinks slowly**.
3. Install the config on the ESP32 and open its logs. Expected, among others:
   - `Connected - forcing MITM encryption`
   - `Passkey requested - replying 123456`
   - `[S][sensor]: 'Terma KTX4 Pairing Trigger' >> 0` → **paired**.

## 3. Remove the Pairing Blocks

The pairing `ble_client` keeps the heater connected, so Home Assistant cannot reach it.

1. Remove `ble_client`, the `sensor`, the `ktx4_mac` substitution and `logger: level: DEBUG`
   (keep `esp32_ble` only if your config had it before).
2. Install again. The bond survives this (a plain "Install", no ESPHome update, worked here).

## 4. Add the Integration

Home Assistant shows a discovered **KTX4 Blue TERMA**: click **Add** (or enable the integration
again). See the main [README](../../README.md#setup).

## Alternative: `bluetoothctl` on the Home Assistant Host

Easier if it works, but it **did not work with the KTX 4 here**. These are the steps of the
original MOA Blue integration. The host adapter then has to be the one Home Assistant uses for
the heater (no ESP32 proxy closer to it).

In a terminal on the Home Assistant host (SSH add-on with access to the host Bluetooth):

```bash
bluetoothctl
power on
scan off                    # stops the scan log spam
pair XX:XX:XX:XX:XX:XX      # the heater's MAC; PIN / passkey: 123456
trust XX:XX:XX:XX:XX:XX
paired-devices              # the heater should be listed
quit
```

Restart Home Assistant and add the integration.

- The MOA notes disagree on pairing mode: try without it first, then with the Bluetooth LED
  blinking (hold power 3–5 s while `pair` runs).
- If `pair` fails: `remove XX:XX:XX:XX:XX:XX`, restart Bluetooth
  (`sudo systemctl restart bluetooth`), try again.

## Troubleshooting

| Symptom | Cause / fix |
| :--- | :--- |
| ESP32 connects, no passkey request | The pairing sensor is missing or has a wrong UUID; the app is connected; the heater is not in pairing mode. |
| Integration cannot connect after pairing | `ble_client` still in the ESP32 config; the Terma app is open; HA reaches the heater through another adapter / proxy that has no bond. |
| `ATT error 0x0e` or `failed to discover services` | The link is not encrypted: no bond on the adapter HA uses. Pair again. |
| Pairing has to be redone (not tested) | Remove the old bond on the ESP32 by erasing its flash (ESPHome web installer / `esptool erase_flash`), install the config with the pairing blocks again and repeat steps 2–3. |
