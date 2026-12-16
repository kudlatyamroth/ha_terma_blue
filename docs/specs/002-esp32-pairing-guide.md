# SPEC-002: ESP32 / ESPHome pairing guide

- **Status:** ✅ Complete (2026-12-16)
- **Date Created:** 2026-12-08
- **Area:** Docs, ESPHome
- **Related:** `PLAN.md` stage 2, `docs/esphome/ktx4-pairing.yaml`

---

## 1. Summary & Motivation

The inherited guide pairs with `bluetoothctl`, which did not work for the KTX 4. What worked
(owner, 2026-12-08) is a one-time pairing from an ESP32 running ESPHome, after which the ESP32's
`ble_client` config is removed and the Terma integration in HA talks to the device through the ESP32.

How it works, as observed:
1. `esp32_ble: io_capability: keyboard_only` + `on_passkey_request` → `passkey_reply: 123456`.
2. `on_connect` forces MITM encryption (`esp_ble_set_encryption(..., ESP_BLE_SEC_ENCRYPT_MITM)`).
3. **Key:** a `ble_client` sensor that reads characteristic `d97352b1`. Reading a protected
   characteristic is what triggers the passkey request; without it the device never asks to pair.
4. Success = with `logger: level: DEBUG`, a line like
   `[S][sensor]: 'Terma KTX4 Pairing Trigger' >> 0`.
5. Remove the `ble_client` / `sensor` blocks, reflash, enable the Terma integration in HA.

Settled since the draft (2026-12-16):
- Architecture: the HA integration connects through the ESP32 Bluetooth proxy (PLAN stage 2,
  point 5). The ESP32 holds the bond; the integration calls `client.pair()` before every
  operation, which makes the ESP32 encrypt with that bond (LESSONS 2026-12-15, `api.py`).
  Without the stored bond on the ESP32 every read fails.
- Domain `terma_blue`; README already has a short "Pairing" section (SPEC-001 step 5) that
  links here.

## 2. Non-Negotiables Checklist

- [x] No code changes, no BLE writes.
- [ ] Every claim in the guide is either observed by the owner or marked as an assumption.

## 3. Affected Files

- `docs/esphome/ktx4-pairing.yaml` (done: owner's YAML, MAC via `substitutions`; header comment
  points to the guide)
- `docs/esphome/README.md` → full guide
- `PAIRING_GUIDE.md` → removed; its content moves to `docs/esphome/README.md`
  (one guide, no MOA `bluetoothctl` text; README links straight to `docs/esphome/`)
- `README.md` "Pairing" section: links updated
- `docs/LESSONS.md`, `docs/STATUS.md`, `PLAN.md` (stage 2 ✅, point 5 marked as decided)

## 4. Technical Design

Guide outline (`docs/esphome/README.md`):
1. Why an ESP32: the heater needs an encrypted bond (MITM, passkey `123456`); `bluetoothctl` did
   not work here; the ESP32 that pairs must be the proxy HA uses for the heater afterwards.
2. Requirements: ESP32 with ESPHome (tested 2026.11.2) as an **active** Bluetooth proxy in HA;
   KTX 4 in range; the heater's MAC (HA → Bluetooth → advertisement monitor, `KTX4 Blue TERMA`).
