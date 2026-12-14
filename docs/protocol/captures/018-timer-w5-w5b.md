# Capture 018: timer start / stop from HA (SPEC-007 W5, W5b)

- **Date / time:** 2026-12-14 20:12–20:30 (+01:00), Monday
- **How read:** HA debug log, SPEC-007 step 3 build; owner compared with the new app 2.0.1

## Raw Bytes

| Time | Check | Wrote | Read back / poll | App |
| :--- | :--- | :--- | :--- | :--- |
| 20:13:00 | setup: manual heater 45 | b2 ← `00 00 01 c2` | b2 `01 c0 01 c2`, b3 `06` | — |
| 20:15:39 | W5 `start_timer` room 22 °C 5 min, turn off | b1 ← `00 00 00 dc`, b3 ← `01`, b6 ← `00 05` | b1 `00 f4 00 dc`, b3 `01`, **b6 `05 05`** | timer counting down from 5 min |
| 20:20:05 | W5 Stop Timer | b3 ← `06`, b2 ← `00 00 01 c2` | b3 `06`, b2 `01 b2 01 c2` | manual heater 45 °C |
| 20:20:34 | poll | — | b3 `06`, **b6 `01 05`** (not cleared by the mode change) | — |
| 20:26:27 | W5b `start_timer` room 22 °C 2 min, turn off | b1 ← `00 00 00 dc`, b3 ← `01`, b6 ← `00 02` | b3 `01`, **b6 `02 02`** | counting down from 2 min |
| 20:30:42 | first poll after the end | — | b3 **`00`** (off), b1 target still 22.0, **b6 `00 02`** | off |

## Interpretation

- Timer sequence (setpoint → mode `1` → b6) and Stop Timer (restore manual heater 45 via mode +
  setpoint) work like the app; W5 and W5b passed. Turn-off timer ends in mode `0`.
- b6 byte 0 = minutes remaining, **byte 1 = the timer length set** (`05`/`02` in 4 reads);
  a mode change does not clear b6, so HA shows the remaining time only in timer modes.
- After the timer the room target keeps the timer setpoint (22.0) while off.
