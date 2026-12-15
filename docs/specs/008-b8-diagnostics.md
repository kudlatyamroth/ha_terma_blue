# SPEC-008: b8 diagnostics as sensors

- **Status:** ✅ Complete (2026-12-15)
- **Date Created:** 2026-12-15
- **Area:** Protocol, Integration code
- **Related:** `docs/protocol/KTX4_BLE.md` (b8 row), captures 010, 011, 014–019, `APP_ANALYSIS.md`

---

## 1. Summary & Motivation

HA reads b8 (44 bytes) in every poll but uses only byte 0 (device class); the rest is in the
debug log. The app shows 25 fields from it (capture 015). Some are useful in HA: firmware and
hardware version on the device page, and a few values that show what the heater is doing
(power regulator fill, calculated power, PID value) or whether something went wrong (watchdog
resets, NOWATER / overheat events).

Read-only: no writes, no new BLE reads (b8 is already read every poll). Fields still
`hypothesis` become sensors only after the owner check below confirms them; until then they
stay out.

## 2. Non-Negotiables Checklist

- [ ] Each sensor's byte layout is `verified` in `KTX4_BLE.md` (captures or app) before it ships.
- [ ] No writes.
- [ ] Owner measurement steps are written out (section 5).
- [ ] `just py-check`, `just test`.

## 3. Affected Files

- `custom_components/terma_moa_blue/protocol.py` — `decode_diagnostics(raw) -> Diagnostics`
- `custom_components/terma_moa_blue/api.py` — keep the decoded diagnostics per poll
- `custom_components/terma_moa_blue/sensor.py` — diagnostic sensors
- `custom_components/terma_moa_blue/entity.py` — `sw_version` / `hw_version` in device info
- `docs/protocol/KTX4_BLE.md`, `docs/protocol/captures/021-…`
- `tests/test_protocol.py` (fixtures from 015 and the HA polls)

## 4. Technical Design

### Protocol / Byte Layout

From capture 015 (app screen = raw frame), big-endian; status today → target status.

| Bytes | Field (app label) | Today | Proposed entity |
| :--- | :--- | :--- | :--- |
| 0 | hardware version (2) | hypothesis (015) | device info `hw_version` |
| 1 | software version (15) | hypothesis (015) | device info `sw_version` |
| 20–21 | watchdog resets (48) | hypothesis | sensor "Watchdog Resets", disabled by default |
| 26 | power regulator fill (1) | hypothesis | sensor "Power Regulator Fill" |
| 27 | calculated heater power (46) | hypothesis, unit unknown | sensor "Calculated Power" (no unit until known) |
| 34 | current PID value (21) | hypothesis | sensor "PID Value", disabled by default |
| 8–15 | starts at the last OVHTOFF / OVHTON / AFT / NOWATER | hypothesis | not in this spec (all 0 except NOWATER 33; meaning of "starts" unclear) |
| 28–31, 42–43 | room target, element temp, counter A / 300 | verified | none (same as b1 / b2 / b4) |

All sensors: `EntityCategory.DIAGNOSTIC`, `state_class: measurement` (watchdog: `total_increasing`),
unknown if b8 is shorter than 44 bytes.

### Code

`Diagnostics` dataclass with the fields above, decoded in `protocol.py` next to
`decode_device_class`; sensors use the existing `value_fn` descriptions in `sensor.py`.

## 5. Owner Measurements Needed

One app screen is not enough to tell uint8 from uint16 or the units. Two more screens with
different heater states:

| # | Set device to | Record |
| :--- | :--- | :--- |
| D1 | heating now (element warming, e.g. manual heater 60 °C for 5 min) | app diagnostics screen (screenshot) + HA debug line `Raw room: …` from the same minute |
| D2 | not heating (manual heater 30 °C or off, element cooled down) | same |

Close the app before HA polls again (one connection at a time). The HA line must be within a
minute of the screenshot.

## 6. Verification Plan

- [x] `just py-check`, `just test`
- [x] D1 + D2 → capture 021: each proposed field matches the app twice with different values → `verified`
- [x] Deployed: device page shows firmware 15 / hardware 2; sensors shown (owner, 2026-12-15)

## 7. Step-by-Step Checklist

- [x] **Step 1:** (2026-12-15, capture 021; D2 = the stale app screen of the 00:17 read, not
      heating) D1, D2 (owner) → capture 021, `KTX4_BLE.md` statuses; drop fields that do not
      match or never change. Result: all proposed fields verified; 26 is 0/1 (heating flag?),
      27 = 0–100 (no unit, probably %), PID changes while heating (keep, disabled by default).
- [x] **Step 2:** (2026-12-15, 302 tests; versions read at setup, a firmware update shows after a reload; deployed, owner sees versions and sensors) `decode_diagnostics` + tests, device info versions, sensors; deploy; compare.
- [x] **Step 3:** LESSONS + STATUS, retro (2026-12-15).

## 8. Retro

- **Obstacles:** the app's diagnostics screen showed its last read from the night before (stale
  frame) and looked like a mismatch; the heater then held a dead Bluetooth connection and needed
  a power cycle.
- **Root cause & solution:** the app shows the raw frame next to the decoded values, so a stale
  screen was recognised by comparing the frame with the HA log, and it still served as the
  "not heating" screen (D2). Three app screens with different values verified the layout; only
  fields that matched and change (or are plain versions / counts) became sensors.
- **Left open:** unit of "Calculated Power" (0–100, probably %); meaning of 26 (0/1), 32–33,
  40–41; counter B reset and b8 14–15 +1 after a power cycle seen once.
- **Entries added to `docs/LESSONS.md`:** compare the raw frame on an app screen with the HA log
  before trusting its values (the app can show an old read); the dead connection lesson.