3. Two ways to add the pairing blocks:
   a. plain ESP32: `bluetooth_proxy: active: true` + the blocks;
   b. SMLIGHT SLZB-06 (vendor package `bt.yaml`): add the blocks to the node YAML next to the
      package (example from the owner's config).
4. Pairing mode: hold power 3–5 s until the Bluetooth LED blinks slowly; close the Terma app.
5. Flash, watch logs: `Passkey requested` → `forcing MITM encryption` → sensor `>> 0` = paired.
6. Remove the `ble_client` + `sensor` blocks (and `logger: DEBUG`), reflash. The bond stays on the
   ESP32 (survives the reflash).
7. Add the integration in HA (discovery card).
8. Alternative: `bluetoothctl` on the HA host (owner, 2026-12-16: keep it, it may work for
   others and is easier). The upstream MOA steps, marked: did not work with the owner's KTX 4;
   the host adapter must then be the one HA uses for the heater.
9. Troubleshooting: no passkey request (sensor missing / wrong UUID / app connected); integration
   cannot connect (`ble_client` still in the config, app open, HA uses another adapter/proxy);
   re-pairing.

Claims not observed by the owner are marked "(not tested)" in the guide.

## 5. Owner Answers (2026-12-08)

| # | Question | Answer |
| :--- | :--- | :--- |
| 1 | Config that stays after pairing? | Active Bluetooth proxy. Owner's ESP32 is an **SMLIGHT SLZB-06mg24** running the vendor ESPHome package `github://smlight-dev/slzb-06-fw-esphome/configs/bt.yaml` (Bluetooth-only); the pairing blocks were merged into that node temporarily. Guide must cover both: SLZB-06 and a plain ESP32 with `bluetooth_proxy: active: true`. |
| 2 | Pairing mode on KTX 4? | Hold the **power button ~3–5 s**; the **Bluetooth LED starts blinking slowly**. |
| 3 | Why remove `ble_client`? | The heater accepts **only one connection at a time**; `ble_client` keeps it open, so the HA integration cannot connect. |
| 4 | ESPHome version | **2026.11.2** |
| 5 | Advertised name | **`KTX4 Blue TERMA`** — match names containing `KTX4` or `KTX 4`. |

### Owner Answers (2026-12-16)

| # | Question | Answer |
| :--- | :--- | :--- |
| 6 | Other adapters / proxies that see the heater? | A second adapter on the HA host; HA **never managed to connect** through it. Only the pairing ESP32 works. |
| 7 | Reflash after removing the pairing blocks? | Plain "Install" (no ESPHome update); HA connected right away, no new pairing. The bond survives a reflash. |
| 8 | Ever had to pair again? | Not so far → re-pairing stays "(not tested)" in the guide. |
| 9 | Phone app still works next to HA? | Yes (one connection at a time). |
| 10 | SLZB-06 node YAML | Given on 2026-12-08 (answer 1, but only described in this spec then); what stays after pairing: |

```yaml
substitutions:
  name: slzb-06mg24-ble
  friendly_name: SLZB-06mg24 - ble

packages:
  SMLIGHT.SLZB-06(Bluetooth-only): "github://smlight-dev/slzb-06-fw-esphome/configs/bt.yaml"

esphome:
  name: ${name}
  name_add_mac_suffix: false
  friendly_name: ${friendly_name}

api:
  encryption:
    key: !secret api_key # the owner's key, removed
```

During pairing the blocks from `ktx4-pairing.yaml` were added below this (the `ktx4_mac`
substitution merged into the existing `substitutions:`).

## 6. Verification Plan

- [x] Owner reads the guide and confirms it matches what they did (2026-12-16).
- [ ] Optional: owner re-pairs from scratch following only the guide (re-pairing stays "(not tested)" until then).

## 7. Step-by-Step Checklist

- [x] **Step 1:** Save the working YAML (`docs/esphome/ktx4-pairing.yaml`).
- [x] **Step 2:** (2026-12-16; how it fits together, requirements, pairing blocks for SLZB-06 (owner's YAML) and a plain ESP32 (not tested), pair, remove blocks, add integration, `bluetoothctl` alternative from the MOA guide (did not work here), troubleshooting; re-pairing by erasing the ESP32 flash marked not tested) Write `docs/esphome/README.md` with the owner's answers (questions 6–10).
- [x] **Step 3:** (2026-12-16; README "Pairing" links the guide and says the bond lives on the ESP32; AGENTS router updated; PLAN mentions left as history) Remove `PAIRING_GUIDE.md`, update links in README "Pairing" and the YAML header.
- [x] **Step 4:** (2026-12-16) LESSONS + STATUS update.

## 8. Retro

- **Obstacles:** `bluetoothctl` pairing (the inherited method) did not work; the ESP32 connected
  but never asked for the passkey; the pairing `ble_client` blocked HA; the draft waited a week and
  the owner's node YAML had been kept only as a description.
- **Root cause & solution:** the heater asks for the passkey only on access to a protected
  characteristic → pairing sensor on `d97352b1`; one connection at a time → remove the pairing
  blocks; the bond lives on the ESP32 and `pair()` in every connection uses it → that ESP32 stays
  the proxy. One guide in `docs/esphome/README.md`, unobserved claims marked "(not tested)".
- **Entries added to `docs/LESSONS.md`:** the pairing entries of 2026-12-08 / 2026-12-15 already
  covered the mechanism; added: the bond lives only on the pairing ESP32.
