# Capture 014: first writes from HA (SPEC-007 W1)

- **Date / time:** 2026-12-13 20:47–20:49 (+01:00), Sunday
- **How read:** HA debug log, SPEC-007 step 2 build; Room climate Off, then Heat
- **Context:** the owner installed the new Terma app (`org.terma.bluelineble` 2.0.1) earlier the same
  day (12:02) and connected it to the heater; b4/b5 changes below happened between 2026-12-10 and
  this capture, cause unknown (new app?)

## Raw Bytes

| Time | Action | Wrote | Read back |
| :--- | :--- | :--- | :--- |
| 20:47:09 | mode only, off | b3 ← `00` | b3 `00`, b1 target 24.0 kept |
| 20:49:29 | mode + setpoint, manual room 24 °C | b3 ← `05`, b1 ← `00 00 00 f0` | b3 `05`, b1 `00 f0 00 f0` |

Poll right after (20:49:33): b1 `00 f1 00 f0`, b2 `01 df 00 f0`, b3 `05`,
b4 `00 00 02 58 00 00 d8 00`, b5 `07 14 27`, b6 `00 00`,
b8 `02 0f 00 00 0a 00 00 0e 00 00 00 00 00 00 00 21 00 00 00 00 00 30 02 3f 01 1b 01 0f 00 f0 01 d9 01 07 15 00 00 21 04 ce 1c 01 00 02`.

Owner: the app showed off after the first write and manual 24 °C after the second.

## What Changed vs Previous Capture

- b4 counter A: `00 00 cb a4` (52132 s, 011, 2026-12-10) → `00 00 02 58` (600 s); counter B:
  46256 (constant in 010/011) → `00 00 d8 00` (55296). The counter was reset in between; HA did not
  write b4 (no reset code deployed).
- b5 clock: heater Sun 20:39 while HA was 20:49 → **10 min behind** (matched HA on 2026-12-10).
- b8 byte 15: `20` (011) → `21`; bytes 38–40 `04 ca be` → `04 ce 1c`.

## Interpretation

- Mode write `0` and `5` and the mode + setpoint sequence work like the app; read-back matches.
  W1 passed. The setpoint write wrote the value already stored (24), so W2 still has to show a
  changed setpoint.
- Counter B is not a simple copy of A at the reset (55296 is not a 300 s multiple). Open question
  for the owner: did the new app reset the counter or show "Total energy used"?
- Clock drift or a write by the new app: clock sync (step 4) will correct it.
