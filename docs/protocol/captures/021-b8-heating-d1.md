# Capture 021: b8 while heating (SPEC-008 D1, first try)

- **Date / time:** 2026-12-15 20:51–20:57 (+01:00), Tuesday
- **How read:** HA debug log (2 polls) + app 2.0.1 diagnostics screenshot (20:57:19)
- **Device state:** manual heater, target 60 °C, element warming 48.4 → 53.0 °C, room 24.3 °C

## Raw Bytes (b8)

| Time | Bytes 24–43 |
| :--- | :--- |
| 20:51:15 (HA) | `01 1b 01 64 02 58 01 e3 01 08 15 00 00 41 04 d0 58 01 00 50` |
| 20:56:48 (HA) | `01 1b 01 64 02 58 02 13 01 09 15 00 00 41 04 d0 59 01 00 51` |
| app screen | `01 1b 00 00 00 00 00 e8 00 e1 15 00 00 81 04 cf 61 01 00 00` |

Bytes 0–23 equal in all three: `02 0f 00 00 0a 00 00 0e 00 00 00 00 00 00 00 21 00 00 00 00 00 30 02 3f`.

## Interpretation

- **The app screen is stale:** its raw frame equals byte for byte the HA read of 2026-12-15
  00:17:32 (after S4, when the owner last opened the app; counter A was 0 then). The app shows
  its last b8 read, also "Nastawy zapisane" 0.0 °C. Not usable as D1; the app values do match
  their own frame with the 015 mapping (30–31 = 232, 36–37 = 129, 38–39 = 1231, 40–41 = 24833).
- From the HA polls (hypotheses, need D2 and a fresh app screen):
  - 26: `01` heating (here and 015), `00` not heating (00:17) → heating on/off?
  - 27: `0x64` = 100 at full heating, 46 in 015 (near the target), 0 not heating → power in %?
  - 28–29 `02 58` = 60.0 = element target in heater mode (room target in room mode, 014–016) —
    the active target ×10.
  - 30–31 = element temperature ×10 again (48.3 / 53.1 vs b2 48.4 / 53.0).
  - 32–33 is one uint16 (`01 08`, `01 09`, `00 e1`, 015 `01 07`), not "byte 33 first min
    temperature" as the app shows it; meaning unknown.
  - 34 = 21 (PID value) in every read so far, also while heating → not useful as a sensor.
  - 36–37 = 65 now, 129 before; 42–43 = counter A / 300 again (80, 81).

## Second try (fresh app read, 21:10)

| Time | Bytes 14–15 / 24–43 |
| :--- | :--- |
| ~21:10 (app, raw frame on the screen) | `00 22` / `01 1b 01 64 02 58 02 12 01 0c 09 00 00 41 04 d0 d1 01 00 53` |
| 21:11:27 (HA) | `00 22` / `01 1b 01 64 02 58 02 06 01 0b 07 00 00 41 04 d0 d1 01 00 53` |

App values (Polish UI) against the app frame, 015 mapping:

| Bytes | App | Frame | 00:17 screen (not heating) | 015 (near target) |
| :--- | :--- | :--- | :--- | :--- |
| 14–15 NOWATER starts | 34 | `00 22` | 33 | 33 |
| 26 power regulator fill | 1 | `01` | 0 | 1 |
| 27 calculated heater power | 100 | `64` | 0 | 46 |
| 28 / 29 "initial room temp 1 / 2" | 2 / 88 | `02 58` (= 600, target 60.0) | 0 / 0 | 0 / 240 |
| 30–31 | 530 | `02 12` (element 53.0) | 232 | 517 |
| 33 first min temp NOWATER | 12 | `0c` (32 = `01`) | 225 | 7 |
| 34 PID value | 9 | `09` | 21 | 21 |
| 36–37 last heater temp | 65 | `00 41` | 129 | 129 |
| 38–39 last room temp | 1232 | `04 d0` | 1231 | 1230 |
| 40–41 operating state | −12031 | `d1 01` (**signed** int16) | 24833 | 7937 |
| 42–43 | — (not shown) | `00 53` = 83 = 24900 / 300 | `00 00` | `00 04` |

- **Layout verified:** every field matches the app on three screens (015, the 00:17 screen, this
  one), with different values in 26, 27, 30–31, 33, 34, 36–37, 38–40. Fields 0–1, 20–23, 25
  never changed but the app shows them from the same positions.
- 26 is 0 or 1 so far (on/off, not a fill %); 27 = 0 / 46 / 100 → probably % (unit not stated by
  the app); 34 changes while heating (21 → 9, HA 7).
- 32–33: the app shows byte 33 only; HA sees `01 0b` / `01 0c` and `00 e1` — probably one uint16,
  meaning unknown.
- **Power cycle in between (owner):** after the first try the heater showed an active
  Bluetooth connection but neither HA nor the app could connect; the owner unplugged it briefly,
  then set manual heater mode again (HA wrote mode 6 at 21:06). After the power cycle:
  - b4 counter B `00 00 6f 54` → `00 00 00 00`, counter A kept counting (24300 → 24900 s) →
    **A survives a power loss, B does not** (one observation);
  - b8 14–15 (app: starts at the last NOWATER event) 33 → 34, NOWATER flag still 0 → the heater
    may count a start-up as a NOWATER start (one observation; 33 → 34 matches one power-up).
