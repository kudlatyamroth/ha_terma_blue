# SPEC-010: Other Terma Blue variants (V2 firmware, second device class, fil pilote)

- **Status:** Approved (2026-12-17, all three variants; work not started). Owner 2026-12-17: reads only; no device data available, so 100 % from the app source; writes only after a user sends a diagnostics file.
- **Date Created:** 2026-12-17
- **Area:** Protocol, Integration code, Docs
- **Related:** `docs/protocol/APP_ANALYSIS.md`, `docs/protocol/KTX4_BLE.md`, SPEC-001 (model check,
  read-only rule), SPEC-008 (b8), README "Help add your heater"

---

## 1. Summary & Motivation

Today the integration fully supports one variant: the owner's KTX 4 Blue (V1 protocol, first
device class). Everything else is either "untested" (V1 with another name; works like KTX 4,
Repairs warning) or **read-only** (V2 firmware or second device class), and read-only still
decodes with the V1 rules, so the values shown may be wrong.

The BlueLine app source tells us how the other variants differ. This spec turns that into:
1. a complete description of each variant in the protocol spec (from the app, status
   `verified (app)` / `hypothesis`);
2. reads decoded per variant, so a V2 or second-class heater shows correct values;
3. a one-file diagnostics download, so an owner of such a heater can send everything we need
   to verify it;
4. a path to writes per variant once someone with that hardware confirms the reads.

The owner has only the KTX 4 (V1, first class). No variant here can be checked on real hardware
by the owner; the owner's part is a regression check that KTX 4 still works.

## 2. What differs (known today)

| Variant | How it is detected | What differs | Source / status |
| :--- | :--- | :--- | :--- |
| **V2 firmware** | GATT service `D97302C1-D19E-11E2-9E96-0800200C9A66` present (`HeaterProtocol.forSession`) | The app's `HeaterCodecV2` overrides 7 codecs: **operating mode** (decode + encode), **heater temperature** (decode + encode), **timer** (decode + encode), **early start** (b7), **diagnostics** (b8, 60 bytes, other layout), **settings**. Room temperature, clock, counter (b4) and the schedule codec are shared with V1. Extra characteristics `D97302C2…C4`: window-opening sensor, temperature sensor data / assignment, settings | new app 2.0.1 (blutter asm); only the b8 V2 layout is described so far; the rest not decoded yet |
| **Second device class** | b8 byte 0 low nibble `0xF` | Heater target is not °C: old app shows the 30–60 value as percent power `(t − 30) × 100 / span`; new app's `TemperatureRules` give the heater target a **0–100** range for this class. Which of the two is on the wire: open question | both apps; conflicting, needs research |
| **Fil pilote** (French pilot wire) | mode byte `& 0x7F` in 40–79 | Mode byte carries an offset: ECO `40`, STOP `50`, ECO1 `60`, ECO2 `70`, COMFORT none; the rest is the normal mode (`45` = ECO + manual room) | old app only (`FilpiloteMode`); not found in the new app; `verified (app)` for decode, today we show `unknown_NN` |
| **Hardware type** | b8 byte 0 (MOA 2, SOA 3, KTX4 4, SKT4 5) | Used by the app only for firmware updates. Owner's KTX 4 reports 2 ("MOA"), so it does not name the model reliably | new app; not used for decoding |
| **`d97352b9`** | read in every poll by the new app | Meaning unknown (name stored in the heater, or receipt) | new app; needs a capture (owner can do this on KTX 4) |

## 3. Non-Negotiables Checklist

- [ ] Every variant rule goes into `docs/protocol/KTX4_BLE.md` (new "Variants" section) with a
      status before any decoder code; golden tests use the app's own rules / examples.
- [ ] V1 first-class decoding (KTX 4) does not change; all existing tests pass unchanged.
- [x] No new BLE writes in this spec (owner 2026-12-17): V2 / second class stay read-only;
      writes come in a later spec, only after a user sends a diagnostics file.
- [ ] Owner measurement steps written out (section 6).
- [ ] Python passes `ruff` + `ty` (`just py-check`).

## 4. Affected Files

- `docs/protocol/APP_ANALYSIS.md`: V2 codec, second class, `d97352b9` findings
- `docs/protocol/KTX4_BLE.md`: new "Variants" section (V2, second class, fil pilote)
- `custom_components/terma_blue/protocol.py`: V2 decoders, fil pilote in `decode_mode`,
  second-class heater target; variant picked once per connection (like the app)
- `custom_components/terma_blue/api.py`: detect V2 from the GATT services (today `protocol_v2`),
  read the extra V2 characteristics as raw payloads
- `custom_components/terma_blue/diagnostics.py` (new): HA "Download diagnostics" with variant,
  GATT services, raw hex of every characteristic, decoded values (MAC redacted)
- `custom_components/terma_blue/sensor.py`, `climate.py`, `select.py`: second-class heater target
  as percent; fil pilote states; V2-only sensors if the app defines them
- `custom_components/terma_blue/translations/`, `strings.json`: new states / Repairs text
- `tests/`: golden tests per variant, diagnostics test
- `README.md`: "Help add your heater" asks for the diagnostics file; supported-variants table

## 5. Technical Design

### Phase A — research (docs only)
No device data will come for now, so the app is the only source: every rule must be read from
the asm, never guessed, and each field gets `verified (app)` only when the app fully defines it.
Source: `local/bluelineble-2.0.1/blutter-out/asm/blueline_protocol/src/` (+ `pp.txt` lookups by
grep for constants and strings). Sizes (≈ tokens to read in full, chars / 3):

