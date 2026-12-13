# Capture 017: setpoint written during a schedule block (SPEC-007 W3b)

- **Date / time:** 2026-12-13 21:39–23:03 (+01:00), Sunday
- **How read:** HA debug log, SPEC-007 step 2 build (diagnostic button "Test W3b Schedule Setpoint +1"),
  polls every ~5.6 min; owner compared with the new app 2.0.1. The app was **not** opened after 21:45.

## Reference State (ground truth)

| What | Value | Source |
| :--- | :--- | :--- |
| Mode | schedule room (`07`) the whole time | b3 |
| Program | Sun 07:00–23:00 room 24 °C (one block, 30-min slots all `0x18`), rest off | 012, app |

## Raw Bytes

| Time | b1 (room cur / target) | b8 26–27 | b8 40 | Note |
| :--- | :--- | :--- | :--- | :--- |
| 21:39:38 | write b1 ← `00 00 00 fa` (25) | | | read back `00 ef 00 fa` |
| 21:44 | `00 ef 00 fa` (23.9 / **25.0**) | `01 43` | `27` | app dashboard 24, app diagnostics "setpoints" 25 / 25 |
| 21:50 | `00 ef 00 fa` | `01 64` | `28` | |
| 21:55 | `00 f2 00 fa` (24.2 / **25.0**) | `01 64` | `29` | |
| 22:01 | `00 f6 00 f0` (24.6 / **24.0**) | `01 14` | `2a` | back to the program |
| 22:07–22:57 | target `00 f0` (24.0) | `01 57` → `00 00` → `01 64` | `2b`…`36` | |
| 23:03 | `00 eb 00 00` (target **0**) | `00 00` | `37` | off block; b2 target `00 00` too |

Full lines: owner's HA log 2026-12-13 21:39–23:03 (not copied; the table holds every changing field).

## What Changed vs Previous Capture

First setpoint write in a schedule mode.

## Interpretation

- The heater **accepts** a setpoint in a schedule mode and heats to it (element rose to 56 °C), but
  only **temporarily**: between 21:55 and 22:01 the target went back to the program value 24.0,
  although the block runs until 23:00 and the app was closed. The revert fits "until the next 30-min
  slot" or "until the full hour" (write at 21:39); one sample cannot tell them apart.
- Variant B ("held until the next block") does not hold: the override lasts at most ~30 min.
- b8 byte 40 is **not** an override flag (hypothesis from 21:44): it counts up by 1 about every
  5 min (`27` … `37` in 79 min), with or without the override.
- b8 26–27 look like a uint16 heater power / regulator value: 0 while the room is above target
  (22:23–22:35), >0 while heating (hypothesis).
- b8 28–29 (room target ×10) followed b1 in every poll, including `00 fa` → `00 f0` → `00 00`.