| File | Lines | ≈ tokens | Needed for |
| :--- | ---: | ---: | :--- |
| `protocol/heater_codec_v2.dart` | 2 266 | 37 k | all 7 V2 codecs |
| `protocol/heater_codec_v1.dart` | 1 967 | 32 k | diff only: the same functions, read per function, not whole |
| `protocol/heater_codec.dart` | 1 176 | 19 k | shared base (room temp, clock, counter) — only what V2 calls |
| `protocol/heater_protocol.dart` | 3 220 | 59 k | only `forSession`, `readAll`, `_readSensor`, `readHeaterTemperature`, `readSettings` (~10 k) |
| `domain/characteristics/operating_mode.dart` | 651 | 11 k | mode enum values |
| `domain/characteristics/diagnostics.dart` | 921 | 16 k | V2 b8 fields |
| `domain/characteristics/service_settings.dart` | 363 | 6 k | V2 settings |
| `domain/temperature_rules.dart` | 305 | 5 k | second class 0–100 |
| `domain/characteristics/sensor_payload.dart`, `telemetry.dart`, `heater_timer.dart` | 270 | 3 k | V2 sensors, timer |

Reading per function instead of whole files: ≈ 90–120 k tokens in total, split over the steps
below so that one step stays ≈ 25–40 k.
- Settle the second-class heater target: raw 30–60 shown as percent, or 0–100 on the wire.
- Check whether the new app still knows fil pilote (decode path of the mode byte).
- Status per field: `verified (app)` only when the app fully defines it, else `hypothesis`.

### Phase B — reads per variant
- `protocol.py`: a variant (`V1`, `V2`) chosen from the GATT services, plus the device class;
  each decoder dispatches on it, like `HeaterProtocol.forSession`. V1 code paths stay as they are.
- Fil pilote: `decode_mode` returns the base mode plus a fil pilote level; the mode sensor shows
  e.g. "ECO · manual room" instead of `unknown_45`.
- Second class: the element thermostat / sensors show percent power instead of °C.
- Read-only stays for V2 and second class; the Repairs text says values come from the app source
  and are not confirmed on a device, and asks for the diagnostics file.

### Phase C — diagnostics download
- `diagnostics.py` (HA platform, Settings → Devices → heater → Download diagnostics): variant,
  device class, hardware type, firmware text, GATT service / characteristic list, raw hex of
  b1–b9 and the V2 characteristics, decoded values, support level. MAC and name redacted with
  `async_redact_data`.
- README: one step instead of four for owners of other heaters (keep the HCI snoop log as
  optional).

### Phase D — writes per variant (not in this spec)
- A later spec, only when a user with that hardware sent diagnostics files in at least two
  states and the reads match the device (same rule as KTX 4: `verified` before writes).

## 6. Owner Measurements Needed

| # | Do | Record |
| :--- | :--- | :--- |
| 1 | After step 8: `just deploy` on KTX 4 | All entities as before, no `unknown_` states, no new Repairs warning |
| 2 | After step 9: Download diagnostics from the heater page | The file (I check it holds everything and no MAC) |
| 3 | Optional: capture `d97352b9` (raw sensor after phase B) in two states | Hex + what the app shows at that time |

## 7. Verification Plan

- [ ] `just py-check`
- [ ] `just test` (existing KTX 4 tests unchanged + golden tests per variant)
- [ ] hassfest + HACS (CI)
- [ ] Owner: KTX 4 regression (measurement 1), diagnostics file (measurement 2)
- [ ] Later, from users: a V2 / second-class / fil pilote heater confirms the reads

## 8. Step-by-Step Checklist

- [ ] **Step 1 (A, ≈ 30 k):** V2 detection and read order: `HeaterProtocol.forSession`,
      `readAll`, which characteristics V2 reads and which codec each one uses; V2 UUIDs
      (`ble_uuids.dart`).
- [ ] **Step 2 (A, ≈ 35 k):** V2 operating mode (decode) + heater temperature (decode), diffed
      against V1; mode enum from `operating_mode.dart`.
- [ ] **Step 3 (A, ≈ 25 k):** V2 timer, early start, settings (decode).
- [ ] **Step 4 (A, ≈ 30 k):** V2 b8 (60 bytes) field by field; V2 sensor payloads (window, room
      sensor).
- [ ] **Step 5 (A, ≈ 15 k):** second class (`temperature_rules.dart`: 0–100 on the wire or a
      display formula) and fil pilote (old app Java, already partly read; new app: present or not).
      Write the "Variants" section of `KTX4_BLE.md` with status per field.
- [ ] **Step 6 (B):** fil pilote decode + golden tests (V1 only, smallest).
- [ ] **Step 7 (B):** V2 reads per variant + golden tests; Repairs text.
- [ ] **Step 8 (B):** second-class percent display + golden tests; stop for measurement 1.
- [ ] **Step 9 (C):** diagnostics download (needed before any variant gets writes); stop for
      measurement 2.
- [ ] **Step 10:** README (supported variants, Help add your heater with the diagnostics file),
      full verification, LESSONS + STATUS update.

## 9. Owner Decisions Needed

1. ~~Writes on unconfirmed variants~~ — decided 2026-12-17: reads only; writes in a later spec
   after a user sends a diagnostics file.
2. ~~Scope~~ — decided 2026-12-17: all three variants (V2, second class, fil pilote).
3. ~~Order~~ — decided 2026-12-17 by the above: research and reads first, diagnostics download
   last (needed only when a user shows up).

## 10. Retro

- **Obstacles:**
- **Root cause & solution:**
- **Entries added to `docs/LESSONS.md`:**
